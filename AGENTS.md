# HotelOps Control Tower

Microsoft Agent-a-Thon — Architect Track

# 1. Mission

You are the implementation agent for **HotelOps Control Tower**, an original Microsoft Foundry multi-agent solution for hotel front-office operations.

Your job is to build the smallest complete, demonstrable, production-oriented MVP that satisfies the Microsoft Agent-a-Thon Architect requirements.

The system transforms messy hotel shift notes and operational events into a structured, grounded, prioritized handover for the next front-desk shift.

The project must demonstrate:

- specialized agents
- explicit agent responsibilities
- grounded behavior
- deterministic tools
- structured context transfer
- multi-agent orchestration
- tracing and monitoring
- systematic evaluation
- governance and human oversight
- a realistic path from prototype to production

This is NOT a generic chatbot project.

This is NOT a Copilot Studio-centered project.

The primary platform is Microsoft Foundry.

---

# 2. Business Problem

Hotel front-office teams work with fragmented operational information:

- guest requests
- maintenance issues
- taxi arrangements
- wake-up calls
- room readiness problems
- late checkout requests
- complaints
- lost and found
- open payments
- unresolved incidents
- notes left by previous staff

During shift changes, information may be incomplete, duplicated, ambiguous, or missing an explicit next action.

This creates operational risk.

Examples:

- maintenance was contacted but nobody followed up
- a guest requested late checkout but availability was never checked
- a taxi is booked but the next shift is unaware
- compensation was discussed without manager approval
- an unresolved case was mistakenly treated as closed
- contradictory notes leave the next shift unsure what to do

HotelOps Control Tower should turn these notes into an actionable handover.

---

# 3. Target Users

Primary user:

- front-desk receptionist / front-office agent

Secondary users:

- shift leader
- duty manager
- front-office manager

The MVP is a decision-support and handover system.

It must NOT autonomously make sensitive guest-facing commitments such as financial compensation.

---

# 4. MVP Scope

Build exactly THREE specialized agents.

Do not add more agents unless there is a strong architectural reason and human approval is obtained.

The agents are:

1. Operations Intake Agent
2. Policy & Context Agent
3. Shift Coordinator Agent

Primary workflow:

Raw shift notes
    ↓
Operations Intake Agent
    ↓
structured operational cases
    ↓
Policy & Context Agent
    ↓
grounded context and policy evidence
    ↓
Shift Coordinator Agent
    ↓
final shift handover + actions + escalations

The MVP should optimize for completeness and demonstrability rather than feature count.

---

# 5. Agent Responsibilities

## 5.1 Operations Intake Agent

### Agent name:

`operations-intake-agent`

### Single responsibility:

Convert messy front-office notes into normalized operational cases.

### Input:

- raw hotel shift notes
- free text
- multiple events may appear in the same input

The agent should extract separate cases.

### Example input:

Room 312 AC still not working. Maintenance informed around 14:10, no update.
Guest went out for dinner and asked about late checkout tomorrow.
Anna left note that manager should follow up but no reason given.
Taxi for 418 tomorrow 04:30.

### Expected conceptual output:

```json
{
  "cases": [
    {
      "case_id": "OPS-001",
      "room": "312",
      "category": "maintenance",
      "summary": "Air conditioning reported not working",
      "status": "open",
      "due_time": null,
      "dependencies": ["maintenance"],
      "missing_information": ["maintenance ETA"]
    },
    {
      "case_id": "OPS-002",
      "room": "312",
      "category": "guest_request",
      "summary": "Late checkout requested",
      "status": "pending",
      "dependencies": ["availability_check"],
      "missing_information": []
    },
    {
      "case_id": "OPS-003",
      "room": "418",
      "category": "transport",
      "summary": "Taxi booked for 04:30",
      "status": "scheduled",
      "dependencies": [],
      "missing_information": []
    }
  ]
}
```

### Preferred categories:

- maintenance
- guest_request
- complaint
- transport
- wake_up
- room_status
- payment
- lost_and_found
- housekeeping
- arrival
- departure
- incident
- other

### The agent must:

- separate unrelated events
- preserve room numbers when provided
- preserve times when provided
- identify missing information
- avoid inventing information
- explicitly mark ambiguity where needed

### The Intake Agent does NOT:

- decide compensation
- make hotel policy
- make final priority decisions
- invent missing details

## 5.2 Policy & Context Agent

### Agent name:

`policy-context-agent`

### Single responsibility:

Enrich one operational case with authoritative hotel policy and current synthetic operational context.

The agent should use deterministic tools.

### Initial MVP tools:

1. `lookup_policy`
2. `get_room_context`

The agent must rely on tool results where applicable rather than model memory.

### Conceptual input:

```json
{
  "case_id": "OPS-001",
  "room": "312",
  "category": "maintenance",
  "summary": "Air conditioning reported not working",
  "status": "open"
}
```

### Conceptual output:

```json
{
  "case_id": "OPS-001",
  "policy_evidence": [
    {
      "policy_id": "OPS-MNT-01",
      "summary": "Unresolved guest-impacting maintenance issues require follow-up."
    }
  ],
  "operational_context": {
    "maintenance_ticket": "MNT-1042",
    "maintenance_status": "assigned"
  },
  "missing_information": [
    "maintenance ETA"
  ]
}
```

The agent must distinguish:

- known facts
- tool-retrieved facts
- policy rules
- missing information

It must NOT infer unavailable operational facts.

## 5.3 Shift Coordinator Agent
### Agent name:

`shift-coordinator-agent`

### Single responsibility:

Convert enriched operational cases into a prioritized and safe shift handover.

### Input:

- normalized cases
- policy evidence
- operational context

#### For each relevant case determine:

- priority
- next action
- responsible role
- whether follow-up is required
- whether handover is required
- whether human approval is required

#### Preferred priority values:

- critical
- high
- medium
- low
- informational

### Conceptual structured output:

```json
{
  "case_id": "OPS-001",
  "priority": "high",
  "owner": "front_desk",
  "next_action": "Contact maintenance for ETA and update guest",
  "follow_up_required": true,
  "handover_required": true,
  "human_approval_required": false
}
```

For sensitive decisions such as compensation:

```json
{
  "human_approval_required": true,
  "next_action": "Escalate compensation request to duty manager"
}
```

The coordinator must never claim that a manager approved something unless approval appears in the input/context.

# 6. Final User Output
The final workflow should produce a concise operational handover similar to:

**HOTEL OPERATIONS — EVENING HANDOVER**

**HIGH PRIORITY**

Room 312  
AC remains unresolved.  
Maintenance ticket MNT-1042 is assigned but no ETA is recorded.

Next action:  
Contact maintenance and update the guest.

**FOLLOW-UP**

Room 312  
Late checkout requested.

Next action:  
Verify next-day availability before confirming.

**SCHEDULED**

Room 418  
Taxi booked for 04:30.  
Ensure night shift is aware.

**HUMAN APPROVAL**

No current cases require approval.

The final output should be operationally useful, not verbose.

# 7. Synthetic Data Only
All project data must be fictional.

**DO NOT include:**

- real guest names
- real booking IDs
- real hotel reservations
- real telephone numbers
- real payment details
- confidential employer information
- copied internal hotel documents

Synthetic room numbers, tickets, policies, guests, events and scenarios are allowed.

The repository should be safe to make public.

# 8. Deterministic Tools

Implement deterministic business tools separately from LLM reasoning.

Initial tool:

## lookup_policy
Input:

```json
{
  "policy_topic": "maintenance_escalation"
}
```

Return policy data from:

`data/hotel_policies.json`

Example content:

```json
{
  "maintenance_escalation": {
    "policy_id": "OPS-MNT-01",
    "rule": "Unresolved guest-impacting maintenance issues require follow-up within 30 minutes.",
    "manager_required_after_minutes": 60
  },

  "late_checkout": {
    "policy_id": "FO-LCO-01",
    "rule": "Late checkout depends on next-day occupancy and requires availability verification."
  },

  "compensation": {
    "policy_id": "GSR-02",
    "rule": "Front-desk agents must not promise compensation outside their predefined authority level."
  }
}
```

Second tool:
## get_room_context

input:
```json
{
  "room_number": "312"
}
```

Reads:

`data/room_context.json`

Example:

```json
{
  "312": {
    "occupied": true,
    "maintenance_ticket": "MNT-1042",
    "maintenance_status": "assigned",
    "next_arrival": null
  }
}
```

Tools must:

- return structured JSON
- handle missing keys gracefully
- never fabricate data
- have unit tests

# 9. Grounding Strategy

MVP grounding:

- deterministic Function Tools
- synthetic structured operational data
- synthetic policy data

Stretch / production roadmap:

- Microsoft Foundry knowledge base
- File Search over hotel SOP documents
- PMS integration
- task management integration
- maintenance system integration

Do NOT block the MVP on implementing a vector database or knowledge base.

If File Search can be added quickly and safely after the MVP works, it may be implemented as an optional enhancement.

# 10. Multi-Agent Contracts

Do not rely on prose handoffs where structured data is practical.

Prefer JSON-compatible schemas between stages.

At minimum define schemas for:

- OperationalCase
- PolicyContext
- CoordinatedAction
- FinalHandover

Validate structured data before passing it downstream where practical.

If a downstream stage cannot parse an upstream result:

- fail visibly
- log the error
- do not silently invent substitute data

# 11. Orchestration

Primary implementation should be programmatic Python orchestration.

Conceptual flow:

```python
raw_notes = load_demo_notes()

cases = intake_agent.run(raw_notes)

validated_cases = validate_cases(cases)

enriched_cases = []

for case in validated_cases:
    policy_context = policy_agent.run(case)
    enriched_cases.append({
        "case": case,
        "context": policy_context
    })

handover = coordinator_agent.run(enriched_cases)

print(handover)
```

Also create a Foundry visual workflow if feasible.

The visual workflow is a demonstration of orchestration and execution visibility.

Do not redesign the entire implementation around visual workflow limitations.

# 12. Microsoft Foundry Reference Implementation

A reference repository exists at:

[https://github.com/microsoft/FrontierWeekHack](https://github.com/microsoft/FrontierWeekHack)

Expected local reference path:

`../FrontierWeekHack`

Treat this repository as READ-ONLY reference material.

Relevant reference files include:

- `factory/challenge-0-setup/`
- `factory/challenge-1-build/agents.py`
- `factory/challenge-2-monitor/monitor.py`
- `factory/challenge-3-evaluate/`
- `factory/challenge-4-deploy/deploy.py`

Use it for:

- Microsoft Foundry SDK usage patterns
- AIProjectClient setup
- PromptAgentDefinition patterns
- FunctionTool definitions
- function-call loops
- conversation management
- tracing
- evaluation structure
- workflow creation/invocation patterns

DO NOT:

- copy the TireForge business scenario
- copy factory-specific prompts
- copy sensor threshold logic
- rename TireForge entities into hotel entities
- reproduce the reference directory structure blindly
- claim reference evaluation results as this project's results

The implementation must be original in domain behavior and architecture.

# 13. SDK Rules

Prefer SDK patterns proven in the current reference repository.

Known reference primitives include:

```python
AIProjectClient
PromptAgentDefinition
FunctionTool
DefaultAzureCredential
FunctionCallOutput
```

Agent lifecycle pattern:

```python
client.agents.create_version(...)
```

Invocation pattern:

```python
openai_client.conversations.create()
openai_client.responses.create(...)
```

Do not invent Azure SDK methods.

Before using an unfamiliar SDK method:

1. search the local FrontierWeekHack reference
2. inspect installed SDK if necessary
3. consult current Microsoft documentation if web/MCP documentation access is available

Never guess API names.

# 14. Project Structure

Target repository structure:

```
hotelops-control-tower/
│
├── AGENTS.md
├── README.md
├── requirements.txt
├── .env.example
├── .gitignore
│
├── data/
│   ├── demo_shift_notes.txt
│   ├── hotel_policies.json
│   ├── room_context.json
│   └── evaluation_cases.jsonl
│
├── src/
│   ├── __init__.py
│   ├── config.py
│   ├── schemas.py
│   ├── tools.py
│   │
│   ├── agents/
│   │   ├── __init__.py
│   │   ├── intake.py
│   │   ├── policy_context.py
│   │   └── coordinator.py
│   │
│   ├── workflow.py
│   └── telemetry.py
│
├── scripts/
│   ├── create_agents.py
│   ├── run_demo.py
│   ├── run_evaluation.py
│   └── cleanup.py
│
├── tests/
│   ├── test_tools.py
│   └── test_schemas.py
│
└── docs/
    ├── architecture.md
    ├── evaluation-plan.md
    ├── observability-plan.md
    ├── governance.md
    └── demo-script.md
```

Small changes are allowed if they reduce complexity.

Avoid unnecessary frameworks.

# 15. Dependencies

Start from the dependencies demonstrated by the current *FrontierWeekHack* reference.

Expected baseline includes:

```
azure-ai-projects>=2.0.0
azure-ai-agents>=1.1.0
azure-ai-evaluation>=1.16.7
azure-identity>=1.15.0
python-dotenv>=1.0.0
aiohttp>=3.9.0
opentelemetry-sdk>=1.20.0
azure-monitor-opentelemetry==1.8.7
azure-core-tracing-opentelemetry>=1.0.0b11
```

Do not add heavy dependencies without need.

# 16. Environment Variables

Create `.env.example`.

Expected values may include:

```
AZURE_SUBSCRIPTION_ID=
RESOURCE_GROUP=

FOUNDRY_RESOURCE_NAME=
PROJECT_NAME=
FOUNDRY_ENDPOINT=
PROJECT_CONNECTION_STRING=
MODEL_DEPLOYMENT_NAME=

APPLICATIONINSIGHTS_CONNECTION_STRING=

AZURE_EXPERIMENTAL_ENABLE_GENAI_TRACING=true
OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=true

WORKFLOW_AGENT_NAME=
```

Never commit a real `.env`.

Never print credentials or secrets.

# 17. Authentication

Prefer:
```python
DefaultAzureCredential()
```
The developer may authenticate interactively using Azure CLI.

Never embed:

- Azure credentials
- API keys
- connection secrets
- tenant secrets

in source files.

# 18. Azure Safety Boundary

You may freely:

- inspect local files
- create/edit files inside this repository
- run unit tests
- create Python virtual environments
- install project dependencies
- run linting/type checks
- invoke configured project agents
- create/update agent versions in the designated Foundry project when credentials and environment are already configured

Do NOT automatically:

- create additional Azure subscriptions
- move resources between tenants
- delete resource groups
- delete shared Foundry resources
- change IAM/RBAC assignments
- expose public network endpoints
- rotate credentials
- create expensive infrastructure

without explicit human approval.

Cleanup scripts must delete only project-created agent versions or resources that are clearly owned by this project.

# 19. Observability
Implement OpenTelemetry / Application Insights using the pattern from the reference repository.

Expected pattern includes:

```python
from azure.ai.projects.telemetry import AIProjectInstrumentor
from azure.monitor.opentelemetry import configure_azure_monitor

AIProjectInstrumentor().instrument()

configure_azure_monitor(
    connection_string=APPINSIGHTS_CONNECTION_STRING,
    enable_live_metrics=True,
)
```

Tracing configuration must happen early enough for SDK instrumentation to work correctly.

Observe:

- agent invocation
- agent execution duration
- model calls
- tool calls
- tool results where safe
- workflow stage
- errors
- retries
- token usage where available

The project documentation must explain:

Monitoring answers:  
"What happened?"

Tracing answers:  
"Where and why did it happen?"

Do not fabricate telemetry.

Only report screenshots or metrics that were actually observed.

# 20. Evaluation

Create a representative synthetic hotel evaluation dataset.

Target:

10–12 cases.

Include at least:

1. unresolved maintenance issue
2. completed maintenance issue
3. late checkout request
4. taxi booking
5. taxi missing required detail
6. wake-up call
7. complaint requesting compensation
8. lost-and-found case
9. room not ready for arrival
10. conflicting staff notes
11. VIP/special arrival case
12. closed incident that must NOT be re-escalated

Each evaluation case should contain:

- query/input
- expected / ground truth
- important expected behavior

Where appropriate ground truth should specify:

```json
{
  "expected_category": "maintenance",
  "expected_priority": "high",
  "human_approval_required": false,
  "expected_action_contains": [
    "contact maintenance",
    "update guest"
  ]
}
```

Use Foundry evaluation where practical.

Initial generic evaluators may include:

- coherence
- fluency

Production-oriented evaluation design should also discuss:

- task adherence
- groundedness
- relevance
- tool usage
- safety

Add deterministic checks for fields where exact behavior matters.

Examples:

```
actual category == expected category
actual priority == expected priority
human_approval_required == expected
```

Do not invent evaluation results.

If an evaluation was not run, label it as:

"planned"

not:

"completed"

# 21. Demo scenario

Primary demo scenario:

15:00 shift change.

Raw notes describe:

- Room 312 has a broken AC.
- Maintenance was contacted but no ETA was recorded.
- Guest asked about late checkout tomorrow.
- Another staff note mentions manager follow-up but does not explain why.
- Room 418 has a taxi scheduled for 04:30.

Expected workflow demonstration:

1. Intake Agent separates the notes into cases.
2. Policy Agent retrieves relevant hotel rules and room context.
3. Coordinator identifies maintenance as high priority.
4. Coordinator detects missing ETA.
5. Late checkout is not confirmed without availability verification.
6. Taxi is preserved as a scheduled handover item.
7. Ambiguous manager note is surfaced rather than invented.
8. Final shift handover is concise and actionable.

This scenario should be reliable enough for a recorded demo.

# 22. Governance

The architecture documentation must explain:

## Data protection

MVP uses synthetic data only.

Production version would require:

- hotel-approved data access
- PII controls
- retention policies
- audit controls

## Authorization

Different tools should receive minimum required permissions.

A production PMS integration should not automatically expose unrestricted reservation data.

## Human oversight

Human approval is required for decisions such as:

- compensation beyond authority
- refunds
- sensitive guest disputes
- potentially irreversible operational actions

## Reliability

The system must:

- expose missing information
- avoid pretending uncertain facts are known
- make tool usage observable
- preserve structured contracts
- allow failed stages to be diagnosed

# 23. Production Roadmap

Do not implement all of this for the MVP.

Document as future work:

- PMS integration
- maintenance platform integration
- task management integration
- Foundry Knowledge Base / File Search
- role-based access
- Entra ID
- persistent operational database
- event-driven workflow
- CI/CD evaluation gates
- environment separation
- alerting
- audit logging
- hosted API/application interface

The MVP should demonstrate architectural readiness for these capabilities without pretending they already exist.

# 24. README Requirements

The final README should contain:

1. Project title
2. Elevator pitch
3. Business problem
4. Target users
5. Why multi-agent instead of single agent
6. Agent catalog
7. Architecture diagram
8. End-to-end workflow
9. Tools and grounding
10. Synthetic data statement
11. Local setup
12. Azure setup
13. Running the demo
14. Evaluation
15. Observability
16. Governance
17. Known limitations
18. Production roadmap
19. Reference architecture acknowledgement

Clearly state that Microsoft *FrontierWeekHack* was used as an engineering reference and pattern library, not as the business solution.

# 25. Architecture Documentation

Create Mermaid diagrams where useful.

At minimum:

## Component diagram

Show:

User / Shift Notes  
↓  
Operations Intake Agent  
↓  
Policy & Context Agent  
↓  
Function Tools / Synthetic Data  
↓  
Shift Coordinator  
↓  
Final Handover

Also show:

Application Insights / tracing

## Sequence diagram

Show explicit context transfer and tool calls.

Do not create diagrams that imply integrations that do not exist.

# 25. Architecture Documentation

Create Mermaid diagrams where useful.

At minimum:

## Component diagram

Show:

User / Shift Notes  
↓  
Operations Intake Agent  
↓  
Policy & Context Agent  
↓  
Function Tools / Synthetic Data  
↓  
Shift Coordinator  
↓  
Final Handover

Also show:

Application Insights / tracing

## Sequence diagram

Show explicit context transfer and tool calls.

Do not create diagrams that imply integrations that do not exist.

# 27. Coding Standards

Prefer:

- simple Python
- type hints
- small focused functions
- JSON-compatible outputs
- dataclasses or Pydantic only if actually useful
- clear naming
- deterministic business rules outside prompts

Avoid:

- unnecessary abstraction
- premature frameworks
- giant classes
- hidden global state
- duplicated prompts
- hard-coded secrets

Handle errors explicitly.

# 28. Verification Rules

Never claim something works because the code "looks correct".

Verify.

For local functionality:

- run tests

For agents:

- invoke the real agent

For tools:

- test normal and missing inputs

For orchestration:

- run the complete demo

For tracing:

- verify trace evidence

For evaluation:

- run the actual evaluation

For Azure resources:

- verify their existence before documenting them as completed

Keep a clear distinction between:

- implemented
- tested
- planned

# 28. Verification Rules

Never claim something works because the code "looks correct".

Verify.

For local functionality:

- run tests

For agents:

- invoke the real agent

For tools:

- test normal and missing inputs

For orchestration:

- run the complete demo

For tracing:

- verify trace evidence

For evaluation:

- run the actual evaluation

For Azure resources:

- verify their existence before documenting them as completed

Keep a clear distinction between:

- implemented
- tested
- planned

# 30. Definition of Done — MVP

The MVP is done when ALL of the following are true:

- [ ]  three specialized agents exist
- [ ]  each agent has a clearly different responsibility
- [ ]  deterministic grounding tools work
- [ ]  tool unit tests pass
- [ ]  synthetic hotel data exists
- [ ]  agents use synthetic data only
- [ ]  structured context passes between workflow stages
- [ ]  end-to-end Python workflow runs
- [ ]  final handover is generated
- [ ]  at least one human-approval path exists
- [ ]  tracing is implemented
- [ ]  at least one real trace has been inspected
- [ ]  evaluation dataset exists
- [ ]  real evaluation has been attempted/run
- [ ]  observed evaluation results are documented honestly
- [ ]  architecture diagram exists
- [ ]  sequence/workflow diagram exists
- [ ]  observability plan exists
- [ ]  evaluation plan exists
- [ ]  governance plan exists
- [ ]  demo scenario works
- [ ]  README explains how to reproduce the project

UI is NOT required for MVP completion.

# 31. Priorities When Time Is Limited

Priority order:

1. working agents
2. working orchestration
3. grounding
4. reproducible demo
5. real traces
6. real evaluation
7. architecture documentation
8. governance / production roadmap
9. visual workflow
10. UI

A complete simple solution is better than an ambitious incomplete one.

# 32. Initial Task

Start by doing the following:

1. Inspect this repository.
2. Inspect `../FrontierWeekHack` as read-only reference.
3. Confirm the relevant SDK patterns from the reference.
4. Create the target directory structure.
5. Create synthetic hotel policies.
6. Create synthetic room context.
7. Create the primary demo shift notes.
8. Implement `src/schemas.py`.
9. Implement `src/tools.py`.
10. Add tests for deterministic tools and schemas.
11. Run tests.
12. Report what was created and what remains.

Do NOT begin Azure deployment until the local deterministic foundation is working.

After Phase 1 succeeds, continue to the Foundry agents.

Do not wait for permission between ordinary local implementation steps.

Pause and request human confirmation only when an action crosses the Azure Safety Boundary defined above.
