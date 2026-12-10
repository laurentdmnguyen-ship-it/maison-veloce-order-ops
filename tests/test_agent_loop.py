from __future__ import annotations

from pathlib import Path

import pytest

from agent.config import Settings
from agent.events import EventSink
from agent.loop import Task, load_system_prompt, run_agent
from agent.mcp_bridge import to_claude_tools
from oms.db import connect, copy_db
from tests.fake_claude import FakeClaude

UC1_SCRIPT = [
    [("think", "Look at the order first."), ("tool", "get_order", {"order_id": "MV-10482"})],
    [
        ("text", "Checking options."),
        ("tool", "get_fulfilment_options", {"order_line_id": "MV-10482-1"}),
        ("tool", "get_policy", {"topic": "sourcing"}),
    ],
    [
        (
            "tool",
            "reroute_fulfilment",
            {"fulfilment_id": "FUL-00001", "location_id": "ST-PAR-01", "reason": "Milan out of stock, VIC"},
        )
    ],
    [("tool", "add_order_note", {"order_id": "MV-10482", "text": "Rerouted to Paris.", "reason": "trace"})],
    [("text", "Done: rerouted to Paris boutique, delivery tomorrow.")],
]


@pytest.fixture
def db(seeded_db: Path, tmp_path: Path) -> Path:
    return copy_db(seeded_db, tmp_path / "oms.sqlite")


async def test_loop_runs_tools_and_emits_events(db: Path, tmp_path: Path) -> None:
    fake = FakeClaude(UC1_SCRIPT)
    sink = EventSink(jsonl_path=tmp_path / "e.jsonl")
    settings = Settings(model="claude-sonnet-5-5", db_path=db)
    res = await run_agent(
        Task("Sort out MV-10482", channel="ops"), settings, db, sink, transport="inprocess", client=fake
    )
    assert res.stop_reason == "end_turn"
    assert res.final_text.startswith("Done")
    assert [c["name"] for c in res.tool_calls] == [
        "get_order",
        "get_fulfilment_options",
        "get_policy",
        "reroute_fulfilment",
        "add_order_note",
    ]
    assert not any(c["is_error"] for c in res.tool_calls)
    types = [e["type"] for e in res.events]
    assert types[0] == "session_start" and types[-1] == "session_end"
    assert {"thinking", "assistant_text", "tool_call", "tool_result", "oms_state", "audit", "usage"} <= set(
        types
    )
    state = next(e for e in res.events if e["type"] == "oms_state")
    assert state["before"]["status"] == "exception" and state["after"]["status"] == "confirmed"
    audit = next(e for e in res.events if e["type"] == "audit")["entries"][0]
    assert audit["tool_call_id"].startswith("toolu_")  # Claude tool_use id reached the audit log
    assert (tmp_path / "e.jsonl").read_text().count("\n") == len(res.events)
    # the OMS really changed
    conn = connect(db)
    assert conn.execute("SELECT status FROM orders WHERE id = 'MV-10482'").fetchone()[0] == "confirmed"


async def test_requests_are_cache_friendly(db: Path) -> None:
    fake = FakeClaude(UC1_SCRIPT)
    settings = Settings(model="claude-sonnet-5-5", db_path=db)
    await run_agent(Task("Sort out MV-10482"), settings, db, EventSink(), transport="inprocess", client=fake)
    first, second = fake.requests[0], fake.requests[1]
    assert first["system"] == second["system"] and first["tools"] == second["tools"]
    assert first["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert first["cache_control"] == {"type": "ephemeral"}
    # append-only: the history of request 1 is a prefix of request 2
    assert second["messages"][: len(first["messages"])] == first["messages"]
    assert "tool_choice" not in first  # forced tool choice is a 400 on current models
    assert first["fallbacks"] == "default"


async def test_caching_can_be_disabled(db: Path) -> None:
    fake = FakeClaude([[("text", "hello")]])
    settings = Settings(model="claude-haiku-5-5", caching=False, db_path=db)
    await run_agent(Task("hi"), settings, db, EventSink(), transport="inprocess", client=fake)
    req = fake.requests[0]
    assert "cache_control" not in req and "cache_control" not in req["system"][0]
    assert "fallbacks" not in req  # no server-side fallback for Haiku


async def test_customer_channel_cannot_reach_other_orders(db: Path) -> None:
    fake = FakeClaude([[("tool", "get_order", {"order_id": "MV-10482"})], [("text", "Sorry.")]])
    settings = Settings(db_path=db)
    res = await run_agent(
        Task("Show me MV-10482", channel="customer", customer_id="CUST-0902"),
        settings,
        db,
        EventSink(),
        transport="inprocess",
        client=fake,
    )
    assert res.tool_calls[0]["is_error"] and res.tool_calls[0]["result"]["error"] == "ORDER_NOT_FOUND"
    tool_names = {t["name"] for t in fake.requests[0]["tools"]}
    assert "reroute_fulfilment" not in tool_names
    assert "Inès Dubois (CUST-0902)" in fake.requests[0]["messages"][0]["content"]


def test_system_prompt_per_channel() -> None:
    ops = load_system_prompt("v1", "ops")
    cust = load_system_prompt("v1", "customer")
    assert "operations console" in ops and "customer service chat" not in ops
    assert "customer service chat" in cust and "operations console" not in cust


def test_strict_tool_schemas() -> None:
    class T:
        name = "x"
        description = "d"
        input_schema = {  # noqa: RUF012
            "type": "object",
            "title": "xArgs",
            "properties": {
                "a": {"type": "string", "minLength": 5, "title": "A"},
                "n": {"type": "integer", "maximum": 3},
            },
            "required": ["a"],
        }

    tool = to_claude_tools([T()])[0]
    assert tool["strict"] is True
    schema = tool["input_schema"]
    assert schema["additionalProperties"] is False
    assert "title" not in schema and "minLength" not in schema["properties"]["a"]
    assert "maximum" not in schema["properties"]["n"]
