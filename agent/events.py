"""Agent events: one schema shared by the JSONL log, the live Agent Theater and the evals.

Every event is a flat JSON object: {"seq", "t" (seconds since session start), "type", ...}.

| type            | payload                                                          |
|-----------------|------------------------------------------------------------------|
| session_start   | session_id, title, channel, customer, model, prompt_version, effort |
| user_message    | text                                                             |
| thinking        | text (summarised reasoning, may be empty)                         |
| assistant_text  | text (what the agent says between tool calls)                     |
| tool_call       | id, name, kind (read/write), input                               |
| tool_result     | id, name, is_error, result, duration_ms                          |
| oms_state       | order_id, before, after (compact order snapshots around a write)  |
| audit           | entries (new audit_log rows)                                     |
| usage           | turn, input/output/cache tokens, cost_usd, latency_ms, served_model |
| final_answer    | text                                                             |
| session_end     | stop_reason, turns, tool_calls, cost_usd, latency_ms, tokens      |
| error           | message                                                          |
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

WRITE_TOOLS = {
    "reroute_fulfilment",
    "split_order_line",
    "cancel_order_line",
    "create_return",
    "create_exchange_order",
    "issue_refund",
    "add_order_note",
}


@dataclass
class EventSink:
    """Collects events in memory, appends them to a JSONL file, and streams them to the
    Agent Theater over a websocket when one is running (never blocks the agent)."""

    jsonl_path: Path | None = None
    ws_url: str | None = None
    echo: bool = False
    events: list[dict[str, Any]] = field(default_factory=list)
    _t0: float = field(default_factory=time.monotonic)
    _ws: Any = None
    _ws_failed: bool = False

    async def open(self) -> None:
        if self.jsonl_path:
            self.jsonl_path.parent.mkdir(parents=True, exist_ok=True)
            self.jsonl_path.write_text("")
        if self.ws_url:
            try:
                from websockets.asyncio.client import connect

                self._ws = await asyncio.wait_for(connect(self.ws_url + "/publish"), timeout=0.5)
            except Exception:
                self._ws_failed = True

    async def close(self) -> None:
        if self._ws is not None:
            with contextlib.suppress(Exception):
                await self._ws.close()

    async def emit(self, type_: str, **payload: Any) -> dict[str, Any]:
        event = {
            "seq": len(self.events),
            "t": round(time.monotonic() - self._t0, 3),
            "type": type_,
            **payload,
        }
        self.events.append(event)
        line = json.dumps(event, default=str, ensure_ascii=False)
        if self.jsonl_path:
            with self.jsonl_path.open("a", encoding="utf-8") as f:
                f.write(line + "\n")
        if self._ws is not None:
            try:
                await self._ws.send(line)
            except Exception:
                self._ws = None
        if self.echo:
            print_event(event)
        return event


def _short(value: Any, limit: int = 160) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
    return text if len(text) <= limit else text[: limit - 1] + "…"


def print_event(e: dict[str, Any]) -> None:
    """Readable console trace for the CLI demos."""
    t = e["type"]
    if t == "session_start":
        print(f"\n━━ {e['title']}  [{e['channel']} channel · {e['model']} · prompt {e['prompt_version']}]")
    elif t == "user_message":
        print(f"\n👤 {e['text']}\n")
    elif t == "thinking" and e.get("text"):
        print(f"   💭 {_short(e['text'], 220)}")
    elif t == "assistant_text":
        print(f"   🗨  {_short(e['text'], 220)}")
    elif t == "tool_call":
        icon = "✏️ " if e["kind"] == "write" else "🔎"
        print(f"   {icon} {e['name']}({_short(e['input'], 140)})")
    elif t == "tool_result":
        mark = "✗" if e["is_error"] else "✓"
        print(f"      {mark} {_short(e['result'], 150)}")
    elif t == "audit":
        for a in e["entries"]:
            print(
                f"      📒 audit: {a['tool']} {a['entity_id']} -> {a['outcome']} ({_short(a['reason'], 60)})"
            )
    elif t == "final_answer":
        print(f"\n🤖 {e['text']}\n")
    elif t == "session_end":
        print(
            f"━━ {e['stop_reason']} · {e['turns']} model calls · {e['tool_calls']} tool calls · "
            f"{e['latency_ms'] / 1000:.1f} s · ${e['cost_usd']:.4f} · "
            f"cache read {e['tokens']['cache_read_input_tokens']} tok"
        )
    elif t == "error":
        print(f"   ⚠️  {e['message']}")
