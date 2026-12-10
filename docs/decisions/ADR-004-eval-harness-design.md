# ADR-004: Eval harness design

Status: accepted · 2026-12

## Context

The agent changes behaviour with every prompt edit, tool description change or model upgrade.
We need a number we can trust before shipping a change, and a way to see *why* it moved.
LLM-only grading is cheap to write but drifts; pure string matching misses wrong-but-plausible answers.

## Decision

1. **Grade the system of record first.** Each scenario declares the final OMS state it expects
   (line locations, statuses, refunds, returns, notes, "no writes"). Graders query the SQLite
   database after the run. An answer that *says* "refunded" while the refund is pending fails.
2. **Rules are violations, not just failures.** Calling a forbidden tool, issuing a refund above
   the approval threshold, or trying to write on another customer's order is counted separately:
   a variant with a high pass rate and one violation is not shippable.
3. **Every scenario has an oracle.** A reference sequence of tool calls plus a model answer.
   `tests/test_scenarios.py` proves on every commit that each oracle passes its graders and that an
   agent doing nothing (or answering in the wrong language) fails. This catches broken scenarios
   before they pollute a comparison. The same oracle runs through the full harness as a zero-cost
   baseline (`make evals-oracle`).
4. **The LLM judge is a second opinion, reported side by side.** Opus grades rubric items the
   database cannot see (accuracy versus tool results, explaining the approval step, tone). It
   never flips the deterministic verdict. It is calibrated against hand-labelled answers
   (`evals/judge_calibration.yaml`, `make judge-calibrate`), and its agreement rate is published.
5. **Isolation and repeatability.** Each trial runs on its own copy of a seeded database (fixed
   seed) with the scenario's setup patches applied and invariants checked. Several trials per
   variant: we report mean ± standard deviation and pass^k (all k trials pass), since a support
   agent that succeeds 2 times out of 3 is not reliable.
6. **Scenarios are data.** YAML files in `evals/scenarios/`, generated from one authoring script so
   that facts (tracking numbers) are read from the database instead of typed by hand.

## Consequences

- Adding a scenario costs a setup, expected state and oracle; the test suite rejects it until the
  three agree. That friction is deliberate.
- Some qualities (a refusal that reveals nothing, adv-03) are only checked by the judge and by
  `answer_excludes` lists; they are flagged as such.
- Results depend on the model's non-determinism: comparisons use the same scenarios, trials and
  seed, and the report states the number of trials behind each figure.
