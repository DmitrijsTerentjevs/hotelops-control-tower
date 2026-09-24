# HotelOps Control Tower

Microsoft Agent-a-Thon — Architect Track

## Elevator pitch

Front-desk shift notes are messy free text — guest requests, maintenance issues, taxis, wake-up
calls, complaints, all jumbled together, with no explicit next action. HotelOps Control Tower is
three specialized Microsoft Foundry agents that turn that mess into a structured, policy-grounded,
prioritized shift handover — surfacing what's missing instead of guessing it, and requiring a human
for anything sensitive (compensation, refunds) instead of deciding it autonomously.

## Business problem

Hotel front-office teams work with fragmented operational information across shift changes:
maintenance issues, late checkout requests, taxi arrangements, wake-up calls, complaints, lost and
found, unresolved incidents, and notes left by previous staff. Information gets duplicated,
contradicted, or dropped, creating real operational risk — a maintenance issue nobody followed up
on, a taxi the next shift doesn't know about, compensation promised without manager approval, a
closed incident mistakenly reopened. This is a decision-support and handover tool for the
front-desk team, not a chatbot, and it must never autonomously make sensitive guest-facing
commitments.

## Target users

- **Primary**: front-desk receptionist / front-office agent, at shift change.
- **Secondary**: shift leader, duty manager, front-office manager.

## Why multi-agent instead of a single agent

See `docs/architecture.md#why-three-agents-not-one` for the full reasoning; in short: the three
stages have genuinely different grounding rules (extraction must *not* consult tools; enrichment
*must* consult tools and never rely on model memory; coordination uses neither raw text nor tools,
only the prior two agents' validated output), and collapsing them would blur exactly the boundary
this system's grounding and human-oversight guarantees depend on. Every real defect found during
evaluation calibration (see below) was traceable to one specific agent's prompt, which a
single-agent design would have made much harder to isolate and fix.

## Agent catalog

| Agent | Foundry name | Responsibility | Tools |
|---|---|---|---|
| Operations Intake Agent | `operations-intake-agent` | Split raw shift notes into normalized `OperationalCase`s | none |
| Policy & Context Agent | `policy-context-agent` | Ground one case in policy + room state | `lookup_policy`, `get_room_context` |
| Shift Coordinator Agent | `shift-coordinator-agent` | Decide priority/owner/next action/approval per case | none |

Full responsibilities, system-prompt rules, and the exact JSON contracts between them are in
`docs/architecture.md`. Source: `src/agents/{intake,policy_context,coordinator}.py`.

## Architecture

```mermaid
flowchart TD
    User["Front-desk staff<br/>(raw shift notes + optional<br/>'Recorded at:' timestamp)"]
    Intake["Operations Intake Agent"]
    Policy["Policy & Context Agent"]
    Tools["lookup_policy / get_room_context"]
    Data[("Synthetic data<br/>hotel_policies.json / room_context.json")]
    Coordinator["Shift Coordinator Agent"]
    Handover["Final Handover<br/>(deterministic rendering)"]
    Insights[("Application Insights")]

    User --> Intake --> Policy --> Coordinator --> Handover --> User
    Policy --> Tools --> Data
    Intake -.-> Insights
    Policy -.-> Insights
    Coordinator -.-> Insights
```

Full component, function-call-sequence, and observability/evaluation-lifecycle diagrams are in
`docs/architecture.md`. **Production architecture is application-side Python orchestration**
(below). `scripts/agent_server.py` wraps the same three agents in a Microsoft Agent
Framework/`agentdev` HTTP adapter so Foundry Toolkit's Agent Inspector can attach to it — that's a
**development tool only**, not a second production path; see `docs/architecture.md` for its current
(partial — discovery works, execution doesn't yet) status.

## End-to-end workflow

```
raw shift notes (+ optional "Recorded at: ..." header, parsed into reference_time)
    → Operations Intake Agent      → normalized OperationalCase[] (validated, fails visibly if malformed)
    → Policy & Context Agent       → PolicyContext per case (grounded in real tool calls, cross-checked
                                       against case-stated facts — disagreements surfaced, never picked)
    → Shift Coordinator Agent      → CoordinatedAction per case
    → render_handover() (Python)  → final shift handover text (bucketed by priority/approval/status)
```

Implemented as programmatic Python orchestration (`src/workflow.py::run_shift_handover`) — not a
Foundry visual workflow, though nothing here blocks adding one later as a secondary demonstration.

## Tools and grounding

Two deterministic function tools (`src/tools.py`), independent of any LLM framework, unit tested
against both normal and missing/malformed inputs (`tests/test_tools.py`):

- `lookup_policy(policy_topic)` — reads `data/hotel_policies.json`.
- `get_room_context(room_number)` — reads `data/room_context.json`.

Both return `found: false` and null fields for anything not on file — never a fabricated value.
Grounding strategy is deliberately MVP-scoped to these two deterministic tools plus synthetic
structured data (AGENTS.md §9); no vector database or knowledge base is implemented (Foundry File
Search over real SOP documents is documented as a fast-follow in `docs/governance.md`, not a
blocker).

## Synthetic data statement

All data in this repository is fictional: room numbers, tickets, guest scenarios, policies. No real
guest names, booking IDs, reservations, phone numbers, payment details, or copied internal hotel
documents appear anywhere (AGENTS.md §7). Safe to make public.

## Local setup

```bash
git clone <this repo>
cd hotelops-control-tower

# This environment's system python3 has no pip and a broken ensurepip. If yours does too:
python3 -m venv --without-pip .venv
./.venv/bin/python <(curl -sL https://bootstrap.pypa.io/get-pip.py)
./.venv/bin/pip install -r requirements.txt

# If your python3 already has a working venv module, the normal path works instead:
#   python3 -m venv .venv && ./.venv/bin/pip install -r requirements.txt

# Tests need no dependencies at all, and run with the system python3 directly:
python3 -m unittest discover -s tests -v
```

## Azure setup

```bash
az login   # interactive Azure CLI auth (DefaultAzureCredential picks this up)
bash scripts/deploy_infra.sh
```

This provisions, in a new resource group: a Foundry AIServices account, a Foundry project, a
`gpt-5.4` GlobalStandard model deployment, a Log Analytics workspace, and an Application Insights
instance connected for tracing — then writes `.env` with the resulting connection details.
**These are real, billable Azure resources.** Override `RESOURCE_GROUP`, `LOCATION`,
`FOUNDRY_RESOURCE_NAME`, `MODEL_DEPLOYMENT_NAME`, etc. as environment variables before running if
you want different names/region/model than the defaults in the script.

Then create the three agents in that project:

```bash
./.venv/bin/python scripts/create_agents.py
```

To tear down: `./.venv/bin/python scripts/cleanup.py` deletes only the agent versions this project
created (tracked in `.foundry_agents.json`); it does **not** delete the resource group, model
deployment, or App Insights instance — those need an explicit `az group delete
--name <resource group>`, which is a separate, deliberate, billable-resource-deleting step.

## Running the demo

```bash
./.venv/bin/python scripts/run_demo.py
```

Runs the full pipeline over `data/demo_shift_notes.txt` (8 events across 8 rooms, including a
genuine contradiction and a genuine date conflict, both correctly surfaced rather than silently
resolved). See `docs/demo-script.md` for a real transcript captured 2026-09-24, talking points, and
a note on run-to-run variance (expected for an LLM system — the deterministic guarantees, not an
exact byte-for-byte match, are what to check).

## Evaluation

```bash
./.venv/bin/python scripts/run_evaluation.py
```

Two distinct evaluation paths — see `docs/evaluation-plan.md` for the full picture:

1. **Programmatic application-side evaluation (implemented, verified)**: 12 cases, one per every
   required scenario type, run against the real live pipeline with deterministic checks plus
   Foundry `CoherenceEvaluator`/`FluencyEvaluator` LLM-judge scoring. Latest verified result:
   **12/12 deterministic checks passed, coherence 4.50/5, fluency 4.00/5**
   (`data/evaluation_results.json`) — not perfectly stable run-to-run (10-12/12 observed across
   repeated calibration runs); read `docs/evaluation-plan.md` before assuming a lower count means a
   real regression.
2. **Foundry-native automatic evaluation (experimental, did not succeed)**: run against the Policy
   & Context agent directly via Foundry's own evaluation surface — errored on all 12 cases
   ("Response string cannot be empty"), diagnosed via trace inspection to a tool-call-stage/
   final-response mismatch, plus a separate dataset/target-mismatch issue. Documented honestly as
   an experiment finding, not hidden and not claimed as a Microsoft platform limitation.

## Observability

OpenTelemetry via `AIProjectInstrumentor` + `azure-monitor-opentelemetry`, exported to Application
Insights. Verified live by querying Application Insights directly (not just trusting the exporter):
real `invoke_agent`/tool-call/model-call spans, real per-agent latencies, and — genuinely, not
staged — a transient `AzureCliCredential` failure caught live during this documentation pass,
visible in the `exceptions` table, that a plain retry resolved. Full breakdown, a known
tool-call-granularity limitation, and what's planned (dashboards, alerting, structured log export)
are in `docs/observability-plan.md`.

## Governance

Synthetic data only; two read-only, narrowly-scoped tools; `DefaultAzureCredential()` throughout,
no embedded secrets; `human_approval_required` as the load-bearing human-oversight gate, verified
live on the compensation-complaint evaluation case; missing information surfaced rather than
guessed, verified across the evaluation suite and the demo run. Full detail — including what's
explicitly *not* implemented (no RBAC/Entra ID, no persisted approval-capture loop, no audit log) —
is in `docs/governance.md`.

## Known limitations

- **Run-to-run variance on judgment calls.** Several priority/category decisions are genuine
  judgment calls where more than one answer is defensible; the evaluation dataset accounts for this
  explicitly (acceptable-value lists in ground truth), but this system's exact output is not
  byte-for-byte reproducible between runs. See `docs/evaluation-plan.md`.
- **Foundry-native automatic evaluation doesn't work yet for this agent shape** — an experimental
  finding, not a documented platform limitation. See `docs/evaluation-plan.md`.
- **Agent Inspector execution returns 404** (`POST /responses` and Invocations Protocol) even though
  discovery/visualization works. Development-tooling limitation, not pursued as a priority fix. See
  `docs/architecture.md`.
- **Tool-call span granularity.** Individual `lookup_policy`/`get_room_context` calls aren't
  separately named in traces — batched under one `execute_tool multi_tool_use.parallel` span by the
  Responses API. See `docs/observability-plan.md`.
- **`DefaultAzureCredential`'s CLI fallback can transiently fail** in this WSL/Windows-interop
  environment specifically — a plain retry has always resolved it when observed. See
  `docs/observability-plan.md`.
- **No persistent storage.** Cases and handovers are computed fresh per run; nothing is saved
  beyond `data/evaluation_results.json`'s evaluation snapshots.
- **No UI.** This is a CLI today (not required for MVP completion).
- **Single Foundry project, no environment separation.** One `hotelops-project`, no dev/staging/prod
  split.
- **Evaluation dataset is single-event only.** Each of the 12 cases isolates one Coordinator
  decision; multi-event extraction, `reference_time` handling, and fact cross-checking are exercised
  by the demo run and `tests/test_handover_regressions.py`'s fakes instead, not by the scored
  evaluation suite.
- **No adversarial or load testing.** See `docs/evaluation-plan.md`.

## Submission documents

`docs/submission-report.md` (polished write-up for PDF/Word conversion) and
`docs/submission-checklist.md` (what's actually done vs. outstanding before this is ready to
submit).

## Production roadmap

PMS integration, maintenance-platform integration, task-management integration, Foundry Knowledge
Base / File Search over real SOP documents, RBAC / Entra ID, a persistent operational database,
event-driven (not synchronous-CLI) orchestration, CI/CD evaluation gates, environment separation,
alerting, audit logging, and a hosted API/application interface. None of this is implemented in the
MVP, and none of it is implied elsewhere in this repository as already existing. Full detail in
`docs/governance.md#production-roadmap`.

## Reference architecture acknowledgement

Microsoft's [`FrontierWeekHack`](https://github.com/microsoft/FrontierWeekHack) repository was used
strictly as an **engineering reference and SDK pattern library** — confirming real, non-guessed
usage of `AIProjectClient`, `PromptAgentDefinition`, `FunctionTool`, the `conversations`/`responses`
call shape, the function-call loop, `AIProjectInstrumentor` + `configure_azure_monitor`, and the
`az`-based infrastructure provisioning pattern (`factory/challenge-0-setup/deploy.sh`,
`challenge-1-build/agents.py`, `challenge-2-monitor/monitor.py`). It was **not** used as the
business solution: none of its TireForge scenario, prompts, threshold logic, or entity names were
reused or renamed. Every prompt, schema, tool, and policy rule in this repository is original to
the hotel domain, and no evaluation results from that reference repository are claimed as this
project's own.

## License

[MIT](LICENSE).
