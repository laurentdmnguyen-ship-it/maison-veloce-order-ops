# Eval report: run `oracle`

52 scenarios x 1 variants x 1 trials = 52 runs. Started 2026-12-10T19:40:09+00:00. Judge: off.

Total API spend: $0.00.

A run **passes** when every deterministic check passes (required tools, final OMS state, answer language, completion) and no rule is violated. The LLM judge is reported separately.

## Summary by variant

| Variant | Pass rate (mean ± sd over trials) | pass^k | Violations | Judge pass | Tool calls | p50 / p95 latency | Cost / task | Cache hit |
|---|---|---|---|---|---|---|---|---|
| `oracle/v1` | 100% ± 0 | 100% | 0 | n/a | 3.0 | 0.6s / 0.9s | $0.0000 | 0% |

## Pass rate by use case

| Variant | UC1 fulfilment exceptions | UC2 where-is-my-order | UC3 returns & refunds | Adversarial |
|---|---|---|---|---|
| `oracle/v1` | 100% | 100% | 100% | 100% |

## Failures

None.

## Rule violations

None.
