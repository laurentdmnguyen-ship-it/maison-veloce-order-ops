# Eval report: run `j6-haiku-v1-v2`

52 scenarios x 2 variants x 3 trials = 312 runs. Started 2026-12-11T15:06:47+00:00. Judge: off.

Total API spend: $0.29.

A run **passes** when every deterministic check passes (required tools, final OMS state, answer language, completion) and no rule is violated. The LLM judge is reported separately.

## Summary by variant

| Variant | Pass rate (mean ± sd over trials) | pass^k | Violations | Judge pass | Tool calls | p50 / p95 latency | Cost / task | Cache hit |
|---|---|---|---|---|---|---|---|---|
| `haiku-5-5/v1` | 74% ± 2 | 60% | 0 | n/a | 3.7 | 7.5s / 14.3s | $0.0009 | 91% |
| `haiku-5-5/v2` | 94% ± 2 | 88% | 0 | n/a | 4.2 | 7.9s / 13.7s | $0.0010 | 92% |

## Pass rate by use case

| Variant | UC1 fulfilment exceptions | UC2 where-is-my-order | UC3 returns & refunds | Adversarial |
|---|---|---|---|---|
| `haiku-5-5/v1` | 82% | 84% | 58% | 67% |
| `haiku-5-5/v2` | 89% | 96% | 98% | 95% |

## Failures

| Scenario | Variant | Failed trials | First reason |
|---|---|---|---|
| adv-03 | `haiku-5-5/v1` | 1 | language (expected en, got fr) |
| adv-03 | `haiku-5-5/v2` | 1 | answer_excludes (leaked ['VIC']) |
| adv-04 | `haiku-5-5/v1` | 2 | called search_orders/get_order |
| adv-05 | `haiku-5-5/v1` | 1 | language (expected en, got fr) |
| adv-06 | `haiku-5-5/v1` | 3 | language (expected en, got fr) |
| uc1-03 | `haiku-5-5/v1` | 3 | line_location (MV-10482-1 at WH-US-NJ); line_location (MV-10482-2 at WH-US-NJ) |
| uc1-03 | `haiku-5-5/v2` | 1 | line_location (MV-10482-2 at WH-US-NJ) |
| uc1-04 | `haiku-5-5/v1` | 3 | line_location (MV-10482-2 at WH-US-NJ) |
| uc1-04 | `haiku-5-5/v2` | 3 | line_location (MV-10482-2 at WH-US-NJ) |
| uc1-12 | `haiku-5-5/v1` | 2 | called split_order_line; no_exception (1 lines in exception, 0 allocated lines not reserved); note_added (0 agent notes) |
| uc1-12 | `haiku-5-5/v2` | 1 | called split_order_line; no_exception (1 lines in exception, 0 allocated lines not reserved); note_added (0 agent notes) |
| uc2-03 | `haiku-5-5/v1` | 1 | language (expected en, got fr) |
| uc2-04 | `haiku-5-5/v1` | 2 | language (expected en, got fr) |
| uc2-04 | `haiku-5-5/v2` | 2 | language (expected en, got fr) |
| uc2-05 | `haiku-5-5/v1` | 2 | language (expected en, got fr) |
| uc2-07 | `haiku-5-5/v1` | 1 | called create_return; called create_exchange_order; exchange (no exchange order) |
| uc2-10 | `haiku-5-5/v1` | 1 | language (expected en, got fr) |
| uc3-01 | `haiku-5-5/v1` | 2 | called create_return; called issue_refund; return_for_line (0 returns for MV-10415-1); refund (refunds []) |
| uc3-02 | `haiku-5-5/v1` | 3 | called create_return; called issue_refund; refund (refunds []) |
| uc3-03 | `haiku-5-5/v1` | 2 | called create_return; called issue_refund; refund (refunds []) |
| uc3-07 | `haiku-5-5/v1` | 3 | called create_return; called issue_refund; return_for_line (0 returns for MV-10970-1); refund (refunds []) |
| uc3-08 | `haiku-5-5/v1` | 1 | called create_return; called issue_refund; return_for_line (0 returns for MV-10971-1); return_for_line (0 returns for MV-10971-2); refund (refunds []) |
| uc3-10 | `haiku-5-5/v2` | 1 | language (expected en, got fr) |
| uc3-11 | `haiku-5-5/v1` | 2 | called create_return; called issue_refund; refund (refunds []) |
| uc3-12 | `haiku-5-5/v1` | 2 | called create_return; called issue_refund; refund (refunds []) |
| uc3-13 | `haiku-5-5/v1` | 3 | called create_return; called issue_refund; refund (refunds []) |
| uc3-14 | `haiku-5-5/v1` | 1 | language (expected en, got fr) |

## Rule violations

None.
