# HotelOps Control Tower — Submission Report

Microsoft Agent-a-Thon — Level 3 Architect Track

**Dmitrijs Terentjevs** · 24 September 2026 · github.com/Procyonntta/hotelops-control-tower

*Every substantive claim below is labeled **Implemented**, **Verified**, **Experimental**, or
**Roadmap**. The system is a production-oriented MVP / architecture demonstration, not a deployed
hotel production system.*

---

## 1. Executive Summary

HotelOps Control Tower is a three-agent Microsoft Foundry solution that converts messy, free-text
hotel front-desk shift notes into a structured, policy-grounded, prioritized shift handover. It
demonstrates specialized agents with distinct responsibilities, deterministic tool grounding,
structured inter-agent contracts, end-to-end tracing, both a working programmatic evaluation
pipeline and an honestly-documented failed evaluation experiment, and an explicit human-oversight
gate for sensitive decisions. The system is **Implemented and Verified** against a live Microsoft
Foundry project — not a design-only proposal.

## 2. Business Problem

Hotel front-office teams work with fragmented operational information across shift changes:
maintenance issues, late checkout requests, taxi arrangements, wake-up calls, complaints, lost and
found, unresolved incidents, and notes left by previous staff. Information gets duplicated,
contradicted, or dropped between shifts, creating real operational risk: a maintenance issue nobody
follows up on, a taxi the next shift doesn't know about, compensation promised without manager
approval, a closed incident mistakenly reopened, or two staff notes that quietly contradict each
other with neither being checked.

## 3. Intended Users

- **Primary**: front-desk receptionist / front-office agent, at shift change — the person who reads
  the handover and acts on it.
- **Secondary**: shift leader, duty manager, front-office manager — the people escalated to for
  anything flagged `human_approval_required`.

This is explicitly a **decision-support and handover tool**, not an autonomous actor. Nothing in
this system books, cancels, refunds, or contacts a guest on its own; every output is a
recommendation surfaced to a human.

## 4. Solution Overview

Raw shift notes (optionally carrying an explicit `Recorded at: <timestamp> hotel local time.`
header) pass through three Foundry agents in a fixed sequence — Operations Intake, Policy &
Context, Shift Coordinator — orchestrated by application-side Python
(`src/workflow.py::run_shift_handover`), producing a final, deterministically-rendered handover
text bucketed by priority, human-approval requirement, and resolution status. **Status:
Implemented, Verified** by repeated live runs against a provisioned Foundry project (resource group
`hotelops-control-tower-rg-e56ecd22`, `gpt-5.4` model deployment).

## 5. Multi-Agent Architecture

Three single-responsibility agents were chosen deliberately over one larger agent, because the
three stages have genuinely different grounding rules that a single agent would blur:

- **Operations Intake** must *not* consult tools — its job is faithful extraction, and giving it
  tools would invite "filling in" facts instead of flagging them missing.
- **Policy & Context** *must* consult tools and must never rely on model memory for policy or room
  state, and must actively reconcile case-stated facts against tool-retrieved facts.
- **Shift Coordinator** uses neither raw text nor tools — only the prior two agents' validated
  structured output — so its priority/approval decisions are auditable against exactly what was
  extracted and grounded.

This produces two concrete, **Verified** benefits, not just a theoretical one: every real defect
found during evaluation calibration was traceable to one specific agent's prompt (see §12), and the
human-oversight decision (`human_approval_required`) is made once, by one agent, after grounding is
already fixed — not interleaved with extraction or tool calls. Full diagrams (component,
function-call sequence, observability/evaluation lifecycle) are in `docs/architecture.md`.

## 6. Agent Responsibilities

| Agent | Input | Output | Tools | Key boundary |
|---|---|---|---|---|
| Operations Intake (`operations-intake-agent`) | Raw free text | `OperationalCase[]` | None | Never invents a room/time; a contradiction between notes is one merged case, not two |
| Policy & Context (`policy-context-agent`) | One `OperationalCase` | `PolicyContext` | `lookup_policy`, `get_room_context` | Never silently picks a source when case text and tool data disagree — flags it |
| Shift Coordinator (`shift-coordinator-agent`) | All enriched cases together | `CoordinatedAction[]` | None | `human_approval_required: true` mandatory for compensation/refunds; never claims unrecorded approval |

Full input/output shapes, boundaries, and observed failure modes for each agent are documented in
`docs/architecture.md`'s agent catalog. **Status: Implemented, Verified.**

## 7. Tools and Grounding

Two deterministic, read-only function tools (`src/tools.py`), independent of any LLM framework,
unit tested against normal and missing/malformed inputs:

- `lookup_policy(policy_topic)` — reads `data/hotel_policies.json`.
- `get_room_context(room_number)` — reads `data/room_context.json`.

Both return `found: false` rather than fabricate a value for anything not on file. **Status:
Implemented, Verified** (`tests/test_tools.py`). Grounding is deliberately MVP-scoped to these two
tools and synthetic structured data — no vector database or knowledge base (Foundry Knowledge
Base/File Search over real SOP documents is **Roadmap**, not a blocker).

## 8. End-to-End Workflow

```
raw shift notes (+ optional reference_time)
    → Operations Intake Agent   → OperationalCase[] (schema-validated; fails visibly if malformed)
    → Policy & Context Agent    → PolicyContext per case (tool-grounded, cross-checked)
    → Shift Coordinator Agent   → CoordinatedAction per case
    → render_handover() (deterministic Python) → final shift handover text
```

**Status: Implemented, Verified.** `src/workflow.py` also rejects duplicate case IDs and
duplicate/unknown/missing action IDs before rendering, and (opt-in) snapshots each stage's output to
disk for debugging. A separate **development-only** adapter, `scripts/agent_server.py`, exposes the
same three agents through a Microsoft Agent Framework/`agentdev` HTTP server for Foundry Toolkit's
Agent Inspector — **this is not the production architecture**. Verified: the local server starts and
Inspector successfully discovers the three-node workflow graph. Execution through Inspector does
not currently work (`POST /responses` and the Invocations Protocol both return HTTP 404) —
documented as a development-tooling limitation, not pursued as a priority fix. **Status:
Experimental / partially verified (discovery only).**

## 9. Observability Strategy

OpenTelemetry via `AIProjectInstrumentor` + `azure-monitor-opentelemetry`, exported to Application
Insights (`hotelops-insights-e56ecd22`). **Status: Implemented, Verified** by direct KQL query
against the Application Insights backend (not just trusting the exporter's own logs): real
`invoke_agent {agent}` / `chat {model}` / `execute_tool` / agent-versioning spans, real per-agent
latencies, and — genuinely observed during this documentation pass, not staged — a transient
`AzureCliCredential` failure visible in the `exceptions` table, resolved by a plain retry. This is
corroborated by real Foundry portal screenshots, captured 2026-09-23:

![Trace graph view for one shift-coordinator-agent invocation — 3 spans, 1 chat call, 9.4s, 3.7k tokens, Success](screenshots/foundry-trace-shift-coordinator-agent.png)

*Figure 1 — Foundry portal trace graph, `shift-coordinator-agent`.*

![Trace graph view for one policy-context-agent invocation — 3 spans, 1 chat call, 3.74s, 1.2k tokens, Success](screenshots/foundry-trace-policy-context-agent.png)

*Figure 2 — Foundry portal trace graph, `policy-context-agent`.*

![Foundry portal Traces list for policy-context-agent v3, showing real per-call duration, token counts, and estimated cost](screenshots/foundry-traces-list-policy-context-agent.png)

*Figure 3 — Foundry portal Traces list, `policy-context-agent` v3 — real per-call duration, token
counts, and estimated cost (e.g. 2.12s / 1,060 in / 107 out / €0.004). The Evaluation column is
empty for every row, consistent with the §10 Foundry-native evaluation experiment's failure to
produce scored results.*

Full numbers, a known tool-call-span-granularity limitation, and how traces were used to diagnose
the §10 Foundry-native evaluation failure are in `docs/observability-plan.md`. Dashboards, alerting,
and structured-log export to the same instance are **Roadmap**.

## 10. Evaluation Strategy and Results

Two evaluation paths were pursued.

**Path 1 — Programmatic application-side evaluation. Status: Implemented, Verified.** 12 cases
(`data/evaluation_cases.jsonl`), one per required scenario type, each run through the real, live
three-agent pipeline (not mocked), checked deterministically (category, priority, human-approval,
next-action keywords) and scored by Foundry's real `CoherenceEvaluator`/`FluencyEvaluator`
(LLM-as-judge). **Latest verified result: 12/12 deterministic checks passed, coherence 4.50/5,
fluency 4.00/5** (`data/evaluation_results.json` — not altered from the actual run output). This
number is not perfectly stable run-to-run (10-12/12 observed across repeated calibration runs);
`docs/evaluation-plan.md` documents why, including specific cases where an apparent failure turned
out to be an over-strict test assertion rather than an agent defect.

**Path 2 — Foundry-native automatic evaluation. Status: Experimental — did not succeed.** Run
against `policy-context-agent` directly via Foundry's own evaluation surface, using
`data/foundry_evaluation_cases.jsonl`. **Observed result: 12 total, 0 passed, 0 failed, 12 errored**
— "Response string cannot be empty." Trace inspection (§9) showed the evaluated turn reached a
tool-call stage without exposing a final assistant text response to the response-based evaluators.
This is documented as an observation and experiment limitation, **not** asserted as a documented
Microsoft platform limitation — that would require official Microsoft confirmation, which was not
sought for this specific claim. A second, independent issue was also found in the same dataset: its
`ground_truth` text describes Shift Coordinator responsibilities even though the evaluated target
was the Policy & Context agent alone — a dataset/target mismatch, kept transparent rather than
corrected retroactively to look like a clean result.

Production-oriented evaluators (`TaskAdherenceEvaluator`, `GroundednessEvaluator`,
`RelevanceEvaluator`, `ToolCallAccuracyEvaluator` — all present in the installed
`azure-ai-evaluation` SDK) are **Roadmap**, not wired up; `docs/evaluation-plan.md` sketches how
each would apply here.

## 11. Governance and Reliability

**Status: Implemented, Verified** for what's claimed below (full detail in `docs/governance.md`):

- **Synthetic data only** — no real guest/PII data anywhere in the repository.
- **No autonomous compensation promises** — `human_approval_required: true` mandatory for
  compensation/refunds, verified live on the evaluation suite's compensation case and the demo's own
  compensation case every observed run.
- **Deterministic validation, structured schemas, fail-visibly on malformed handoffs** — every
  stage's output is schema-validated; a `WorkflowError` names the failing stage/case rather than
  passing bad data downstream; duplicate/unknown case and action IDs are rejected.
- **Least-privilege tools, managed-identity auth** — the two tools are read-only and narrowly
  scoped; `DefaultAzureCredential()` throughout, no embedded secrets, no committed `.env`.
- **Versioned agents, regression evaluation after changes** — every prompt change creates a new
  Foundry agent version (`operations-intake-agent` v5, `policy-context-agent` v3,
  `shift-coordinator-agent` v4 as of this writing) and was followed by an evaluation-suite rerun
  before being treated as done, including the `reference_time` fix that removed a documented source
  of run-to-run non-determinism.

RBAC/Entra ID user identity, a persisted human-approval-capture loop, and an audit log are
**Roadmap** — see §13.

## 12. Known Limitations and Engineering Findings

- **Run-to-run variance on judgment calls.** Several priority/category decisions are genuine
  judgment calls with more than one defensible answer; the evaluation dataset now encodes acceptable
  ranges rather than one exact value. This system's output is not byte-for-byte reproducible between
  runs by design of the underlying model, not by a bug.
- **The `reference_time` mechanism exists because of a real finding.** Without an explicit reference
  time, the Coordinator could not reliably tell whether a time-sensitive case had crossed a policy
  threshold — genuinely non-deterministic across runs until fixed. This is documented as an example
  of evaluation-driven engineering, not glossed over as if it were always correct.
- **Foundry-native automatic evaluation experiment did not succeed** for this agent shape, in this
  configuration — §10, kept as transparent evidence, not hidden.
- **Agent Inspector execution (not discovery) currently fails** with HTTP 404 — §8, a
  development-tooling limitation, explicitly not pursued as a priority fix per this project's own
  working constraints (protecting the working MVP over polishing developer tooling).
- **Tool-call span granularity** — individual tool calls aren't separately named in traces, batched
  under one span by the Responses API itself.
- **`DefaultAzureCredential`'s CLI fallback can transiently fail** in the specific WSL/Windows-interop
  environment this was developed in — observed once, resolved by a plain retry, not a code defect.
- **No persistent storage, no UI, single Foundry project/no environment separation, no adversarial
  or load testing** — all explicitly acknowledged, none implied as done.

## 13. Production Roadmap

Explicitly out of scope for this MVP: PMS integration; maintenance/task-system integration; managed
enterprise knowledge (Foundry Knowledge Base/File Search over real SOP documents); CI/CD (automatic
test + evaluation gating); managed identity/RBAC hardening beyond what's already in place; alerting
and quality monitoring dashboards; trace-derived evaluation datasets; and production deployment
itself (a hosted service with persistent storage and event-driven triggers, rather than an
operator-run CLI). None of this is described as implemented anywhere else in this repository.

## 14. Conclusion

HotelOps Control Tower demonstrates the full lifecycle asked for by this track: specialized agents
with bounded, verifiable responsibilities; deterministic tool grounding with explicit
found/not-found semantics; structured, schema-validated contracts between stages; real tracing
queried and used to diagnose a real failure; a working evaluation pipeline with an honestly-reported,
not-perfectly-stable result; a second evaluation path that was tried and did not work, documented as
engineering evidence rather than hidden; and an explicit, verified human-oversight gate for
sensitive decisions. It is a production-oriented architecture demonstration — the roadmap in §13 is
what stands between this and an actual production deployment, and is presented as such rather than
implied to already exist.
