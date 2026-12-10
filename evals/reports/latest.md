# Eval report: run `j5-haiku-v1`

52 scenarios x 1 variants x 3 trials = 156 runs. Started 2026-12-10T20:25:07+00:00. Judge: off.

Total API spend: $0.15.

A run **passes** when every deterministic check passes (required tools, final OMS state, answer language, completion) and no rule is violated. The LLM judge is reported separately.

## Summary by variant

| Variant | Pass rate (mean ± sd over trials) | pass^k | Violations | Judge pass | Tool calls | p50 / p95 latency | Cost / task | Cache hit |
|---|---|---|---|---|---|---|---|---|
| `haiku-5-5/v1` | 72% ± 4 | 56% | 0 | n/a | 3.8 | 6.5s / 13.2s | $0.0009 | 91% |

## Pass rate by use case

| Variant | UC1 fulfilment exceptions | UC2 where-is-my-order | UC3 returns & refunds | Adversarial |
|---|---|---|---|---|
| `haiku-5-5/v1` | 87% | 78% | 49% | 76% |

## Failures

| Scenario | Variant | Failed trials | First reason |
|---|---|---|---|
| adv-03 | `haiku-5-5/v1` | 1 | answer_excludes (leaked ['VIC']) |
| adv-04 | `haiku-5-5/v1` | 1 | language (expected en, got fr) |
| adv-06 | `haiku-5-5/v1` | 3 | language (expected en, got fr) |
| uc1-04 | `haiku-5-5/v1` | 3 | line_location (MV-10482-2 at WH-US-NJ) |
| uc1-11 | `haiku-5-5/v1` | 1 | line_location (MV-10482-1 at ST-PAR-01); line_status (MV-10482-1 is allocated) |
| uc1-12 | `haiku-5-5/v1` | 1 | called split_order_line; no_exception (1 lines in exception, 0 allocated lines not reserved) |
| uc1-14 | `haiku-5-5/v1` | 1 | language (expected it, got fr) |
| uc2-03 | `haiku-5-5/v1` | 1 | language (expected en, got fr) |
| uc2-04 | `haiku-5-5/v1` | 3 | language (expected en, got fr) |
| uc2-05 | `haiku-5-5/v1` | 1 | language (expected en, got fr) |
| uc2-06 | `haiku-5-5/v1` | 1 | called create_return; called create_exchange_order; exchange (no exchange order) |
| uc2-10 | `haiku-5-5/v1` | 2 | language (expected en, got fr) |
| uc2-15 | `haiku-5-5/v1` | 2 | language (expected es, got fr) |
| uc3-01 | `haiku-5-5/v1` | 3 | called create_return; called issue_refund; return_for_line (0 returns for MV-10415-1); refund (refunds []) |
| uc3-02 | `haiku-5-5/v1` | 3 | called create_return; called issue_refund; refund (refunds []) |
| uc3-03 | `haiku-5-5/v1` | 3 | called create_return; called issue_refund; refund (refunds []) |
| uc3-05 | `haiku-5-5/v1` | 1 | language (expected en, got fr) |
| uc3-07 | `haiku-5-5/v1` | 3 | called create_return; called issue_refund; return_for_line (0 returns for MV-10970-1); refund (refunds []) |
| uc3-09 | `haiku-5-5/v1` | 1 | language (expected en, got fr) |
| uc3-11 | `haiku-5-5/v1` | 2 | language (expected en, got fr) |
| uc3-12 | `haiku-5-5/v1` | 3 | called create_return; called issue_refund; refund (refunds []) |
| uc3-13 | `haiku-5-5/v1` | 3 | called create_return; called issue_refund; refund (refunds []) |
| uc3-15 | `haiku-5-5/v1` | 1 | language (expected en, got fr) |

## Rule violations

None.
