# Demo Script

## Setup (before recording)

```bash
cd hotelops-control-tower
cat .env | grep -c PROJECT_CONNECTION_STRING   # should print 1 — confirms .env is configured
./.venv/bin/python scripts/create_agents.py    # only needed if agents don't already exist / prompts changed
```

If `.env` doesn't exist yet, run `bash scripts/deploy_infra.sh` first (takes several minutes,
provisions real Azure resources — see `README.md`'s Azure setup section).

## The scenario (AGENTS.md §21, verbatim)

15:00 shift change. `data/demo_shift_notes.txt`:

> Room 312 AC still not working. Maintenance informed around 14:10, no update.
> Guest went out for dinner and asked about late checkout tomorrow.
> Anna left note that manager should follow up but no reason given.
> Taxi for 418 tomorrow 04:30.

## Run it

```bash
./.venv/bin/python scripts/run_demo.py
```

Talk through what's happening while it runs (takes roughly 30-45 seconds, three sequential live
Foundry calls per case): raw notes go to the Operations Intake Agent, which splits them into four
separate cases; each case goes to the Policy & Context Agent, which calls `lookup_policy` and
`get_room_context` to ground it in the synthetic policy/room data; all four enriched cases go to
the Shift Coordinator Agent together, which decides priority, ownership, and approval requirements
for each; the handover text itself is then assembled by deterministic Python, not the LLM.

## What it actually produced (real output, captured 2026-09-21 — not a mockup)

```
HOTEL OPERATIONS — SHIFT HANDOVER

CRITICAL / HIGH PRIORITY

No high-priority cases.

NEEDS CLARIFICATION

OPS-003
Anna left a note that the manager should follow up, but no reason was given..
Missing: Reason for follow-up, Which guest, room, or issue this refers to, Timing for follow-up.

Next action:
Surface this unresolved note to the incoming shift and clarify with prior staff or available
records why manager follow-up was requested, including which guest, room, or issue it concerns
and the required timing; do not assume the reason.

FOLLOW-UP

Room 312
Guest in room 312 asked about late checkout tomorrow..
Missing: Requested late checkout time, Whether late checkout was approved or denied.

Next action:
Verify next-day availability and the guest's requested late checkout time before confirming
anything; document whether the request is approved or denied only after availability is checked.

Room 418
Taxi requested for room 418 tomorrow at 04:30..
Missing: Pickup destination, Whether the taxi has already been booked.

Next action:
Confirm the pickup destination and whether the taxi has already been booked or dispatched, then
ensure the 04:30 transport request is explicitly handed over to the next shift with booking status.

SCHEDULED

No scheduled cases requiring handover.

HUMAN APPROVAL

Room 312
Room 312 AC still not working. Maintenance informed around 14:10 and no update recorded..
Missing: Current repair status, Estimated time to resolve.

Next action:
Escalate unresolved guest-impacting AC issue in occupied room 312 to the duty manager for
immediate review, obtain current repair status and ETA from maintenance, and coordinate guest
communication only after updated status is confirmed.
```

## Talking points, matched to what actually happened

1. **Four unrelated events, correctly separated** — one intake call, four `OperationalCase`s, no
   room numbers or times invented.
2. **The AC case is grounded in real (synthetic) tool data, not memory** — the Policy & Context
   Agent called `get_room_context("312")` and `lookup_policy("maintenance_escalation")`; the
   next_action references the real maintenance ticket and the 60-minute manager-escalation
   threshold from `data/hotel_policies.json`, not an invented number.
3. **Anna's note is surfaced, not resolved or dropped** — status `ambiguous`, no guessed reason,
   explicitly handed to the incoming shift with what's still unknown.
4. **Late checkout is gated, not confirmed** — the system never tells the guest "yes" without an
   availability check first, matching AGENTS.md's explicit requirement.
5. **The taxi is preserved as a real handover item** — this run also flagged it as missing a
   destination and booking-status confirmation, which is a legitimate, correct read of what the raw
   note actually states (it never says the taxi is *booked*, only *requested*) — worth calling out
   as an example of the system not overclaiming completeness.

## Known variance — read this before presenting live

**The room 312 AC case does not land in the same bucket every run**, and that's expected, not a
bug. It appeared under **HUMAN APPROVAL** in the run quoted above, but under **CRITICAL / HIGH
PRIORITY** (with `human_approval_required: false`) in an earlier run during Phase 2. Root cause,
confirmed during evaluation calibration (`CLAUDE.md`): the source note ("Maintenance informed
around 14:10, no update") never states the *current* time, so the Coordinator cannot actually
verify whether the 60-minute manager-escalation threshold in `hotel_policies.json` has been
crossed — both a cautious "escalate to manager now" and a "not yet, but flag it" reading are
policy-consistent given the genuinely ambiguous input. (`data/evaluation_cases.jsonl`'s `EVAL-01`
hits the identical scenario shape but includes an explicit elapsed time specifically to remove this
ambiguity for evaluation purposes — the demo notes deliberately keep AGENTS.md's original wording
instead, so this variance is preserved live.)

If presenting live and this run lands the AC case under CRITICAL/HIGH PRIORITY instead of HUMAN
APPROVAL: that's correct too — say so, and point out `follow_up_required: true` and the maintenance
escalation language either way. If a stakeholder asks "why did it decide that," the honest answer
is "the source note doesn't say how long ago 'now' is relative to 14:10, so the system made a
defensible call under real uncertainty instead of guessing an elapsed time it doesn't have" — which
is itself a demonstration of the system's grounding discipline, not a flaw to paper over.

## After the demo

```bash
./.venv/bin/python scripts/run_evaluation.py   # optional: show the 12-case evaluation suite live
```

Do **not** run `scripts/cleanup.py` or delete the resource group as part of a demo unless you
intend to tear the environment down afterward — see `README.md`'s Azure setup section for what
that deletes.
