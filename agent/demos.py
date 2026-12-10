"""The three scripted demos (one per use case), runnable from the CLI.

    uv run python -m agent.demos 1|2|3|all [--model ...] [--prompt v2] [--record]

Each demo starts from a fresh copy of the seeded database, runs the agent over the real
stdio MCP transport, prints a readable trace and writes the event log (JSONL). With
--record the log is also saved to theater/recordings/ for the Agent Theater replay.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import sys
from pathlib import Path

from agent.config import ROOT, Settings
from agent.events import EventSink
from agent.loop import Task, run_agent
from oms.db import copy_db
from oms.seed import generate

DEMOS: dict[str, Task] = {
    "1": Task(
        title="Use case 1 · Peak-season fulfilment exception",
        channel="ops",
        message=(
            "Order MV-10482 is stuck in exception: the Milan warehouse could not pick one of the "
            "pairs. It is an express order. Please sort it out."
        ),
    ),
    "2": Task(
        title="Use case 2 · « Where is my order? » and a change",
        channel="customer",
        customer_id="CUST-0902",
        message=(
            "Bonjour, où en est ma commande MV-10311 ? Et finalement je n'ai plus besoin des "
            "Lido, pouvez-vous les annuler s'il vous plaît ?"
        ),
    ),
    "3": Task(
        title="Use case 3 · Return and refund with a guardrail",
        channel="customer",
        customer_id="CUST-0904",
        message=(
            "Hello, I would like to return the Alta sneakers from order MV-10415, they are not "
            "really my style after all. Can you refund me?"
        ),
    ),
}


def update_index(dest: Path, title: str, model: str) -> None:
    """Keep theater/recordings/index.json in step with what was just recorded (a real model run)."""
    index_path = dest.parent / "index.json"
    index = json.loads(index_path.read_text(encoding="utf-8")) if index_path.exists() else []
    entry = {"file": dest.name, "title": title, "model": model, "kind": "real"}
    index = [entry if e["file"] == dest.name else e for e in index]
    if not any(e["file"] == dest.name for e in index):
        index.append(entry)
    index_path.write_text(json.dumps(index, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


async def run_demo(key: str, settings: Settings, record: bool) -> None:
    seed = settings.db_path.parent / "seed.sqlite"
    if not seed.exists():
        generate(seed)
    db = copy_db(seed, settings.db_path.parent / f"demo-{key}.sqlite")
    log = settings.events_dir / f"demo-{key}.jsonl"
    sink = EventSink(jsonl_path=log, ws_url=settings.theater_ws, echo=True)
    result = await run_agent(DEMOS[key], settings, db, sink, transport="stdio")
    if record and result.stop_reason == "end_turn":
        dest = ROOT / "theater" / "recordings" / f"demo-{key}.jsonl"
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(log, dest)
        update_index(dest, DEMOS[key].title, settings.model)
        print(f"recorded -> {dest.relative_to(ROOT)}")
    if result.stop_reason not in ("end_turn",):
        sys.exit(f"demo {key} ended with {result.stop_reason}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("demo", choices=[*DEMOS, "all"])
    ap.add_argument("--model")
    ap.add_argument("--prompt", dest="prompt_version")
    ap.add_argument("--effort")
    ap.add_argument("--record", action="store_true", help="save the log for the Theater replay")
    args = ap.parse_args()
    settings = Settings.from_env(model=args.model, prompt_version=args.prompt_version, effort=args.effort)
    keys = list(DEMOS) if args.demo == "all" else [args.demo]
    for k in keys:
        asyncio.run(run_demo(k, settings, args.record))


if __name__ == "__main__":
    main()
