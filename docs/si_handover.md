# IT handover: plugging the agent into a real OMS

This repository uses a mock OMS so it can be shared. This note lists what an IT team needs to
replace it, and what stays the same.

## What stays

- The **agent loop** (`agent/loop.py`), prompts, event stream and Theater.
- The **tool contract**: names, inputs, outputs and error codes of the MCP tools. The agent only
  knows this contract.
- The **eval harness**, extended with real (anonymised) cases.

## What changes

The MCP server's tools call the real OMS API instead of `oms/service.py`. Each tool becomes a thin
adapter:

| Tool | Real-system capability needed | Notes |
|---|---|---|
| `search_orders`, `get_order` | order search and order detail with lines, fulfilments, returns, refunds | must support filtering by customer id |
| `get_customer` | customer profile, tier | ops channel only |
| `get_inventory`, `list_locations` | available-to-promise per location | ATP, not raw on-hand |
| `get_fulfilment_options` | sourcing candidates with cost and lead time | may wrap the OMS sourcing engine if it exists |
| `get_policy` | policy texts | can stay static, versioned with the tool layer |
| `reroute_fulfilment`, `split_order_line` | fulfilment reassignment | must be idempotent (tool call id as idempotency key) |
| `cancel_order_line` | line cancellation + payment authorisation release | |
| `create_return`, `create_exchange_order` | return authorisation, label, exchange order | |
| `issue_refund` | refund on a return, with approval workflow | threshold enforced by the OMS or the adapter, never by the prompt |
| `add_order_note` | order notes | |

Where the OMS cannot enforce a rule (for example the refund threshold), the adapter enforces it
and writes the audit entry.

## Integration checklist

- **Identity**: the customer channel's customer id comes from the authenticated web or app session
  and is passed to the MCP server by the host, never from the conversation.
- **Service account** for the agent with least privilege per channel.
- **Idempotency**: pass the model's `tool_use` id as an idempotency key on writes; retries must not
  double-cancel or double-refund.
- **Timeouts and retries**: the server returns `UPSTREAM_TIMEOUT` / `OMS_UNAVAILABLE` with a hint;
  the prompt allows one retry (eval adv-05/06 cover this).
- **Audit**: keep the agent's audit (actor, tool call id, reason, outcome) next to the OMS's own
  history, or push it to the SIEM.
- **Observability**: the event stream (`agent/events.py`) is JSONL; ship it to the log platform.
  Tokens, cost and latency are per call.
- **Environments**: run the eval suite against a staging OMS seeded with known fixtures before each
  release of prompts, tools or model version.
- **Data residency and retention**: decide where logs and recordings live and for how long.

## Effort (indicative)

| Work | Size |
|---|---|
| Adapters for 14 tools on a documented REST/GraphQL API | 2–3 weeks |
| Identity and channel wiring in the web chat / ops console | 1–2 weeks |
| Staging fixtures + porting the eval suite to them | 1–2 weeks |
| Shadow-mode pilot on one market | 4 weeks |

These depend on the OMS API's coverage; the first discovery step is mapping the table above to
real endpoints.
