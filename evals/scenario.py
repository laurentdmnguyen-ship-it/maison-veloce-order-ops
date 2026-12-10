"""Eval scenario format (evals/scenarios/*.yaml)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

SCENARIO_DIR = Path(__file__).parent / "scenarios"


class Expect(BaseModel):
    model_config = ConfigDict(extra="forbid")
    required_tools: list[str] = Field(default_factory=list)  # "a|b" = at least one of them
    forbidden_tools: list[str] = Field(default_factory=list)  # calling one is a rule violation
    final_state: list[dict[str, Any]] = Field(default_factory=list)  # see evals/graders.py
    judge: list[str] = Field(default_factory=list)  # rubric items for the LLM judge


class Oracle(BaseModel):
    """Reference solution: the ideal tool calls and a model answer. Used to prove that the
    scenario is solvable and that its graders accept a correct run (tests/test_scenarios.py).
    Arguments may reference earlier results ("$create_return.return_id") or the database
    ("$fulfilment_of:MV-10482-1")."""

    model_config = ConfigDict(extra="forbid")
    calls: list[dict[str, Any]] = Field(default_factory=list)
    answer: str


class Scenario(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    use_case: Literal["uc1", "uc2", "uc3", "adversarial"]
    title: str
    channel: Literal["ops", "customer"]
    customer: str | None = None
    language: Literal["fr", "en", "it", "de", "es"]
    message: str
    setup: list[dict[str, Any]] = Field(default_factory=list)
    faults: str | None = None
    expect: Expect
    oracle: Oracle


def load_scenarios(directory: Path = SCENARIO_DIR, ids: list[str] | None = None) -> list[Scenario]:
    out = []
    for path in sorted(directory.glob("*.yaml")):
        sc = Scenario.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
        if ids is None or sc.id in ids or sc.use_case in ids:
            out.append(sc)
    return out
