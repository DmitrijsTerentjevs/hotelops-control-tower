"""Shared paths and environment configuration.

Stays free of third-party imports at module level (python-dotenv is optional, loaded lazily in
load_env()) so src/schemas.py and src/tools.py keep working with zero dependencies installed.
"""

import os
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = REPO_ROOT / "data"

HOTEL_POLICIES_PATH = DATA_DIR / "hotel_policies.json"
ROOM_CONTEXT_PATH = DATA_DIR / "room_context.json"
DEMO_SHIFT_NOTES_PATH = DATA_DIR / "demo_shift_notes.txt"
EVALUATION_CASES_PATH = DATA_DIR / "evaluation_cases.jsonl"
EVALUATION_RESULTS_PATH = DATA_DIR / "evaluation_results.json"

ENV_PATH = REPO_ROOT / ".env"
FOUNDRY_AGENTS_MANIFEST_PATH = REPO_ROOT / ".foundry_agents.json"


def load_env() -> None:
    """Load .env into the process environment, if python-dotenv is installed and .env exists."""
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    load_dotenv(ENV_PATH)


@dataclass
class FoundrySettings:
    project_connection_string: str | None
    foundry_endpoint: str | None
    model_deployment_name: str | None
    appinsights_connection_string: str | None
    genai_tracing_enabled: bool


def get_foundry_settings() -> FoundrySettings:
    """Read Foundry/Azure Monitor settings from the environment, loading .env first if possible."""
    load_env()
    return FoundrySettings(
        project_connection_string=os.getenv("PROJECT_CONNECTION_STRING") or None,
        foundry_endpoint=os.getenv("FOUNDRY_ENDPOINT") or None,
        model_deployment_name=os.getenv("MODEL_DEPLOYMENT_NAME") or None,
        appinsights_connection_string=os.getenv("APPLICATIONINSIGHTS_CONNECTION_STRING") or None,
        genai_tracing_enabled=os.getenv("AZURE_EXPERIMENTAL_ENABLE_GENAI_TRACING") == "true",
    )
