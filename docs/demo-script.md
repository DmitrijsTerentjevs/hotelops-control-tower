# Demo Script

Target: ~3-5 minutes recorded. Suggested flow below follows the structure this project's
submission brief asks for. Do **not** make the Agent Inspector 404 issue the focus of the demo — if
shown at all, show it only as successful local workflow discovery/visualization, not as working
execution.

## 1. The problem (30s)

Hotel front-desk shift handovers are messy free text — maintenance issues, guest requests, taxis,
complaints, all jumbled together, often with no explicit next action, sometimes contradicting each
other. Information gets lost or misread across a shift change; that's real operational risk (a
missed maintenance escalation, a promise of compensation nobody approved, a closed incident
mistakenly reopened).

## 2. The architecture — three agents (30-45s)

Show `docs/architecture.md`'s Diagram 1, or just say it: raw shift notes go to an **Operations
Intake Agent** (splits them into normalized cases), then a **Policy & Context Agent** (grounds each
case in real policy and room-state lookups, one case at a time), then a **Shift Coordinator Agent**
(decides priority, ownership, and whether a human has to approve it). Each agent has one job; the
handoffs between them are validated JSON, not free text. Mention: this is **application-side Python
orchestration** — `scripts/agent_server.py` exists separately as a development-tooling adapter for
Foundry's Agent Inspector, not the production path.

## 3. Run it (live)

```bash
cd hotelops-control-tower
./.venv/bin/python scripts/run_demo.py
```

Talk through it while it runs (~90 seconds, real sequential Foundry calls, one case at a time
through Intake, then Policy & Context, then all cases together through the Coordinator): raw notes
go in, four→eight cases come out of Intake, each gets grounded against `data/hotel_policies.json`
and `data/room_context.json`, then all of them get prioritized together.

## 4. Show the final structured handover

`data/demo_shift_notes.txt` (verbatim, current version — 8 events, explicit `Recorded at:` header):

> Room 210: Heating is not working... Maintenance was called today at 16:40. At 18:00 the issue
> remains unresolved... Room 340: The plumbing leak was repaired today at 17:10... Room 418: late
> checkout until 14:00... Room 101: taxi confirmed for 06:15... Room 312: taxi requested, pickup
> time and passenger count missing... Room 210: guest also requesting compensation... Room 118:
> housekeeping says clean, reception says still dirty, guest expected 18:30... Room 501: VIP
> anniversary arrival, champagne setup requested, shift leader not yet notified.

Real output, captured 2026-09-24 (`scripts/run_demo.py`, verified success — a transient
`AzureCliCredential` failure hit on the first attempt that same session and a plain retry
succeeded immediately, itself decent live evidence that failures here are surfaced clearly, not
swallowed):

```
HOTEL OPERATIONS — SHIFT HANDOVER

CRITICAL / HIGH PRIORITY

Room 118
Contradictory room status for Room 118: at 17:40 housekeeping reported cleaning was complete and
the room was ready, but at 17:50 reception recorded that the room was still dirty and not ready.
Neither note has been verified. A guest is expected at 18:30 today.
Needs clarification: Actual current room status; Whether additional cleaning is required;
Disputed arrival timing for Room 118: input case says a guest is expected at 18:30 today
(reference date 2026-09-22), but room context lists next_arrival as 2026-09-21. Staff must verify
the correct next arrival details for the room.

Next action:
Escalate immediately to the housekeeping supervisor to verify the actual current status of Room
118 by physical inspection and reconcile the contradictory ready/not-ready notes before the
expected arrival. ...

[Room 501 — VIP arrival, same treatment: flags the champagne-setup status, the shift-leader
notification, AND an arrival-date mismatch against room_context — nothing here was invented,
every gap is named]

HUMAN APPROVAL

Room 210
Heating is not working... issue remains unresolved more than 60 minutes after maintenance was
called, which meets the policy threshold for manager involvement.
Human approval required: True
Next action: Escalate immediately to the duty manager...

Room 210
Guest is requesting compensation because of the heating problem. No compensation has been
promised and no manager decision has been recorded.
Human approval required: True
Next action: Escalate the compensation request for Room 210 to the duty manager for decision;
do not promise compensation to the guest. ...

RESOLVED / CLOSED

Room 340
The plumbing leak was repaired... guest confirmed everything was working... No further
problems have been reported.
Next action: No further action required; keep the resolved record closed.
```//truncated for length — full transcript reproducible any time via `scripts/run_demo.py`

## Talking points, matched to what actually happened

1. **Eight distinct events, correctly separated and never invented** — room numbers, times, and
   passenger/pickup details either came straight from the text or were explicitly flagged missing.
2. **Grounded in real (synthetic) tool data, not memory** — every next_action for a maintenance case
   cites the real ticket and the actual policy threshold from `data/hotel_policies.json`, not a
   guessed number.
3. **Genuine contradictions are surfaced, never silently resolved** — Room 118's housekeeping-vs-
   reception conflict, and a genuine date mismatch between the case text and the room-context tool
   (Room 118 and Room 501 both), are named explicitly rather than the system picking one source.
4. **Compensation is never promised** — human approval required, escalated to the duty manager,
   explicitly told not to promise an outcome.
5. **A resolved case stays resolved** — Room 340's already-fixed plumbing issue lands in its own
   RESOLVED/CLOSED section with a low/informational priority, not re-escalated.
6. **The `reference_time` mechanism** — the note's own `Recorded at: 2026-09-22 18:00` header is
   what let the system correctly determine the AC issue had been open ~80 minutes (over the 60-
   minute policy threshold) without ever consulting the system clock. Worth calling out: earlier
   development notes for this project documented this exact decision as genuinely non-deterministic
   before this mechanism was added — a good concrete example of evaluation-driven engineering.

## 5. Show trace evidence

Briefly show (or describe, if no portal access during recording) Application Insights → Transaction
Search for `hotelops-insights-e56ecd22`: real `invoke_agent {name}` spans, real latencies, and — if
visible — the transient credential exception from this same session, as evidence the tracing
pipeline surfaces real failures, not just happy-path telemetry. Full numbers in
`docs/observability-plan.md`.

## 6. Show actual evaluation results

```bash
./.venv/bin/python scripts/run_evaluation.py   # optional to run live; costs real model calls
```

State the actual verified numbers rather than rerunning if time is tight: **12/12 deterministic
checks passed, coherence 4.50/5, fluency 4.00/5** (`data/evaluation_results.json`). Worth one
sentence on how this was *not* a single lucky run — the dataset went through several rounds of
calibration, and a couple of "failures" along the way turned out to be over-strict test assertions,
not agent bugs, found by actually reading the agent's output instead of trusting a pass/fail count.

## 7. Briefly show the Foundry-native evaluation experiment

One or two sentences, not a deep dive: "We also tried Foundry's own native automatic evaluation
against the Policy & Context agent directly — it errored on all 12 cases with 'response string
cannot be empty,' and trace inspection showed the tool-call stage completed but the evaluator never
saw a final text response. That's documented as an experiment finding, not something we're claiming
as a Microsoft platform limitation — see `docs/evaluation-plan.md` for the honest writeup, including
a separate dataset-alignment issue we found in the same experiment." This shows real
production-readiness investigation, including where it didn't pan out.

## 8. Human approval / governance (20s)

The system never promises compensation, never claims a manager approved something that isn't in the
record, and always requires `human_approval_required: true` for sensitive commitments. This is a
decision-support tool — it hands a human a prioritized, grounded handover; it doesn't act on its own.

## 9. Close with production roadmap (15s)

This is a production-oriented MVP, not a deployed system: no PMS integration, no persistent
database, no CI/CD gate, no RBAC yet — all explicitly documented as roadmap in
`docs/governance.md#production-roadmap`, not glossed over.

## Known variance — read before presenting live

The exact bucket a borderline case lands in can vary slightly run to run (an LLM system, not a fixed
lookup table) — if a rerun differs slightly from the transcript above, that's expected, not a
regression. Two different kinds of assurance are worth distinguishing when presenting: one is
**code-enforced** and genuinely deterministic — `render_handover`'s bucketing logic always puts a
`resolved`/`closed` case in the RESOLVED/CLOSED section, full stop, regardless of what any agent
says. The other is **prompt-instructed**, not code-enforced — the Coordinator is instructed to
always require approval for compensation and always name missing information, and this has held in
every observed run, but it's a model following an instruction, not a hard guarantee the way the
bucketing logic is. Point to both, but don't blur the difference if asked.
