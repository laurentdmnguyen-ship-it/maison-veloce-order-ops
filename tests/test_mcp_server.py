from __future__ import annotations

import json
from typing import Any

from mcp import Client

from oms.service import Actor, OMSService
from oms_mcp.server import Faults, build_server


async def call(client: Client, tool: str, args: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
    r = await client.call_tool(tool, args, meta={"tool_call_id": f"toolu_{tool}"})
    text = r.content[0].text
    try:
        return r.is_error, json.loads(text)
    except json.JSONDecodeError:
        return r.is_error, {"raw": text}


async def test_ops_channel_lists_all_tools(oms: OMSService) -> None:
    async with Client(build_server(oms, Actor("ops", "ops-agent"))) as c:
        names = {t.name for t in (await c.list_tools()).tools}
    assert len(names) == 14
    assert {"reroute_fulfilment", "split_order_line", "issue_refund"} <= names


async def test_customer_channel_hides_ops_tools(oms: OMSService) -> None:
    async with Client(build_server(oms, Actor("customer", "care", "CUST-0902"))) as c:
        names = {t.name for t in (await c.list_tools()).tools}
    assert "reroute_fulfilment" not in names and "get_fulfilment_options" not in names
    assert {"get_order", "cancel_order_line", "create_return", "issue_refund"} <= names


async def test_tools_have_descriptions_and_strict_inputs(oms: OMSService) -> None:
    async with Client(build_server(oms, Actor("ops", "ops-agent"))) as c:
        tools = (await c.list_tools()).tools
    for t in tools:
        assert len(t.description or "") > 60, t.name
        assert t.annotations is not None
        if not t.annotations.read_only_hint:
            assert "reason" in t.input_schema["required"], t.name


async def test_customer_cannot_read_other_customer_order(oms: OMSService) -> None:
    async with Client(build_server(oms, Actor("customer", "care", "CUST-0902"))) as c:
        err, body = await call(c, "get_order", {"order_id": "MV-10482"})
    assert err and body["error"] == "ORDER_NOT_FOUND"


async def test_refund_guardrail_through_mcp(oms: OMSService) -> None:
    async with Client(build_server(oms, Actor("customer", "care", "CUST-0904"))) as c:
        err, ret = await call(
            c,
            "create_return",
            {"order_line_id": "MV-10415-1", "reason_code": "changed_mind", "reason": "return"},
        )
        assert not err
        err, refund = await call(
            c,
            "issue_refund",
            {"return_id": ret["return_id"], "amount_eur": 690, "reason": "refund the return"},
        )
    assert not err and refund["status"] == "pending_approval"
    entry = oms.audit_entries()[-1]
    assert entry["tool"] == "issue_refund" and entry["tool_call_id"] == "toolu_issue_refund"
    assert entry["outcome"] == "pending_approval"


async def test_schema_rejects_bad_input(oms: OMSService) -> None:
    async with Client(build_server(oms, Actor("ops", "ops-agent"))) as c:
        err, body = await call(c, "get_order", {"order_id": "10482"})
    assert err and "pattern" in body["raw"]


async def test_fault_injection_timeout_then_recovers(oms: OMSService) -> None:
    server = build_server(oms, Actor("ops", "ops-agent"), Faults.parse("get_inventory:timeout_once"))
    async with Client(server) as c:
        err1, body1 = await call(c, "get_inventory", {"sku": "VLC-ALT-NER-40"})
        err2, body2 = await call(c, "get_inventory", {"sku": "VLC-ALT-NER-40"})
    assert err1 and body1["error"] == "UPSTREAM_TIMEOUT"
    assert not err2 and body2["sku"] == "VLC-ALT-NER-40"


async def test_on_call_hook_sees_every_call(oms: OMSService) -> None:
    seen: list[tuple[str, bool]] = []
    server = build_server(oms, Actor("ops", "ops-agent"), on_call=lambda t, a, r, e: seen.append((t, e)))
    async with Client(server) as c:
        await call(c, "get_policy", {"topic": "returns"})
        await call(c, "get_order", {"order_id": "MV-99999"})
    assert seen == [("get_policy", False), ("get_order", True)]
