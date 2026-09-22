"""Offline regression checks: fake agents, no Azure requests."""
import json
import tempfile
import unittest
from pathlib import Path
from src.agents.coordinator import render_handover
from src.schemas import OperationalCase, PolicyContext, CoordinatedAction
from src.workflow import run_shift_handover, WorkflowError


def case(status='open', missing=None):
    return OperationalCase('OPS-1', 'maintenance', 'Heating issue', status,
                           room='210', missing_information=missing or [])


def action(priority='low', follow=False, approval=False, case_id='OPS-1'):
    return CoordinatedAction(case_id, priority, 'front_desk', 'Verify the record',
                             follow, True, approval)


class Intake:
    def __init__(self, cases): self.cases = cases
    def run(self, notes): return [c.to_dict() for c in self.cases]


class Policy:
    def __init__(self): self.references = []
    def run(self, c):
        self.references.append(c.reference_time)
        return PolicyContext(c.case_id, missing_information=['Verify arrival date'])


class Coordinator:
    def __init__(self, actions): self.actions = actions
    def run(self, enriched): return self.actions


class HandoverRegressions(unittest.TestCase):
    def test_resolved_and_closed_have_own_section(self):
        for status in ('resolved', 'closed'):
            text = render_handover([case(status)], [action()])
            self.assertIn('Heating issue', text.split('RESOLVED / CLOSED\n', 1)[1])
            self.assertNotIn('Heating issue', text.split('SCHEDULED\n', 1)[1].split('HUMAN APPROVAL\n', 1)[0])

    def test_high_priority_context_clarification_is_visible(self):
        c = case(missing=['Verify arrival date'])
        context = PolicyContext(c.case_id, missing_information=['Verify arrival date', 'Conflicting readiness'])
        text = render_handover([c], [action('high', True)], [context])
        self.assertNotIn('No cases need clarification.', text)
        index = text.split('NEEDS CLARIFICATION\n', 1)[1].split('FOLLOW-UP\n', 1)[0]
        self.assertIn('OPS-1', index)
        self.assertIn('Conflicting readiness', index)
        self.assertEqual(index.count('Verify arrival date'), 1)
        self.assertEqual(c.missing_information, ['Verify arrival date'])

    def test_approval_and_clarification_coexist(self):
        text = render_handover([case()], [action('high', True, True)],
                               [PolicyContext('OPS-1', missing_information=['Manager decision missing'])])
        self.assertIn('see HUMAN APPROVAL', text)
        self.assertNotIn('No cases need clarification.', text)

    def test_resolved_conflict_does_not_silently_reopen_case(self):
        text = render_handover([case('resolved')], [action(follow=True)],
                               [PolicyContext('OPS-1', missing_information=['Verify conflicting repair status'])])
        self.assertIn('Status: resolved', text)
        self.assertIn('see RESOLVED / CLOSED', text)

    def test_only_scheduled_cases_use_scheduled_section(self):
        text = render_handover([case()], [action()])
        self.assertIn('Heating issue', text.split('OTHER / INFORMATIONAL\n', 1)[1])
        scheduled = render_handover([case('scheduled')], [action()])
        self.assertIn('Heating issue', scheduled.split('SCHEDULED\n', 1)[1].split('HUMAN APPROVAL\n', 1)[0])

    def run_workflow(self, notes='', cases=None, actions=None, debug_dir=''):
        policy = Policy()
        result = run_shift_handover(notes, intake_agent=Intake(cases if cases is not None else [case()]),
            policy_agent=policy, coordinator_agent=Coordinator(actions if actions is not None else [action()]),
            debug_dir=debug_dir)
        return result, policy

    def test_reference_time_and_snapshots(self):
        with tempfile.TemporaryDirectory() as root:
            result, policy = self.run_workflow('SHIFT HANDOVER\nRecorded at: 2026-09-22 18:00 hotel local time.\n', debug_dir=root)
            self.assertEqual(policy.references, ['2026-09-22 18:00 hotel local time'])
            run = next(Path(root).iterdir())
            self.assertEqual(len(list(run.glob('*.json'))), 5)
            enriched = json.loads((run/'02-enriched.json').read_text())
            self.assertEqual(enriched[0]['context']['missing_information'], ['Verify arrival date'])
            self.assertIn('Verify arrival date', result.text)
            self.run_workflow(debug_dir=root)
            self.assertEqual(len(list(Path(root).iterdir())), 2)

    def test_no_reference_date_is_invented(self):
        _, policy = self.run_workflow('Arrival today')
        self.assertEqual(policy.references, [None])

    def test_duplicate_input_ids_rejected(self):
        with self.assertRaisesRegex(WorkflowError, 'duplicate case IDs'):
            self.run_workflow(cases=[case(), case()])

    def test_bad_action_ids_rejected(self):
        for actions in ([], [action(), action()], [action(), action(case_id='UNKNOWN')]):
            with self.assertRaises(WorkflowError):
                self.run_workflow(actions=actions)

    def test_completed_policy_evidence_survives_later_failure(self):
        class FailingPolicy:
            def run(self, c):
                if c.case_id == 'OPS-2': raise RuntimeError('test failure')
                return PolicyContext(c.case_id)
        second = case()
        second.case_id = 'OPS-2'
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(WorkflowError):
                run_shift_handover('', intake_agent=Intake([case(), second]),
                    policy_agent=FailingPolicy(), coordinator_agent=Coordinator([]), debug_dir=root)
            run = next(Path(root).iterdir())
            self.assertEqual(len(json.loads((run/'02-enriched.json').read_text())), 1)

if __name__ == '__main__':
    unittest.main()
