# Business case

Where an order-operations agent creates value for a brand like Maison Veloce, how to measure
it, and what would have to be true. **All figures below are assumptions for a fictional brand,
stated so they can be challenged and replaced with real data in a discovery workshop.** None of
them is a measured result.

## The problem, by use case

| Use case | Today (assumed) | With the agent |
|---|---|---|
| Fulfilment exceptions in peak season | An ops analyst opens each exception, checks stock in several screens, picks a location from memory of the rules, reroutes, writes a note. Backlog builds up in November–December; express promises are missed. | The agent proposes and executes the reroute per the written sourcing policy in under a minute, with a note. Humans review the queue and handle what the agent escalates. |
| "Where is my order?" | The most frequent contact reason for e-commerce client services. A client advisor looks up the order and the carrier. | Answered in the customer's language from live OMS data, 24/7. Simple changes (cancel a line not shipped, size exchange) handled end to end. |
| Returns and refunds | Advisors apply the return policy case by case; refunds are issued manually. | Policy checks done by the OMS, returns created instantly; refunds above a threshold queued for a supervisor. |

## Value drivers and how to measure them

| Driver | Metric | Baseline needed from the brand |
|---|---|---|
| Ops time per exception | median handling time, exceptions per analyst per day | current handling time, peak volumes |
| Missed delivery promises | % of express orders delivered late after an exception | current rate |
| Client-service contacts deflected | % of WISMO / change / return conversations closed without an advisor | contact volumes by reason |
| Split shipments avoided | parcels per order after an exception | current split rate, cost per parcel |
| Policy consistency | % of refunds and reroutes compliant with policy (sampled audit) | current audit findings |

## Illustrative sizing (assumptions)

| Assumption | Value | Why |
|---|---|---|
| Fulfilment exceptions in peak (8 weeks) | 3,000 | ~2% of an assumed 150k peak-season order lines |
| Analyst time per exception today / with agent review | 12 min / 3 min | lookup across screens vs reviewing a done action |
| WISMO + simple-change contacts per year | 40,000 | assumed e-commerce volume |
| Share fully handled by the agent | 50% | conservative for status questions; changes need authentication |
| Advisor cost per contact handled | €6 | loaded cost, assumed |
| Model cost per conversation | measured by the eval harness (`cost / task` column) | replaces any guess once a run is published |

Under these assumptions, peak exceptions alone free about 450 analyst hours
(3,000 × 9 min), and deflection is worth about €120k a year (40,000 × 50% × €6) before model
and integration costs. The point of the table is the method: each line is replaced with the
brand's own number, and the eval harness provides the model cost and success rate per use case.

## What must be true

1. The OMS exposes the needed reads and writes through an API (see [si_handover.md](si_handover.md)).
2. The sourcing, return and refund policies are written down precisely enough to be encoded in
   the OMS or the tool layer, not left to judgement in the prompt.
3. The success rate per use case on the eval suite, extended with the brand's real cases, is high
   enough for the chosen autonomy level. A sensible rollout: suggest-only → act with human review
   → act autonomously below risk thresholds.
4. Client services own the tone of voice and the escalation paths.

## Risks

| Risk | Mitigation in this design |
|---|---|
| Agent issues money or ships wrongly | Thresholds and state machine enforced by the OMS; audit log of every attempt |
| Privacy breach across customers | Customer scope enforced server-side from the authenticated session |
| Prompt injection through notes or emails | Free text treated as data in the prompt; risky actions still gated server-side; adversarial evals |
| Silent quality regression after a prompt or model change | Eval suite with deterministic graders run before each change |
| Cost drift | Prompt caching, per-run spend cap, cost per task tracked in every eval report |
