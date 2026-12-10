"""The agent loop: Claude Messages API + MCP tools, written by hand on purpose.

Why a manual loop rather than the SDK tool runner or the Agent SDK (ADR-002): we need an
event for every step (Agent Theater, evals), before/after OMS snapshots around each write,
per-call token and cost accounting, and full control of what is sent back (append-only
history, so prompt caching and preserved thinking keep working).
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import anthropic
from mcp import Client

from agent.config import FALLBACK_MODELS, PRICING, ROOT, Settings, cost_usd
from agent.events import WRITE_TOOLS, EventSink
from agent.mcp_bridge import open_mcp, to_claude_tools
from oms.db import connect
from oms.errors import OMSError
from oms.service import Actor, CallContext, OMSService

PROMPTS_DIR = ROOT / "agent" / "prompts"
TOKEN_KEYS = ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")


@dataclass
class Task:
    """One request to the agent."""

    message: str
    channel: Literal["ops", "customer"] = "ops"
    customer_id: str | None = None
    title: str = "Agent session"
    faults: str | None = None


@dataclass
class AgentResult:
    final_text: str
    stop_reason: str
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    turns: int = 0
    tokens: dict[str, int] = field(default_factory=dict)
    cost_usd: float = 0.0
    latency_ms: int = 0
    served_models: list[str] = field(default_factory=list)
    events: list[dict[str, Any]] = field(default_factory=list)


def load_system_prompt(version: str, channel: str) -> str:
    """The system prompt is a frozen file per version: byte-identical across sessions of a
    channel, so it is cached together with the tool definitions."""
    text = (PROMPTS_DIR / f"{version}.md").read_text(encoding="utf-8")
    common, _, rest = text.partition("<!-- channel:ops -->")
    ops, _, customer = rest.partition("<!-- channel:customer -->")
    return (common + (ops if channel == "ops" else customer)).strip()


def session_block(observer: OMSService, task: Task) -> str:
    if task.channel == "customer":
        c = observer.get_customer(CallContext(Actor("ops", "observer")), task.customer_id or "")
        who = f"authenticated customer: {c['first_name']} {c['last_name']} ({c['id']}), tier {c['tier']}"
        return f"<session>\nchannel: customer service chat\n{who}\n</session>\n\n"
    return "<session>\nchannel: operations console (Maison Veloce order operations team)\n</session>\n\n"


class Observer:
    """Read-only view of the OMS used for the before/after panel and the audit feed."""

    def __init__(self, db_path: Path) -> None:
        self.service = OMSService(connect(db_path))
        self.ctx = CallContext(Actor("ops", "observer"))
        self.last_audit = self._max_audit()

    def _max_audit(self) -> int:
        return self.service.conn.execute("SELECT COALESCE(MAX(id), 0) FROM audit_log").fetchone()[0]

    def order_id_for(self, tool_input: dict[str, Any]) -> str | None:
        conn = self.service.conn
        if oid := tool_input.get("order_id"):
            return str(oid).upper()
        if lid := tool_input.get("order_line_id"):
            return str(lid).rsplit("-", 1)[0]
        if fid := tool_input.get("fulfilment_id"):
            r = conn.execute("SELECT order_id FROM fulfilments WHERE id = ?", (fid,)).fetchone()
            return r[0] if r else None
        if rid := tool_input.get("return_id"):
            r = conn.execute("SELECT order_id FROM returns WHERE id = ?", (rid,)).fetchone()
            return r[0] if r else None
        return None

    def snapshot(self, order_id: str | None) -> dict[str, Any] | None:
        if not order_id:
            return None
        try:
            o = self.service.get_order(self.ctx, order_id)
        except OMSError:
            return None
        return {
            "order_id": order_id,
            "status": o["order"]["status"],
            "lines": [
                {
                    "id": ln["id"],
                    "sku": ln["sku"],
                    "status": ln["status"],
                    "fulfilment_id": ln["fulfilment_id"],
                }
                for ln in o["lines"]
            ],
            "fulfilments": [
                {"id": f["id"], "location_id": f["location_id"], "status": f["status"]}
                for f in o["fulfilments"]
            ],
            "returns": [{"id": r["id"], "status": r["status"]} for r in o["returns"]],
            "refunds": [
                {"id": r["id"], "amount_eur": r["amount_eur"], "status": r["status"]} for r in o["refunds"]
            ],
        }

    def new_audit(self) -> list[dict[str, Any]]:
        rows = self.service.audit_entries(self.last_audit)
        if rows:
            self.last_audit = rows[-1]["id"]
        return rows


def make_client() -> anthropic.AsyncAnthropic:
    # Explicit base URL: an ANTHROPIC_BASE_URL set for another tool must not redirect the agent.
    # A user-scoped key (sk-ant-usr-) must name its workspace on every request.
    workspace = os.getenv("ANTHROPIC_WORKSPACE_ID")
    return anthropic.AsyncAnthropic(
        base_url=os.getenv("AGENT_API_BASE_URL", "https://api.anthropic.com"),
        default_headers={"anthropic-workspace-id": workspace} if workspace else None,
    )


async def run_agent(
    task: Task,
    settings: Settings,
    db_path: Path,
    sink: EventSink,
    transport: Literal["stdio", "inprocess"] = "stdio",
    client: anthropic.AsyncAnthropic | None = None,
) -> AgentResult:
    client = client or make_client()
    actor = Actor(task.channel, "ops-agent" if task.channel == "ops" else "care-agent", task.customer_id)
    observer = Observer(db_path)
    await sink.open()
    await sink.emit(
        "session_start",
        title=task.title,
        channel=task.channel,
        customer=task.customer_id,
        model=settings.model,
        prompt_version=settings.prompt_version,
        effort=settings.effort,
        caching=settings.caching,
    )
    try:
        async with open_mcp(db_path, actor, transport, task.faults, settings.refund_threshold_eur) as mcp:
            return await _loop(task, settings, sink, mcp, observer, client)
    finally:
        observer.service.conn.close()
        await sink.close()


async def _loop(
    task: Task,
    settings: Settings,
    sink: EventSink,
    mcp: Client,
    observer: Observer,
    client: anthropic.AsyncAnthropic,
) -> AgentResult:
    tools = to_claude_tools((await mcp.list_tools()).tools)
    system_text = load_system_prompt(settings.prompt_version, task.channel)
    system: list[dict[str, Any]] = [{"type": "text", "text": system_text}]
    if settings.caching:
        # breakpoint 1: tools + system (identical for every session of this channel and version)
        system[0]["cache_control"] = {"type": "ephemeral"}
    messages: list[Any] = [{"role": "user", "content": session_block(observer.service, task) + task.message}]
    await sink.emit("user_message", text=task.message)

    totals = dict.fromkeys(TOKEN_KEYS, 0)
    result = AgentResult(final_text="", stop_reason="max_turns")
    t_start = time.monotonic()

    for turn in range(1, settings.max_turns + 1):
        params: dict[str, Any] = {
            "model": settings.model,
            "max_tokens": settings.max_tokens,
            "system": system,
            "tools": tools,
            "messages": messages,
            "thinking": {"type": "adaptive", "display": "summarized"},
            "output_config": {"effort": settings.effort},
        }
        if settings.caching:
            # breakpoint 2 (automatic): moves forward with the conversation inside the loop
            params["cache_control"] = {"type": "ephemeral"}
        betas = []
        if settings.fallbacks and settings.model in FALLBACK_MODELS:
            betas.append("server-side-fallback-2026-07-01")
            params["fallbacks"] = "default"
        t0 = time.monotonic()
        try:
            response = await client.beta.messages.create(betas=betas, **params)
        except anthropic.APIStatusError as err:
            await sink.emit("error", message=f"API error {err.status_code}: {err.message}")
            result.stop_reason = "api_error"
            break
        except anthropic.APIConnectionError as err:
            await sink.emit("error", message=f"Connection error: {err}")
            result.stop_reason = "api_error"
            break
        latency = int((time.monotonic() - t0) * 1000)
        usage = {k: int(getattr(response.usage, k, 0) or 0) for k in TOKEN_KEYS}
        served = response.model
        call_cost = cost_usd(served if served in PRICING else settings.model, usage)
        for k in TOKEN_KEYS:
            totals[k] += usage[k]
        result.cost_usd += call_cost
        result.turns = turn
        result.served_models.append(served)
        await sink.emit(
            "usage", turn=turn, latency_ms=latency, cost_usd=round(call_cost, 6), served_model=served, **usage
        )

        texts, tool_uses = [], []
        for block in response.content:
            if block.type == "thinking":
                await sink.emit("thinking", text=block.thinking or "")
            elif block.type == "text":
                texts.append(block.text)
            elif block.type == "tool_use":
                tool_uses.append(block)
        text = "\n".join(t for t in texts if t.strip()).strip()

        # append-only history: the assistant turn goes back exactly as received
        messages.append({"role": "assistant", "content": response.content})

        if response.stop_reason == "refusal":
            await sink.emit("error", message="The model declined this request (refusal).")
            result.stop_reason = "refusal"
            result.final_text = text
            break
        if response.stop_reason == "pause_turn":
            continue
        if response.stop_reason != "tool_use" or not tool_uses:
            result.final_text = text
            result.stop_reason = response.stop_reason or "end_turn"
            break
        if text:
            await sink.emit("assistant_text", text=text)

        tool_results = []
        for tu in tool_uses:
            kind = "write" if tu.name in WRITE_TOOLS else "read"
            tool_input = dict(tu.input)
            await sink.emit("tool_call", id=tu.id, name=tu.name, kind=kind, input=tool_input)
            order_id = observer.order_id_for(tool_input) if kind == "write" else None
            before = observer.snapshot(order_id) if order_id else None
            t1 = time.monotonic()
            r = await mcp.call_tool(tu.name, tool_input, meta={"tool_call_id": tu.id})
            text_out = "".join(getattr(c, "text", "") for c in r.content)
            try:
                parsed: Any = json.loads(text_out)
            except json.JSONDecodeError:
                parsed = text_out
            await sink.emit(
                "tool_result",
                id=tu.id,
                name=tu.name,
                is_error=bool(r.is_error),
                result=parsed,
                duration_ms=int((time.monotonic() - t1) * 1000),
            )
            result.tool_calls.append(
                {
                    "id": tu.id,
                    "name": tu.name,
                    "kind": kind,
                    "input": tool_input,
                    "is_error": bool(r.is_error),
                    "result": parsed,
                }
            )
            if kind == "write":
                if order_id:
                    await sink.emit(
                        "oms_state", order_id=order_id, before=before, after=observer.snapshot(order_id)
                    )
                entries = observer.new_audit()
                if entries:
                    await sink.emit("audit", entries=entries)
            tool_results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": tu.id,
                    "content": text_out,
                    "is_error": bool(r.is_error),
                }
            )
        messages.append({"role": "user", "content": tool_results})

    result.tokens = totals
    result.latency_ms = int((time.monotonic() - t_start) * 1000)
    if result.final_text:
        await sink.emit("final_answer", text=result.final_text)
    await sink.emit(
        "session_end",
        stop_reason=result.stop_reason,
        turns=result.turns,
        tool_calls=len(result.tool_calls),
        cost_usd=round(result.cost_usd, 6),
        latency_ms=result.latency_ms,
        tokens=totals,
    )
    result.events = sink.events
    return result
