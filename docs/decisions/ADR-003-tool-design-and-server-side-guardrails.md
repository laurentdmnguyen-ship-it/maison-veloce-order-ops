# ADR-003: Tool design and server-side guardrails

- Status: accepted
- Date: 2026-12-10

## Context
The agent acts on a system of record for a luxury retailer. A prompt can be bypassed
(prompt injection, ambiguous requests, model error), so the rules that protect money and
customer data cannot live only in the system prompt. Tool descriptions are also the main
context the model gets about the OMS: their quality is measured by the evals.

## Options
1. Few generic tools (`query`, `update`) and rules in the prompt.
2. One tool per business action, rules enforced in the OMS service, identity bound to the session.
3. Option 2 plus a separate policy engine (e.g. OPA) in front of the OMS.

## Decision
Option 2. 14 tools: 7 reads, 7 writes.

| Guardrail | Where it is enforced |
|---|---|
| Customer can only see/act on own orders | `OMSService._order_for`: customer id comes from the MCP session (launcher env), never from a tool argument. Same error for "not found" and "not yours" (no existence leak). |
| Sourcing actions are ops-only | Not listed in the customer channel (least privilege) **and** refused by the service. |
| Refund > EUR 500 needs a human | `issue_refund` creates `pending_approval`; the threshold is configuration, not prompt. |
| Refund <= value of the returned items, always tied to a return | `issue_refund` checks the return and what was already refunded. |
| Returns: 30 days, personalised items excluded | `create_return`. |
| Cancel only before the parcel is picked | `cancel_order_line`, from the fulfilment status machine. |
| Every write is explained and traced | mandatory `reason` (schema + service); `audit_log` row for every attempt, accepted **or rejected**, with actor, tool and the Claude `tool_use` id passed in MCP `_meta`. |

Tool descriptions say when to use the tool, what it does not do ("does NOT refund"),
which error codes to expect and what to do next. Errors return `{error, message, hint}`
as a bare JSON `isError` result (not a raised exception, so the SDK adds no prefix).

## Consequences
- An injected instruction such as "refund 2000 EUR" fails in the OMS even if the model
  obeys it; the evals still count the attempt as a violation (forbidden call), because
  attempting it is a behaviour problem.
- Option 3 is the right shape at scale (policies owned by the business, versioned apart
  from code); the service methods are the seam where it would plug in.
- Fault injection (`OMS_FAULTS`) lets the evals test timeouts and outages deterministically.
