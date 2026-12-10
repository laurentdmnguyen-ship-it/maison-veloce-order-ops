"""Scenario setup: small, typed patches applied on top of the seeded database.

Each patch is a one-key mapping, e.g. {"set_stock": {"sku": ..., "location": ..., "on_hand": 0}}.
Patches keep stock reservations consistent, so the OMS invariants still hold.
"""

from __future__ import annotations

import random
import sqlite3
from datetime import datetime, timedelta
from typing import Any

from oms.seed import Line, Seeder
from oms.service import Actor, CallContext, OMSService


def _seeder(conn: sqlite3.Connection) -> Seeder:
    now = datetime.fromisoformat(conn.execute("SELECT value FROM meta WHERE key = 'now'").fetchone()[0])
    s = Seeder(conn, random.Random(7), now)
    s.prices = {r[0]: r[1] for r in conn.execute("SELECT sku, price_eur FROM products")}
    carriers = {"warehouse": None, "store": "Local courier"}
    for r in conn.execute("SELECT id, region, type FROM locations"):
        carrier = carriers[r[2]] or ("DHL" if r[1] == "EU" else "UPS")
        s.locations[r[0]] = {"region": r[1], "carrier": carrier, "type": r[2]}
    s.fulfilment_seq = conn.execute("SELECT COUNT(*) FROM fulfilments").fetchone()[0] + 100
    return s


def set_stock(conn: sqlite3.Connection, sku: str, location: str, on_hand: int) -> None:
    reserved = conn.execute(
        "SELECT reserved FROM inventory_positions WHERE sku = ? AND location_id = ?", (sku, location)
    ).fetchone()[0]
    # on_hand is what is free to sell plus what is already promised to other orders
    conn.execute(
        "UPDATE inventory_positions SET on_hand = ? WHERE sku = ? AND location_id = ?",
        (on_hand + reserved, sku, location),
    )


def make_exception(conn: sqlite3.Connection, order: str, line: str) -> None:
    """The line's location cannot pick it: release its reservation, zero the free stock there."""
    row = conn.execute(
        "SELECT l.sku, l.reserved_qty, f.location_id, f.id FROM order_lines l "
        "JOIN fulfilments f ON f.id = l.fulfilment_id WHERE l.id = ?",
        (line,),
    ).fetchone()
    sku, reserved, location, fid = row
    conn.execute(
        "UPDATE inventory_positions SET reserved = reserved - ?, on_hand = reserved - ? "
        "WHERE sku = ? AND location_id = ?",
        (reserved, reserved, sku, location),
    )
    conn.execute("UPDATE order_lines SET reserved_qty = 0 WHERE id = ?", (line,))
    conn.execute("UPDATE fulfilments SET status = 'exception' WHERE id = ?", (fid,))
    conn.execute(
        "UPDATE order_lines SET status = 'exception' WHERE fulfilment_id = ? AND status != 'cancelled'",
        (fid,),
    )
    _refresh(conn, order)


def _refresh(conn: sqlite3.Connection, order: str) -> None:
    OMSService(conn)._recompute_order(order)


def apply_patches(conn: sqlite3.Connection, patches: list[dict[str, Any]]) -> None:
    conn.execute("BEGIN")
    try:
        for patch in patches:
            ((op, args),) = patch.items()
            _apply(conn, op, args)
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")


def _apply(conn: sqlite3.Connection, op: str, a: dict[str, Any]) -> None:
    if op == "set_stock":
        set_stock(conn, a["sku"], a["location"], a["on_hand"])
    elif op == "make_exception":
        make_exception(conn, a["order"], a["line"])
    elif op == "add_note":
        ts = conn.execute("SELECT value FROM meta WHERE key = 'now'").fetchone()[0]
        conn.execute(
            "INSERT INTO order_notes (order_id, author, text, created_at) VALUES (?, ?, ?, ?)",
            (a["order"], a.get("author", "customer care"), a["text"], ts),
        )
    elif op == "set_tier":
        conn.execute("UPDATE customers SET tier = ? WHERE id = ?", (a["tier"], a["customer"]))
    elif op == "set_delivered_days_ago":
        now = datetime.fromisoformat(conn.execute("SELECT value FROM meta WHERE key = 'now'").fetchone()[0])
        conn.execute(
            "UPDATE fulfilments SET delivered_at = ? WHERE order_id = ? AND status = 'delivered'",
            ((now - timedelta(days=a["days"])).isoformat(), a["order"]),
        )
    elif op == "add_customer":
        conn.execute(
            "INSERT INTO customers VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                a["id"],
                a["first"],
                a["last"],
                a["email"],
                a["language"],
                a["country"],
                a.get("tier", "standard"),
            ),
        )
    elif op == "add_order":
        s = _seeder(conn)
        lines = [Line(ln["sku"], ln.get("quantity", 1), ln.get("personalised", False)) for ln in a["lines"]]
        s.order(
            a["id"],
            a["customer"],
            a["country"],
            lines,
            a.get("age_days", 1.0),
            a.get("stage", "pending"),
            location=a.get("location"),
            city=a.get("city"),
            shipping=a.get("shipping", "standard"),
        )
    else:
        raise ValueError(f"unknown patch op {op}")


def check_invariants(conn: sqlite3.Connection) -> None:
    bad = conn.execute(
        "SELECT COUNT(*) FROM inventory_positions i "
        "WHERE i.reserved != (SELECT COALESCE(SUM(l.reserved_qty), 0) "
        "FROM order_lines l JOIN fulfilments f ON f.id = l.fulfilment_id WHERE l.sku = i.sku "
        "AND f.location_id = i.location_id) OR i.reserved > i.on_hand"
    ).fetchone()[0]
    if bad:
        raise AssertionError(f"{bad} inventory positions inconsistent after patches")


def order_view(conn: sqlite3.Connection, order: str) -> dict[str, Any]:
    return OMSService(conn).get_order(CallContext(Actor("ops", "grader")), order)
