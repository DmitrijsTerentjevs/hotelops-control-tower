# Observability Plan

Two different questions, two different tools (AGENTS.md §19):

- **Monitoring answers "What happened?"** — is the system up, how many requests, how many errors,
  how long did things take. Aggregate, operational.
- **Tracing answers "Where and why did it happen?"** — for one specific run, which agent handled
  it, which tools it called, in what order, with what latency, and where exactly a failure
  occurred. Per-request, causal.

Both are implemented here via the same pipe: OpenTelemetry spans, emitted by
`AIProjectInstrumentor().instrument()`, exported to Azure Monitor via
`configure_azure_monitor(connection_string=...)` (`src/telemetry.py::setup_tracing`), landing in
the Application Insights instance `hotelops-insights-e56ecd22` (resource group
`hotelops-control-tower-rg-e56ecd22`). This mirrors the reference pattern confirmed in
`../FrontierWeekHack/factory/challenge-2-monitor/monitor.py`, adapted to this project's own agent
names.

## What is actually observed (not aspirational)

Queried live via `az monitor app-insights query` on 2026-09-21, covering ~51 minutes of real usage
(agent creation, `scripts/run_demo.py`, and repeated `scripts/run_evaluation.py` calibration runs):

```
dependencies | where timestamp > ago(4h) | summarize total=count(), succeeded=countif(success==true)
→ total = 1587, succeeded = 1532 (96.5%), earliest = 2026-09-21T09:54:58Z, latest = 2026-09-21T10:45:07Z
```

Breakdown by span name (top entries):

| span name | count | what it is |
|---|---|---|
| `chat gpt-5.4-2026-03-05` | 317 | raw model calls underneath every agent invocation |
| `create_conversation` | 286 | one per `agent.run()` call (`FoundryPromptAgent.run`) |
| `invoke_agent policy-context-agent[:v]` | 392 (198+194) | Policy & Context Agent invocations |
| `invoke_agent operations-intake-agent[:v]` | 109 (96+13) | Operations Intake Agent invocations |
| `invoke_agent shift-coordinator-agent[:v]` | 108 (95+13) | Shift Coordinator Agent invocations |
| `execute_tool multi_tool_use.parallel` | 68 | tool-call round trips (see limitation below) |
| `GET /metadata/identity/oauth2/token` | 37 | `DefaultAzureCredential` acquiring an AAD token |
| `POST .../agents/operations-intake-agent/versions` | 17 | `agent.create()` versioning calls |

Sample real per-invocation latencies (milliseconds, from a live query, all `success: True`,
`resultCode: 0`):

| span | duration (ms) |
|---|---|
| `invoke_agent shift-coordinator-agent` | 1300–1810 |
| `invoke_agent policy-context-agent` | 1584–5056 (wider range — includes tool round-trips) |
| `invoke_agent operations-intake-agent` | 1287–1765 |

The Policy & Context Agent is visibly the slowest and most variable stage, consistent with it being
the only one that makes tool calls mid-turn.

**Exceptions**: 17 recorded in the `exceptions` table over the same window — all attributable to
the live `429 RateLimitError` from the shared `gpt-5.4` deployment during evaluation runs (see
`CLAUDE.md`'s evaluation calibration notes); each was retried successfully by the SDK's own retry
logic, which is exactly why the overall dependency success rate (96.5%) is high despite these.

**What "verified" means here, precisely**: these numbers come from querying Application Insights'
own tables (`dependencies`, `exceptions`) via the Azure CLI — i.e. the data is confirmed present
and queryable in the backend, not just "the exporter said it sent something." This is stronger than
just watching the SDK log `Transmission succeeded`, but it stops short of visually inspecting the
Foundry/Azure Monitor **portal UI** (the "Agents" trace pane, the transaction-search view) — this
environment has no browser. Anyone with portal access should still open Application Insights →
Transaction Search / the Foundry project's Traces pane to see this visually; the KQL queries above
are what a CI check or an on-call engineer would run to check the same thing headlessly.

## Known limitation: tool-call granularity

Individual tool calls (`lookup_policy`, `get_room_context`) do not appear as separately named spans
— they're captured inside the batched `execute_tool multi_tool_use.parallel` span rather than as
`execute_tool lookup_policy` / `execute_tool get_room_context`. This is the Responses API's own
parallel-function-call batching, not something this project's code controls. It means "which tool
was called with what argument" isn't currently a single filterable span name — App Insights
`customEvents`/span-attribute inspection on that batched span (not yet built into any query here)
would be needed to break it down further. Documented as a known gap rather than worked around,
since fixing it would mean fighting the SDK's own batching rather than genuinely improving
grounding.

## What's traced vs what's logged

- **Agent invocation, duration, model calls, tool round-trips, errors, retries** — captured
  automatically by `AIProjectInstrumentor`, confirmed above.
- **Workflow stage progression** (`stage=intake status=start`, etc.) — captured separately via
  Python's stdlib `logging` in `src/workflow.py`, visible in stdout/any log sink, not yet piped
  into Application Insights as structured log records (planned, not done — would use
  `logging`'s `OpenTelemetry` handler bridge).
- **Token usage** — present in the Coherence/Fluency evaluator results already (`prompt_tokens`,
  `completion_tokens`, `total_tokens` per judged response, see `data/evaluation_results.json`), but
  not yet extracted from the agent invocation spans themselves into a dashboard.
- **Tool results** — visible in span content where safe (these are synthetic policy/room-context
  values, never real guest data, so no redaction concern), but only inside the batched tool-call
  span described above.

## Planned, not implemented

- A saved Log Analytics workbook / dashboard (latency percentiles per agent, error rate, span count
  over time) — the raw data above supports one, but none has been built.
- Alerting (e.g. on sustained `429` rate, on `dependencies` success rate dropping) — App Insights
  supports this natively; not configured.
- Piping `src/workflow.py`'s stage-level `logging` calls into the same Application Insights instance
  as structured log records, so stage failures are queryable alongside spans instead of only in
  stdout.
- Correlating a single end-to-end shift-handover run (`run_shift_handover`) as one Application
  Insights **operation** with all three agent invocations as child spans of it — right now each
  `agent.run()` call opens its own `conversation`, so spans for the same shift-handover run aren't
  automatically grouped under one parent trace ID. Would need an explicit root span wrapping
  `run_shift_handover` in `src/workflow.py`.
