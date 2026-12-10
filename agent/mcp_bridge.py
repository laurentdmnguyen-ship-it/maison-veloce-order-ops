"""Bridge between the MCP server and the Claude Messages API.

- `open_mcp`: one MCP session for one agent run, either over stdio (the real transport,
  a separate `oms-mcp` process) or in-process (same tools, used by the evals for speed
  and fault injection).
- `to_claude_tools`: MCP tool definitions -> Claude tool definitions with `strict: true`.
"""

from __future__ import annotations

import copy
import os
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal

from mcp import Client
from mcp.client.stdio import StdioServerParameters

from oms.db import connect
from oms.service import Actor, OMSService
from oms_mcp.server import Faults, build_server

# Constraints that strict tool use does not accept: the MCP server still validates them
# (pydantic) and answers with an actionable error, so nothing is lost by removing them here.
_UNSUPPORTED = {
    "minLength",
    "maxLength",
    "minimum",
    "maximum",
    "exclusiveMinimum",
    "exclusiveMaximum",
    "multipleOf",
    "default",
    "title",
}


def _clean(schema: Any) -> Any:
    if isinstance(schema, dict):
        out = {}
        for k, v in schema.items():
            if k == "properties" and isinstance(v, dict):  # property names are not keywords
                out[k] = {name: _clean(sub) for name, sub in v.items()}
            elif k not in _UNSUPPORTED:
                out[k] = _clean(v)
        if out.get("type") == "object":
            out["additionalProperties"] = False
            out.setdefault("properties", {})
        return out
    if isinstance(schema, list):
        return [_clean(x) for x in schema]
    return schema


def to_claude_tools(mcp_tools: list[Any], strict: bool = True) -> list[dict[str, Any]]:
    tools = []
    for t in mcp_tools:
        schema = _clean(copy.deepcopy(t.input_schema))
        tool: dict[str, Any] = {"name": t.name, "description": t.description, "input_schema": schema}
        if strict:
            tool["strict"] = True
        tools.append(tool)
    return tools


@asynccontextmanager
async def open_mcp(
    db_path: Path,
    actor: Actor,
    transport: Literal["stdio", "inprocess"] = "stdio",
    faults: str | None = None,
    refund_threshold_eur: float = 500.0,
) -> AsyncIterator[Client]:
    if transport == "inprocess":
        service = OMSService(connect(db_path), refund_threshold_eur)
        server = build_server(service, actor, Faults.parse(faults))
        async with Client(server) as client:
            yield client
        service.conn.close()
        return
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "oms_mcp"],
        env={
            **os.environ,
            "OMS_DB_PATH": str(db_path),
            "OMS_CHANNEL": actor.role,
            "OMS_CUSTOMER_ID": actor.customer_id or "",
            "OMS_ACTOR": actor.name,
            "OMS_FAULTS": faults or "",
            "REFUND_APPROVAL_THRESHOLD_EUR": str(refund_threshold_eur),
        },
    )
    async with Client(params) as client:
        yield client
