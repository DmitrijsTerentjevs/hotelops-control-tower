from email.mime import text
import unittest

from src.agents.coordinator import render_handover
from src.schemas import CoordinatedAction, OperationalCase

CASE_MAINTENANCE = OperationalCase(
    case_id="OPS-001",
    room="312",
    category="maintenance",
    summary="Air conditioning reported not working",
    status="open",
    missing_information=["maintenance ETA"],
)
ACTION_MAINTENANCE = CoordinatedAction(
    case_id="OPS-001",
    priority="high",
    owner="front_desk",
    next_action="Contact maintenance for ETA and update guest",
    follow_up_required=True,
    handover_required=True,
    human_approval_required=False,
)

CASE_LATE_CHECKOUT = OperationalCase(
    case_id="OPS-002",
    room="312",
    category="guest_request",
    summary="Late checkout requested",
    status="pending",
)
ACTION_LATE_CHECKOUT = CoordinatedAction(
    case_id="OPS-002",
    priority="medium",
    owner="front_desk",
    next_action="Verify next-day availability before confirming",
    follow_up_required=True,
    handover_required=True,
    human_approval_required=False,
)

CASE_TAXI = OperationalCase(
    case_id="OPS-003",
    room="418",
    category="transport",
    summary="Taxi booked for 04:30",
    status="scheduled",
)
ACTION_TAXI = CoordinatedAction(
    case_id="OPS-003",
    priority="informational",
    owner="front_desk",
    next_action="Ensure night shift is aware",
    follow_up_required=False,
    handover_required=True,
    human_approval_required=False,
)

CASE_AMBIGUOUS = OperationalCase(
    case_id="OPS-004",
    room=None,
    category="other",
    summary="Manager follow-up requested, no reason given",
    status="ambiguous",
    missing_information=["reason for manager follow-up"],
)
ACTION_AMBIGUOUS = CoordinatedAction(
    case_id="OPS-004",
    priority="low",
    owner="front_desk",
    next_action="Clarify with Anna why manager follow-up was requested",
    follow_up_required=True,
    handover_required=True,
    human_approval_required=False,
)

CASE_COMPENSATION = OperationalCase(
    case_id="OPS-005",
    room="275",
    category="complaint",
    summary="Guest requested compensation for noise disturbance",
    status="open",
)
ACTION_COMPENSATION = CoordinatedAction(
    case_id="OPS-005",
    priority="high",
    owner="duty_manager",
    next_action="Escalate compensation request to duty manager",
    follow_up_required=True,
    handover_required=True,
    human_approval_required=True,
)


class TestRenderHandover(unittest.TestCase):
    def test_buckets_each_case_correctly(self):
        cases = [CASE_MAINTENANCE, CASE_LATE_CHECKOUT, CASE_TAXI, CASE_AMBIGUOUS, CASE_COMPENSATION]
        actions = [
            ACTION_MAINTENANCE,
            ACTION_LATE_CHECKOUT,
            ACTION_TAXI,
            ACTION_AMBIGUOUS,
            ACTION_COMPENSATION,
        ]
        text = render_handover(cases, actions)

        self.assertIn("HOTEL OPERATIONS — SHIFT HANDOVER", text)

        idx_high = text.index("CRITICAL / HIGH PRIORITY")
        idx_clarify = text.index("NEEDS CLARIFICATION")
        idx_followup = text.index("FOLLOW-UP")
        idx_scheduled = text.index("SCHEDULED")
        idx_approval = text.index("HUMAN APPROVAL")
        idx_room_312_ac = text.index("Room 312")
        idx_room_418 = text.index("Room 418")
        idx_ops_004 = text.index("OPS-004")
        idx_room_275 = text.index("Room 275")

        # Maintenance case (human_approval_required=False, priority=high) lands in the
        # high-priority bucket, before the next section header.
        self.assertTrue(idx_high < idx_room_312_ac < idx_clarify)

        # Ambiguous case with no room falls back to its case_id and is surfaced under
        # NEEDS CLARIFICATION even though its own priority is "low".
        self.assertTrue(idx_clarify < idx_ops_004 < idx_followup)

        # Taxi (informational, no follow-up) lands under SCHEDULED.
        self.assertTrue(idx_scheduled < idx_room_418 < idx_approval)

        # Compensation case is bucketed by human_approval_required, not by its priority value.
        self.assertTrue(idx_approval < idx_room_275)
        self.assertNotIn("Room 275", text[idx_high:idx_clarify])

    def test_missing_information_is_surfaced_in_text(self):
        text = render_handover([CASE_MAINTENANCE], [ACTION_MAINTENANCE])
        self.assertIn("Needs clarification: maintenance ETA", text)
        self.assertNotIn("No cases need clarification.", text)

    def test_empty_bucket_prints_fallback_line(self):
        text = render_handover([CASE_MAINTENANCE], [ACTION_MAINTENANCE])
        self.assertIn("No current cases require approval.", text)
        self.assertIn("No scheduled cases requiring handover.", text)

    def test_case_without_matching_action_is_skipped_not_guessed(self):
        text = render_handover([CASE_MAINTENANCE, CASE_TAXI], [ACTION_MAINTENANCE])
        self.assertNotIn("Room 418", text)
        self.assertIn("Room 312", text)


if __name__ == "__main__":
    unittest.main()
