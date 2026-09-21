# Architecture

HotelOps Control Tower is three single-responsibility Microsoft Foundry prompt agents,
orchestrated by plain Python, grounded by two deterministic function tools over synthetic JSON
data, and traced end-to-end into Application Insights. There is no vector database, no knowledge
base, and no PMS/maintenance-system integration in the MVP — see
[Production Roadmap](governance.md#production-roadmap) for what a real deployment would add.

## Component diagram

```mermaid
flowchart TD
    User["Front-desk staff<br/>(raw shift notes)"]
    Intake["Operations Intake Agent<br/>(operations-intake-agent)"]
    Policy["Policy & Context Agent<br/>(policy-context-agent)"]
    Tools["Function Tools<br/>lookup_policy / get_room_context"]
    Data[("Synthetic data<br/>hotel_policies.json / room_context.json")]
    Coordinator["Shift Coordinator Agent<br/>(shift-coordinator-agent)"]
    Handover["Final Handover<br/>(rendered text, deterministic)"]
    Insights[("Application Insights<br/>traces + dependencies")]

    User --> Intake
    Intake -->|"OperationalCase[]"| Policy
    Policy --> Tools
    Tools --> Data
    Policy -->|"PolicyContext"| Coordinator
    Coordinator -->|"CoordinatedAction[]"| Handover
    Handover --> User

    Intake -.->|OTel spans| Insights
    Policy -.->|OTel spans| Insights
    Coordinator -.->|OTel spans| Insights
```

Each solid arrow is a real, implemented data flow (`src/workflow.py:run_shift_handover`); each
dashed arrow is telemetry, not business data (`src/telemetry.py:setup_tracing`, instrumented via
`AIProjectInstrumentor` + `azure-monitor-opentelemetry`). No arrow here implies an integration that
doesn't exist — there is deliberately no PMS, maintenance-system, or knowledge-base box.

## Sequence diagram

Shows one case's full round trip, including the explicit structured handoffs between stages and
the deterministic tool calls — this is the actual `workflow.run_shift_handover` control flow, not
a simplification.

```mermaid
sequenceDiagram
    actor Staff as Front-desk staff
    participant WF as workflow.run_shift_handover
    participant IA as Operations Intake Agent
    participant PA as Policy & Context Agent
    participant LP as lookup_policy
    participant GR as get_room_context
    participant CA as Shift Coordinator Agent
    participant AI as Application Insights

    Staff->>WF: raw_notes (free text)
    WF->>IA: raw_notes
    IA-->>WF: {"cases": [OperationalCase, ...]} (JSON)
    WF->>WF: validate_cases() — fail visibly if malformed

    loop for each validated OperationalCase
        WF->>PA: OperationalCase (JSON)
        PA->>LP: lookup_policy(policy_topic)
        LP-->>PA: {found, policy_id, rule} or {found: false}
        PA->>GR: get_room_context(room_number)
        GR-->>PA: {found, occupied, maintenance_ticket, ...} or {found: false}
        PA-->>WF: PolicyContext (policy_evidence, operational_context, missing_information)
    end

    WF->>CA: [{case, context}, ...] (all enriched cases at once)
    CA-->>WF: [CoordinatedAction, ...] — one per case, same order
    WF->>WF: render_handover() — deterministic Python, not LLM
    WF-->>Staff: FinalHandover.text

    par telemetry (throughout)
        IA-)AI: invoke_agent span
        PA-)AI: invoke_agent span + execute_tool span
        CA-)AI: invoke_agent span
    end
```

Real, observed span names and durations for exactly this flow are in
[observability-plan.md](observability-plan.md).

## Why three agents, not one

- **Single responsibility, single failure mode.** If the Coordinator produces a bad priority, that
  bug lives in one ~100-line prompt, not in a monolithic prompt also responsible for extraction and
  grounding. `docs/evaluation-plan.md`'s calibration history shows this mattered in practice — every
  real bug found (ambiguous-note merging, VIP priority) was traceable to exactly one agent's rules.
- **Different grounding needs per stage.** The Intake Agent must *not* consult tools (it must
  faithfully extract only what's stated); the Policy Agent *must* consult tools and must not use
  model memory; the Coordinator uses neither raw text nor tools, only the two agents' structured
  output. Collapsing these into one agent would blur exactly the boundary AGENTS.md's grounding
  strategy depends on (see §9).
- **Independent verification.** Each stage's output is a validated schema
  (`OperationalCase`/`PolicyContext`/`CoordinatedAction`), so a downstream stage's bad output can be
  attributed to a specific upstream agent rather than debugged as one large opaque completion.
- **Matches the required human-oversight seam.** `human_approval_required` is a Coordinator-only
  decision, made after grounding is already fixed by the Policy Agent — a single agent doing
  extraction, grounding, and the approval call in one pass would make that seam harder to audit.

## Data contracts

`src/schemas.py` defines `OperationalCase`, `PolicyContext`, `CoordinatedAction`, and
`FinalHandover` as plain dataclasses with `from_dict`/`to_dict` and explicit field validation
(`SchemaValidationError` on anything malformed — see `validate_cases`). Nothing is passed between
stages as free-form prose; every handoff in the sequence diagram above is one of these four
JSON-compatible shapes. If a stage returns something that doesn't validate, `src/workflow.py`
raises `WorkflowError` and logs the stage/case that failed — it never substitutes a guess.

## Deliberately deterministic pieces

Two parts of the system are plain Python, not LLM output, by design:

- `src/tools.py` (`lookup_policy`, `get_room_context`): reads the synthetic JSON files directly and
  returns `found: false` rather than fabricating a value for an unknown topic/room.
- `src/agents/coordinator.py::render_handover`: turns the Coordinator's structured
  `CoordinatedAction` list into the final handover text via fixed bucketing rules (priority,
  `human_approval_required`, case status), not a model completion — so the handover's format and
  safety framing ("no current cases require approval," etc.) can't drift between runs the way free
  text would.

## Reference architecture

The Foundry SDK usage patterns here (`AIProjectClient`, `PromptAgentDefinition`, `FunctionTool`,
the `conversations`/`responses` call shape, the function-call loop, `AIProjectInstrumentor` +
`configure_azure_monitor`) were confirmed against Microsoft's `FrontierWeekHack` reference repo
(`factory/challenge-1-build/agents.py`, `challenge-2-monitor/monitor.py`,
`challenge-0-setup/deploy.sh`) — used strictly as an SDK pattern library. None of that repo's
TireForge business logic, prompts, or scenario data were reused; every prompt, schema, tool, and
policy rule in this repository is original to the hotel domain.
