"""Creates/versions the three HotelOps agents in the configured Foundry project.

Usage:
    python scripts/create_agents.py

Requires PROJECT_CONNECTION_STRING and MODEL_DEPLOYMENT_NAME in .env (see .env.example) pointing
at an already-provisioned Foundry project — this script does not create Azure resources itself
(see AGENTS.md section 18: provisioning new/expensive infrastructure needs explicit human
approval, done outside this script). Records each created (agent_name, version) pair in
.foundry_agents.json so scripts/cleanup.py can delete only what this project created.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.config import FOUNDRY_AGENTS_MANIFEST_PATH, get_foundry_settings  # noqa: E402
from src.telemetry import setup_tracing  # noqa: E402


def main() -> int:
    setup_tracing()

    settings = get_foundry_settings()
    missing = [
        name
        for name, value in (
            ("PROJECT_CONNECTION_STRING", settings.project_connection_string),
            ("MODEL_DEPLOYMENT_NAME", settings.model_deployment_name),
        )
        if not value
    ]
    if missing:
        print(f"Missing required environment variables: {', '.join(missing)}")
        print("Copy .env.example to .env and point it at a provisioned Foundry project, then re-run.")
        return 1

    try:
        from src.agents.coordinator import ShiftCoordinatorAgent
        from src.agents.intake import OperationsIntakeAgent
        from src.agents.policy_context import PolicyContextAgent
    except ImportError as exc:
        print(f"Azure AI Foundry SDK not installed: {exc}")
        print("Install with: pip install -r requirements.txt")
        return 1

    manifest: dict[str, str] = {}
    for agent_cls in (OperationsIntakeAgent, PolicyContextAgent, ShiftCoordinatorAgent):
        agent = agent_cls()
        created = agent.create()
        manifest[created.name] = created.version
        print(f"Created {created.name} (version {created.version})")

    FOUNDRY_AGENTS_MANIFEST_PATH.write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"Wrote {FOUNDRY_AGENTS_MANIFEST_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
