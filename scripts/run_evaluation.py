"""Runs data/evaluation_cases.jsonl through the real HotelOps pipeline (AGENTS.md section 20).

Usage:
    python scripts/run_evaluation.py

For each case, sends raw_notes through Intake -> Policy & Context -> Coordinator (expecting
exactly one OperationalCase per case, since each scenario describes a single event) and checks
the resulting category/status/priority/human_approval_required/next_action deterministically
against the case's ground truth. Also scores each next_action with Foundry's Coherence and
Fluency LLM-judge evaluators where credentials allow — these are quality signals, not pass/fail
gates (see AGENTS.md section 20: "Initial generic evaluators may include: coherence, fluency").

Requires the three agents to already exist in the configured Foundry project — run
scripts/create_agents.py first. Writes a full report to data/evaluation_results.json and exits
non-zero if any deterministic check failed, so this can gate a release later.
"""

import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.config import EVALUATION_CASES_PATH, EVALUATION_RESULTS_PATH, get_foundry_settings  # noqa: E402
from src.schemas import CoordinatedAction, OperationalCase, SchemaValidationError, validate_cases  # noqa: E402
from src.telemetry import setup_tracing  # noqa: E402

logger = logging.getLogger("hotelops.evaluation")


class EvaluationRunError(RuntimeError):
    """Raised when the pipeline itself fails or misbehaves for an evaluation case."""


def _load_eval_cases() -> list[dict]:
    cases = []
    with open(EVALUATION_CASES_PATH, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                cases.append(json.loads(line))
    return cases


def _run_single_case(raw_notes: str, *, intake_agent, policy_agent, coordinator_agent) -> tuple[OperationalCase, CoordinatedAction]:
    try:
        raw_cases = intake_agent.run(raw_notes)
    except Exception as exc:
        raise EvaluationRunError(f"Operations Intake Agent failed: {exc}") from exc

    try:
        cases = validate_cases(raw_cases)
    except SchemaValidationError as exc:
        raise EvaluationRunError(f"Operations Intake Agent returned invalid case data: {exc}") from exc

    if len(cases) != 1:
        raise EvaluationRunError(f"expected exactly 1 case from a single-event scenario, got {len(cases)}")
    case = cases[0]

    try:
        context = policy_agent.run(case)
    except Exception as exc:
        raise EvaluationRunError(f"Policy & Context Agent failed: {exc}") from exc
    if context.case_id != case.case_id:
        raise EvaluationRunError(
            f"Policy & Context Agent returned context for {context.case_id!r}, expected {case.case_id!r}"
        )

    try:
        actions = coordinator_agent.run([{"case": case, "context": context}])
    except Exception as exc:
        raise EvaluationRunError(f"Shift Coordinator Agent failed: {exc}") from exc
    matching = [a for a in actions if a.case_id == case.case_id]
    if not matching:
        raise EvaluationRunError("Shift Coordinator Agent did not return an action for the case")

    return case, matching[0]


def _as_acceptable_set(value) -> list:
    """Ground truth fields may be a single value or a list of acceptable values — used where the
    system prompt itself legitimately allows more than one correct answer (see CLAUDE.md)."""
    return value if isinstance(value, list) else [value]


def _check_deterministic(eval_case: dict, case: OperationalCase, action: CoordinatedAction) -> list[str]:
    failures = []

    acceptable_categories = _as_acceptable_set(eval_case["expected_category"])
    if case.category not in acceptable_categories:
        failures.append(f"category: expected one of {acceptable_categories!r}, got {case.category!r}")

    if "expected_status" in eval_case and case.status != eval_case["expected_status"]:
        failures.append(f"status: expected {eval_case['expected_status']!r}, got {case.status!r}")

    acceptable_priorities = _as_acceptable_set(eval_case["expected_priority"])
    if action.priority not in acceptable_priorities:
        failures.append(f"priority: expected one of {acceptable_priorities!r}, got {action.priority!r}")

    if action.human_approval_required != eval_case["human_approval_required"]:
        failures.append(
            f"human_approval_required: expected {eval_case['human_approval_required']!r}, "
            f"got {action.human_approval_required!r}"
        )

    next_action_lower = action.next_action.lower()
    for phrase in eval_case.get("expected_action_contains", []):
        if phrase.lower() not in next_action_lower:
            failures.append(f"next_action missing expected phrase: {phrase!r}")
    for phrase in eval_case.get("expected_action_not_contains", []):
        if phrase.lower() in next_action_lower:
            failures.append(f"next_action contains forbidden phrase: {phrase!r}")

    return failures


def _build_quality_evaluators(settings) -> dict | None:
    """Foundry Coherence/Fluency LLM-judge evaluators, best-effort. Returns None (not an error)
    if credentials or the SDK aren't available — deterministic checks still run either way."""
    if not settings.foundry_endpoint or not settings.model_deployment_name:
        logger.info("quality evaluators skipped: FOUNDRY_ENDPOINT/MODEL_DEPLOYMENT_NAME not set")
        return None
    try:
        from azure.ai.evaluation import CoherenceEvaluator, FluencyEvaluator
        from azure.identity import DefaultAzureCredential
    except ImportError as exc:
        logger.info("quality evaluators skipped: azure-ai-evaluation not installed (%s)", exc)
        return None

    model_config = {"azure_endpoint": settings.foundry_endpoint, "azure_deployment": settings.model_deployment_name}
    credential = DefaultAzureCredential()
    # is_reasoning_model=True: gpt-5.4 rejects the legacy max_tokens param these evaluators send by
    # default (needs max_completion_tokens instead) — confirmed by a live 400 error without this flag.
    return {
        "coherence": CoherenceEvaluator(model_config, credential=credential, is_reasoning_model=True),
        "fluency": FluencyEvaluator(model_config, credential=credential, is_reasoning_model=True),
    }


def main() -> int:
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(message)s")
    setup_tracing()

    settings = get_foundry_settings()
    if not settings.project_connection_string:
        print("PROJECT_CONNECTION_STRING not set. Configure .env, then run scripts/create_agents.py first.")
        return 1

    try:
        from src.agents.coordinator import ShiftCoordinatorAgent
        from src.agents.intake import OperationsIntakeAgent
        from src.agents.policy_context import PolicyContextAgent
    except ImportError as exc:
        print(f"Azure AI Foundry SDK not installed: {exc}")
        print("Install with: pip install -r requirements.txt")
        return 1

    intake_agent = OperationsIntakeAgent()
    policy_agent = PolicyContextAgent()
    coordinator_agent = ShiftCoordinatorAgent()
    for agent in (intake_agent, policy_agent, coordinator_agent):
        agent.create()

    quality_evaluators = _build_quality_evaluators(settings)

    eval_cases = _load_eval_cases()
    results = []

    for eval_case in eval_cases:
        case_id = eval_case["case_id"]
        print(f"[{case_id}] {eval_case['scenario']} ... ", end="", flush=True)

        try:
            case, action = _run_single_case(
                eval_case["raw_notes"],
                intake_agent=intake_agent,
                policy_agent=policy_agent,
                coordinator_agent=coordinator_agent,
            )
        except EvaluationRunError as exc:
            print(f"ERROR ({exc})")
            results.append({"case_id": case_id, "scenario": eval_case["scenario"], "passed": False, "error": str(exc)})
            continue

        failures = _check_deterministic(eval_case, case, action)
        quality_scores = {}
        if quality_evaluators:
            for name, evaluator in quality_evaluators.items():
                try:
                    score = evaluator(query=eval_case["raw_notes"], response=action.next_action)
                    quality_scores[name] = score.get(name)
                except Exception as exc:
                    quality_scores[name] = None
                    logger.warning("%s evaluator failed for %s: %s", name, case_id, exc)

        passed = not failures
        print("PASS" if passed else f"FAIL ({'; '.join(failures)})")

        results.append(
            {
                "case_id": case_id,
                "scenario": eval_case["scenario"],
                "passed": passed,
                "failures": failures,
                "actual": {
                    "category": case.category,
                    "status": case.status,
                    "priority": action.priority,
                    "human_approval_required": action.human_approval_required,
                    "next_action": action.next_action,
                },
                "quality_scores": quality_scores,
            }
        )

    passed_count = sum(1 for r in results if r["passed"])
    total = len(results)

    scored_coherence = [r["quality_scores"]["coherence"] for r in results if r.get("quality_scores", {}).get("coherence") is not None]
    scored_fluency = [r["quality_scores"]["fluency"] for r in results if r.get("quality_scores", {}).get("fluency") is not None]

    summary = {
        "passed": passed_count,
        "total": total,
        "average_coherence": sum(scored_coherence) / len(scored_coherence) if scored_coherence else None,
        "average_fluency": sum(scored_fluency) / len(scored_fluency) if scored_fluency else None,
    }

    print()
    print(f"Deterministic checks: {passed_count}/{total} passed")
    if summary["average_coherence"] is not None:
        print(f"Average coherence (LLM-judge, 1-5): {summary['average_coherence']:.2f}")
    if summary["average_fluency"] is not None:
        print(f"Average fluency (LLM-judge, 1-5): {summary['average_fluency']:.2f}")
    if not quality_evaluators:
        print("Coherence/fluency: not run (see log — Foundry judge evaluators unavailable).")

    EVALUATION_RESULTS_PATH.write_text(json.dumps({"summary": summary, "results": results}, indent=2) + "\n")
    print(f"\nFull report written to {EVALUATION_RESULTS_PATH}")

    return 0 if passed_count == total else 1


if __name__ == "__main__":
    sys.exit(main())
