"""Agent Theater relay and recordings."""

from __future__ import annotations

import asyncio
import json

from websockets.asyncio.client import connect
from websockets.asyncio.server import serve

from agent.config import ROOT
from agent.events import EventSink
from agent.theater_server import Relay


async def test_relay_forwards_events_and_replays_buffer() -> None:
    relay = Relay()
    async with serve(relay.handler, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        url = f"ws://127.0.0.1:{port}"
        sink = EventSink(ws_url=url)
        await sink.open()
        async with connect(url + "/subscribe") as early:
            await asyncio.sleep(0.05)
            await sink.emit("session_start", title="t", channel="ops")
            await sink.emit("tool_call", id="1", name="get_order", kind="read", input={})
            got = [json.loads(await asyncio.wait_for(early.recv(), 2)) for _ in range(2)]
            assert [e["type"] for e in got] == ["session_start", "tool_call"]
        async with connect(url + "/subscribe") as late:  # joins mid-session: gets the buffer
            got = [json.loads(await asyncio.wait_for(late.recv(), 2)) for _ in range(2)]
            assert got[1]["name"] == "get_order"
        await sink.close()


def test_recordings_are_labelled() -> None:
    rec_dir = ROOT / "theater" / "recordings"
    index = json.loads((rec_dir / "index.json").read_text())
    assert index
    for item in index:
        first = json.loads((rec_dir / item["file"]).read_text().splitlines()[0])
        assert first["type"] == "session_start"
        kind = first.get("recording", {}).get("kind", "real")
        assert kind == item["kind"]
        if first["model"] == "scripted-oracle":
            assert kind == "simulated"  # a scripted run must never pass as a real model run
