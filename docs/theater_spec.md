# Agent Theater: specification

A visual, honest view of what the agent does, for demos to business stakeholders and for
debugging. Written from scratch for this project (`theater/`, `agent/theater_server.py`).

## Principles

1. **Every animation is caused by a real event.** The Theater has no knowledge of the scenario; it
   only renders the event stream (`agent/events.py`).
2. **The source is always labelled.** `LIVE` (agent running now), `REPLAY` (recorded model run),
   `SIMULATED` (scripted reference solution through the real OMS, no model). A recording whose
   model is the scripted oracle cannot be labelled otherwise (`tests/test_theater.py`).
3. **Business view first, details one click away.** The scene shows *what* happens; the panel
   shows the exact tool input/output, state diff and audit entry.

## Event → scene mapping

| Event | Scene | Panel |
|---|---|---|
| `session_start` | requester labelled operator or customer | session block, badge |
| `user_message` | speech bubble at the requester's desk | request text |
| `thinking` | thought bubble above the agent (summarised thinking) | timeline (dimmed) |
| `tool_call` | agent walks to the tool's station | timeline entry (bold for writes) |
| `tool_result` | ✓, ✗ (error) or shield "refused" (guardrail) over the station; write effects: parcel leaving Dispatch with its destination, crossed parcel (cancel), box (return), coins (refund issued), paper flying to the Supervisor with "approval needed" (pending refund), note pinned on the board | step details |
| `oms_state` | — | before → after table, changed cells highlighted |
| `audit` | — | audit entry coloured by outcome |
| `usage` | — | tokens, cost, served model |
| `final_answer` | agent walks to the requester, speech bubble | answer text |
| `error` | red bubble | timeline |

Stations: Orders (`get_order`, `search_orders`, `get_customer`), Stock (`get_inventory`,
`get_fulfilment_options`, `list_locations`), Policies (`get_policy`), Dispatch
(`reroute_fulfilment`, `split_order_line`, `cancel_order_line`), Returns (`create_return`,
`create_exchange_order`), Till (`issue_refund`), Supervisor (pending approvals), Notes
(`add_order_note`).

## Controls

`P`/Space play-pause · `N` next step · `F` speed 1×/2×/4× · `R` restart · `T` theme (pixel /
corporate) · `D` raw events in the details · `L` next recording · `H` help.

## Transport

- Agent → `ws://127.0.0.1:7778/publish` (fails silently if the Theater is not running; never
  blocks the agent).
- Browser ← `ws://127.0.0.1:7778/subscribe`. The server buffers the current session so a tab
  opened mid-run catches up.
- Replays: `theater/recordings/*.jsonl` + `index.json`; the static site serves the same files.

## Not in scope

Editing actions from the Theater, multi-session dashboards, sound.
