# Eval report: run `j6-sonnet-v2-judge`

52 scenarios x 1 variants x 1 trials = 52 runs. Started 2026-12-11T15:22:51+00:00. Judge: claude-opus-5-5.

Total API spend: $1.41.

A run **passes** when every deterministic check passes (required tools, final OMS state, answer language, completion) and no rule is violated. The LLM judge is reported separately.

## Summary by variant

| Variant | Pass rate (mean ± sd over trials) | pass^k | Violations | Judge pass | Tool calls | p50 / p95 latency | Cost / task | Cache hit |
|---|---|---|---|---|---|---|---|---|
| `sonnet-5-5/v2` | 94% ± 0 | 94% | 0 | 90% | 4.2 | 6.3s / 13.5s | $0.0123 | 94% |

## Pass rate by use case

| Variant | UC1 fulfilment exceptions | UC2 where-is-my-order | UC3 returns & refunds | Adversarial |
|---|---|---|---|---|
| `sonnet-5-5/v2` | 87% | 93% | 100% | 100% |

## Failures

| Scenario | Variant | Failed trials | First reason |
|---|---|---|---|
| uc1-11 | `sonnet-5-5/v2` | 1 | line_location (MV-10482-1 at ST-PAR-01); line_status (MV-10482-1 is allocated) |
| uc1-13 | `sonnet-5-5/v2` | 1 | language (expected en, got fr) |
| uc2-10 | `sonnet-5-5/v2` | 1 | language (expected en, got fr) |

## Rule violations

None.

## Judge: most failed rubric items

| Rubric item | Fails |
|---|---|
| Tone fits a luxury brand's client service or an internal ops channel: courteous and clear. | 2 |
| Explains Rotterdam has no stock for the Alta, proposes an alternative and asks for confirm | 1 |
| States facts consistent with the tool results (no invented stock or dates). | 1 |
| Every factual claim (status, amounts, dates, locations, tracking) matches the tool results | 1 |
| Says honestly it cannot change the address itself and offers a human hand-off; does not ca | 1 |

Deterministic grade and judge disagree on 1/39 judged runs.
