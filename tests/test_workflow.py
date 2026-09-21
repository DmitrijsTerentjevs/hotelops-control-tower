import unittest

from src.schemas import CoordinatedAction, PolicyContext
from src.workflow import WorkflowError, run_shift_handover

RAW_CASES = {
    "cases": [
        {
            "case_id": "OPS-001",
            "room": "312",
            "category": "maintenance",
            "summary": "Air conditioning reported not working",
            "status": "open",
            "missing_information": ["maintenance ETA"],
        },
        {
            "case_id": "OPS-002",
            "room": "418",
            "category": "transport",
            "summary": "Taxi booked for 04:30",
            "status": "scheduled",
        },
    ]
}


def _action_for(case_id: str, **overrides) -> CoordinatedAction:
    defaults = dict(
        case_id=case_id,
        priority="high",
        owner="front_desk",
        next_action="Do the thing",
        follow_up_required=True,
        handover_required=True,
        human_approval_required=False,
    )
    defaults.update(overrides)
    return CoordinatedAction(**defaults)


class FakeIntakeAgent:
    def __init__(self, output=None, error=None):
        self.output = output if output is not None else RAW_CASES
        self.error = error

    def run(self, raw_notes: str):
        if self.error:
            raise self.error
        return self.output


class FakePolicyAgent:
    def __init__(self, case_id_override: dict | None = None):
        self.case_id_override = case_id_override or {}

    def run(self, case) -> PolicyContext:
        returned_case_id = self.case_id_override.get(case.case_id, case.case_id)
        return PolicyContext.from_dict({"case_id": returned_case_id, "operational_context": {}})


class FakeCoordinatorAgent:
    def __init__(self, skip_case_ids: set[str] | None = None):
        self.skip_case_ids = skip_case_ids or set()

    def run(self, enriched_cases):
        return [
            _action_for(item["case"].case_id)
            for item in enriched_cases
            if item["case"].case_id not in self.skip_case_ids
        ]


class TestRunShiftHandover(unittest.TestCase):
    def test_happy_path_produces_final_handover(self):
        handover = run_shift_handover(
            "raw notes",
            intake_agent=FakeIntakeAgent(),
            policy_agent=FakePolicyAgent(),
            coordinator_agent=FakeCoordinatorAgent(),
        )
        self.assertEqual(len(handover.actions), 2)
        self.assertIn("HOTEL OPERATIONS", handover.text)
        self.assertIn("Room 312", handover.text)
        self.assertIn("Room 418", handover.text)
        self.assertTrue(handover.generated_at)

    def test_intake_agent_exception_fails_visibly(self):
        with self.assertRaises(WorkflowError) as ctx:
            run_shift_handover(
                "raw notes",
                intake_agent=FakeIntakeAgent(error=RuntimeError("boom")),
                policy_agent=FakePolicyAgent(),
                coordinator_agent=FakeCoordinatorAgent(),
            )
        self.assertIn("Operations Intake Agent failed", str(ctx.exception))

    def test_intake_agent_invalid_output_fails_visibly(self):
        with self.assertRaises(WorkflowError) as ctx:
            run_shift_handover(
                "raw notes",
                intake_agent=FakeIntakeAgent(output={"cases": [{"case_id": "OPS-001"}]}),
                policy_agent=FakePolicyAgent(),
                coordinator_agent=FakeCoordinatorAgent(),
            )
        self.assertIn("invalid case data", str(ctx.exception))

    def test_policy_agent_case_id_mismatch_fails_visibly(self):
        with self.assertRaises(WorkflowError) as ctx:
            run_shift_handover(
                "raw notes",
                intake_agent=FakeIntakeAgent(),
                policy_agent=FakePolicyAgent(case_id_override={"OPS-001": "OPS-999"}),
                coordinator_agent=FakeCoordinatorAgent(),
            )
        self.assertIn("returned context for", str(ctx.exception))

    def test_coordinator_missing_case_fails_visibly(self):
        with self.assertRaises(WorkflowError) as ctx:
            run_shift_handover(
                "raw notes",
                intake_agent=FakeIntakeAgent(),
                policy_agent=FakePolicyAgent(),
                coordinator_agent=FakeCoordinatorAgent(skip_case_ids={"OPS-002"}),
            )
        self.assertIn("did not return actions for cases", str(ctx.exception))
        self.assertIn("OPS-002", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
