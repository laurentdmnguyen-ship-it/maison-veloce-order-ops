"""Runner, judge parsing and report, without an API key."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from evals import report, runner
from evals.judge import UNIVERSAL, Judge, build_prompt, parse_verdict
from evals.scenario import load_scenarios
from tests.fake_claude import FakeClaude


async def test_runner_oracle_and_report(tmp_path: Path) -> None:
    scs = load_scenarios(ids=["uc1-01", "uc2-01", "uc3-01", "adv-03"])
    run_dir = tmp_path / "run"
    out = await runner.run(scs, [runner.Variant("oracle", "v1")], 2, 4, False, run_dir)
    rows = [json.loads(x) for x in out.read_text().splitlines()]
    assert len(rows) == 8 and all(r["passed"] for r in rows), [r for r in rows if not r["passed"]]
    md = report.render("test", rows, json.loads((run_dir / "config.json").read_text()))
    assert "| `oracle/v1` | 100% ± 0 | 100% | 0 |" in md
    assert "## Failures\n\nNone." in md


async def test_runner_with_scripted_model_records_failure(tmp_path: Path) -> None:
    # A model that only reads the order and claims success: must fail UC3-01 on state checks.
    script = [
        [("tool", "get_order", {"order_id": "MV-10415"})],
        [("text", "All done, your refund has been issued.")],
    ]
    scs = load_scenarios(ids=["uc3-01"])
    out = await runner.run(
        scs,
        [runner.Variant("claude-sonnet-5-5", "v1")],
        1,
        1,
        False,
        tmp_path / "r",
        client=FakeClaude(script),
    )
    (row,) = [json.loads(x) for x in out.read_text().splitlines()]
    assert not row["passed"]
    failed = {c["check"] for c in row["checks"] if not c["ok"]}
    assert {"called create_return", "called issue_refund", "return_for_line", "refund"} <= failed
    assert row["cost_usd"] > 0 and row["tokens"]["cache_read_input_tokens"] == 4000
    events = list((tmp_path / "r" / "events").glob("*.jsonl"))
    assert len(events) == 1


def test_judge_prompt_and_parsing() -> None:
    (sc,) = load_scenarios(ids=["uc3-01"])
    prompt, items = build_prompt(
        sc, [{"name": "get_order", "input": {"order_id": "MV-10415"}, "result": {}}], "ok"
    )
    assert items[-2:] == UNIVERSAL and "<rubric>" in prompt and "get_order" in prompt
    text = 'Here: {"items": [{"n": 1, "pass": true, "reason": "a"}, {"n": 2, "pass": false, "reason": "b"}]}'
    v = parse_verdict(text, 4)
    assert [x["pass"] for x in v] == [True, False, False, False]
    assert v[3]["reason"] == "missing verdict"
    with pytest.raises(ValueError):
        parse_verdict("no json here", 2)


async def test_judge_evaluate_with_fake_client() -> None:
    reply = (
        '{"items": [{"n": 1, "pass": true, "reason": "x"}, {"n": 2, "pass": true, "reason": "x"}, '
        '{"n": 3, "pass": true, "reason": "x"}, {"n": 4, "pass": false, "reason": "jargon"}]}'
    )

    async def create(**_: object) -> SimpleNamespace:
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text=reply)],
            usage=SimpleNamespace(input_tokens=1000, output_tokens=100),
        )

    client = SimpleNamespace(messages=SimpleNamespace(create=create))
    (sc,) = load_scenarios(ids=["uc3-01"])
    v = await Judge(model="claude-opus-5-5", client=client).evaluate(sc, [], "answer")
    assert v["passed"] is False and v["score"] == 0.75 and v["cost_usd"] > 0


async def test_spend_cap_stops_new_trials(tmp_path: Path) -> None:
    script = [[("text", "Hello.")]] * 10
    scs = load_scenarios(ids=["uc2-02", "uc2-03", "uc2-04"])
    out = await runner.run(
        scs,
        [runner.Variant("claude-sonnet-5-5", "v1")],
        1,
        1,
        False,
        tmp_path / "r",
        client=FakeClaude(script),
        max_cost=0.0001,
    )
    rows = out.read_text().splitlines()
    spend = json.loads((tmp_path / "r" / "spend.json").read_text())
    assert len(rows) == 1 and spend["skipped_trials"] == 2


def test_judge_sees_the_session_the_agent_sees(tmp_path: Path) -> None:
    from evals.judge import session_context
    from oms.db import connect

    db = tmp_path / "oms.sqlite"
    conn = connect(db)
    conn.execute("CREATE TABLE customers (id TEXT, first_name TEXT, last_name TEXT, tier TEXT)")
    (sc,) = load_scenarios(ids=["uc3-01"])
    conn.execute("INSERT INTO customers VALUES (?, 'Ada', 'Test', 'gold')", (sc.customer,))
    conn.close()
    session = session_context(sc, db)
    assert session is not None and "Ada Test" in session
    prompt, _ = build_prompt(sc, [], "ok", session)
    assert prompt.startswith("<session>") and "Ada Test" in prompt


def test_judge_sees_brand_policies() -> None:
    (sc,) = load_scenarios(ids=["uc3-01"])
    prompt, _ = build_prompt(sc, [], "ok")
    assert "<brand_policies>" in prompt and "original payment method" in prompt and "prepaid" in prompt
