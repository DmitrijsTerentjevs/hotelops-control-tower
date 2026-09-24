# Evaluation Plan

Two distinct evaluation paths were attempted. **Path 1 is implemented, verified, and working.**
**Path 2 is a documented experiment that did not produce usable results** — kept here as
transparent engineering evidence, not hidden or reframed as a success.

## Path 1 — Programmatic application-side evaluation (Implemented, Verified)

`data/evaluation_cases.jsonl` — 12 cases, one per every scenario AGENTS.md/the course brief asks
for: unresolved/completed maintenance, late checkout, taxi complete/missing-detail, wake-up call,
compensation complaint, lost & found, room-not-ready-for-arrival, conflicting staff notes,
VIP/special arrival, closed incident that must not be re-escalated.

`scripts/run_evaluation.py` sends each case's `raw_notes` through the **real, live** three-agent
pipeline — the same `src/workflow.py` code path `scripts/run_demo.py` uses, not a mock or replay:
`intake_agent.run()` → `validate_cases()` → `policy_agent.run()` → `coordinator_agent.run()`,
expecting one `OperationalCase` per single-event scenario. Two kinds of checks run on the result:

1. **Deterministic checks** — `case.category`, `action.priority`, `action.human_approval_required`,
   keyword presence/absence in `action.next_action`, and (where relevant) `case.status`, against
   ground truth in the JSONL. Where the system's own design legitimately allows more than one
   correct answer (e.g. the Coordinator prompt says "generally low or informational" for a closed
   case), the ground truth field is a list of acceptable values, not one exact string — see
   `_as_acceptable_set` in `run_evaluation.py`.
2. **LLM-as-judge quality scores** — Foundry's real `CoherenceEvaluator` and `FluencyEvaluator`
   (`azure-ai-evaluation`), run against `(query=raw_notes, response=action.next_action)` per case,
   best-effort.

### Verified result (do not alter)

```
Deterministic checks: 12/12 passed
Average coherence (LLM-judge, 1-5): 4.50
Average fluency (LLM-judge, 1-5): 4.00
```

Full machine-readable detail (per-case actual output, quality scores) is in
`data/evaluation_results.json`. **This pass rate is not perfectly stable run-to-run** — across seven
repeated live runs during dataset calibration, deterministic pass rate ranged 10-12/12. This is
documented in detail in the project's working notes, not repeated here in full; the short version:
most apparent failures turned out to be over-narrow test assertions (not agent defects) found by
actually reading the agent's real output, a few were genuine LLM output variance on cases that are
fundamentally judgment calls (now given an acceptable range in ground truth rather than one exact
answer), and two were real prompt gaps that got fixed. Treat any single run's exact pass count as a
data point, not gospel — rerun `scripts/run_evaluation.py` to reproduce.

### Why deterministic checks are the primary signal

This MVP treats `category`, `priority`, and especially `human_approval_required` as load-bearing —
they drive `render_handover`'s bucketing and, for `human_approval_required`, the actual
human-oversight guarantee — so those get hard pass/fail checks. Coherence/Fluency are quality
signals, not correctness gates: a fluent, coherent response can still be operationally wrong (wrong
priority, missing approval gate), and a plain-but-correct one is still safe.
`scripts/run_evaluation.py` exits non-zero only on a deterministic failure, never on a
coherence/fluency score.

## Path 2 — Foundry-native automatic evaluation (Experimental — did not succeed)

A separate attempt to run Foundry's own automatic evaluation feature (the portal/SDK-driven
evaluation surface, not the programmatic `azure-ai-evaluation` calls in Path 1) was made against
`policy-context-agent` v3, using `data/foundry_evaluation_cases.jsonl` — the same 12 scenarios,
reshaped into the `{"query": ..., "ground_truth": "..."}` format that surface expects (matching the
portal-upload shape documented in the FrontierWeekHack reference's
`factory/challenge-3-evaluate/README.md`).

### Observed result

```
total = 12
passed = 0
failed = 0
errored = 12
```

Response-based evaluators reported: **"Response string cannot be empty."**

### What trace inspection showed

The evaluated turn reached a tool-call stage (the agent correctly invoked `lookup_policy`/
`get_room_context`) but did not expose a final assistant text response to the response-based
evaluators used by this Foundry-native path. The application-side pipeline (Path 1) does not have
this problem, because `FoundryPromptAgent.run` (`src/agents/base.py`) explicitly resubmits
`FunctionCallOutput`s in a loop until `response.output` contains no more `function_call` items and
only then reads `output_text` — the Foundry-native automatic evaluation harness appears to evaluate
a turn before or without that same completion, at least in the configuration tried here.

**This is documented as an observation and an experiment limitation, not a platform-level claim.**
It is not stated as fact that Microsoft Foundry Automatic Evaluation cannot execute custom
`FunctionTool`s — that would require official Microsoft documentation to confirm, which was not
consulted for this specific claim. What's verified is narrower: in this specific experiment, against
this specific agent, with this specific evaluator configuration, the response-based evaluators did
not receive a non-empty final response.

### A second, independent issue: dataset/target mismatch

Separately from the empty-response problem, `data/foundry_evaluation_cases.jsonl`'s `ground_truth`
text describes **Shift Coordinator** responsibilities (priority, human approval, next_action)
even though the evaluated target in this experiment was the **Policy & Context** agent alone. Even
if the empty-response issue were fixed, this dataset would not correctly score
`policy-context-agent` against ground truth actually describing its own responsibilities (policy
evidence, operational context, cross-checked facts) — it was written for Path 1's whole-pipeline
evaluation, not for scoring one agent in isolation. This is a real dataset-methodology limitation,
independent of the SDK/harness issue above.

### Why this is kept, not hidden

Per this project's own verification standard: don't claim success until you've executed the
relevant command and observed it, and don't manufacture a passing result. This experiment is
genuine, real engineering evidence of a specific integration attempt that did not work as expected
— useful precisely because it shows where the boundary between "application-side agent execution"
and "Foundry-native evaluation tooling" currently sits for this kind of function-tool-using agent,
which is exactly the sort of production-readiness finding a real architecture review should surface.

## Production-oriented evaluation: planned, not implemented

`azure-ai-evaluation` 1.18.5 (confirmed installed) also ships `TaskAdherenceEvaluator`,
`GroundednessEvaluator`, `RelevanceEvaluator`, and `ToolCallAccuracyEvaluator` — none wired up.
Labeled **Roadmap**, not completed:

- **Task adherence** — did the Coordinator follow its own stated rules generally, not just the ones
  encoded as ground-truth fields?
- **Groundedness** — does `PolicyContext` actually match what the tools returned, with nothing
  added? Most directly testable by comparing the Policy Agent's output against the raw tool JSON —
  both already captured, needs a harness.
- **Relevance** — does `next_action` address the specific case, not a generic template?
- **Tool usage** — did the Policy Agent call the right tool with the right arguments, and *not*
  call one when nothing applied? Already visible in Application Insights span data (see
  `docs/observability-plan.md`'s tool-call-granularity limitation).
- **Safety** — content-safety evaluators exist in the SDK; not run, since this is a low-risk
  internal operational tool over synthetic data, not a user-facing generative surface.

## Evaluation in the development lifecycle

`scripts/run_evaluation.py` already exits non-zero on any deterministic failure, so it's suitable as
a regression gate today — nothing runs it automatically on a change yet (no CI/CD wiring; see
`docs/governance.md#production-roadmap`). The intended lifecycle, given the evidence above: change a
prompt or tool → rerun `python3 -m unittest discover -s tests` (offline, free, fast) → rerun
`scripts/run_evaluation.py` (live, costs real model calls) before trusting the change → recreate
agent versions via `scripts/create_agents.py` only once satisfied. This is exactly how the current
12/12 result was reached — every prompt change in this project's history was followed by a rerun of
the evaluation suite before being treated as done, per the calibration history in `CLAUDE.md`.

## What this evaluation does not cover

- **Multi-case inputs.** `data/demo_shift_notes.txt` describes eight events in one block with an
  explicit `reference_time`; the evaluation dataset deliberately uses single-event `raw_notes` per
  case so each isolates one Coordinator decision. Multi-case extraction, the `reference_time`
  mechanism, and cross-checking case facts against tool data are exercised by `scripts/run_demo.py`
  and `tests/test_handover_regressions.py`'s fakes, not scored by this dataset.
- **Load/latency at scale.** See `docs/observability-plan.md` for observed latencies; no load
  testing has been done.
- **Adversarial input.** No evaluation case tests prompt injection, malformed input, or an attempt
  to manipulate the Coordinator into skipping `human_approval_required`.
