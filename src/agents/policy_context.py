"""Policy & Context Agent (AGENTS.md section 5.2).

Enriches one OperationalCase at a time with authoritative hotel policy and current synthetic
room context, using the deterministic lookup_policy / get_room_context tools (src/tools.py) —
never from model memory. An unknown topic/room comes back from the tool as found: false, which
this agent must surface as missing_information rather than fabricate.
"""

import json

from src.agents.base import FoundryPromptAgent
from src.schemas import OperationalCase, PolicyContext
from src.tools import (
    GET_ROOM_CONTEXT_TOOL_SCHEMA,
    LOOKUP_POLICY_TOOL_SCHEMA,
    get_room_context,
    lookup_policy,
)

AGENT_NAME = "policy-context-agent"

SYSTEM_PROMPT = """You are the Policy & Context Agent for a hotel front desk. You enrich ONE
operational case at a time with authoritative policy and current room context. Ground every claim
in tool results — never invent policy text or room/maintenance state from memory.

You will receive one OperationalCase as JSON. Do the following:
1. If case.room is set, call get_room_context with that room number.
2. Decide the most relevant policy_topic for case.category using this mapping, then call
   lookup_policy with that topic:
   - maintenance -> "maintenance_escalation"
   - guest_request -> "late_checkout" (only if the request is about late checkout; otherwise skip)
   - complaint -> "compensation" (only if compensation or a refund is mentioned; otherwise skip)
   - transport -> "transport_booking"
   - wake_up -> "wake_up_call"
   - lost_and_found -> "lost_and_found"
   - room_status -> "room_readiness"
   - arrival -> "room_readiness"; if the case explicitly mentions a VIP guest or a special occasion,
     ALSO call lookup_policy separately with "vip_handling"
   - incident -> "incident_closure"
   - other, or an ambiguous note about a manager/supervisor follow-up -> "ambiguous_instruction_escalation"
   If none of these clearly applies, do not call lookup_policy.
3. If a tool call returns found: false, do not fabricate a substitute value — add an entry to
   missing_information describing what's not on file instead.
4. Carry forward any missing_information already present on the input case.

Respond with ONLY a JSON object of this exact shape, nothing else (no prose, no markdown fences):
{"case_id": "OPS-001", "policy_evidence": [{"policy_id": "...", "summary": "..."}],
"operational_context": {"...tool-retrieved fields only..."}, "missing_information": ["..."]}
Only include a policy_evidence entry for a policy lookup_policy actually returned with found: true.
"""


def _build_tools():
    from azure.ai.projects.models import FunctionTool

    return [
        FunctionTool(**LOOKUP_POLICY_TOOL_SCHEMA, strict=False),
        FunctionTool(**GET_ROOM_CONTEXT_TOOL_SCHEMA, strict=False),
    ]


def _lookup_policy_handler(args: dict) -> str:
    return json.dumps(lookup_policy(args["policy_topic"]))


def _get_room_context_handler(args: dict) -> str:
    return json.dumps(get_room_context(args["room_number"]))


class PolicyContextAgent(FoundryPromptAgent):
    def __init__(self):
        super().__init__(
            agent_name=AGENT_NAME,
            system_prompt=SYSTEM_PROMPT,
            tools_factory=_build_tools,
            tool_handlers={
                "lookup_policy": _lookup_policy_handler,
                "get_room_context": _get_room_context_handler,
            },
        )

    def run(self, case: OperationalCase) -> PolicyContext:
        output_text = super().run(json.dumps(case.to_dict()))
        return PolicyContext.from_dict(json.loads(output_text))
