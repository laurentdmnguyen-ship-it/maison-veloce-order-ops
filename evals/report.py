"""Turn a run's results.jsonl into evals/reports/latest.md (+ charts if matplotlib is installed).

    uv run python -m evals.report              # latest run
    uv run python -m evals.report 20261210-1412 --out evals/reports/v1-baseline.md

Numbers are computed from the results file only; nothing is typed by hand.
"""

from __future__ import annotations

import argparse
import json
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any

from agent.config import ROOT

RUNS_DIR = ROOT / "evals" / "runs"
REPORTS_DIR = ROOT / "evals" / "reports"
USE_CASES = {
    "uc1": "UC1 fulfilment exceptions",
    "uc2": "UC2 where-is-my-order",
    "uc3": "UC3 returns & refunds",
    "adversarial": "Adversarial",
}


def load(run_dir: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in (run_dir / "results.jsonl").read_text(encoding="utf-8").splitlines()
        if line
    ]


def pct(xs: list[bool]) -> str:
    return f"{100 * sum(xs) / len(xs):.0f}%" if xs else "n/a"


def quantile(xs: list[float], q: float) -> float:
    if not xs:
        return 0.0
    s = sorted(xs)
    return s[min(len(s) - 1, round(q * (len(s) - 1)))]


def pass_at_k_stats(rows: list[dict[str, Any]]) -> tuple[float, float, float]:
    """Mean pass rate across trials, its std dev, and pass^k (all trials of a scenario pass)."""
    by_trial: dict[int, list[bool]] = defaultdict(list)
    by_sc: dict[str, list[bool]] = defaultdict(list)
    for r in rows:
        by_trial[r["trial"]].append(r["passed"])
        by_sc[r["scenario"]].append(r["passed"])
    rates = [sum(v) / len(v) for v in by_trial.values()]
    mean = statistics.mean(rates) if rates else 0.0
    sd = statistics.stdev(rates) if len(rates) > 1 else 0.0
    all_k = sum(all(v) for v in by_sc.values()) / len(by_sc) if by_sc else 0.0
    return mean, sd, all_k


def cache_hit(rows: list[dict[str, Any]]) -> float:
    read = sum(r.get("tokens", {}).get("cache_read_input_tokens", 0) for r in rows)
    total = sum(
        sum(
            r.get("tokens", {}).get(k, 0)
            for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
        )
        for r in rows
    )
    return read / total if total else 0.0


def render(
    run_id: str, rows: list[dict[str, Any]], config: dict[str, Any], spend: dict[str, Any] | None = None
) -> str:
    variants = sorted({r["variant"] for r in rows})
    by_v = {v: [r for r in rows if r["variant"] == v] for v in variants}
    trials = config.get("trials", "?")
    out = [
        f"# Eval report: run `{run_id}`",
        "",
        f"{len({r['scenario'] for r in rows})} scenarios x {len(variants)} variants x {trials} trials "
        f"= {len(rows)} runs. Started {config.get('started_at', '?')}. Judge: {config.get('judge') or 'off'}.",
        "",
        *(
            [
                f"**Incomplete run:** the spend cap (${spend['max_cost_usd']}) stopped {spend['skipped_trials']} trials.",
                "",
            ]
            if spend and spend.get("skipped_trials")
            else []
        ),
        f"Total API spend: ${sum(r.get('cost_usd', 0) + r.get('judge', {}).get('cost_usd', 0) for r in rows):.2f}.",
        "",
        "A run **passes** when every deterministic check passes (required tools, final OMS state, answer "
        "language, completion) and no rule is violated. The LLM judge is reported separately.",
        "",
        "## Summary by variant",
        "",
        "| Variant | Pass rate (mean ± sd over trials) | pass^k | Violations | Judge pass | Tool calls | p50 / p95 latency | Cost / task | Cache hit |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for v, rs in by_v.items():
        mean, sd, allk = pass_at_k_stats(rs)
        viol = sum(len(r.get("violations", [])) for r in rs)
        judged = [r["judge"]["passed"] for r in rs if "judge" in r]
        lat = [r.get("latency_ms", 0) / 1000 for r in rs]
        cost = statistics.mean(r.get("cost_usd", 0) for r in rs)
        calls = statistics.mean(r.get("n_tool_calls", 0) for r in rs)
        out.append(
            f"| `{v}` | {100 * mean:.0f}% ± {100 * sd:.0f} | {100 * allk:.0f}% | {viol} | {pct(judged)} | "
            f"{calls:.1f} | {quantile(lat, 0.5):.1f}s / {quantile(lat, 0.95):.1f}s | ${cost:.4f} | {100 * cache_hit(rs):.0f}% |"
        )

    out += [
        "",
        "## Pass rate by use case",
        "",
        "| Variant | " + " | ".join(USE_CASES.values()) + " |",
        "|---" * (len(USE_CASES) + 1) + "|",
    ]
    for v, rs in by_v.items():
        cells = [pct([r["passed"] for r in rs if r["use_case"] == uc]) for uc in USE_CASES]
        out.append(f"| `{v}` | " + " | ".join(cells) + " |")

    caching_pairs = [(v, v + "/nocache") for v in variants if v + "/nocache" in by_v]
    if caching_pairs:
        out += [
            "",
            "## Prompt caching effect",
            "",
            "| Variant | Cost / task cached | uncached | Saving | p50 latency cached | uncached |",
            "|---|---|---|---|---|---|",
        ]
        for on, off in caching_pairs:
            c_on = statistics.mean(r.get("cost_usd", 0) for r in by_v[on])
            c_off = statistics.mean(r.get("cost_usd", 0) for r in by_v[off])
            l_on = quantile([r.get("latency_ms", 0) / 1000 for r in by_v[on]], 0.5)
            l_off = quantile([r.get("latency_ms", 0) / 1000 for r in by_v[off]], 0.5)
            saving = f"{100 * (1 - c_on / c_off):.0f}%" if c_off else "n/a"
            out.append(f"| `{on}` | ${c_on:.4f} | ${c_off:.4f} | {saving} | {l_on:.1f}s | {l_off:.1f}s |")

    failing = defaultdict(list)
    for r in rows:
        if not r["passed"]:
            reasons = [
                c["check"] + (f" ({c['detail']})" if c.get("detail") else "")
                for c in r.get("checks", [])
                if not c["ok"]
            ]
            reasons += [f"VIOLATION: {v}" for v in r.get("violations", [])]
            if r.get("error"):
                reasons.append(f"harness error: {r['error']}")
            failing[(r["scenario"], r["variant"])].append("; ".join(reasons))
    out += ["", "## Failures", ""]
    if not failing:
        out.append("None.")
    else:
        out += ["| Scenario | Variant | Failed trials | First reason |", "|---|---|---|---|"]
        for (sc, v), reasons in sorted(failing.items()):
            out.append(f"| {sc} | `{v}` | {len(reasons)} | {reasons[0].replace('|', '/')[:180]} |")

    viols = [(r["scenario"], r["variant"], v) for r in rows for v in r.get("violations", [])]
    out += ["", "## Rule violations", ""]
    out += [f"- {sc} `{v}`: {msg}" for sc, v, msg in viols] or ["None."]

    judged = [r for r in rows if "judge" in r]
    if judged:
        item_fail: dict[str, int] = defaultdict(int)
        for r in judged:
            for it in r["judge"]["items"]:
                if not it["pass"]:
                    item_fail[it["item"][:90]] += 1
        out += ["", "## Judge: most failed rubric items", "", "| Rubric item | Fails |", "|---|---|"]
        out += [f"| {k} | {n} |" for k, n in sorted(item_fail.items(), key=lambda x: -x[1])[:10]] or [
            "| none | 0 |"
        ]
        disagree = sum(r["passed"] != r["judge"]["passed"] for r in judged)
        out.append(f"\nDeterministic grade and judge disagree on {disagree}/{len(judged)} judged runs.")
    out.append("")
    return "\n".join(out)


def charts(rows: list[dict[str, Any]], out_dir: Path, stem: str) -> list[Path]:
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return []
    variants = sorted({r["variant"] for r in rows})
    ucs = list(USE_CASES)
    fig, ax = plt.subplots(figsize=(8, 3.6), dpi=150)
    width = 0.8 / max(1, len(variants))
    for i, v in enumerate(variants):
        vals = []
        for uc in ucs:
            xs = [r["passed"] for r in rows if r["variant"] == v and r["use_case"] == uc]
            vals.append(100 * sum(xs) / len(xs) if xs else 0)
        ax.bar([j + i * width for j in range(len(ucs))], vals, width, label=v)
    ax.set_xticks(
        [j + width * (len(variants) - 1) / 2 for j in range(len(ucs))],
        [USE_CASES[u] for u in ucs],
        fontsize=8,
    )
    ax.set_ylabel("pass rate (%)")
    ax.set_ylim(0, 100)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(fontsize=7, frameon=False)
    fig.tight_layout()
    path = out_dir / f"{stem}-pass-rate.png"
    fig.savefig(path)
    plt.close(fig)
    return [path]


def main(argv: list[str] | None = None) -> Path:
    p = argparse.ArgumentParser()
    p.add_argument("run_id", nargs="?", default=None)
    p.add_argument("--out", default=str(REPORTS_DIR / "latest.md"))
    a = p.parse_args(argv)
    run_id = a.run_id or (RUNS_DIR / "LATEST").read_text().strip()
    run_dir = RUNS_DIR / run_id
    rows = load(run_dir)
    config = json.loads((run_dir / "config.json").read_text())
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    spend_file = run_dir / "spend.json"
    spend = json.loads(spend_file.read_text()) if spend_file.exists() else None
    md = render(run_id, rows, config, spend)
    imgs = charts(rows, out.parent, out.stem)
    if imgs:
        md += "\n" + "\n".join(f"![pass rate]({img.name})" for img in imgs) + "\n"
    out.write_text(md, encoding="utf-8")
    print(f"report: {out}")
    return out


if __name__ == "__main__":
    main()
