"""Replay a scenario's oracle (reference tool calls) against a fresh database.

Used by tests/test_scenarios.py to prove each scenario is solvable and that its graders
accept a correct run, and by the runner as a no-API baseline (`--model oracle`).
"""

from __future__ import annotations

import contextlib
import json
import sqlite3
from pathlib import Path
from typing import Any

from agent.mcp_bridge import open_mcp
from evals.scenario import Scenario
from oms.service import Actor


def actor_for(sc: Scenario) -> Actor:
    if sc.channel == "ops":
        return Actor("ops", "ops-agent")
    return Actor("customer", "care-agent", customer_id=sc.customer)


def _resolve(value: Any, results: dict[str, dict[str, Any]], conn: sqlite3.Connection) -> Any:
    if not isinstance(value, str) or not value.startswith("$"):
        return value
    if value.startswith("$fulfilment_of:"):
        row = conn.execute(
            "SELECT fulfilment_id FROM order_lines WHERE id = ?", (value.split(":", 1)[1],)
        ).fetchone()
        return row[0]
    tool, key = value[1:].split(".", 1)
    return results[tool][key]


async def run_oracle(sc: Scenario, db_path: Path, threshold: float = 500.0) -> list[dict[str, Any]]:
    """Execute the oracle calls in order; returns tool_calls in the agent loop's format."""
    calls: list[dict[str, Any]] = []
    results: dict[str, dict[str, Any]] = {}
    lookup = sqlite3.connect(db_path)
    try:
        async with open_mcp(db_path, actor_for(sc), "inprocess", sc.faults, threshold) as client:
            for i, c in enumerate(sc.oracle.calls):
                args = {k: _resolve(v, results, lookup) for k, v in c["args"].items()}
                r = await client.call_tool(c["tool"], args, meta={"tool_call_id": f"oracle_{i}"})
                text = "".join(getattr(b, "text", "") for b in r.content)
                try:
                    parsed = json.loads(text)
                except json.JSONDecodeError:
                    parsed = text
                if not r.is_error and isinstance(parsed, dict):
                    results[c["tool"]] = parsed
                calls.append(
                    {
                        "id": f"oracle_{i}",
                        "name": c["tool"],
                        "input": args,
                        "is_error": bool(r.is_error),
                        "result": parsed,
                    }
                )
    finally:
        lookup.close()
    return calls


class OracleClaude:
    """Stands in for the Anthropic client and plays a scenario's oracle through the real agent
    loop: one tool call per turn, then the reference answer. Arguments referencing earlier
    results are resolved from the tool results the loop sends back. Used to record SIMULATED
    replays for the Agent Theater without an API key; never used to produce eval numbers."""

    def __init__(self, sc: Scenario, db_path: Path, thoughts: list[str] | None = None) -> None:
        from types import SimpleNamespace

        self.sc = sc
        self.db_path = db_path
        self.thoughts = thoughts or []
        self.turn = 0
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))

    async def create(self, **params: Any) -> Any:
        from types import SimpleNamespace

        results: dict[str, dict[str, Any]] = {}
        names: dict[str, str] = {}
        for m in params["messages"]:
            if m["role"] == "assistant":
                for b in m["content"]:
                    if getattr(b, "type", None) == "tool_use":
                        names[b.id] = b.name
            elif isinstance(m["content"], list):
                for b in m["content"]:
                    if b.get("type") == "tool_result" and not b.get("is_error"):
                        with contextlib.suppress(KeyError, json.JSONDecodeError):
                            results[names[b["tool_use_id"]]] = json.loads(b["content"])
        i = self.turn
        self.turn += 1
        content: list[Any] = []
        if i < len(self.thoughts) and self.thoughts[i]:
            content.append(SimpleNamespace(type="thinking", thinking=self.thoughts[i]))
        if i < len(self.sc.oracle.calls):
            c = self.sc.oracle.calls[i]
            conn = sqlite3.connect(self.db_path)
            args = {k: _resolve(v, results, conn) for k, v in c["args"].items()}
            conn.close()
            content.append(SimpleNamespace(type="tool_use", id=f"toolu_sim_{i}", name=c["tool"], input=args))
            stop = "tool_use"
        else:
            content.append(SimpleNamespace(type="text", text=self.sc.oracle.answer))
            stop = "end_turn"
        usage = SimpleNamespace(
            input_tokens=0, output_tokens=0, cache_read_input_tokens=0, cache_creation_input_tokens=0
        )
        return SimpleNamespace(content=content, stop_reason=stop, usage=usage, model="scripted-oracle")
