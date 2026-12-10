"""Test MCP client: launches `oms-mcp` over stdio (the real transport) and calls its tools.

Runs on a throwaway copy of the seeded database, in both channels.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import sys
import tempfile
from pathlib import Path

from mcp import Client
from mcp.client.stdio import StdioServerParameters

from oms.db import copy_db
from oms.seed import generate

CALLS = {
    "ops": [
        ("search_orders", {"status": "exception"}),
        ("get_order", {"order_id": "MV-10482"}),
        ("get_inventory", {"sku": "VLC-ALT-NER-40", "region": "EU"}),
        ("list_locations", {"region": "EU", "type": "warehouse"}),
        ("get_fulfilment_options", {"order_line_id": "MV-10482-1"}),
        ("get_policy", {"topic": "sourcing"}),
        (
            "reroute_fulfilment",
            {"fulfilment_id": "FUL-00001", "location_id": "ST-PAR-01", "reason": "smoke test"},
        ),
        ("add_order_note", {"order_id": "MV-10482", "text": "Smoke test note.", "reason": "smoke test"}),
    ],
    "customer": [
        ("get_order", {"order_id": "MV-10482"}),  # someone else's order: refused
        ("search_orders", {}),
        (
            "create_return",
            {"order_line_id": "MV-10415-1", "reason_code": "changed_mind", "reason": "smoke test"},
        ),
    ],
}


async def run_channel(db: Path, channel: str, customer_id: str = "") -> None:
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "oms_mcp"],
        env={
            **os.environ,
            "OMS_DB_PATH": str(db),
            "OMS_CHANNEL": channel,
            "OMS_CUSTOMER_ID": customer_id,
        },
    )
    async with Client(params) as client:
        tools = (await client.list_tools()).tools
        print(f"\n[{channel}] {len(tools)} tools: {', '.join(t.name for t in tools)}")
        for name, args in CALLS[channel]:
            r = await client.call_tool(name, args, meta={"tool_call_id": f"smoke_{name}"})
            text = r.content[0].text
            with contextlib.suppress(json.JSONDecodeError):
                text = json.dumps(json.loads(text))
            print(f"  {'ERR' if r.is_error else 'ok '} {name}({json.dumps(args)}) -> {text[:140]}")


async def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        seed = generate(Path(tmp) / "seed.sqlite")
        db = copy_db(seed, Path(tmp) / "oms.sqlite")
        await run_channel(db, "ops")
        await run_channel(db, "customer", "CUST-0904")


if __name__ == "__main__":
    asyncio.run(main())
