"""End-to-end HotelOps Control Tower orchestration (AGENTS.md sections 10-11).

Agents are injected rather than constructed here, so the pipeline can be exercised with fakes in
tests (see tests/test_workflow.py) as well as with real, already-created Foundry agents (see
scripts/run_demo.py). Every stage validates its upstream input and fails visibly — via
WorkflowError, logged — rather than passing through or inventing substitute data, per section 10.
"""

from __future__ import annotations

import datetime
import logging
import json
import os
import re
import tempfile
from pathlib import Path

from src.agents.coordinator import render_handover
from src.schemas import FinalHandover, SchemaValidationError, validate_cases

logger = logging.getLogger("hotelops.workflow")


class WorkflowError(RuntimeError):
    """Raised when a workflow stage fails or returns data that cannot be trusted downstream."""


def run_shift_handover(raw_notes: str, *, intake_agent, policy_agent, coordinator_agent, debug_dir: str | None = None) -> FinalHandover:
    """Runs Operations Intake -> Policy & Context -> Shift Coordinator over raw shift notes.

    intake_agent, policy_agent, coordinator_agent must already be create()'d and expose .run(...)
    matching src/agents/{intake,policy_context,coordinator}.py.
    """
    # Opt-in snapshots; each run gets a new directory so prior evidence survives.
    debug_root = debug_dir if debug_dir is not None else os.getenv("HOTELOPS_DEBUG_DIR")
    run_dir = None
    if debug_root:
        root = Path(debug_root)
        root.mkdir(parents=True, exist_ok=True)
        run_dir = Path(tempfile.mkdtemp(prefix="run-", dir=root))

    def snapshot(name, value):
        if run_dir is not None:
            target = run_dir / name
            temporary = target.with_suffix(".tmp")
            temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
            temporary.replace(target)

    # The demo has an explicit header. Never infer its date from the machine clock.
    match = re.search(
        r"^Recorded at:\s*(\d{4}-\d{2}-\d{2} \d{2}:\d{2}) hotel local time\.?\s*$",
        raw_notes, re.MULTILINE,
    )
    reference_time = None
    if match:
        try:
            datetime.datetime.strptime(match.group(1), "%Y-%m-%d %H:%M")
        except ValueError as exc:
            raise WorkflowError("Invalid Recorded at timestamp") from exc
        reference_time = match.group(1) + " hotel local time"
    snapshot("00-input.json", {"raw_notes": raw_notes, "reference_time": reference_time})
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

    case_ids = [case.case_id for case in cases]
    if len(set(case_ids)) != len(case_ids):
        raise WorkflowError("Operations Intake Agent returned duplicate case IDs")
    for case in cases:
        case.reference_time = reference_time
    snapshot("01-intake.json", [case.to_dict() for case in cases])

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
        snapshot("02-enriched.json", [
            {"case": item["case"].to_dict(), "context": item["context"].to_dict()}
            for item in enriched
        ])
        logger.info("stage=policy_context status=done case_id=%s", case.case_id)

    logger.info("stage=coordinator status=start case_count=%d", len(enriched))
    try:
        actions = coordinator_agent.run(enriched)
    except Exception as exc:
        logger.error("stage=coordinator status=error error=%s", exc)
        raise WorkflowError(f"Shift Coordinator Agent failed: {exc}") from exc

    snapshot("03-actions.json", [action.to_dict() for action in actions])
    returned_ids = [action.case_id for action in actions]
    if len(set(returned_ids)) != len(returned_ids):
        raise WorkflowError("Shift Coordinator Agent returned duplicate action case IDs")
    unexpected = set(returned_ids) - set(case_ids)
    if unexpected:
        raise WorkflowError(f"Shift Coordinator Agent returned unknown case IDs: {sorted(unexpected)}")
    action_case_ids = set(returned_ids)
    missing = [case.case_id for case in cases if case.case_id not in action_case_ids]
    if missing:
        raise WorkflowError(f"Shift Coordinator Agent did not return actions for cases: {missing}")
    logger.info("stage=coordinator status=done")

    handover = FinalHandover(
        generated_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        actions=actions,
        text=render_handover(cases, actions, [item["context"] for item in enriched]),
    )
    snapshot("04-handover.json", handover.to_dict())
    if run_dir is not None:
        logger.info("debug_artifacts=%s", run_dir.resolve())
    logger.info("stage=workflow status=done")
    return handover
