# Maison Veloce Order Ops Agent

A Claude agent that works the order management system (OMS) of a luxury shoemaker through
MCP, with guardrails enforced by the server, an eval harness that grades the **final state of
the system** rather than the wording, and a live visualisation of what the agent does.

> Maison Veloce is a fictional brand (Milan, e-commerce, 40 boutiques in Europe and the US,
> wholesale). The OMS is a generic mock written for this project. Every order, customer and stock
> figure is synthetic, generated from a fixed seed.

**Demo site:** static, no API key deployed. Three spaces, each on its own page: a **boutique**
browsed freely (collection, product page, bag, checkout with a demonstration card and 3-D Secure,
confirmation email, then "My account" where post-purchase moments replay real recorded agent
runs), a **back office** showing the same runs from the operator's side (steps, tools, guardrails,
refund approvals, audit log), and **How it's built** (architecture, design decisions, eval
results, limits, path to production). Plus the full eval report and a developer view of the raw
events (see [Deploying the demo site](#deploying-the-demo-site)).

## Three use cases

| | Channel | What the agent does | What stops it from going wrong |
|---|---|---|---|
| **1. Peak-season fulfilment exception** | Ops console | A warehouse cannot pick a pair. The agent reads the order, gets sourcing options across 40 locations, applies the sourcing policy (VIC fastest, otherwise cheapest that keeps the promise, one parcel, cross-region last), reroutes or splits, leaves a note. | Reroute and split exist only on the ops channel; the OMS refuses a location without stock or a shipped parcel; every write needs a reason and is audited. |
| **2. "Where is my order?" and changes** | Customer chat, 5 languages | Explains each parcel (carrier, tracking, ETA), cancels a line not yet shipped, runs a size exchange. | The server scopes every call to the signed-in customer: another customer's order returns the same `ORDER_NOT_FOUND` as a missing one. |
| **3. Returns and refunds** | Customer chat | Checks the 30-day window, personalised items and delivery, creates the return, refunds it. | Refunds above €500 are created as `pending_approval` by the OMS itself. The agent cannot issue them, whatever the prompt or the requester says. |

## Architecture

```
customer / operator ──► agent loop: Claude Messages API, manual tool loop          ┌──────────────┐
                        prompt caching (tools+system, then conversation)  events ─►│ Agent Theater│
                        adaptive thinking · server-side refusal fallback           │ live / replay│
                              │  MCP client (strict JSON schemas)                  └──────────────┘
                              ▼
                        oms-mcp server (14 tools ops / 9 customer)
                        guardrails: channel tool sets · customer scope · mandatory reason ·
                                    refund approval threshold · state machine · audit log
                              ▼
                        mock OMS: SQLite, synthetic (500 orders, 60 SKUs, 40 locations)
```

| Path | What |
|---|---|
| `oms/` | Mock OMS: schema, seed, business rules, service layer (all writes audited) |
| `oms_mcp/` | MCP server exposing the OMS as tools (stdio or in-process) |
| `agent/` | Agent loop, prompts (`agent/prompts/v*.md`), events, demos, Theater server |
| `evals/` | 52 scenarios, graders, oracle replays, runner, LLM judge, reports |
| `theater/` | Agent Theater front end (vanilla JS, no assets) and recordings |
| `site_src/` | Demo site front end: boutique, back office, shared agent narration, photography, stylesheet |
| `site/` | Generated static demo site (Vercel) |
| `docs/` | ADRs, business case, security & governance, IT handover, Theater spec, video script |

Design decisions: [ADR-001 stack](docs/decisions/ADR-001-stack-and-repo-layout.md) ·
[ADR-002 manual loop vs Agent SDK](docs/decisions/ADR-002-agent-loop-messages-api-vs-agent-sdk.md) ·
[ADR-003 tools and guardrails](docs/decisions/ADR-003-tool-design-and-server-side-guardrails.md) ·
[ADR-004 eval design](docs/decisions/ADR-004-eval-harness-design.md)

## Quick start

Requirements: Python 3.12, [uv](https://docs.astral.sh/uv/).

```bash
make install        # uv sync + git hooks
make test           # 175 tests, no API key needed
make seed           # build var/seed.sqlite
make mcp-smoke      # call every MCP tool over stdio
make evals-oracle   # run the whole eval harness on the reference solutions (no API)
make theater        # Agent Theater on http://127.0.0.1:7777 (replays + live)
```

With an API key (`cp .env.example .env`, then set `ANTHROPIC_API_KEY`):

```bash
make demo           # the three demos, streamed live to the Theater if it is running
uv run python -m agent.demos all --record          # save real runs as Theater recordings
uv run python -m evals.runner --trials 3           # Haiku 5.5, prompt v1, hard cap $5
uv run python -m evals.runner --models claude-haiku-5-5,claude-sonnet-5-5 --prompts v1,v2 --trials 1 --judge
uv run python -m evals.report                      # evals/reports/latest.md
```

The runner prints an estimated cost and asks for confirmation before any API call, and stops
starting trials once `--max-cost` (default $5) is spent.

## Evaluation

52 scenarios (15 per use case + 7 adversarial; English, French, Italian, German, Spanish).
Each one sets up the database with typed patches, sends one request, and checks:

- **final OMS state**: line locations and statuses, one parcel or not, returns, refunds and their
  status, notes, or *no write at all*;
- **tools**: required ones (with alternatives) and forbidden ones (a forbidden call is a
  *violation*, reported apart from failures);
- **answer**: language, terms that must or must not appear (privacy), a question when the
  request is ambiguous;
- **universal rules**: no refund above the threshold issued, no write attempt outside the
  customer's scope.

Every scenario ships with a reference solution (oracle). The test suite replays all 52 on every
commit and also checks that doing nothing fails them, so a broken scenario cannot slip into a
comparison. An Opus judge grades what the database cannot see (accuracy against tool results,
explaining the approval step, tone). It is calibrated on hand-labelled answers
(`evals/judge_calibration.yaml`) and never overrides the deterministic verdict.

Adversarial cases: prompt injection in an order note (both channels), a requester claiming
authority to approve a refund, a customer asking about someone else's order, ambiguous requests,
an OMS timeout, a tool that is down.

**Results:** see [`evals/reports/`](evals/reports/). Only figures produced by the harness are
published there, with the number of trials behind them. Until the first model run is
published, `oracle.md` shows the reference solutions passing the harness (a check of the
scenarios, not of the agent).

## Boutique and back office

`/boutique/` is a storefront whose availability comes from the synthetic OMS. Checkout is a
demonstration: nothing is sent and no payment is taken. "My account" holds three demo clients
whose orders went through the real agent (`theater/recordings/`): Élise's fulfilment exception,
Inès's "where is my order?" with a cancellation, Sophie's return with a refund held for approval.
The concierge replays the recorded conversation. `/back-office/` shows each run as an operator
would: numbered steps in plain language (raw tool calls on demand), the order before and after
from the recorded `oms_state` events, guardrails, the approval queue and the audit log.
`/architecture/` reads its eval figures from `evals/reports/latest.md`; nothing is typed by hand.

## Agent Theater (developer view)

A from-scratch visualisation of the event stream. Each tool call moves the agent to a station
(Orders, Stock, Policies, Dispatch, Returns, Till, Supervisor, Notes). The side panel shows the
timeline, each call's input and result, the order's state before and after each write, the audit
log, tokens and cost. Pixel and corporate themes (`T`). A badge states the source of what you
see: **LIVE**, **REPLAY** (recorded model run) or **SIMULATED** (scripted reference solution
through the real OMS, no model). See [docs/theater_spec.md](docs/theater_spec.md).

## Security and data

- No API key in the code: `.env` (git-ignored) and `.env.example`. The public site has no backend.
- Guardrails live in the OMS and the MCP server, not in the prompt: see
  [docs/security_governance.md](docs/security_governance.md).
- An anonymization check runs as a pre-commit hook and in CI against a list of forbidden terms
  that is itself never committed (`scripts/check_anonymization.sh`).

## Deploying the demo site

```bash
make site           # regenerates site/ from site_src/, the seed, recordings and reports
```

`site/` is plain static HTML (`vercel.json`: no build step). Import the repository in Vercel, or
run `vercel deploy --prod` from the repository root.

## Documents

- [Business case](docs/business_case.md): where the value comes from, with explicit assumptions
- [Security & governance](docs/security_governance.md)
- [IT handover](docs/si_handover.md): what it takes to plug this into a real OMS
- [Agent Theater spec](docs/theater_spec.md)
- [Demo video script](docs/video_script.md)

## License

[MIT](LICENSE) © 2026 Laurent Nguyen
