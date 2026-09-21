"""Deterministic business tools used by the Policy & Context Agent.

These are plain functions, independent of any LLM/agent framework, so they can be unit
tested directly and wrapped as Foundry FunctionTools later (see AGENTS.md section 8).
They read synthetic JSON data files and must never fabricate a result: an unknown
policy topic or room number returns a "not found" shape instead of raising or guessing.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from src.config import HOTEL_POLICIES_PATH, ROOM_CONTEXT_PATH

# Foundry FunctionTool parameter schemas, in plain dict form so this module stays free of any
# azure.ai.projects import. src/agents/policy_context.py wraps these as FunctionTool(**schema).
LOOKUP_POLICY_TOOL_SCHEMA = {
    "name": "lookup_policy",
    "description": (
        "Look up an authoritative hotel policy by topic. Returns found: false (never a guess) "
        "if the topic is not on file."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "policy_topic": {
                "type": "string",
                "description": "The policy topic key, e.g. 'maintenance_escalation', 'late_checkout', 'compensation'.",
            }
        },
        "required": ["policy_topic"],
        "additionalProperties": False,
    },
}

GET_ROOM_CONTEXT_TOOL_SCHEMA = {
    "name": "get_room_context",
    "description": (
        "Look up current synthetic operational context (occupancy, maintenance ticket/status, "
        "next arrival) for a room. Returns found: false (never a guess) if the room is not on file."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "room_number": {
                "type": "string",
                "description": "The room number to look up, e.g. '312'.",
            }
        },
        "required": ["room_number"],
        "additionalProperties": False,
    },
}


class DataFileError(RuntimeError):
    """Raised when a required synthetic data file is missing or not valid JSON."""


def _load_json(path: Path) -> dict[str, Any]:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError as exc:
        raise DataFileError(f"Data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataFileError(f"Data file is not valid JSON: {path} ({exc})") from exc


def lookup_policy(policy_topic: str, *, policies_path: Path = HOTEL_POLICIES_PATH) -> dict[str, Any]:
    """Look up an authoritative hotel policy by topic.

    Returns a structured result with ``found`` indicating whether the topic exists in
    ``data/hotel_policies.json``. Unknown topics return ``found: False`` and null fields
    rather than an invented policy.
    """
    policies = _load_json(policies_path)
    policy = policies.get(policy_topic)

    if policy is None:
        return {
            "policy_topic": policy_topic,
            "found": False,
            "policy_id": None,
            "rule": None,
        }

    return {
        "policy_topic": policy_topic,
        "found": True,
        "policy_id": policy.get("policy_id"),
        "rule": policy.get("rule"),
        **{k: v for k, v in policy.items() if k not in {"policy_id", "rule"}},
    }


def get_room_context(room_number: str, *, room_context_path: Path = ROOM_CONTEXT_PATH) -> dict[str, Any]:
    """Look up current synthetic operational context for a room.

    Returns a structured result with ``found`` indicating whether the room exists in
    ``data/room_context.json``. Unknown rooms return ``found: False`` and null fields
    rather than invented occupancy or maintenance state.
    """
    rooms = _load_json(room_context_path)
    room = rooms.get(str(room_number))

    if room is None:
        return {
            "room_number": room_number,
            "found": False,
            "occupied": None,
            "maintenance_ticket": None,
            "maintenance_status": None,
            "next_arrival": None,
        }

    return {
        "room_number": room_number,
        "found": True,
        "occupied": room.get("occupied"),
        "maintenance_ticket": room.get("maintenance_ticket"),
        "maintenance_status": room.get("maintenance_status"),
        "next_arrival": room.get("next_arrival"),
    }
