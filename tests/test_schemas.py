import unittest

from src.schemas import (
    CoordinatedAction,
    OperationalCase,
    PolicyContext,
    PolicyEvidence,
    SchemaValidationError,
    validate_cases,
)


class TestOperationalCase(unittest.TestCase):
    def test_from_dict_minimal_case(self):
        case = OperationalCase.from_dict(
            {
                "case_id": "OPS-001",
                "room": "312",
                "category": "maintenance",
                "summary": "Air conditioning reported not working",
                "status": "open",
                "dependencies": ["maintenance"],
                "missing_information": ["maintenance ETA"],
            }
        )
        self.assertEqual(case.case_id, "OPS-001")
        self.assertEqual(case.room, "312")
        self.assertEqual(case.category, "maintenance")
        self.assertEqual(case.dependencies, ["maintenance"])
        self.assertEqual(case.missing_information, ["maintenance ETA"])

    def test_from_dict_defaults_optional_fields(self):
        case = OperationalCase.from_dict(
            {
                "case_id": "OPS-003",
                "category": "transport",
                "summary": "Taxi booked for 04:30",
                "status": "scheduled",
            }
        )
        self.assertIsNone(case.room)
        self.assertIsNone(case.due_time)
        self.assertEqual(case.dependencies, [])
        self.assertEqual(case.missing_information, [])

    def test_from_dict_rejects_unknown_category(self):
        with self.assertRaises(SchemaValidationError):
            OperationalCase.from_dict(
                {
                    "case_id": "OPS-004",
                    "category": "not_a_real_category",
                    "summary": "Something happened",
                    "status": "open",
                }
            )

    def test_from_dict_rejects_missing_required_field(self):
        with self.assertRaises(SchemaValidationError):
            OperationalCase.from_dict(
                {
                    "case_id": "OPS-005",
                    "category": "maintenance",
                    "status": "open",
                    # summary missing
                }
            )

    def test_from_dict_rejects_non_dict(self):
        with self.assertRaises(SchemaValidationError):
            OperationalCase.from_dict("not a dict")  # type: ignore[arg-type]


class TestValidateCases(unittest.TestCase):
    def test_validate_cases_accepts_wrapped_shape(self):
        cases = validate_cases(
            {
                "cases": [
                    {
                        "case_id": "OPS-001",
                        "room": "312",
                        "category": "maintenance",
                        "summary": "AC not working",
                        "status": "open",
                    },
                    {
                        "case_id": "OPS-002",
                        "room": "312",
                        "category": "guest_request",
                        "summary": "Late checkout requested",
                        "status": "pending",
                    },
                ]
            }
        )
        self.assertEqual(len(cases), 2)
        self.assertEqual(cases[0].case_id, "OPS-001")
        self.assertEqual(cases[1].case_id, "OPS-002")

    def test_validate_cases_accepts_bare_list(self):
        cases = validate_cases(
            [
                {
                    "case_id": "OPS-003",
                    "category": "transport",
                    "summary": "Taxi booked",
                    "status": "scheduled",
                }
            ]
        )
        self.assertEqual(len(cases), 1)

    def test_validate_cases_rejects_missing_cases_key(self):
        with self.assertRaises(SchemaValidationError):
            validate_cases({"not_cases": []})

    def test_validate_cases_fails_visibly_on_bad_case(self):
        with self.assertRaises(SchemaValidationError):
            validate_cases({"cases": [{"case_id": "OPS-001"}]})


class TestPolicyContext(unittest.TestCase):
    def test_from_dict_round_trip(self):
        context = PolicyContext.from_dict(
            {
                "case_id": "OPS-001",
                "policy_evidence": [
                    {"policy_id": "OPS-MNT-01", "summary": "Unresolved maintenance requires follow-up."}
                ],
                "operational_context": {"maintenance_ticket": "MNT-1042", "maintenance_status": "assigned"},
                "missing_information": ["maintenance ETA"],
            }
        )
        self.assertEqual(context.case_id, "OPS-001")
        self.assertEqual(len(context.policy_evidence), 1)
        self.assertIsInstance(context.policy_evidence[0], PolicyEvidence)
        self.assertEqual(context.operational_context["maintenance_ticket"], "MNT-1042")

    def test_from_dict_defaults_empty_collections(self):
        context = PolicyContext.from_dict({"case_id": "OPS-002"})
        self.assertEqual(context.policy_evidence, [])
        self.assertEqual(context.operational_context, {})
        self.assertEqual(context.missing_information, [])

    def test_to_dict_serializes_nested_evidence(self):
        context = PolicyContext.from_dict(
            {
                "case_id": "OPS-001",
                "policy_evidence": [{"policy_id": "OPS-MNT-01", "summary": "Follow-up required."}],
            }
        )
        as_dict = context.to_dict()
        self.assertEqual(as_dict["policy_evidence"], [{"policy_id": "OPS-MNT-01", "summary": "Follow-up required."}])


class TestCoordinatedAction(unittest.TestCase):
    def test_from_dict_valid_action(self):
        action = CoordinatedAction.from_dict(
            {
                "case_id": "OPS-001",
                "priority": "high",
                "owner": "front_desk",
                "next_action": "Contact maintenance for ETA and update guest",
                "follow_up_required": True,
                "handover_required": True,
                "human_approval_required": False,
            }
        )
        self.assertEqual(action.priority, "high")
        self.assertFalse(action.human_approval_required)

    def test_from_dict_rejects_unknown_priority(self):
        with self.assertRaises(SchemaValidationError):
            CoordinatedAction.from_dict(
                {
                    "case_id": "OPS-001",
                    "priority": "urgent",  # not a real priority value
                    "owner": "front_desk",
                    "next_action": "Do something",
                    "follow_up_required": True,
                    "handover_required": True,
                    "human_approval_required": False,
                }
            )

    def test_from_dict_rejects_non_bool_flag(self):
        with self.assertRaises(SchemaValidationError):
            CoordinatedAction.from_dict(
                {
                    "case_id": "OPS-001",
                    "priority": "high",
                    "owner": "front_desk",
                    "next_action": "Do something",
                    "follow_up_required": "yes",  # must be a real bool
                    "handover_required": True,
                    "human_approval_required": False,
                }
            )


if __name__ == "__main__":
    unittest.main()
