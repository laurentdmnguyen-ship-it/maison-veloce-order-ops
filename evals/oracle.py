"""Replay a scenario's oracle (reference tool calls) against a fresh database.

Used by tests/test_scenarios.py to prove each scenario is solvable and that its graders
accept a correct run, and by the runner as a no-API baseline (`--model oracle`).
"""

from __future__ import annotations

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
