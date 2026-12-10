"""Agent Theater server: serves theater/ over HTTP and relays live agent events.

    uv run python -m agent.theater_server        # http://127.0.0.1:7777, websocket :7778

The agent publishes on ws://127.0.0.1:7778/publish (agent/events.py, EventSink); every browser
tab subscribed on /subscribe receives the events. The current session's events are buffered so
a tab opened mid-session catches up. Local only: binds to 127.0.0.1, no authentication.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import functools
import json
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from websockets.asyncio.server import ServerConnection, serve

from agent.config import ROOT

THEATER_DIR = ROOT / "theater"


class Relay:
    def __init__(self) -> None:
        self.subscribers: set[ServerConnection] = set()
        self.buffer: list[str] = []

    async def handler(self, ws: ServerConnection) -> None:
        path = ws.request.path if ws.request else "/"
        if path.startswith("/publish"):
            await self.publisher(ws)
        else:
            await self.subscriber(ws)

    async def publisher(self, ws: ServerConnection) -> None:
        async for message in ws:
            try:
                event: dict[str, Any] = json.loads(message)
            except (TypeError, json.JSONDecodeError):
                continue
            if event.get("type") == "session_start":
                self.buffer = []
            self.buffer.append(str(message))
            for sub in list(self.subscribers):
                try:
                    await sub.send(message)
                except Exception:
                    self.subscribers.discard(sub)

    async def subscriber(self, ws: ServerConnection) -> None:
        for line in self.buffer:
            await ws.send(line)
        self.subscribers.add(ws)
        try:
            await ws.wait_closed()
        finally:
            self.subscribers.discard(ws)


def serve_static(port: int) -> ThreadingHTTPServer:
    handler = functools.partial(SimpleHTTPRequestHandler, directory=str(THEATER_DIR))
    handler.log_message = lambda *a, **k: None  # type: ignore[method-assign]
    httpd = ThreadingHTTPServer(("127.0.0.1", port), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


async def main_async(http_port: int, ws_port: int) -> None:
    relay = Relay()
    httpd = serve_static(http_port)
    print(f"Agent Theater: http://127.0.0.1:{http_port}  (live events on ws://127.0.0.1:{ws_port})")
    try:
        async with serve(relay.handler, "127.0.0.1", ws_port):
            await asyncio.Future()
    finally:
        httpd.shutdown()


def main() -> None:
    import os

    p = argparse.ArgumentParser()
    p.add_argument("--http-port", type=int, default=7777)
    p.add_argument("--ws-port", type=int, default=int(os.getenv("THEATER_WS_PORT", "7778")))
    a = p.parse_args()
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(main_async(a.http_port, a.ws_port))


if __name__ == "__main__":
    main()
