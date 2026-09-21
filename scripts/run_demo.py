"""Runs the full HotelOps Control Tower pipeline over data/demo_shift_notes.txt and prints the
resulting shift handover.

Usage:
    python scripts/run_demo.py

Requires the three agents to already exist in the configured Foundry project — run
scripts/create_agents.py first.
"""

import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.config import DEMO_SHIFT_NOTES_PATH, get_foundry_settings  # noqa: E402
from src.telemetry import setup_tracing  # noqa: E402
from src.workflow import WorkflowError, run_shift_handover  # noqa: E402


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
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

    raw_notes = DEMO_SHIFT_NOTES_PATH.read_text()

    try:
        handover = run_shift_handover(
            raw_notes,
            intake_agent=intake_agent,
            policy_agent=policy_agent,
            coordinator_agent=coordinator_agent,
        )
    except WorkflowError as exc:
        print(f"Workflow failed: {exc}")
        return 1

    print(handover.text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
