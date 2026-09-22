"""Structured contracts passed between HotelOps Control Tower workflow stages.

Plain dataclasses are used instead of a validation framework: the schemas are small,
dependency-free, and the workflow only needs to reject malformed upstream output early
and explicitly (see AGENTS.md section 10 — "fail visibly, do not silently invent data").
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any, Optional

CASE_CATEGORIES = frozenset(
    {
        "maintenance",
        "guest_request",
        "complaint",
        "transport",
        "wake_up",
        "room_status",
        "payment",
        "lost_and_found",
        "housekeeping",
        "arrival",
        "departure",
        "incident",
        "other",
    }
)

CASE_STATUSES = frozenset({"open", "pending", "scheduled", "resolved", "closed", "ambiguous"})

PRIORITIES = frozenset({"critical", "high", "medium", "low", "informational"})


class SchemaValidationError(ValueError):
    """Raised when upstream data does not conform to a workflow contract."""


def _require_str(data: dict, key: str, context: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise SchemaValidationError(f"{context}: field '{key}' must be a non-empty string, got {value!r}")
    return value


def _require_choice(data: dict, key: str, choices: frozenset, context: str) -> str:
    value = _require_str(data, key, context)
    if value not in choices:
        raise SchemaValidationError(
            f"{context}: field '{key}' has value {value!r}, expected one of {sorted(choices)}"
        )
    return value


def _optional_str_list(data: dict, key: str, context: str) -> list[str]:
    value = data.get(key, [])
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise SchemaValidationError(f"{context}: field '{key}' must be a list of strings, got {value!r}")
    return list(value)


def _require_bool(data: dict, key: str, context: str) -> bool:
    value = data.get(key)
    if not isinstance(value, bool):
        raise SchemaValidationError(f"{context}: field '{key}' must be a boolean, got {value!r}")
    return value


@dataclass
class OperationalCase:
    """A single normalized operational case produced by the Operations Intake Agent."""

    case_id: str
    category: str
    summary: str
    status: str
    room: Optional[str] = None
    due_time: Optional[str] = None
    dependencies: list[str] = field(default_factory=list)
    missing_information: list[str] = field(default_factory=list)

    reference_time: Optional[str] = None

    @staticmethod
    def from_dict(data: dict[str, Any]) -> "OperationalCase":
        if not isinstance(data, dict):
            raise SchemaValidationError(f"OperationalCase: expected an object, got {type(data).__name__}")
        case_id = _require_str(data, "case_id", "OperationalCase")
        context = f"OperationalCase[{case_id}]"
        return OperationalCase(
            case_id=case_id,
            category=_require_choice(data, "category", CASE_CATEGORIES, context),
            summary=_require_str(data, "summary", context),
            status=_require_choice(data, "status", CASE_STATUSES, context),
            reference_time=data.get("reference_time"),
            room=data.get("room"),
            due_time=data.get("due_time"),
            dependencies=_optional_str_list(data, "dependencies", context),
            missing_information=_optional_str_list(data, "missing_information", context),
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def validate_cases(raw: dict[str, Any] | list[Any]) -> list[OperationalCase]:
    """Validate the Operations Intake Agent's output into a list of OperationalCase.

    Accepts either ``{"cases": [...]}`` (the Intake Agent's conceptual output shape) or a
    bare list of case dicts. Raises SchemaValidationError on the first malformed case.
    """
    if isinstance(raw, dict):
        cases = raw.get("cases")
        if cases is None:
            raise SchemaValidationError("validate_cases: expected a 'cases' key in the input object")
    elif isinstance(raw, list):
        cases = raw
    else:
        raise SchemaValidationError(f"validate_cases: expected an object or list, got {type(raw).__name__}")

    if not isinstance(cases, list):
        raise SchemaValidationError(f"validate_cases: 'cases' must be a list, got {type(cases).__name__}")

    return [OperationalCase.from_dict(case) for case in cases]


@dataclass
class PolicyEvidence:
    """A single policy rule cited in support of a case's handling."""

    policy_id: str
    summary: str

    @staticmethod
    def from_dict(data: dict[str, Any]) -> "PolicyEvidence":
        if not isinstance(data, dict):
            raise SchemaValidationError(f"PolicyEvidence: expected an object, got {type(data).__name__}")
        return PolicyEvidence(
            policy_id=_require_str(data, "policy_id", "PolicyEvidence"),
            summary=_require_str(data, "summary", "PolicyEvidence"),
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PolicyContext:
    """The Policy & Context Agent's enrichment of a single OperationalCase."""

    case_id: str
    policy_evidence: list[PolicyEvidence] = field(default_factory=list)
    operational_context: dict[str, Any] = field(default_factory=dict)
    missing_information: list[str] = field(default_factory=list)

    @staticmethod
    def from_dict(data: dict[str, Any]) -> "PolicyContext":
        if not isinstance(data, dict):
            raise SchemaValidationError(f"PolicyContext: expected an object, got {type(data).__name__}")
        case_id = _require_str(data, "case_id", "PolicyContext")
        context = f"PolicyContext[{case_id}]"

        raw_evidence = data.get("policy_evidence", [])
        if not isinstance(raw_evidence, list):
            raise SchemaValidationError(f"{context}: field 'policy_evidence' must be a list, got {raw_evidence!r}")

        raw_operational_context = data.get("operational_context", {})
        if not isinstance(raw_operational_context, dict):
            raise SchemaValidationError(
                f"{context}: field 'operational_context' must be an object, got {raw_operational_context!r}"
            )

        return PolicyContext(
            case_id=case_id,
            policy_evidence=[PolicyEvidence.from_dict(item) for item in raw_evidence],
            operational_context=dict(raw_operational_context),
            missing_information=_optional_str_list(data, "missing_information", context),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "policy_evidence": [item.to_dict() for item in self.policy_evidence],
            "operational_context": self.operational_context,
            "missing_information": self.missing_information,
        }


@dataclass
class CoordinatedAction:
    """The Shift Coordinator Agent's decision for a single case."""

    case_id: str
    priority: str
    owner: str
    next_action: str
    follow_up_required: bool
    handover_required: bool
    human_approval_required: bool

    @staticmethod
    def from_dict(data: dict[str, Any]) -> "CoordinatedAction":
        if not isinstance(data, dict):
            raise SchemaValidationError(f"CoordinatedAction: expected an object, got {type(data).__name__}")
        case_id = _require_str(data, "case_id", "CoordinatedAction")
        context = f"CoordinatedAction[{case_id}]"
        return CoordinatedAction(
            case_id=case_id,
            priority=_require_choice(data, "priority", PRIORITIES, context),
            owner=_require_str(data, "owner", context),
            next_action=_require_str(data, "next_action", context),
            follow_up_required=_require_bool(data, "follow_up_required", context),
            handover_required=_require_bool(data, "handover_required", context),
            human_approval_required=_require_bool(data, "human_approval_required", context),
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class FinalHandover:
    """The rendered end-of-shift handover produced from a list of CoordinatedAction."""

    generated_at: str
    actions: list[CoordinatedAction]
    text: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "generated_at": self.generated_at,
            "actions": [action.to_dict() for action in self.actions],
            "text": self.text,
        }
