# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Repository state

Phase 1 (local deterministic foundation) and Phase 2 (Foundry agents) are implemented **and
verified end-to-end against a live Foundry project**:
- `data/` — synthetic policies, room context, demo shift notes.
- `src/schemas.py`, `src/tools.py`, `src/config.py` — zero external dependencies, fully unit tested.
- `src/agents/base.py` — shared create/run/cleanup + function-call-loop scaffolding (patterns
  confirmed against `../FrontierWeekHack`'s `factory/challenge-1-build/agents.py`).
- `src/agents/{intake,policy_context,coordinator}.py` — the three agents from AGENTS.md §5, plus
  `render_handover()` in `coordinator.py` (deterministic, not LLM-generated, on purpose).
- `src/workflow.py` — orchestration per §11, agents injected so it's testable with fakes.
- `src/telemetry.py` — tracing setup per §19, mirroring `challenge-2-monitor/monitor.py`.
- `scripts/deploy_infra.sh` — provisions the Foundry account/project/model deployment + Log
  Analytics + App Insights (adapted from `challenge-0-setup/deploy.sh`), writes `.env`.
- `scripts/{create_agents,run_demo,cleanup}.py` — all run for real against the live project (see
  below).

**Live Azure resources exist** in resource group `hotelops-control-tower-rg-e56ecd22`
(subscription "DmitrijsT", region `swedencentral`): a Foundry AIServices account
(`hotelops-foundry-e56ecd22`) with project `hotelops-project` and a `gpt-5.4` GlobalStandard model
deployment (capacity 10), plus a Log Analytics workspace and an Application Insights instance
wired for tracing. **These are billable** (the model deployment and App Insights ingestion in
particular) — nothing here auto-deletes them. `.env` (gitignored) holds the real connection
details; `.foundry_agents.json` (gitignored) tracks the 3 created agent versions for
`scripts/cleanup.py`, which deletes only those tracked versions, never a broader sweep. Deleting
the whole resource group (`az group delete`) is the only way to stop all billing; that's a
destructive action outside `cleanup.py`'s scope and needs explicit approval before running.

**Verified by actually running it (2026-09-21), not just reading the code:** `scripts/create_agents.py`
created all three agent versions in Foundry; `scripts/run_demo.py` ran the full
Intake → Policy & Context → Coordinator pipeline over `data/demo_shift_notes.txt` against real
model calls and real tool round-trips, and traces were confirmed delivered to Application Insights
(`Transmission succeeded` in the logs). The resulting handover correctly: flagged room 312's AC
issue as CRITICAL/HIGH PRIORITY with the real maintenance ticket ID and a "missing ETA" call-out;
surfaced Anna's ambiguous manager note under NEEDS CLARIFICATION without inventing a reason; and
gated the late-checkout request behind an availability check rather than confirming it. Full
transcript isn't kept in the repo — rerun `scripts/run_demo.py` to reproduce.

**Phase 3 (evaluation) is also done and verified live.** `data/evaluation_cases.jsonl` has 12
cases, one per AGENTS.md §20's required scenario list, each sent through the real 3-agent pipeline
(not canned — `scripts/run_evaluation.py` calls `intake_agent.run` → `validate_cases` →
`policy_agent.run` → `coordinator_agent.run` per case, expecting exactly 1 `OperationalCase` out of
each single-event `raw_notes`). Deterministic checks compare `category`/`priority`/
`human_approval_required`/keyword-in-`next_action` against ground truth; `expected_priority` may be
a list of acceptable values where the system prompt itself allows more than one correct answer
(e.g. `["low", "informational"]` for a resolved/closed case), and `expected_status` is optional.
Also scores each `next_action` with Foundry's real `CoherenceEvaluator`/`FluencyEvaluator`
(LLM-as-judge), best-effort. **Real results across seven repeated live runs during calibration:
10-12/12 deterministic checks passed (12, 12, 11, 10, 12 on the last five), average coherence
~4.5-4.75/5, average fluency ~4.0-4.1/5.** This is not perfectly stable run-to-run — see below —
so don't treat a single run's exact pass count as gospel; rerun `scripts/run_evaluation.py` to
reproduce. Full report lands in `data/evaluation_results.json` (committed, regenerate rather than
hand-edit, so it always reflects the run that produced it).

Getting the dataset calibrated took four real rounds, each caught by actually rerunning the suite
rather than trusting one green run — worth knowing before touching this dataset or the prompts
again. In every round, **read the actual `next_action` text in `data/evaluation_results.json`
before assuming a failure means the agents are wrong** — most of these were test-authoring bugs:
- Round 1 (mostly test-authoring bugs): asserting `expected_action_contains: ["resolved"]` when
  the agent correctly said "resolution"; asserting exactly `"informational"` when the coordinator's
  own prompt says "generally low or informational" for closed cases (both are valid — fixed by
  allowing `expected_priority`/`expected_category` to be a list of acceptable values, see
  `_as_acceptable_set` in `run_evaluation.py`); asserting category `"other"`/`"room_status"` when
  the model's `"housekeeping"` was actually more specific and correct; and an
  `expected_action_not_contains: ["reopen", "escalate"]` check that broke on a *correct* answer
  that (correctly) said "do NOT reopen or escalate" — keyword-*absence* checks can't distinguish a
  bad recommendation from a correct refusal that uses the same words.
- Round 1 also surfaced two real prompt gaps, fixed by strengthening the prompts (not by loosening
  the test): the Intake Agent's ambiguity rule only covered "instruction without a stated reason,"
  not "two notes contradict each other" (added); the Coordinator had no rule tying
  `vip_handling`-style "must-flag-regardless-of-status" policy evidence to an elevated priority
  (added — "flag it" isn't worth much if the resulting priority is indistinguishable from routine).
- Round 2 (`EVAL-08`, lost and found): genuine run-to-run LLM variance — priority alternated
  between `"low"` and `"medium"` across identical reruns with identical inputs, both defensible for
  "needs a real follow-up action but nothing urgent." Fixed by widening `expected_priority` to
  `["low", "medium"]`, not by changing the prompt.
- Round 3 (`EVAL-02`): the phrase check `expected_action_contains: ["no further action"]` was too
  narrow — a correct rerun said "No further **escalation** needed" instead. Widened to the stable
  common fragment `"no further"`.
- Round 4 (`EVAL-09` and `EVAL-10`, found together in one rerun): `EVAL-09`'s category alternated
  between `"housekeeping"` and `"room_status"` across reruns — the same kind of defensible
  labeling variance as round 2 (fixed the same way: `expected_category: ["housekeeping",
  "room_status"]`). `EVAL-10` was a real Intake Agent bug this time: the prompt said to keep a
  contradiction between two notes "as its own case" but didn't say *how many* cases that should
  be, and the model sometimes split the one contradiction into two separate cases instead of one
  merged ambiguous case — the evaluation harness (which expects exactly 1 case per single-event
  scenario) then errored instead of scoring it. Fixed by making the Intake prompt explicit: a
  contradiction is ONE case, not two, with a summary stating the contradiction itself.
- General lesson: for any case here that's fundamentally a judgment call rather than a rule with
  one right answer, give the ground truth an acceptable range up front instead of discovering the
  flakiness one run at a time. Given how many rounds this took, treat 12/12 on any single run as a
  good sign, not proof there's no more variance left to find — this eval was not re-run enough
  times after round 4 to rule out a round 5.
- `CoherenceEvaluator`/`FluencyEvaluator` need `is_reasoning_model=True` against `gpt-5.4` — without
  it they send `max_tokens`, which this model rejects (`400 unsupported_parameter`, wants
  `max_completion_tokens`). Also: `credential` goes in the evaluator constructor kwarg, not inside
  `model_config` — passing it inside `model_config` hits a real bug in this SDK version
  (1.18.5) on Python 3.14, where validating the `NotRequired[Any]`-typed `credential` field calls
  `isinstance(v, typing.Any)`, which raises `TypeError` in 3.11+ (`Any` became a real class). Also
  seen live: `gpt-5.4` rate-limited (429) mid-run on the judge calls — the SDK's own retry (30s
  backoff) recovered it without intervention, so a stray 429 traceback in the log is not a failure
  by itself; check the final PASS/FAIL line.

**Phase 4 (docs) is done.** `docs/architecture.md` (component + sequence Mermaid diagrams, the
"why three agents" rationale), `docs/observability-plan.md` (real Application Insights KQL query
results — 1,587 dependency spans, 96.5% success, real per-agent latencies — not just "should be
traced"), `docs/evaluation-plan.md` (methodology + the actual 12-case results + what's planned but
not built: task adherence/groundedness/relevance/tool-usage/safety evaluators), `docs/governance.md`
(data protection/authorization/human oversight/reliability, each split into what's actually
implemented vs. genuinely not, plus the §23 production roadmap), and `docs/demo-script.md` (a real
captured transcript from `scripts/run_demo.py`, plus an explicit heads-up that the room-312 AC
case's bucket — CRITICAL/HIGH PRIORITY vs. HUMAN APPROVAL — varies run to run for a documented
reason, so a live demo doesn't get derailed by it). `README.md` covers all 19 sections AGENTS.md
§24 asks for. This closes every item in AGENTS.md §30's Definition of Done.

`AGENTS.md` is the authoritative, detailed spec (32 sections); this file is a condensed operating
guide. When the two disagree, `AGENTS.md` wins.

**Getting a working Python environment here**: this system's `python3` ships with no `pip` and a
broken `ensurepip` (`sudo apt install python3.14-venv` would fix it properly, but there's no
passwordless `sudo`). The workaround that worked: `python3 -m venv --without-pip .venv` (skips the
broken ensurepip step entirely), then bootstrap pip inside that isolated venv with
`./.venv/bin/python <(curl -sL https://bootstrap.pypa.io/get-pip.py)` (or download it first) —
`.venv/bin/pip install -r requirements.txt` from there. Don't use `pip install --user` or
`--break-system-packages` directly against the system `python3`; Debian's PEP 668 guard blocks the
former (correctly) and the latter risks the system install. `.venv/` is gitignored. Tests still
run fine with plain `python3 -m unittest` (stdlib only, no venv needed) for anyone who just wants
to touch the deterministic code.

**A second environment quirk**: the `az` CLI reachable from here is the Windows `az.exe` via WSL
interop, and its output carries `\r` line endings that `$(...)` doesn't strip — this silently
broke string comparisons and resource-ID variables in `scripts/deploy_infra.sh` on the first run
(a polling loop that should've exited immediately looped all 36 times; a resource-update call
failed with a confusing "Bad Request" because the captured resource ID had a trailing `\r` baked
in). The fix, already in the script: redefine `az` as `az() { command az "$@" | tr -d '\r'; }`
before any output-capturing call — safe here because the script also has `set -o pipefail`, so a
real `az` failure still propagates through the `tr` in the pipe. Worth remembering if any other
script in this repo starts capturing `az` output.

## Project

**HotelOps Control Tower** (Microsoft Agent-a-Thon — Architect Track): a multi-agent system on
Microsoft Foundry that turns messy hotel front-desk shift notes into a structured, grounded,
prioritized shift handover. It is a decision-support/handover tool, not a chatbot, and must never
autonomously make guest-facing commitments (e.g. compensation).

## Reference repository (read-only)

`../FrontierWeekHack` (sibling directory, confirmed present) is Microsoft's reference
implementation — use it **only** for Azure AI Foundry SDK patterns (`AIProjectClient`,
`PromptAgentDefinition`, `FunctionTool`, `DefaultAzureCredential`, conversation/response calls,
tracing setup, evaluation structure). Relevant paths: `factory/challenge-0-setup/`,
`factory/challenge-1-build/agents.py`, `factory/challenge-2-monitor/monitor.py`,
`factory/challenge-3-evaluate/`, `factory/challenge-4-deploy/deploy.py`.

Do **not**: copy its TireForge business scenario, its prompts, its sensor/threshold logic, or
rename its entities into hotel entities. Do not invent Azure SDK method names — verify against this
reference repo or current Microsoft docs first.

## Architecture (target)

Exactly three agents, single responsibility each, in a fixed pipeline. Do not add agents without a
strong architectural reason and human approval.

```
raw shift notes
    -> Operations Intake Agent   (operations-intake-agent)   -> normalized OperationalCase[]
    -> Policy & Context Agent    (policy-context-agent)      -> PolicyContext (per case)
    -> Shift Coordinator Agent   (shift-coordinator-agent)   -> CoordinatedAction -> FinalHandover
```

- **Operations Intake Agent**: splits raw free-text notes into separate normalized cases
  (room, category, summary, status, dependencies, missing_information). Never invents missing
  details, decides compensation, sets policy, or makes final priority calls.
- **Policy & Context Agent**: enriches *one case at a time* using two deterministic tools —
  `lookup_policy` (reads `data/hotel_policies.json`) and `get_room_context` (reads
  `data/room_context.json`). Must rely on tool output, not model memory, and must keep known facts,
  tool-retrieved facts, policy rules, and missing information clearly distinct. Never infers
  operational facts the tools didn't return.
- **Shift Coordinator Agent**: turns enriched cases into `priority` (critical/high/medium/low/
  informational), `owner`, `next_action`, `follow_up_required`, `handover_required`, and
  `human_approval_required`, then assembles the final concise handover text. Must never claim a
  manager approved something unless that appears in the input/context.

Orchestration is primarily **programmatic Python** (sequential calls: intake -> validate -> policy
enrichment per case -> coordinator), with a Foundry visual workflow as a secondary demonstration —
don't redesign the Python implementation around visual-workflow limitations.

Pass structured (JSON-schema-validated) data between stages, not prose. Minimum schemas:
`OperationalCase`, `PolicyContext`, `CoordinatedAction`, `FinalHandover`. If a downstream stage
can't parse an upstream result, fail visibly and log — never silently substitute invented data.

## Target project structure

```
data/        demo_shift_notes.txt, hotel_policies.json, room_context.json, evaluation_cases.jsonl
src/         config.py, schemas.py, tools.py, agents/{intake,policy_context,coordinator}.py,
             workflow.py, telemetry.py
scripts/     deploy_infra.sh, create_agents.py, run_demo.py, run_evaluation.py, cleanup.py
tests/       test_tools.py, test_schemas.py, test_coordinator.py, test_workflow.py,
             test_run_evaluation.py
docs/        architecture.md, evaluation-plan.md, observability-plan.md, governance.md,
             demo-script.md
```

Small deviations are fine if they reduce complexity; avoid unnecessary frameworks.

## Commands

No external dependencies needed:

```bash
python3 -m unittest discover -s tests -v   # all tests: schemas, tools, coordinator, workflow
```

Needs the venv (see "Getting a working Python environment here" above) and the `.env` already
written by `scripts/deploy_infra.sh`:

```bash
./.venv/bin/python scripts/create_agents.py   # creates/versions the 3 agents; writes .foundry_agents.json
./.venv/bin/python scripts/run_demo.py        # end-to-end pipeline over data/demo_shift_notes.txt
./.venv/bin/python scripts/run_evaluation.py  # runs data/evaluation_cases.jsonl; writes data/evaluation_results.json
./.venv/bin/python scripts/cleanup.py         # deletes only agent versions listed in .foundry_agents.json
```

To provision (or re-provision under a new suffix) the Foundry project itself:

```bash
bash scripts/deploy_infra.sh   # takes several minutes; creates billable Azure resources
```

## Hard constraints

- **Synthetic data only.** No real guest names, booking IDs, reservations, phone numbers, payment
  details, or copied internal hotel documents. The repo must stay safe to make public.
- **Grounding over invention.** Every agent must surface missing information rather than fabricate
  it; deterministic tools (`lookup_policy`, `get_room_context`) return structured JSON, handle
  missing keys gracefully, and must have unit tests covering normal and missing-input cases.
- **Human approval boundary.** Compensation, refunds, sensitive guest disputes, and irreversible
  operational actions require `human_approval_required: true` — never auto-approve or claim
  approval that isn't in the input/context.
- **Azure safety boundary.** Freely inspect/edit repo files, run tests, create venvs, install deps,
  lint/type-check, invoke configured project agents, and create/update agent versions in an
  already-configured Foundry project. Never (without explicit human approval): create Azure
  subscriptions, move resources between tenants, delete resource groups or shared Foundry
  resources, change IAM/RBAC, expose public endpoints, rotate credentials, or create expensive
  infrastructure. Cleanup scripts delete only project-created resources.
- **Auth**: use `DefaultAzureCredential()`; never embed Azure credentials, API keys, or connection
  secrets in source. Never commit a real `.env` (only `.env.example`).
- **Verification, not vibes.** Don't claim something works because it "looks correct." Run tests
  for local functionality, invoke the real agent for agent behavior, test tools against normal and
  missing inputs, run the full demo for orchestration, check actual trace output for tracing claims,
  and run the actual evaluation before reporting results. Keep "implemented" vs "tested" vs
  "planned" distinct in any status reporting — an evaluation that wasn't run is "planned," not
  "completed."

## Coding standards

Simple Python, type hints, small focused functions, JSON-compatible outputs between stages,
dataclasses/Pydantic only where they earn their keep, deterministic business rules (policy lookups,
priority rules) implemented outside prompts. Avoid unnecessary abstraction, premature frameworks,
giant classes, hidden global state, duplicated prompts. Handle errors explicitly.

## Priority order when time is limited

working agents > working orchestration > grounding > reproducible demo > real traces > real
evaluation > architecture docs > governance/roadmap docs > visual workflow > UI. A UI is explicitly
**not** required for MVP completion.
