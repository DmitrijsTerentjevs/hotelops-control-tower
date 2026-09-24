# Architecture

**Status: Implemented and Verified** (against a live Microsoft Foundry project; see
`docs/observability-plan.md` and `docs/evaluation-plan.md` for the evidence). This is a
production-oriented MVP / architecture demonstration, not a deployed hotel production system — see
`docs/governance.md#production-roadmap` for what's still missing before it would be one.

HotelOps Control Tower is three single-responsibility Microsoft Foundry prompt agents, orchestrated
by plain **application-side Python**, grounded by two deterministic function tools over synthetic
JSON data, and traced end-to-end into Application Insights. There is no vector database, no
knowledge base, and no PMS/maintenance-system integration in the MVP.

## Diagram 1 — High-level architecture

```mermaid
flowchart TD
    User["Front-desk staff<br/>(raw shift notes + optional<br/>'Recorded at:' timestamp)"]
    Intake["Operations Intake Agent<br/>(operations-intake-agent)"]
    Policy["Policy & Context Agent<br/>(policy-context-agent)"]
    LP["lookup_policy"]
    GR["get_room_context"]
    Data[("Synthetic data<br/>hotel_policies.json / room_context.json")]
    Coordinator["Shift Coordinator Agent<br/>(shift-coordinator-agent)"]
    Handover["Final Handover<br/>(render_handover — deterministic Python)"]
    Insights[("Application Insights<br/>traces + dependencies")]

    User --> Intake
    Intake -->|"OperationalCase[]<br/>(+ reference_time)"| Policy
    Policy --> LP --> Data
    Policy --> GR --> Data
    Policy -->|"PolicyContext[]<br/>(cross-checked, disputes flagged)"| Coordinator
    Coordinator -->|"CoordinatedAction[]"| Handover
    Handover --> User

    Intake -.->|OTel spans| Insights
    Policy -.->|OTel spans| Insights
    Coordinator -.->|OTel spans| Insights
```

Every solid arrow is a real, implemented data flow (`src/workflow.py::run_shift_handover`); every
dashed arrow is telemetry, not business data. No arrow here implies an integration that doesn't
exist — no PMS, maintenance-system, or knowledge-base box.

## Diagram 2 — Function-call sequence (Policy & Context Agent)

This is the actual application-side mechanism every tool call in this project goes through — a
local Python function, not a Foundry-hosted tool:

```mermaid
sequenceDiagram
    participant App as Application (src/agents/base.py)
    participant Model as Foundry model (gpt-5.4)
    participant Tool as Local Python tool handler

    App->>Model: responses.create(input, agent_reference=policy-context-agent)
    Model-->>App: response.output contains a function_call item
    App->>Tool: handler(json.loads(function_call.arguments))
    Note over Tool: lookup_policy() or get_room_context()<br/>reads data/*.json, returns found:true/false
    Tool-->>App: JSON result string
    App->>Model: responses.create(input=[FunctionCallOutput(call_id, result)], same conversation)
    Model-->>App: response.output is now final assistant text (no more function_call items)
    App-->>App: json.loads(response.output_text) -> PolicyContext
```

Confirmed against the FrontierWeekHack reference's `factory/challenge-1-build/agents.py`
function-call loop pattern — the loop in `FoundryPromptAgent.run` (`src/agents/base.py`) keeps
resubmitting `FunctionCallOutput`s until `response.output` contains no more `function_call` items.

## Diagram 3 — Observability / evaluation lifecycle

```mermaid
flowchart LR
    Runtime["Application runtime<br/>(scripts/run_demo.py,<br/>scripts/run_evaluation.py)"]
    OTel["AIProjectInstrumentor +<br/>azure-monitor-opentelemetry"]
    AppInsights[("Application Insights<br/>traces / dependencies / exceptions")]
    EvalDataset["data/evaluation_cases.jsonl<br/>(12 cases, real pipeline)"]
    Deterministic["Deterministic checks<br/>(category, priority, approval, keywords)"]
    LLMJudge["Foundry CoherenceEvaluator /<br/>FluencyEvaluator (LLM-as-judge)"]
    Results[("data/evaluation_results.json")]

    Runtime -->|OTel spans| OTel --> AppInsights
    EvalDataset --> Runtime
    Runtime --> Deterministic
    Runtime --> LLMJudge
    Deterministic --> Results
    LLMJudge --> Results
    AppInsights -.->|used to diagnose the Foundry-native<br/>eval experiment, see evaluation-plan.md| Results
```

This is the *implemented* programmatic path. A separate, experimental Foundry-native automatic
evaluation path was also tried (portal/SDK evaluation against `data/foundry_evaluation_cases.jsonl`)
— see `docs/evaluation-plan.md` for why it's documented as an experiment, not a working second
pipeline.

## Why three agents, not one

The three stages have genuinely different grounding rules, and collapsing them would blur exactly
the boundary this system's grounding and human-oversight guarantees depend on:

- **Operations Intake** must *not* consult tools — its job is faithful extraction of what's
  stated, and giving it tools would invite it to "fill in" facts instead of flagging them missing.
- **Policy & Context** *must* consult tools and must never rely on model memory for policy or room
  state — and now must actively cross-check the case's own stated facts against what the tools
  return, surfacing disagreements rather than picking a side.
- **Shift Coordinator** uses neither raw text nor tools — only the prior two agents' validated,
  structured output — so its priority/approval decisions are auditable against exactly what was
  extracted and grounded, not against the original free text.

This also produces **evaluation isolation**: every real defect found during calibration (see
`docs/evaluation-plan.md`) was traceable to one specific agent's prompt — the Intake Agent's
ambiguity rule, or the Coordinator's priority rule — which a single monolithic agent would have made
much harder to isolate, test, and fix independently. And it produces a clean **human-oversight
seam**: `human_approval_required` is decided once, by the Coordinator, after grounding is already
fixed by the Policy Agent — not interleaved with extraction or tool calls.

## Agent catalog

### Operations Intake Agent (`operations-intake-agent`)

| | |
|---|---|
| Responsibility | Convert raw, messy shift notes into normalized `OperationalCase[]` — one case per distinct event, several may appear in one input. |
| Input | Raw free text (optionally containing a `Recorded at: <timestamp> hotel local time.` header, parsed separately by `src/workflow.py` into `reference_time`, not by this agent). |
| Output | `{"cases": [OperationalCase, ...]}` JSON — validated by `src/schemas.py::validate_cases` before use. |
| Tools | None. |
| Boundaries | Does not decide compensation, hotel policy, priority, or category grounding. Never invents a room number or time not stated. A contradiction between two notes about the same fact becomes one merged case with `status: "ambiguous"`, not two separate cases. |
| Failure modes observed | Malformed/invalid JSON output → caught by `validate_cases`, raises `WorkflowError`, logged with the stage name (`src/workflow.py`). Splitting one contradiction into two cases instead of merging — a real bug found during evaluation calibration, fixed by making the merge rule explicit in the prompt (see `CLAUDE.md`/eval history). |

### Policy & Context Agent (`policy-context-agent`)

| | |
|---|---|
| Responsibility | Enrich **one case at a time** with authoritative policy and current room state, and reconcile the case's own stated facts against what the tools actually return. |
| Input | One `OperationalCase` (JSON), including `reference_time`. |
| Output | `PolicyContext` — `policy_evidence` (only entries the tool actually returned `found: true` for), `operational_context` (tool-retrieved fields only, never overwritten by case text), `missing_information` (includes any dispute between case text and tool data, stated explicitly: "input says X, tool says Y, verify"). |
| Tools | `lookup_policy(policy_topic)`, `get_room_context(room_number)` — both deterministic, read-only, synthetic-data-only, return `found: false` rather than fabricate. |
| Boundaries | Must ground every claim in tool output, never model memory. Never silently picks a source when case and tool data disagree — always flags it. Only calls `lookup_policy` for topics that clearly apply (see the mapping table in `src/agents/policy_context.py`'s system prompt). |
| Failure modes observed | A tool call for an unknown topic/room returns `found: false` — the agent is instructed to turn that into a `missing_information` entry, verified by `tests/test_tools.py`. In the Foundry-native evaluation experiment (see `docs/evaluation-plan.md`), this agent's final turn sometimes ended at the tool-call stage without a exposed final text response to the evaluator harness — an experiment-harness-level observation, not something observed in the application-side pipeline. |

### Shift Coordinator Agent (`shift-coordinator-agent`)

| | |
|---|---|
| Responsibility | Turn every enriched case into `priority`/`owner`/`next_action`/`follow_up_required`/`handover_required`/`human_approval_required`. |
| Input | `[{"case": OperationalCase, "context": PolicyContext}, ...]` — all enriched cases from one shift-note batch, together. |
| Output | `[CoordinatedAction, ...]`, exactly one per input case, same order — validated and cross-checked for duplicate/missing/unknown case IDs by `src/workflow.py`. |
| Tools | None — decides only from the two prior agents' structured output. |
| Boundaries | `human_approval_required: true` mandatory for compensation/refunds/sensitive commitments. Never states a manager approved something not explicitly in the input. Never resurrects a `resolved`/`closed` case into active work unless policy evidence and missing_information say otherwise. Uses `reference_time`, never the system clock, to reason about elapsed time. |
| Failure modes observed | Without an explicit `reference_time`, this agent's escalation decision for a time-sensitive case (open past a 60-minute threshold or not) was genuinely non-deterministic across runs — this is exactly why `reference_time` was added (see `CLAUDE.md`). Missing or duplicate `case_id`s in its own output are rejected by `src/workflow.py` before rendering. |

## Orchestration: two distinct paths, only one is production

**Production**: `src/workflow.py::run_shift_handover`, invoked by `scripts/run_demo.py` and
`scripts/run_evaluation.py` — synchronous, application-side Python, exactly the sequence in Diagram
1. This is the architecture this project actually claims.

**Development tooling only**: `scripts/agent_server.py` wraps the same three agent classes
(`OperationsIntakeAgent`, `PolicyContextAgent`, `ShiftCoordinatorAgent` — the identical Foundry
agents, not different ones) in a Microsoft Agent Framework `WorkflowBuilder` graph, served over HTTP
via `agentdev` so Foundry Toolkit's **Agent Inspector** can attach to it. **This is not the
production architecture** and must never be described as such. Verified state: the local server
starts and Agent Inspector successfully discovers the workflow graph (three nodes:
`operations-intake` → `policy-context` → `shift-coordinator`); actually invoking a run *through*
Inspector currently fails — both the Responses Protocol (`POST /responses`) and the Invocations
Protocol return HTTP 404. Discovery/visualization works; execution through that specific HTTP
surface does not, as of this writing.

**Root cause, investigated and confirmed (not just observed) 2026-09-24**: `agentdev.localdebug`'s
`configure_agent_server` — the function `scripts/agent_server.py` calls to wire up Inspector
support — is documented in its own docstring as expecting an
`agent_framework_foundry_hosting.ResponsesHostServer` instance as the app; that class, per the
comments in `agentdev`'s own source, is what's actually supposed to provide the `/responses`
endpoint. `scripts/agent_server.py` instead builds a bare `starlette.applications.Starlette()` app
and manually sets `app._agent = workflow` — enough for `configure_agent_server` to extract the
agent/workflow for discovery and mount its `/agentdev/*` visualization endpoints, but nothing in
that path ever mounts a `/responses` route, because that was always `ResponsesHostServer`'s job, not
`configure_agent_server`'s. Confirmed `agent_framework_foundry_hosting` is not installed
(`ModuleNotFoundError`) and is not in `requirements.txt`. A correct fix would mean adding that
package as a new dependency and rebuilding the app around `ResponsesHostServer(...)` instead of a
bare `Starlette()` — a real, if bounded, refactor of `scripts/agent_server.py`, not a one-line
registration/decorator fix. Per this project's own working constraints (protect the working MVP,
don't add dependencies for a development-tooling nicety), this was **not attempted** — documented
here as a precise, confirmed root cause rather than an unexplained 404, which is itself the
appropriate stopping point given the constraint.

## Data contracts

`src/schemas.py` defines `OperationalCase` (now including `reference_time`), `PolicyContext`,
`CoordinatedAction`, and `FinalHandover` as plain dataclasses with `from_dict`/`to_dict` and
explicit field validation (`SchemaValidationError` on anything malformed). Nothing passes between
stages as free-form prose. `src/workflow.py` additionally rejects duplicate case IDs from Intake and
duplicate/unknown/missing case IDs from the Coordinator's output — both real defensive checks, not
hypothetical ones, exercised directly by `tests/test_handover_regressions.py`.

## Reference architecture

Foundry SDK usage patterns (`AIProjectClient`, `PromptAgentDefinition`, `FunctionTool`, the
`conversations`/`responses` call shape, the function-call loop, `AIProjectInstrumentor` +
`configure_azure_monitor`) were confirmed against Microsoft's `FrontierWeekHack` reference repo
(`factory/challenge-1-build/agents.py`, `challenge-2-monitor/monitor.py`,
`challenge-0-setup/deploy.sh`) — used strictly as an SDK pattern library. None of that repo's
TireForge business logic, prompts, or scenario data were reused; every prompt, schema, tool, and
policy rule here is original to the hotel domain.
