"""Record SIMULATED Agent Theater replays (no API key needed).

The reference solution of a scenario is played through the real agent loop, MCP server and
OMS: tool results, state changes and audit entries are real, but no model is involved. Every
recording is labelled as such in its first event, and the Theater shows a SIMULATED badge.
Real recordings come from `uv run python -m agent.demos all --record` (needs an API key).

    uv run python scripts/record_simulated.py
"""

from __future__ import annotations

import asyncio
import json
import tempfile
from pathlib import Path

from agent.config import ROOT, Settings
from agent.demos import DEMOS
from agent.events import EventSink
from agent.loop import run_agent
from evals.oracle import OracleClaude
from evals.runner import prepare_db
from evals.scenario import load_scenarios
from oms.seed import generate

OUT = ROOT / "theater" / "recordings"
# demo key -> scenario with the same request, and a one-line plan shown as "thinking"
PLAN = {
    "1": (
        "uc1-01",
        [
            "Read the order to see which line is blocked.",
            "Where is the Alta black 40 in stock, and can one place ship both pairs?",
            "Check the sourcing rules for a VIC express order.",
            "Paris has both pairs in 2 days: reroute the whole parcel.",
            "Leave a note so the team knows why.",
        ],
    ),
    "2": (
        "uc2-01",
        [
            "Check the order belongs to this customer and where each pair is.",
            "Is the Lido still cancellable?",
            "Lido not shipped yet: cancel that line only.",
        ],
    ),
    "3": (
        "uc3-01",
        [
            "Check the order and that the Alta was delivered within 30 days.",
            "Read the refund rules.",
            "Create the return first.",
            "Refund EUR 690: above the threshold, the system will ask for approval.",
        ],
    ),
}


async def record(key: str, seed: Path, tmp: Path) -> Path:
    sc_id, thoughts = PLAN[key]
    (sc,) = load_scenarios(ids=[sc_id])
    db = prepare_db(sc, seed, tmp / f"{key}.sqlite")
    task = DEMOS[key]
    settings = Settings.from_env(model="scripted-oracle", fallbacks=False)
    out = OUT / f"demo-{key}.jsonl"
    sink = EventSink(jsonl_path=out)
    await run_agent(task, settings, db, sink, transport="inprocess", client=OracleClaude(sc, db, thoughts))
    lines = out.read_text(encoding="utf-8").splitlines()
    first = json.loads(lines[0])
    first["recording"] = {
        "kind": "simulated",
        "note": (
            "Scripted reference solution played through the real agent loop, MCP server and OMS. "
            "No model involved."
        ),
    }
    lines[0] = json.dumps(first, ensure_ascii=False)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


async def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        seed = generate(tmp / "seed.sqlite")
        for key in PLAN:
            print(await record(key, seed, tmp))
    index = []
    for f in sorted(OUT.glob("*.jsonl")):
        first = json.loads(f.read_text(encoding="utf-8").splitlines()[0])
        index.append(
            {
                "file": f.name,
                "title": first.get("title"),
                "model": first.get("model"),
                "kind": first.get("recording", {}).get("kind", "real"),
            }
        )
    (OUT / "index.json").write_text(json.dumps(index, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    asyncio.run(main())
