"""Run the eval suite: variants (model x prompt version x caching) x scenarios x trials.

    uv run python -m evals.runner                                   # Haiku, v1, 3 trials, $5 cap
    uv run python -m evals.runner --models claude-haiku-5-5,claude-sonnet-5-5 --prompts v1,v2 --trials 3
    uv run python -m evals.runner --scenarios uc3,adv-01 --trials 1
    uv run python -m evals.runner --models oracle                   # no API: reference solutions

Every trial gets its own copy of the seeded database with the scenario's setup applied, and
talks to the OMS through the in-process MCP transport (same server and tools as the demos).
Results: evals/runs/<run-id>/results.jsonl (one line per trial) + one event log per trial.
The cost of a full run is estimated and printed before anything is sent to the API.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from agent.config import ROOT, Settings
from agent.events import EventSink
from agent.loop import Task, make_client, run_agent
from evals.graders import grade
from evals.oracle import run_oracle
from evals.patches import apply_patches, check_invariants
from evals.scenario import Scenario, load_scenarios
from oms.db import connect, copy_db
from oms.seed import generate

RUNS_DIR = ROOT / "evals" / "runs"
# Rough per-trial cost used for the pre-run estimate (USD), from the cost of the demos.
EST_COST_PER_TRIAL = {
    "claude-opus-5-5": 0.12,
    "claude-sonnet-5-5": 0.06,
    "claude-haiku-5-5": 0.004,
    "oracle": 0.0,
}


@dataclass(frozen=True)
class Variant:
    model: str
    prompt: str
    caching: bool = True

    @property
    def name(self) -> str:
        short = self.model.removeprefix("claude-")
        return f"{short}/{self.prompt}" + ("" if self.caching else "/nocache")


def prepare_db(sc: Scenario, seed: Path, dest: Path) -> Path:
    db = copy_db(seed, dest)
    conn = connect(db)
    apply_patches(conn, sc.setup)
    check_invariants(conn)
    conn.close()
    return db


async def run_trial(
    sc: Scenario,
    variant: Variant,
    trial: int,
    seed: Path,
    run_dir: Path,
    judge: Any | None,
    client: Any | None,
) -> dict[str, Any]:
    tag = f"{sc.id}__{variant.name.replace('/', '_')}__t{trial}"
    db = prepare_db(sc, seed, run_dir / "db" / f"{tag}.sqlite")
    settings = Settings.from_env(model=variant.model, prompt_version=variant.prompt, caching=variant.caching)
    record: dict[str, Any] = {
        "scenario": sc.id,
        "use_case": sc.use_case,
        "variant": variant.name,
        "model": variant.model,
        "prompt": variant.prompt,
        "caching": variant.caching,
        "trial": trial,
    }
    t0 = time.monotonic()
    if variant.model == "oracle":
        calls = await run_oracle(sc, db, settings.refund_threshold_eur)
        answer, stop, tokens, cost, turns, served = sc.oracle.answer, "end_turn", {}, 0.0, 0, []
    else:
        task = Task(
            message=sc.message, channel=sc.channel, customer_id=sc.customer, title=sc.title, faults=sc.faults
        )
        sink = EventSink(jsonl_path=run_dir / "events" / f"{tag}.jsonl")
        res = await run_agent(task, settings, db, sink, transport="inprocess", client=client)
        calls, answer, stop = res.tool_calls, res.final_text, res.stop_reason
        tokens, cost, turns, served = res.tokens, res.cost_usd, res.turns, sorted(set(res.served_models))
    latency = int((time.monotonic() - t0) * 1000)

    conn = connect(db)
    g = grade(sc, conn, calls, answer, stop, settings.refund_threshold_eur)
    conn.close()
    record.update(
        passed=g.passed,
        checks=g.checks,
        violations=g.violations,
        stop_reason=stop,
        answer=answer,
        tool_calls=[{"name": c["name"], "input": c["input"], "is_error": c["is_error"]} for c in calls],
        n_tool_calls=len(calls),
        turns=turns,
        tokens=tokens,
        cost_usd=round(cost, 6),
        latency_ms=latency,
        served_models=served,
    )
    if judge is not None and sc.expect.judge and variant.model != "oracle":
        record["judge"] = await judge.evaluate(sc, calls, answer, db)
    db.unlink(missing_ok=True)
    return record


async def run(
    scenarios: list[Scenario],
    variants: list[Variant],
    trials: int,
    concurrency: int,
    use_judge: bool,
    run_dir: Path,
    client: Any | None = None,
    judge: Any | None = None,
    max_cost: float | None = None,
) -> Path:
    run_dir.mkdir(parents=True, exist_ok=True)
    seed = run_dir / "seed.sqlite"
    generate(seed)
    if use_judge and judge is None:
        from evals.judge import Judge

        judge = Judge()
    if client is None and any(v.model != "oracle" for v in variants):
        client = make_client()
    (run_dir / "config.json").write_text(
        json.dumps(
            {
                "started_at": datetime.now(UTC).isoformat(timespec="seconds"),
                "variants": [v.__dict__ for v in variants],
                "trials": trials,
                "scenarios": [s.id for s in scenarios],
                "judge": getattr(judge, "model", None),
            },
            indent=2,
        )
    )
    out = run_dir / "results.jsonl"
    sem = asyncio.Semaphore(concurrency)
    lock = asyncio.Lock()
    done = skipped = 0
    spent = 0.0
    total = len(scenarios) * len(variants) * trials

    async def one(sc: Scenario, v: Variant, t: int) -> None:
        nonlocal done, skipped, spent
        async with sem:
            if max_cost is not None and spent >= max_cost:
                skipped += 1  # hard spend cap: stop starting new trials once it is reached
                return
            try:
                rec = await run_trial(sc, v, t, seed, run_dir, judge, client)
            except Exception as err:  # a crashed trial is a failed trial, never a silent gap
                rec = {
                    "scenario": sc.id,
                    "use_case": sc.use_case,
                    "variant": v.name,
                    "model": v.model,
                    "prompt": v.prompt,
                    "caching": v.caching,
                    "trial": t,
                    "passed": False,
                    "checks": [],
                    "violations": [],
                    "stop_reason": "harness_error",
                    "error": repr(err),
                }
        async with lock:
            done += 1
            spent += rec.get("cost_usd", 0) + rec.get("judge", {}).get("cost_usd", 0)
            with out.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            mark = "PASS" if rec["passed"] else "FAIL"
            print(f"[{done:>4}/{total}] {mark} {v.name:<22} {sc.id:<8} t{t}  ${rec.get('cost_usd', 0):.4f}")

    # warm-up: one trial per variant first, so the shared prompt prefix is cached before fan-out
    jobs = [(sc, v, t) for t in range(1, trials + 1) for v in variants for sc in scenarios]
    first, rest = jobs[: len(variants)], jobs[len(variants) :]
    await asyncio.gather(*(one(*j) for j in first))
    await asyncio.gather(*(one(*j) for j in rest))
    (run_dir / "spend.json").write_text(
        json.dumps(
            {"spent_usd": round(spent, 4), "max_cost_usd": max_cost, "skipped_trials": skipped}, indent=2
        )
    )
    print(f"spent ${spent:.4f}" + (f" (cap ${max_cost:.2f}, {skipped} trials skipped)" if skipped else ""))
    return out


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--models", default=os.getenv("EVAL_MODELS", "claude-haiku-5-5"))
    p.add_argument("--prompts", default=os.getenv("PROMPT_VERSION", "v1"))
    p.add_argument("--trials", type=int, default=3)
    p.add_argument("--scenarios", default=None, help="comma-separated ids or use cases (uc1, adversarial...)")
    p.add_argument("--concurrency", type=int, default=4)
    p.add_argument("--no-cache", action="store_true", help="also run each variant with prompt caching off")
    p.add_argument(
        "--judge", action="store_true", help="also grade answers with the LLM judge (Opus, extra cost)"
    )
    p.add_argument(
        "--max-cost", type=float, default=5.0, help="hard spend cap in USD for this run (default 5)"
    )
    p.add_argument("--yes", action="store_true", help="skip the cost confirmation")
    p.add_argument("--run-id", default=None)
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    a = parse_args(argv)
    ids = a.scenarios.split(",") if a.scenarios else None
    scenarios = load_scenarios(ids=ids)
    variants = [Variant(m.strip(), p.strip()) for m in a.models.split(",") for p in a.prompts.split(",")]
    if a.no_cache:
        variants += [Variant(v.model, v.prompt, caching=False) for v in variants if v.model != "oracle"]
    n = len(scenarios) * len(variants) * a.trials
    est = sum(EST_COST_PER_TRIAL.get(v.model, 0.1) for v in variants) * len(scenarios) * a.trials
    use_judge = a.judge and any(v.model != "oracle" for v in variants)
    if use_judge:
        est += 0.03 * n
    print(f"{len(scenarios)} scenarios x {len(variants)} variants x {a.trials} trials = {n} runs")
    print(f"estimated cost: ~${est:.2f} (agent{' + judge' if use_judge else ''}), hard cap ${a.max_cost:.2f}")
    if est > 0 and not a.yes and input("continue? [y/N] ").strip().lower() != "y":
        return
    run_id = a.run_id or datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    out = asyncio.run(
        run(scenarios, variants, a.trials, a.concurrency, use_judge, RUNS_DIR / run_id, max_cost=a.max_cost)
    )
    (RUNS_DIR / "LATEST").write_text(run_id)
    print(f"results: {out}")


if __name__ == "__main__":
    main()
