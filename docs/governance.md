# Governance

## Data protection

**Implemented**: every file in `data/` is synthetic — fictional room numbers, tickets, policies,
and scenarios (`AGENTS.md` §7). No real guest names, booking IDs, phone numbers, payment details,
or copied internal hotel documents exist anywhere in this repository, which is what makes it safe
to make public. `.env` (the file holding real Azure connection strings) is gitignored and was never
committed; `.env.example` documents its shape with no real values.

**Not applicable yet, but would be required for production**: hotel-approved data access
agreements, PII handling for real guest data (none exists here), retention policies for handover
records, audit controls on who read/edited a handover. None of this is built because there is no
real guest data to protect yet — documented here as a gap, not silently assumed away.

## Authorization

**Implemented**: the two deterministic tools (`lookup_policy`, `get_room_context`) are read-only
and scoped to exactly the two synthetic JSON files in `data/` — they cannot write, cannot reach any
other system, and return `found: false` rather than an error or a guess for anything outside their
data. Azure-side, `DefaultAzureCredential()` is used throughout (`src/agents/base.py`,
`scripts/deploy_infra.sh`'s use of `az` under the operator's own login) — no API keys are embedded
in source, and the Foundry account's `disableLocalAuth` was left at its provisioned default rather
than forced open.

**Not implemented**: no role-based access control on who can trigger `scripts/run_demo.py` in a
real deployment, no Entra ID-backed user identity flowing through to the agents (this is a
single-operator CLI tool today, not a multi-user service), no distinction between a front-desk
agent's and a duty manager's permissions within the system itself (that distinction is currently
just a string in `CoordinatedAction.owner`, not an enforced access boundary). A real PMS
integration would need to expose a narrower read scope than "all reservation data" per tool, the
same way `lookup_policy`/`get_room_context` are scoped narrowly today — that's a design principle
already followed here, just not yet exercised against a real, larger data source.

## Human oversight

**Implemented and the single most load-bearing guarantee in this system**: the Shift Coordinator
Agent sets `human_approval_required: true` for compensation, refunds, and other sensitive
guest-facing commitments (`src/agents/coordinator.py`'s system prompt), and `render_handover`
buckets every such case under a dedicated **HUMAN APPROVAL** section regardless of its priority
value — so a human can't miss it by skimming past a "medium priority" label. This was verified
live: `EVAL-07` (a compensation complaint) required `human_approval_required: true` and an
escalation to the duty manager in every observed run (`data/evaluation_results.json`).

The Coordinator is also explicitly instructed never to state or imply that a manager approved,
confirmed, or resolved anything unless that appears in the input/context — verified live by
`EVAL-10` (conflicting staff notes) and the demo scenario's "Anna left a note that manager should
follow up" case, both of which were surfaced as unresolved rather than assumed resolved in every
observed run.

**Not implemented**: there is no workflow step that actually *captures* a human's approval and
feeds it back into the system (e.g. a duty manager clicking "approved" and that fact then appearing
in a later `OperationalCase.dependencies` or `missing_information`) — today, `human_approval_required`
is a flag surfaced to a human reader of the handover text, not a gate the system itself enforces
before further action. There is also no UI in this MVP for that human to act through (explicitly
not required for MVP completion per AGENTS.md §31); a real deployment would need one.

## Reliability

**Implemented**, verified by actually running the system, not by inspection:

- **Missing information is exposed, not hidden.** Every agent surfaces `missing_information`
  explicitly rather than guessing — confirmed across the evaluation dataset (e.g. `EVAL-05`'s
  missing taxi pickup time, `EVAL-01`'s missing maintenance ETA) and the demo run.
- **Uncertain facts are not presented as known.** `lookup_policy`/`get_room_context` return
  `found: false` for anything not on file rather than fabricating a value (`tests/test_tools.py`
  covers this directly); the Policy & Context Agent is instructed to turn a `found: false` result
  into a `missing_information` entry, not a guess.
- **Tool usage is observable.** Every tool call and agent invocation is a named span in Application
  Insights, confirmed by live KQL query (`docs/observability-plan.md`) — not just "should be
  observable in principle."
- **Structured contracts are enforced.** `src/schemas.py`'s `validate_cases` and per-dataclass
  `from_dict` reject malformed data at each stage boundary; `src/workflow.py` turns any such
  rejection into a `WorkflowError` with the specific stage and reason logged, rather than passing
  bad data downstream. Exercised directly by `tests/test_workflow.py`'s fault-injection tests
  (intake exception, invalid schema, case-ID mismatch, missing coordinator output).
- **Failed stages are diagnosable.** A `WorkflowError` names the failing stage and (where
  applicable) the specific `case_id`; combined with the Application Insights spans above, a failure
  in a real run can be traced back to the exact agent call that caused it.

## Production Roadmap

Explicitly out of scope for this MVP (AGENTS.md §23) — listed here as future work, not implied
anywhere else in this repository:

- **PMS integration** — real reservation/guest data, replacing the synthetic `room_context.json`.
  Would need the narrow-scope-per-tool principle above applied to a much larger, sensitive dataset.
- **Maintenance platform integration** — real ticket creation/status instead of a static JSON
  lookup; `maintenance_ticket`/`maintenance_status` in `get_room_context` are placeholders for this.
- **Task management integration** — turning a `CoordinatedAction` into an actual assigned task
  (e.g. in a ticketing system) rather than a line in rendered text.
- **Foundry Knowledge Base / File Search** — grounding `lookup_policy` in real hotel SOP documents
  instead of a hand-authored JSON file, explicitly allowed as a fast-follow per AGENTS.md §9 but not
  required for or blocking the MVP.
- **Role-based access control / Entra ID** — see Authorization above.
- **Persistent operational database** — cases and handovers are computed fresh per run today, not
  stored; no history of past shifts exists beyond `data/evaluation_results.json`'s eval snapshots.
- **Event-driven workflow** — today's orchestration is a synchronous Python call chain
  (`run_shift_handover`), not triggered by e.g. a new-note event.
- **CI/CD evaluation gates** — `scripts/run_evaluation.py` already exits non-zero on any
  deterministic failure (suitable for a gate), but nothing runs it automatically on a PR or a
  schedule yet.
- **Environment separation** — one Foundry project exists (`hotelops-project`); no
  dev/staging/prod split.
- **Alerting** — see `docs/observability-plan.md`.
- **Audit logging** — no persistent, tamper-evident record of who ran what or which handover was
  produced when, beyond Application Insights' own retention.
- **Hosted API/application interface** — this is a CLI (`scripts/run_demo.py`) today, not a service
  other systems could call.
