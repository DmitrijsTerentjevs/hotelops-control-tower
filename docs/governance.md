# Governance

## Data protection — Implemented

Every file in `data/` is synthetic — fictional room numbers, tickets, policies, and scenarios. No
real guest names, booking IDs, phone numbers, payment details, or copied internal hotel documents
exist anywhere in this repository, which is what makes it safe to make public. `.env` (real Azure
connection strings) is gitignored and was never committed; `.env.example` documents its shape with
no real values. `AGENTS.md`, `CLAUDE.md`, `final-sprint.md`, and
`agentathon-rules-and-requirements.md` — the internal development-agent instructions and assignment
brief — are also gitignored, since they're local working documents, not part of the public solution.

**Roadmap**: hotel-approved data access agreements, PII handling for real guest data, retention
policies for real handover records, audit controls on who read/edited a handover — none of this is
built because there is no real guest data to protect yet.

## No autonomous compensation promises / manager approval for sensitive actions — Implemented, Verified

The Shift Coordinator Agent's system prompt requires `human_approval_required: true` for
compensation, refunds, and other sensitive guest-facing commitments, and never lets it promise an
outcome — only escalate. **Verified live**: `EVAL-07` (a compensation complaint) required
`human_approval_required: true` and an escalation to the duty manager in every observed evaluation
run (`data/evaluation_results.json`); the current demo scenario's Room 210 compensation case
(`OPS-006`) does the same in the freshly captured 2026-09-24 transcript (see
`docs/demo-script.md`) — "Escalate the compensation request for Room 210 to the duty manager for
decision; do not promise compensation to the guest."

The Coordinator is also explicitly instructed never to state or imply that a manager approved,
confirmed, or resolved anything unless that appears in the input/context — verified by `EVAL-10`
(conflicting staff notes) and the demo's own contradictory-notes cases (Room 118, Room 501), both
surfaced as unresolved rather than assumed resolved in every observed run.

**Roadmap**: nothing in this MVP actually *captures* a human's approval and feeds it back into the
system — `human_approval_required` is a flag surfaced to a human reader of the handover text, not a
gate the system itself enforces before further action. There's also no UI for that human to act
through (not required for MVP completion).

## Deterministic validation / structured schemas / fail visibly — Implemented, Verified

`src/schemas.py`'s `validate_cases` and per-dataclass `from_dict` reject malformed data at every
stage boundary. `src/workflow.py` turns any such rejection into a `WorkflowError` naming the
specific stage and (where applicable) case ID, rather than passing bad data downstream — and also
now rejects duplicate case IDs from Intake and duplicate/missing/unknown case IDs from the
Coordinator's output. Exercised directly by `tests/test_workflow.py` and
`tests/test_handover_regressions.py`'s fault-injection tests (intake exception, invalid schema,
case-ID mismatch/duplication, missing coordinator output, a later case's failure not losing an
earlier case's already-completed policy enrichment). 52 tests pass as of 2026-09-24.

Beyond validation: the Policy & Context Agent's cross-check rule (case-stated facts vs.
tool-retrieved facts) is itself a reliability mechanism — a genuine factual disagreement (e.g. the
case says a guest arrives "today," the room-context tool says a different date) is surfaced as
`missing_information`, never silently resolved one way. This is directly grounded in real,
observed tool output, not narrated from memory — verified in the 2026-09-24 demo transcript (Room
118, Room 501 both show this).

## Least-privilege / managed identity as production direction — Implemented (as far as an MVP goes)

The two deterministic tools are read-only and scoped to exactly the two synthetic JSON files in
`data/` — they cannot write, and cannot reach any other system. `DefaultAzureCredential()` is used
throughout (`src/agents/base.py`, and the operator's own `az login` for `scripts/deploy_infra.sh`)
— no API keys embedded in source, and the Foundry account's `disableLocalAuth` was left at its
provisioned default rather than forced open, i.e. Entra ID auth is the primary path, not an
afterthought.

**Roadmap**: no RBAC on who can trigger `scripts/run_demo.py` in a real deployment, no Entra
ID-backed *user* identity flowing through to the agents (this is a single-operator CLI tool, not a
multi-user service), no distinction between a front-desk agent's and a duty manager's system-level
permissions (currently just a string in `CoordinatedAction.owner`). A real PMS integration would
need per-tool scoping narrower than "all reservation data," the same principle already followed for
the two existing tools, just not yet exercised against a larger real data source.

## No committed secrets — Verified

`.env` is gitignored and was never committed (checked via `git log` across this repository's
history — no commit touches `.env`). `.env.example` documents the required shape with empty values.
`.foundry_agents.json` (tracks agent versions for cleanup) is also gitignored, since it names
real, live resource identifiers.

## Human oversight — Implemented, Verified

Covered above under compensation/approval; the single most load-bearing guarantee in this system.
Also worth noting directly: this is explicitly a **decision-support and handover tool**, not an
autonomous actor — nothing in this system books, cancels, refunds, or contacts a guest on its own.
Every output is a recommendation surfaced to a human (the incoming shift, the duty manager), never
an executed action.

## Versioned agents / regression evaluation after changes — Implemented, Verified

Every `agent.create()` call versions the Foundry agent (`client.agents.create_version`) rather than
mutating one in place — `operations-intake-agent` is at version 5, `policy-context-agent` at version
3, `shift-coordinator-agent` at version 4 as of 2026-09-24 (`.foundry_agents.json`), reflecting the
real prompt-iteration history documented in this project's working notes. The evaluation dataset
(`data/evaluation_cases.jsonl`) was used as an actual regression check during that iteration, not
just written once and forgotten — every prompt change was followed by a rerun of
`scripts/run_evaluation.py` before being treated as done. Concretely: the `reference_time` mechanism
(added to remove a documented source of run-to-run non-determinism in the Coordinator's escalation
decisions) was itself driven by exactly this kind of evaluation-then-fix cycle.

**Roadmap**: nothing runs the evaluation suite automatically on a change (no CI/CD); versioning is
manual (`scripts/create_agents.py` must be rerun to pick up a prompt edit — see the note in
`CLAUDE.md` about the manifest going stale if `run_demo.py`/`run_evaluation.py` version an agent
without that script's knowledge).

## Reliability, beyond the above — Implemented, Verified

- Uncertain facts are not presented as known: `lookup_policy`/`get_room_context` return
  `found: false` for anything not on file rather than fabricating a value (`tests/test_tools.py`).
- Tool usage is observable: every tool call and agent invocation is a named span in Application
  Insights, confirmed by live query (`docs/observability-plan.md`).
- A transient infrastructure failure (an `AzureCliCredential` hiccup during this documentation
  pass) was caught, diagnosed from real trace/exception data, and did not corrupt or silently
  half-complete a handover — `run_shift_handover` raised a clear `WorkflowError` instead.

## Production Roadmap

Explicitly out of scope for this MVP — listed as future work, not implied anywhere else in this
repository as already existing:

- **PMS integration** — real reservation/guest data, replacing the synthetic `room_context.json`.
- **Maintenance/task system integration** — real ticket creation/status instead of a static JSON
  lookup.
- **Managed enterprise knowledge** — grounding `lookup_policy` in real hotel SOP documents via
  Foundry Knowledge Base / File Search instead of a hand-authored JSON file.
- **CI/CD** — automatic test + evaluation runs on every change; `scripts/run_evaluation.py` already
  exits non-zero on a deterministic failure, suitable as a gate, just not wired to run automatically.
- **Managed identity / RBAC hardening** — see above.
- **Alerts / quality monitoring** — Application Insights supports this natively over the data
  already being collected; not configured.
- **Trace-derived evaluation datasets** — using real production traces (once there are any) to seed
  or expand the evaluation dataset, rather than hand-authored scenarios only.
- **Production deployment** — this is a CLI (`scripts/run_demo.py`) run by an operator today, not a
  hosted service; no environment separation (one Foundry project, `hotelops-project`), no persistent
  operational database (cases/handovers are computed fresh per run), no event-driven trigger (a new
  note doesn't automatically start a run).

Do not describe any of the above as implemented elsewhere in this repository.
