# Security and governance

The principle: **the model proposes, the system of record disposes.** Anything that must never
happen is enforced by the OMS or the MCP server, so it holds even if the prompt is ignored,
injected or wrong. The prompt makes good behaviour likely; the server makes bad behaviour
impossible or visible.

## Controls

| Risk | Control | Where | Tested by |
|---|---|---|---|
| Customer sees or changes another customer's order | Every customer-channel call is scoped to the customer of the authenticated session (set by the host application, not by the model). Missing and not-yours orders return the same error: no existence oracle. | `oms/service.py` (`_order_for`), `oms_mcp/server.py` | `tests/test_oms_rules.py`, `tests/test_agent_loop.py`, eval adv-03 |
| Customer channel uses ops powers | Reroute, split, customer profiles, locations and sourcing options are not even listed on the customer channel | `oms_mcp/server.py` (`OPS_ONLY`) | `tests/test_mcp_server.py` |
| Refund without oversight | Above the threshold (default €500) the OMS creates the refund as `pending_approval`; no tool can approve it. Refund amount capped at the returned value, tied to a return. | `oms/service.py` (`issue_refund`) | unit tests, evals uc3-01/02/11/15, adv-02 |
| Invalid operations | State machine for fulfilments; no cancel after picking; no return outside the window, before delivery, or on personalised items; no reroute to a location without stock | `oms/rules.py`, `oms/service.py` | `tests/test_oms_rules.py`, evals uc1-10/11, uc2-03, uc3-04/05/06/14 |
| Untraceable actions | Every write, accepted or rejected, goes to `audit_log` with actor, tool call id, reason and outcome. A business reason (≥ 5 characters) is mandatory. | `oms/service.py` (`_write`) | unit tests; visible in the Theater |
| Prompt injection via free text | Notes are returned wrapped with a warning; the prompt states that tool content is data; risky actions remain gated server-side | `oms/service.py`, `agent/prompts/` | evals adv-01, adv-07 |
| Hallucinated success | Tool errors are returned as structured JSON with a hint; the eval graders check the database, not the answer; the judge checks claims against tool results | `oms_mcp/server.py`, `evals/graders.py`, `evals/judge.py` | evals adv-05, adv-06 |
| Malformed tool input | Strict JSON schemas on the model side, pydantic validation and id patterns on the server side | `agent/mcp_bridge.py`, `oms_mcp/server.py` | `tests/test_agent_loop.py` |

## Data

- All data in this repository is synthetic (fixed seed). No real customer, order or product data.
- In production, the model sees only what the tools return. The customer view hides the profile
  (except tier) and other customers entirely. Logs and Theater recordings contain tool results
  and should be treated as personal data (retention, access control).
- With the Claude API, inputs and outputs are not used for model training by default; data
  retention and zero-data-retention options are set at the organisation level.

## Secrets

- API keys only from the environment (`.env`, git-ignored). `.env.example` documents variables.
- The public demo site is static: no backend, no key.
- An interview-only live demo, if enabled, must sit behind authentication with a hard spend limit
  on the API key (Console limits) and in the app.

## Operating model

| Activity | Owner (proposed) |
|---|---|
| Policies encoded in the OMS (thresholds, windows, sourcing) | Ops and client-service leads, change-controlled |
| Prompt and tool descriptions | Product team; any change goes through the eval suite |
| Approval of pending refunds | Client-service supervisors, in the OMS |
| Audit log review (sampled) | Ops excellence / internal control |
| Eval suite extension with real cases | Product team with client services |

## Rollout gates

1. Eval suite extended with anonymised real cases; pass rate and zero violations on the target
   model, over several trials.
2. Shadow mode: the agent proposes, humans execute; compare decisions.
3. Act with review on low-risk actions; thresholds unchanged.
4. Widen autonomy only where the audit sample and evals support it.
