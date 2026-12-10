# Demo video script (about 3 minutes)

Record with real runs (`uv run python -m agent.demos all --record`, then the Theater in
replay) so the badge reads REPLAY, not SIMULATED.

| Time | Screen | Voice-over |
|---|---|---|
| 0:00–0:15 | Site overview page | "Maison Veloce is a fictional luxury sneaker house: e-commerce, forty boutiques, peak season coming. I built a Claude agent that works their order system through MCP, with guardrails in the system itself and an eval suite that checks the database, not the wording." |
| 0:15–0:55 | Theater, demo 1, pixel theme | "Milan can't pick a pair on an express order for a VIC client. The agent reads the order, asks the OMS for sourcing options, reads the sourcing policy… Paris has both pairs in two days: it reroutes the whole parcel and leaves a note. On the right: the exact tool calls, the order before and after, and the audit entry with the reason." |
| 0:55–1:25 | Theater, demo 2 | "Customer channel, in French. The server only lets the agent see this customer's orders. The Brera have shipped, so it gives the tracking; the Lido haven't, so it can cancel them." |
| 1:25–2:00 | Theater, demo 3, then corporate theme (T) | "A €690 return. The agent creates the return and requests the refund, but above €500 the OMS itself puts it on hold for a supervisor: the paper goes to the Supervisor desk. And the answer says so: no false promise." |
| 2:00–2:40 | Evals page, report table | "Fifty-two scenarios, five languages, including injections in order notes and someone claiming to be a manager. A run passes only if the final state is right and no rule is broken. Every scenario has a reference solution that the test suite replays on every commit. Here: pass rate per model and prompt version, violations, cost per task and the cache hit rate." |
| 2:40–3:00 | README / ADRs | "Decisions are written up as ADRs, and there is a handover note for plugging this into a real OMS. Thanks for watching." |

Checklist before recording: real recordings in `theater/recordings/`, latest eval report
published, browser at 1440×900, speed 1×.
