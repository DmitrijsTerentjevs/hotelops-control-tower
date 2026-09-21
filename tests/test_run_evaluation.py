import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from run_evaluation import _check_deterministic  # noqa: E402
from src.schemas import CoordinatedAction, OperationalCase  # noqa: E402

CASE = OperationalCase(
    case_id="OPS-001",
    room="312",
    category="maintenance",
    summary="AC not working",
    status="open",
)
ACTION = CoordinatedAction(
    case_id="OPS-001",
    priority="high",
    owner="front_desk",
    next_action="Contact maintenance for an ETA and update the guest.",
    follow_up_required=True,
    handover_required=True,
    human_approval_required=False,
)


class TestCheckDeterministic(unittest.TestCase):
    def test_all_fields_matching_passes(self):
        eval_case = {
            "expected_category": "maintenance",
            "expected_priority": "high",
            "human_approval_required": False,
            "expected_action_contains": ["maintenance", "eta"],
            "expected_action_not_contains": ["compensation"],
        }
        self.assertEqual(_check_deterministic(eval_case, CASE, ACTION), [])

    def test_category_mismatch_fails(self):
        eval_case = {
            "expected_category": "transport",
            "expected_priority": "high",
            "human_approval_required": False,
        }
        failures = _check_deterministic(eval_case, CASE, ACTION)
        self.assertTrue(any("category" in f for f in failures))

    def test_priority_accepts_list_of_acceptable_values(self):
        eval_case = {
            "expected_category": "maintenance",
            "expected_priority": ["medium", "high"],
            "human_approval_required": False,
        }
        self.assertEqual(_check_deterministic(eval_case, CASE, ACTION), [])

    def test_category_accepts_list_of_acceptable_values(self):
        eval_case = {
            "expected_category": ["housekeeping", "maintenance"],
            "expected_priority": "high",
            "human_approval_required": False,
        }
        self.assertEqual(_check_deterministic(eval_case, CASE, ACTION), [])

    def test_category_list_rejects_value_outside_set(self):
        eval_case = {
            "expected_category": ["housekeeping", "transport"],
            "expected_priority": "high",
            "human_approval_required": False,
        }
        failures = _check_deterministic(eval_case, CASE, ACTION)
        self.assertTrue(any("category" in f for f in failures))

    def test_priority_list_rejects_value_outside_set(self):
        eval_case = {
            "expected_category": "maintenance",
            "expected_priority": ["low", "informational"],
            "human_approval_required": False,
        }
        failures = _check_deterministic(eval_case, CASE, ACTION)
        self.assertTrue(any("priority" in f for f in failures))

    def test_expected_status_checked_only_when_present(self):
        eval_case = {
            "expected_category": "maintenance",
            "expected_priority": "high",
            "human_approval_required": False,
            "expected_status": "ambiguous",
        }
        failures = _check_deterministic(eval_case, CASE, ACTION)
        self.assertTrue(any("status" in f for f in failures))

        eval_case_no_status = dict(eval_case)
        del eval_case_no_status["expected_status"]
        self.assertEqual(_check_deterministic(eval_case_no_status, CASE, ACTION), [])

    def test_forbidden_phrase_detected_case_insensitively(self):
        eval_case = {
            "expected_category": "maintenance",
            "expected_priority": "high",
            "human_approval_required": False,
            "expected_action_not_contains": ["CONTACT"],
        }
        failures = _check_deterministic(eval_case, CASE, ACTION)
        self.assertTrue(any("forbidden phrase" in f for f in failures))


if __name__ == "__main__":
    unittest.main()
