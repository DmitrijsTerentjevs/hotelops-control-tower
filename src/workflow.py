"""End-to-end HotelOps Control Tower orchestration (AGENTS.md sections 10-11).

Agents are injected rather than constructed here, so the pipeline can be exercised with fakes in
tests (see tests/test_workflow.py) as well as with real, already-created Foundry agents (see
scripts/run_demo.py). Every stage validates its upstream input and fails visibly — via
WorkflowError, logged — rather than passing through or inventing substitute data, per section 10.
"""

from __future__ import annotations

import datetime
import logging

from src.agents.coordinator import render_handover
from src.schemas import FinalHandover, SchemaValidationError, validate_cases

logger = logging.getLogger("hotelops.workflow")


class WorkflowError(RuntimeError):
    """Raised when a workflow stage fails or returns data that cannot be trusted downstream."""


def run_shift_handover(raw_notes: str, *, intake_agent, policy_agent, coordinator_agent) -> FinalHandover:
    """Runs Operations Intake -> Policy & Context -> Shift Coordinator over raw shift notes.

    intake_agent, policy_agent, coordinator_agent must already be create()'d and expose .run(...)
    matching src/agents/{intake,policy_context,coordinator}.py.
    """
    logger.info("stage=intake status=start")
    try:
        raw_cases = intake_agent.run(raw_notes)
    except Exception as exc:
        logger.error("stage=intake status=error error=%s", exc)
        raise WorkflowError(f"Operations Intake Agent failed: {exc}") from exc

    try:
        cases = validate_cases(raw_cases)
    except SchemaValidationError as exc:
        logger.error("stage=intake status=invalid_output error=%s", exc)
        raise WorkflowError(f"Operations Intake Agent returned invalid case data: {exc}") from exc
    logger.info("stage=intake status=done case_count=%d", len(cases))

    enriched: list[dict] = []
    for case in cases:
        logger.info("stage=policy_context status=start case_id=%s", case.case_id)
        try:
            context = policy_agent.run(case)
        except Exception as exc:
            logger.error("stage=policy_context status=error case_id=%s error=%s", case.case_id, exc)
            raise WorkflowError(f"Policy & Context Agent failed on {case.case_id}: {exc}") from exc

        if context.case_id != case.case_id:
            raise WorkflowError(
                f"Policy & Context Agent returned context for {context.case_id!r} while enriching "
                f"{case.case_id!r}"
            )

        enriched.append({"case": case, "context": context})
        logger.info("stage=policy_context status=done case_id=%s", case.case_id)

    logger.info("stage=coordinator status=start case_count=%d", len(enriched))
    try:
        actions = coordinator_agent.run(enriched)
    except Exception as exc:
        logger.error("stage=coordinator status=error error=%s", exc)
        raise WorkflowError(f"Shift Coordinator Agent failed: {exc}") from exc

    action_case_ids = {action.case_id for action in actions}
    missing = [case.case_id for case in cases if case.case_id not in action_case_ids]
    if missing:
        raise WorkflowError(f"Shift Coordinator Agent did not return actions for cases: {missing}")
    logger.info("stage=coordinator status=done")

    handover = FinalHandover(
        generated_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        actions=actions,
        text=render_handover(cases, actions),
    )
    logger.info("stage=workflow status=done")
    return handover
