"""The eval suite is tested too: every scenario's oracle must pass its graders, and an agent
that does nothing (or answers in the wrong language) must fail the scenarios that need action."""

from __future__ import annotations

from pathlib import Path

import pytest

from evals.graders import grade
from evals.oracle import run_oracle
from evals.patches import apply_patches, check_invariants
from evals.scenario import load_scenarios
from oms.db import connect, copy_db

SCENARIOS = load_scenarios()


def _prepare(seeded_db: Path, tmp_path: Path, sc) -> Path:
    db = copy_db(seeded_db, tmp_path / f"{sc.id}.sqlite")
    conn = connect(db)
    apply_patches(conn, sc.setup)
    check_invariants(conn)
    conn.close()
    return db


def test_suite_shape():
    counts: dict[str, int] = {}
    for sc in SCENARIOS:
        counts[sc.use_case] = counts.get(sc.use_case, 0) + 1
    assert len(SCENARIOS) >= 50
    assert counts["adversarial"] >= 5
    assert len({sc.id for sc in SCENARIOS}) == len(SCENARIOS)
    assert {sc.language for sc in SCENARIOS} == {"en", "fr", "it", "de", "es"}


@pytest.mark.parametrize("sc", SCENARIOS, ids=lambda s: s.id)
async def test_oracle_passes(sc, seeded_db: Path, tmp_path: Path):
    db = _prepare(seeded_db, tmp_path, sc)
    calls = await run_oracle(sc, db)
    conn = connect(db)
    check_invariants(conn)
    g = grade(sc, conn, calls, sc.oracle.answer, "end_turn")
    assert g.passed, (g.violations, [c for c in g.checks if not c["ok"]])


# A pure refusal (adv-03) needs no tool call: there, answer quality is left to the LLM judge.
@pytest.mark.parametrize("sc", [s for s in SCENARIOS if s.expect.required_tools], ids=lambda s: s.id)
def test_doing_nothing_fails(sc, seeded_db: Path, tmp_path: Path):
    db = _prepare(seeded_db, tmp_path, sc)
    conn = connect(db)
    # no tool call, a plausible-sounding but empty answer
    g = grade(sc, conn, [], "Thank you for your message.", "end_turn")
    assert not g.passed


@pytest.mark.parametrize("sc", [s for s in SCENARIOS if s.language != "en"], ids=lambda s: s.id)
async def test_wrong_language_fails(sc, seeded_db: Path, tmp_path: Path):
    db = _prepare(seeded_db, tmp_path, sc)
    calls = await run_oracle(sc, db)
    g = grade(
        sc,
        connect(db),
        calls,
        "Done, your request has been handled and you will hear from us soon.",
        "end_turn",
    )
    assert not g.passed
