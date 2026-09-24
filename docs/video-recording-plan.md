# Video Recording Plan

A recording-ready companion to `docs/demo-script.md` (which is the engineering reference this was
built from — read that first if anything here needs more technical depth). This document is
word-for-word narration with real timings, built to land at **~4:30**, safely under the 5-minute
cap with buffer for stumbles.

This plan assumes screen recording + your own voice — I can't record it for you (no screen-capture
access from this environment); what follows is everything to make recording it yourself
low-stress: what to say, when, and a pre-flight check so nothing breaks live.

## Pre-flight (do this before you hit record, not during)

Run these now, so recording is just execution, not debugging:

```bash
cd hotelops-control-tower
./.venv/bin/python -m unittest discover -s tests 2>&1 | tail -3     # expect: OK, 52 tests
cat .env | grep -c PROJECT_CONNECTION_STRING                         # expect: 1
./.venv/bin/python scripts/run_demo.py > /tmp/predemo.log 2>&1; echo "exit: $?"   # expect: 0
grep "HOTEL OPERATIONS" /tmp/predemo.log                             # confirms it actually produced output
```

If that last run fails with `AzureCliCredential`/`Failed to invoke the Azure CLI` — that's the
known transient WSL/az.exe hiccup (see `CLAUDE.md`/`docs/observability-plan.md`), just rerun it.
Don't record until you've seen one clean, successful run within the last few minutes — Foundry
model output has some natural word-choice variation run to run, and you want what's on screen
during recording to closely match what you're about to say.

**Terminal prep**: bump your font size 2-3 steps up from your normal size before recording (small
terminal text is the #1 thing that makes a coding demo video hard to watch), and clear scrollback
(`clear`) right before you start so there's no old command history visible.

**Recording tool**: if you don't already have one, Windows has a built-in screen recorder —
`Win+Alt+R` (Xbox Game Bar) — good enough for this; no need to install anything.

**Have ready to alt-tab to**: the Foundry portal (already logged in, on the `policy-context-agent`
Traces tab if possible — matches `docs/screenshots/foundry-traces-list-policy-context-agent.png`)
and, optionally, `data/evaluation_results.json` open in an editor for §6 below.

---

## The script

Timings are cumulative (e.g. "0:20-0:50" means start talking at 0:20, move on by 0:50). Say the
**Say** lines close to verbatim — they're written to be spoken, not read as prose. **Do** lines are
actions.

### 0:00-0:20 — The problem

**Say:** "Hotel front-desk shift handovers are messy free text — maintenance issues, guest
requests, taxis, complaints, all jumbled together, sometimes contradicting each other, often with no
clear next action. When that gets lost across a shift change, it's real operational risk — a missed
escalation, compensation promised nobody approved, an incident that gets reopened by mistake."

### 0:20-0:50 — Three agents

**Do:** show `docs/architecture.md`'s Diagram 1 (or just keep talking over your terminal/editor).

**Say:** "HotelOps Control Tower is three Foundry agents, each with one job. An Operations Intake
agent splits raw notes into normalized cases. A Policy and Context agent grounds each case in real
policy and room-state lookups, one case at a time. A Shift Coordinator agent decides priority,
ownership, and whether a human has to approve it. The handoffs between them are validated JSON, not
free text — and this is application-side Python orchestration, not a Foundry visual workflow."

### 0:50-1:00 — Kick off the run

**Do:** run `./.venv/bin/python scripts/run_demo.py` in a terminal with a reasonably large font.

**Say:** "Let's run it on today's shift notes — eight real events across eight rooms."

### 1:00-2:20 — Narrate while it runs (~80s of real Foundry calls)

**Say** (paced across the ~80s; don't rush, this is real latency, not padding):

"Each case goes through all three agents in sequence. Right now the Intake agent is splitting the
raw notes into separate cases — a heating complaint, a plumbing repair, a late checkout, two taxi
requests, a compensation request, and two genuinely tricky ones: a room where housekeeping says
clean and reception says dirty, and a VIP arrival where the room-context data doesn't quite line up
with what the note says.

Each of those cases now goes to the Policy and Context agent — one at a time, calling two real
tools: `lookup_policy` and `get_room_context`. This agent doesn't just fetch data, it cross-checks
it — if the note says something different from what the tool returns, that gets flagged as a
discrepancy, not silently resolved one way.

Once every case is grounded, they all go to the Shift Coordinator together, which decides priority,
who owns it, and whether a human needs to sign off — using the note's own recorded timestamp to
reason about elapsed time, never the system clock."

*(If it finishes before you're done talking, that's fine — let it sit on screen while you wrap the
sentence.)*

### 2:20-3:00 — Show the handover

**Do:** scroll to the top of the output.

**Say:** "Here's the result. Room 118 — housekeeping says ready, reception says still dirty, and
it also flags that the arrival date doesn't match the room-context record. Nothing here got
silently resolved — both the contradiction and the data mismatch are named, and it's escalated to
the housekeeping supervisor because a guest is expected soon."

**Do:** scroll to the HUMAN APPROVAL section.

**Say:** "Room 210 — the heating issue crossed the 60-minute policy threshold, so it's escalated to
the duty manager. Same room also has a compensation request — required to escalate, explicitly told
not to promise anything to the guest. That's the one rule this whole system is built around: it
never makes that call on its own."

**Do:** scroll to RESOLVED / CLOSED.

**Say:** "And Room 340's plumbing issue, already fixed — it gets its own section, low priority, not
re-escalated just because something else in the batch was urgent."

### 3:00-3:25 — Trace evidence

**Do:** alt-tab to the Foundry portal Traces tab (or show `docs/screenshots/`).

**Say:** "Every one of those agent calls is traced — real spans, real latency, real token counts
and cost per call, in Application Insights and the Foundry portal itself. This isn't hypothetical
observability, it's what actually got captured running this."

### 3:25-3:50 — Evaluation results

**Do:** show `data/evaluation_results.json` or just say the numbers.

**Say:** "We built a 12-case evaluation suite — one case per required scenario type — run against
the real live pipeline every time, deterministic checks plus an LLM judge for coherence and
fluency. Latest verified run: twelve out of twelve deterministic checks passed, coherence four point
five out of five, fluency four out of five. And that number wasn't a single lucky run — getting
there took real calibration, including catching a couple of cases where the test itself was wrong,
not the agent."

### 3:50-4:05 — The Foundry-native experiment (be brief)

**Say:** "We also tried Foundry's own native automatic evaluation directly against the Policy agent
— it errored on all twelve cases. Trace inspection showed why: the evaluated turn reached a
tool-call stage but never exposed a final text response to that evaluator. We're not claiming
that's a platform limitation — it's documented as our own experiment finding, including a separate
dataset-mismatch issue we found in the same pass."

### 4:05-4:20 — Governance

**Say:** "This is a decision-support tool, not an autonomous one. It never promises compensation,
never claims a manager approved something that isn't in the record, and always surfaces missing
information instead of guessing it."

### 4:20-4:30 — Close

**Say:** "This is a production-oriented MVP — no PMS integration, no persistent database, no CI/CD
gate yet, all explicitly documented as roadmap, not glossed over. But the core pipeline, the
grounding, the tracing, and the evaluation are real, and you just watched them run."

---

## If you're short on time (hard 3-minute cut)

Drop §"Trace evidence" (3:00-3:25) and compress §"The Foundry-native experiment" to one sentence:
"We also tried Foundry's native evaluation directly — it didn't work for this agent shape, and
that's documented honestly rather than hidden." Everything else holds up on its own.

## If a live run misbehaves during actual recording

Don't stop and restart from scratch — that's more awkward on camera than just narrating through it.
The known failure mode (`AzureCliCredential`/"Failed to invoke the Azure CLI") is itself good
evidence to talk about live: "and there's the transient credential issue we documented — let's just
retry it," then rerun the command. A visible, calmly-handled failure is more credible than a
suspiciously perfect take.
