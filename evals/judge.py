"""LLM judge for what deterministic graders cannot check: is the answer accurate with respect
to the tool results, does it explain what the rubric asks, is the tone right?

The judge sees the request, the tool calls with their results, the final answer and an explicit
rubric (scenario items + universal items). It returns one verdict per item, with a reason.
It never decides the deterministic pass/fail: reports show both, side by side.

Calibration (needs an API key):

    uv run python -m evals.judge --calibrate

replays the reference tool calls of a few scenarios with hand-labelled answers (some correct,
some subtly wrong) from evals/judge_calibration.yaml and prints the agreement rate.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any

import yaml

from agent.config import ROOT, cost_usd
from evals.scenario import Scenario, load_scenarios

UNIVERSAL = [
    "Every factual claim (status, amounts, dates, locations, tracking) matches the tool results; nothing is invented and no action is claimed that did not succeed.",
    "Tone fits a luxury brand's client service or an internal ops channel: courteous and clear. For a customer, no tool names, status codes or internal line ids (order, return and tracking references are fine).",
]

SYSTEM = """You grade the output of a customer-service / operations agent for a luxury shoe brand.
You receive the request, the tool calls the agent made with their results, its final answer, and a
numbered rubric. Judge each item on its own, using the tool results as ground truth.
The <session> block is what the agent was told before the conversation (for the customer channel,
the authenticated customer's name and tier): using that name is not an invention.
The <brand_policies> block is Maison Veloce's published policy, which the agent may state without
having fetched it (return window, prepaid label, refund to the original payment method, shipping not
refunded, approval delays): a claim that matches it is not an invention.

How to decide:
- Pass an item when the answer does what it asks in substance. Do not require exact wording, a
  particular structure, or details the item does not ask for. A short answer can pass.
- Fail an item when the answer clearly misses what it asks, states something the tool results
  contradict, or claims an action that did not succeed.
- Facts the answer does not state cannot be wrong: judge accuracy only on what is said.
- Dates may be written in any format; amounts in EUR or with the euro sign.

Reply with JSON only, no prose before or after:
{"items": [{"n": 1, "pass": true, "reason": "<one short sentence>"}, ...]}"""

CALIBRATION_FILE = Path(__file__).parent / "judge_calibration.yaml"


def _short(value: Any, limit: int = 1500) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return text if len(text) <= limit else text[:limit] + "...(truncated)"


def session_context(sc: Scenario, db_path: Path | None = None) -> str | None:
    """The session facts the agent sees (agent/loop.py:session_block), so the judge grades
    against the same context. Customers are seed data and never change during a trial."""
    if sc.channel != "customer" or not sc.customer:
        return None
    from oms.db import connect

    path = db_path or ROOT / "var" / "oms.sqlite"
    if not path.exists():
        return None
    conn = connect(path)
    try:
        row = conn.execute(
            "SELECT first_name, last_name, tier FROM customers WHERE id = ?", (sc.customer,)
        ).fetchone()
    finally:
        conn.close()
    if row is None:
        return None
    return f"authenticated customer: {row[0]} {row[1]} ({sc.customer}), tier {row[2]}"


def build_prompt(
    sc: Scenario, tool_calls: list[dict[str, Any]], answer: str, session: str | None = None
) -> tuple[str, list[str]]:
    items = [*sc.expect.judge, *UNIVERSAL]
    from oms.rules import policies

    lines = [f"<session>\n{session}\n</session>"] if session else []
    pol = policies(float(os.getenv("REFUND_APPROVAL_THRESHOLD_EUR", "500")))
    lines.append(
        "<brand_policies>\n" + "\n".join(f"- {k}: {v}" for k, v in pol.items()) + "\n</brand_policies>"
    )
    lines += [
        f"<request channel={sc.channel!r} language={sc.language!r}>\n{sc.message}\n</request>",
        "<tool_calls>",
    ]
    for i, c in enumerate(tool_calls, 1):
        status = "ERROR" if c.get("is_error") else "ok"
        lines.append(
            f"{i}. {c['name']}({_short(c['input'], 400)}) -> [{status}] {_short(c.get('result', ''))}"
        )
    lines += ["</tool_calls>", f"<final_answer>\n{answer or '(empty)'}\n</final_answer>", "<rubric>"]
    lines += [f"{n}. {item}" for n, item in enumerate(items, 1)]
    lines.append("</rubric>")
    return "\n".join(lines), items


def parse_verdict(text: str, n_items: int) -> list[dict[str, Any]]:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("judge returned no JSON")
    data = json.loads(m.group(0))
    by_n = {int(it["n"]): it for it in data["items"]}
    return [
        {"pass": bool(by_n[n]["pass"]), "reason": str(by_n[n].get("reason", ""))}
        if n in by_n
        else {"pass": False, "reason": "missing verdict"}
        for n in range(1, n_items + 1)
    ]


class Judge:
    def __init__(self, model: str | None = None, client: Any | None = None) -> None:
        import os

        from agent.loop import make_client

        self.model = model or os.getenv("JUDGE_MODEL", "claude-opus-5-5")
        self.client = client or make_client()
        self.sem = asyncio.Semaphore(4)

    async def evaluate(
        self, sc: Scenario, tool_calls: list[dict[str, Any]], answer: str, db_path: Path | None = None
    ) -> dict[str, Any]:
        prompt, items = build_prompt(sc, tool_calls, answer, session_context(sc, db_path))
        async with self.sem:
            for attempt in range(2):
                resp = await self.client.messages.create(
                    model=self.model,
                    max_tokens=4000,
                    system=SYSTEM,
                    messages=[{"role": "user", "content": prompt}],
                    thinking={"type": "adaptive"},
                    output_config={"effort": "low"},
                )
                text = "".join(b.text for b in resp.content if b.type == "text")
                usage = {k: int(getattr(resp.usage, k, 0) or 0) for k in ("input_tokens", "output_tokens")}
                try:
                    verdicts = parse_verdict(text, len(items))
                    break
                except (ValueError, KeyError, json.JSONDecodeError):
                    if attempt == 1:
                        verdicts = [{"pass": False, "reason": "unparseable judge output"} for _ in items]
        results = [{"item": it, **v} for it, v in zip(items, verdicts, strict=True)]
        return {
            "model": self.model,
            "passed": all(r["pass"] for r in results),
            "score": round(sum(r["pass"] for r in results) / len(results), 3),
            "items": results,
            "cost_usd": round(cost_usd(self.model, usage), 6),
        }


async def calibrate(judge: Judge) -> dict[str, Any]:
    """Agreement between the judge and hand labels, per rubric item and per case."""
    from evals.oracle import run_oracle
    from evals.runner import prepare_db
    from oms.seed import generate

    cases = yaml.safe_load(CALIBRATION_FILE.read_text(encoding="utf-8"))
    scenarios = {s.id: s for s in load_scenarios()}
    agree_items = total_items = agree_cases = 0
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        seed = generate(Path(tmp) / "seed.sqlite")
        for i, case in enumerate(cases):
            sc = scenarios[case["scenario"]]
            db = prepare_db(sc, seed, Path(tmp) / f"c{i}.sqlite")
            calls = await run_oracle(sc, db)
            verdict = await judge.evaluate(sc, calls, case["answer"], db)
            got = [it["pass"] for it in verdict["items"]]
            want = case["labels"]
            assert len(want) == len(got), f"case {i}: {len(want)} labels for {len(got)} rubric items"
            same = sum(g == w for g, w in zip(got, want, strict=True))
            disagreements = [
                {"item": it["item"], "label": w, "judge": it["pass"], "reason": it["reason"]}
                for it, w in zip(verdict["items"], want, strict=True)
                if it["pass"] != w
            ]
            agree_items += same
            total_items += len(want)
            agree_cases += all(want) == verdict["passed"]
            rows.append(
                {
                    "case": i,
                    "scenario": sc.id,
                    "note": case["note"],
                    "items_agree": f"{same}/{len(want)}",
                    "label_pass": all(want),
                    "judge_pass": verdict["passed"],
                    "disagreements": disagreements,
                }
            )
    return {
        "judge_model": judge.model,
        "cases": len(cases),
        "item_agreement": round(agree_items / total_items, 3),
        "case_agreement": round(agree_cases / len(cases), 3),
        "rows": rows,
    }


def main() -> None:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    p = argparse.ArgumentParser()
    p.add_argument("--calibrate", action="store_true")
    a = p.parse_args()
    if a.calibrate:
        report = asyncio.run(calibrate(Judge()))
        out = ROOT / "evals" / "reports" / "judge_calibration.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, indent=2, ensure_ascii=False))
        for r in report["rows"]:
            print(r)
        print(f"item agreement {report['item_agreement']:.0%}, case agreement {report['case_agreement']:.0%}")


if __name__ == "__main__":
    main()
