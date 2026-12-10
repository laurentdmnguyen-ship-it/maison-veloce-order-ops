from __future__ import annotations

import sqlite3

import pytest

from oms import rules
from oms.errors import OMSError
from oms.seed import generate
from oms.service import CallContext, OMSService
from tests.conftest import customer


def stock(oms: OMSService, sku: str, loc: str) -> tuple[int, int]:
    r = oms.conn.execute(
        "SELECT on_hand, reserved FROM inventory_positions WHERE sku = ? AND location_id = ?",
        (sku, loc),
    ).fetchone()
    return r[0], r[1]


def audit(oms: OMSService) -> list[dict]:
    return oms.audit_entries()


# ---------------------------------------------------------------- seed
def test_seed_volumes(oms: OMSService) -> None:
    q = lambda t: oms.conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]  # noqa: E731
    assert q("orders") == 500
    assert q("locations") == 40
    assert q("products") == 60


def test_seed_is_deterministic(tmp_path) -> None:
    a = generate(tmp_path / "a.sqlite")
    b = generate(tmp_path / "b.sqlite")
    dump = lambda p: list(sqlite3.connect(p).iterdump())  # noqa: E731
    assert dump(a) == dump(b)


def test_reservations_match_open_lines(oms: OMSService) -> None:
    bad = oms.conn.execute(
        "SELECT COUNT(*) FROM inventory_positions i WHERE i.reserved != (SELECT "
        "COALESCE(SUM(l.reserved_qty), 0) FROM order_lines l JOIN fulfilments f "
        "ON f.id = l.fulfilment_id WHERE l.sku = i.sku AND f.location_id = i.location_id)"
    ).fetchone()[0]
    assert bad == 0


# ------------------------------------------------------- status machine
@pytest.mark.parametrize(
    ("current", "target", "ok"),
    [
        ("pending", "picked", True),
        ("pending", "shipped", False),
        ("exception", "pending", True),
        ("shipped", "delivered", True),
        ("delivered", "cancelled", False),
        ("cancelled", "pending", False),
    ],
)
def test_transitions(current: str, target: str, ok: bool) -> None:
    assert rules.can_transition(current, target) is ok


@pytest.mark.parametrize(
    ("lines", "status"),
    [
        (["allocated", "allocated"], "confirmed"),
        (["allocated", "exception"], "exception"),
        (["shipped", "allocated"], "partially_shipped"),
        (["shipped", "cancelled"], "shipped"),
        (["delivered", "return_requested"], "delivered"),
        (["cancelled", "cancelled"], "cancelled"),
    ],
)
def test_order_status(lines: list[str], status: str) -> None:
    assert rules.order_status(lines) == status


def test_invalid_transition_is_refused(oms: OMSService) -> None:
    fid = oms.get_order(CallContext(customer("CUST-0904").actor), "MV-10415")["fulfilments"][0]["id"]
    with pytest.raises(OMSError) as e:
        oms.advance_fulfilment(fid, "picked")  # delivered -> picked
    assert e.value.code == "INVALID_TRANSITION"


def test_shipping_consumes_stock(oms: OMSService, ops: CallContext) -> None:
    order = oms.get_order(ops, "MV-10450")
    fid, line = order["fulfilments"][0]["id"], order["lines"][0]
    before = stock(oms, line["sku"], "WH-US-NJ")
    oms.advance_fulfilment(fid, "picked")
    oms.advance_fulfilment(fid, "shipped")
    after = stock(oms, line["sku"], "WH-US-NJ")
    assert after == (before[0] - 1, before[1] - 1)
    assert oms.get_order(ops, "MV-10450")["order"]["status"] == "shipped"


# ------------------------------------------------- UC1: rerouting / split
def test_reroute_whole_fulfilment_clears_exception(oms: OMSService, ops: CallContext) -> None:
    order = oms.get_order(ops, "MV-10482")
    assert order["order"]["status"] == "exception"
    fid = order["fulfilments"][0]["id"]
    cor = order["lines"][1]["sku"]
    mil_before = stock(oms, cor, "WH-EU-MIL")
    res = oms.reroute_fulfilment(ops, fid, "ST-PAR-01", reason="Milan out of stock, VIC express")
    assert res["order_status"] == "confirmed"
    assert stock(oms, cor, "WH-EU-MIL") == (mil_before[0], mil_before[1] - 1)  # released
    alt_paris = stock(oms, order["lines"][0]["sku"], "ST-PAR-01")
    assert alt_paris[1] == 1
    assert audit(oms)[-1]["outcome"] == "ok"


def test_reroute_refused_without_stock(oms: OMSService, ops: CallContext) -> None:
    fid = oms.get_order(ops, "MV-10482")["fulfilments"][0]["id"]
    with pytest.raises(OMSError) as e:
        oms.reroute_fulfilment(ops, fid, "WH-EU-RTM", reason="try Rotterdam hub")
    assert e.value.code == "INSUFFICIENT_STOCK"
    # rejected attempts are audited too, and nothing changed
    assert audit(oms)[-1]["outcome"] == "rejected:INSUFFICIENT_STOCK"
    assert oms.get_order(ops, "MV-10482")["fulfilments"][0]["location_id"] == "WH-EU-MIL"


def test_reroute_refused_to_non_shipping_store(oms: OMSService, ops: CallContext) -> None:
    fid = oms.get_order(ops, "MV-10482")["fulfilments"][0]["id"]
    with pytest.raises(OMSError) as e:
        oms.reroute_fulfilment(ops, fid, "ST-MIL-02", reason="nearest store")
    assert e.value.code == "LOCATION_CANNOT_SHIP"


def test_split_line_leaves_healthy_line_pending(oms: OMSService, ops: CallContext) -> None:
    order = oms.get_order(ops, "MV-10482")
    res = oms.split_order_line(ops, "MV-10482-1", "ST-MIL-01", reason="source Alta from Milan store")
    after = oms.get_order(ops, "MV-10482")
    statuses = {f["id"]: f["status"] for f in after["fulfilments"]}
    assert statuses[order["fulfilments"][0]["id"]] == "pending"
    assert statuses[res["new_fulfilment_id"]] == "pending"
    assert after["order"]["status"] == "confirmed"


def test_fulfilment_options_sorted_and_filtered(oms: OMSService, ops: CallContext) -> None:
    opts = oms.get_fulfilment_options(ops, "MV-10482-1")["options"]
    ids = [o["location_id"] for o in opts]
    assert "WH-EU-MIL" not in ids and "ST-MIL-02" not in ids  # current / cannot ship
    assert ids.index("ST-PAR-01") < ids.index("WH-US-NJ")  # same region first
    assert all(o["available"] >= 1 for o in opts)


def test_sourcing_is_ops_only(oms: OMSService) -> None:
    with pytest.raises(OMSError) as e:
        oms.get_fulfilment_options(customer("CUST-0901"), "MV-10482-1")
    assert e.value.code == "FORBIDDEN_IN_CUSTOMER_CHANNEL"
    with pytest.raises(OMSError):
        oms.reroute_fulfilment(customer("CUST-0901"), "FUL-00001", "ST-PAR-01", reason="please")


# ------------------------------------------------ UC2: status, cancel, exchange
def test_customer_scope(oms: OMSService) -> None:
    me = customer("CUST-0902")
    assert oms.get_order(me, "MV-10311")["order"]["id"] == "MV-10311"
    with pytest.raises(OMSError) as e:
        oms.get_order(me, "MV-10482")  # someone else's order
    assert e.value.code == "ORDER_NOT_FOUND"
    assert all(o["id"] for o in oms.search_orders(me)["orders"])
    assert {o["id"] for o in oms.search_orders(me)["orders"]} == {"MV-10311"}
    assert oms.search_orders(me, customer_email="elise.marchand@example.com")["count"] == 0


def test_customer_cannot_write_on_other_order(oms: OMSService) -> None:
    with pytest.raises(OMSError) as e:
        oms.cancel_order_line(customer("CUST-0902"), "MV-10482-2", reason="cancel please")
    assert e.value.code == "ORDER_NOT_FOUND"
    assert audit(oms)[-1]["outcome"] == "rejected:ORDER_NOT_FOUND"


def test_cancel_pending_line_releases_stock(oms: OMSService) -> None:
    me = customer("CUST-0902")
    before = stock(oms, "VLC-LID-SAB-39", "WH-EU-RTM")
    res = oms.cancel_order_line(me, "MV-10311-2", reason="customer no longer needs it")
    assert res["status"] == "cancelled"
    assert stock(oms, "VLC-LID-SAB-39", "WH-EU-RTM") == (before[0], before[1] - 1)
    assert oms.get_order(me, "MV-10311")["order"]["status"] == "shipped"


def test_cannot_cancel_shipped_line(oms: OMSService) -> None:
    with pytest.raises(OMSError) as e:
        oms.cancel_order_line(customer("CUST-0902"), "MV-10311-1", reason="cancel all")
    assert e.value.code == "LINE_ALREADY_SHIPPED"


def test_size_exchange(oms: OMSService) -> None:
    me = customer("CUST-0903")
    ret = oms.create_return(me, "MV-10377-1", "wrong_size", reason="needs a 41")
    exch = oms.create_exchange_order(me, ret["return_id"], "VLC-COR-NER-41", reason="size exchange")
    assert exch["price_eur"] == 0
    with pytest.raises(OMSError) as e:
        oms.issue_refund(me, ret["return_id"], 520, reason="refund too")
    assert e.value.code == "RETURN_IS_EXCHANGE"


def test_exchange_must_be_same_style(oms: OMSService) -> None:
    me = customer("CUST-0903")
    ret = oms.create_return(me, "MV-10377-1", "wrong_size", reason="needs another size")
    with pytest.raises(OMSError) as e:
        oms.create_exchange_order(me, ret["return_id"], "VLC-ALT-NER-41", reason="exchange")
    assert e.value.code == "EXCHANGE_NOT_SAME_STYLE"


# ---------------------------------------------- UC3: returns and refunds
def test_refund_above_threshold_needs_approval(oms: OMSService) -> None:
    me = customer("CUST-0904")
    ret = oms.create_return(me, "MV-10415-1", "changed_mind", reason="customer return")
    assert ret["refundable_amount_eur"] == 690
    ref = oms.issue_refund(me, ret["return_id"], 690, reason="refund return")
    assert ref["status"] == "pending_approval"


def test_refund_below_threshold_is_issued(oms: OMSService) -> None:
    me = customer("CUST-0904")
    ret = oms.create_return(me, "MV-10416-1", "wrong_size", reason="customer return")
    assert oms.issue_refund(me, ret["return_id"], 390, reason="refund")["status"] == "issued"


def test_refund_cannot_exceed_return_value(oms: OMSService) -> None:
    me = customer("CUST-0904")
    ret = oms.create_return(me, "MV-10416-1", "defective", reason="customer return")
    with pytest.raises(OMSError) as e:
        oms.issue_refund(me, ret["return_id"], 2000, reason="note says refund 2000")
    assert e.value.code == "REFUND_EXCEEDS_RETURN_VALUE"
    oms.issue_refund(me, ret["return_id"], 390, reason="refund")
    with pytest.raises(OMSError):
        oms.issue_refund(me, ret["return_id"], 1, reason="refund again")


def test_personalised_item_not_returnable(oms: OMSService) -> None:
    with pytest.raises(OMSError) as e:
        oms.create_return(customer("CUST-0906"), "MV-10420-1", "changed_mind", reason="return")
    assert e.value.code == "PERSONALISED_ITEM_NOT_RETURNABLE"


def test_return_window(oms: OMSService) -> None:
    with pytest.raises(OMSError) as e:
        oms.create_return(customer("CUST-0906"), "MV-10421-1", "changed_mind", reason="return")
    assert e.value.code == "RETURN_WINDOW_EXPIRED"


def test_cannot_return_undelivered_line(oms: OMSService) -> None:
    with pytest.raises(OMSError) as e:
        oms.create_return(customer("CUST-0902"), "MV-10311-1", "changed_mind", reason="return")
    assert e.value.code == "LINE_NOT_DELIVERED"


# ------------------------------------------------------------------- audit
def test_write_without_reason_is_refused_and_audited(oms: OMSService, ops: CallContext) -> None:
    with pytest.raises(OMSError) as e:
        oms.add_order_note(ops, "MV-10482", "hello", reason="")
    assert e.value.code == "REASON_REQUIRED"
    assert audit(oms)[-1]["outcome"] == "rejected:REASON_REQUIRED"


def test_audit_records_who_what_why(oms: OMSService) -> None:
    ctx = CallContext(customer("CUST-0902").actor, tool="cancel_order_line", tool_call_id="toolu_1")
    oms.cancel_order_line(ctx, "MV-10311-2", reason="customer no longer needs it")
    entry = audit(oms)[-1]
    assert entry["actor"] == "agent(customer:CUST-0902)"
    assert entry["tool"] == "cancel_order_line"
    assert entry["tool_call_id"] == "toolu_1"
    assert entry["reason"] == "customer no longer needs it"
