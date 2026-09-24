# Observability Plan

**Status: Implemented and Verified.**

Two different questions, two different tools:

- **Monitoring answers "What happened?"** — aggregate operational signal: how many requests, how
  many errors, how long did things take.
- **Tracing answers "Where and why did it happen?"** — per-request, causal: for one specific run,
  which agent handled it, which tools it called, in what order, with what latency, where a failure
  occurred.

Both are implemented via one pipe: OpenTelemetry spans from `AIProjectInstrumentor().instrument()`,
exported by `configure_azure_monitor(connection_string=...)` (`src/telemetry.py::setup_tracing`)
into Application Insights `hotelops-insights-e56ecd22` (resource group
`hotelops-control-tower-rg-e56ecd22`). This mirrors the pattern confirmed in the FrontierWeekHack
reference's `factory/challenge-2-monitor/monitor.py`, adapted to this project's own agent names.

## What is actually observed (queried live, not aspirational)

Queried via `az monitor app-insights query` on 2026-09-24, covering agent creation and two
`scripts/run_demo.py` runs (one that hit a transient credential failure, one that succeeded):

```
dependencies | summarize total=count(), succeeded=countif(success==true)
→ total = 162, succeeded = 153 (94.4%), window: 2026-09-23T23:40:55Z – 2026-09-23T23:44:23Z (UTC)
```

Span breakdown (top entries):

| span name | count | what it is |
|---|---|---|
| `invoke_agent policy-context-agent[:v]` | 66 (33+33) | Policy & Context Agent invocations |
| `chat gpt-5.4-2026-03-05` | 20 | raw model calls underneath agent invocations |
| `create_conversation` | 20 | one per `agent.run()` call |
| `execute_tool multi_tool_use.parallel` | 16 | tool-call round trips (see limitation below) |
| `AIProjectClient.get_openai_client` | 8 | client setup, in-process |
| `GET /metadata/identity/oauth2/token` | 6 | `DefaultAzureCredential` acquiring an AAD token |
| `POST .../agents/{name}/versions` | 10 (4+3+3) | `agent.create()` versioning calls, all 3 agents |
| `create_agent {name}` | 6 | agent creation, Foundry side |

**Exceptions**: 3 in the same window — 1 `azure.identity._exceptions.CredentialUnavailableError`
and 2 `requests.exceptions.ConnectTimeout`. These are real, and they correspond exactly to a
transient failure captured live during this documentation pass: `DefaultAzureCredential`'s
`AzureCliCredential` fallback (which shells out to `az.exe` via WSL interop) failed once mid-run at
the Coordinator stage, after 8/8 cases had already succeeded through Intake and Policy & Context. A
plain retry of `scripts/run_demo.py` succeeded immediately. This is environment flakiness in this
specific WSL/Windows-interop setup, not a code defect — and it's genuinely visible in the
exceptions table, which is itself evidence the tracing pipeline surfaces real failures rather than
only happy-path telemetry.

**What "verified" means here, precisely**: this data comes from querying Application Insights' own
`dependencies`/`exceptions` tables via the Azure CLI — confirmed present and queryable in the
backend, not just "the exporter said it sent something." The CLI-based investigation itself was done
in an environment with no browser access, so it stops short of visually inspecting the Foundry/Azure
Monitor portal UI directly — but the portal was separately opened and screenshotted (2026-09-23, see
"Portal evidence" below), so this project does have both forms of confirmation, not just one.

**A caveat about historical data**: telemetry from an earlier verification session (2026-09-21,
1,587 dependency spans, 96.5% success — cited in this project's earlier development notes) is no
longer queryable in this instance as of 2026-09-24, despite the component's retention being
configured at 90 days. The root cause wasn't investigated — the resource group, component name, and
retention setting are all unchanged — so no specific cause is claimed here; this doc reports only
what's currently, actually queryable (2026-09-23 onward).

## Portal evidence (screenshots)

The CLI/KQL evidence above is corroborated by actual Foundry portal screenshots, captured
2026-09-23, in `docs/screenshots/`:

- **`foundry-trace-shift-coordinator-agent.png`** — a trace graph view for one
  `invoke_agent shift-coordinator-agent` call: 3 spans, 1 chat call, 9.4s total, 3.7k tokens, all
  marked Success. Shows the same nested `Invoke Agent` → `Invoke Agent:{version}` → `Chat` span
  structure the KQL queries above surface as flat rows, here as the portal's own graph.
- **`foundry-trace-policy-context-agent.png`** — same view for one
  `invoke_agent policy-context-agent` call: 3 spans, 1 chat call, 3.74s total, 1.2k tokens, Success.
  Consistent with the tool-call-heavy latency profile already noted above.
- **`foundry-traces-list-policy-context-agent.png`** — the portal's own Traces tab for
  `policy-context-agent` (version 3, published), listing real individual runs with **duration,
  token counts, and estimated cost per call** — a data point the CLI queries above don't surface.
  Sample rows: 3.115s / 1,149 in / 255 out / €0.006; 2.120s / 1,060 in / 107 out / €0.004; 1.634s /
  1,055 in / 90 out / €0.003. Some rows show 0 tokens in/out with no cost — consistent with an
  intermediate function-call round-trip being logged as its own trace entry separately from the
  turn that produces final billable output. The **Evaluation** column is empty (`--`) for every row
  shown, which is consistent with — not just asserted alongside — the Foundry-native evaluation
  experiment's failure to produce scored results (see `docs/evaluation-plan.md`).

## How traces were used to investigate the Foundry-native evaluation failure

When the Foundry-native automatic evaluation experiment (see `docs/evaluation-plan.md`) returned
`"Response string cannot be empty"` for all 12 cases against `policy-context-agent`, trace
inspection was the actual diagnostic method used: the evaluated turn's spans showed
`execute_tool`/tool-call activity had occurred, but no corresponding final assistant-text output was
available to the response-based evaluators. That's exactly the kind of question tracing — not
monitoring — is for: not "did it run" (monitoring would say yes, spans exist) but "where exactly did
the expected data stop flowing" (tracing shows the tool-call stage completed but the final-text
stage's output wasn't what the evaluator harness expected).

## Known limitation: tool-call span granularity

Individual tool calls (`lookup_policy`, `get_room_context`) don't appear as separately named spans
— they're batched under one `execute_tool multi_tool_use.parallel` span, a batching behavior of the
Responses API itself, not something this project's code controls. "Which tool was called with what
argument" isn't a single filterable span name today; breaking it down further would need
span-attribute inspection on that batched span, not yet built into any query here.

## What's traced vs what's logged vs what's planned

- **Agent invocation, duration, model calls, tool round-trips, errors, retries, agent-version
  creation** — captured automatically by `AIProjectInstrumentor`, confirmed above by direct query.
- **Workflow stage progression** (`stage=intake status=start`, etc.) and **debug snapshots**
  (`src/workflow.py`'s opt-in `debug_dir`/`HOTELOPS_DEBUG_DIR` per-stage JSON dumps) — captured via
  Python's stdlib `logging` / filesystem, not yet piped into Application Insights as structured log
  records (**Roadmap**).
- **Token usage** — present per-call in the Coherence/Fluency evaluator results
  (`prompt_tokens`/`completion_tokens`/`total_tokens` in `data/evaluation_results.json`), not yet
  extracted from the agent-invocation spans themselves into a dashboard (**Roadmap**).
- **A dashboard/workbook, alerting** (e.g. on sustained credential/connection failures, on a
  dependency success-rate drop) — the raw data above supports one; none has been built
  (**Roadmap**).
- **Correlating one end-to-end `run_shift_handover` call as a single Application Insights
  operation** — each `agent.run()` opens its own `conversation`, so spans from the same
  shift-handover run aren't automatically grouped under one parent trace ID today. Would need an
  explicit root span wrapping `run_shift_handover` (**Roadmap**).
