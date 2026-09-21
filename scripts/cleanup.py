"""Deletes only the Foundry agent versions this project created.

Usage:
    python scripts/cleanup.py

Reads .foundry_agents.json (written by scripts/create_agents.py) and deletes exactly the
(agent_name, version) pairs listed there via the confirmed agents.delete_version SDK call —
never a broader sweep — per AGENTS.md section 18 ("Cleanup scripts must delete only
project-created agent versions or resources that are clearly owned by this project.").
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.config import FOUNDRY_AGENTS_MANIFEST_PATH, get_foundry_settings  # noqa: E402


def main() -> int:
    if not FOUNDRY_AGENTS_MANIFEST_PATH.exists():
        print(f"No {FOUNDRY_AGENTS_MANIFEST_PATH.name} manifest found; nothing to clean up.")
        return 0

    settings = get_foundry_settings()
    if not settings.project_connection_string:
        print("PROJECT_CONNECTION_STRING not set; cannot clean up.")
        return 1

    try:
        from azure.ai.projects import AIProjectClient
        from azure.identity import DefaultAzureCredential
    except ImportError as exc:
        print(f"Azure AI Foundry SDK not installed: {exc}")
        print("Install with: pip install -r requirements.txt")
        return 1

    manifest: dict[str, str] = json.loads(FOUNDRY_AGENTS_MANIFEST_PATH.read_text())

    client = AIProjectClient(endpoint=settings.project_connection_string, credential=DefaultAzureCredential())
    remaining: dict[str, str] = {}
    for agent_name, version in manifest.items():
        try:
            client.agents.delete_version(agent_name=agent_name, agent_version=version)
            print(f"Deleted {agent_name} v{version}")
        except Exception as exc:
            remaining[agent_name] = version
            print(f"Failed to delete {agent_name} v{version}: {exc}")
    client.close()

    if remaining:
        FOUNDRY_AGENTS_MANIFEST_PATH.write_text(json.dumps(remaining, indent=2) + "\n")
        print(f"{len(remaining)} agent version(s) could not be deleted; manifest updated.")
        return 1

    FOUNDRY_AGENTS_MANIFEST_PATH.unlink()
    print("All tracked agent versions deleted; manifest removed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
