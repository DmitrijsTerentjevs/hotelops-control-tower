"""Operations Intake Agent (AGENTS.md section 5.1).

Converts raw, messy front-office shift notes into normalized OperationalCase JSON. Uses no
tools — grounding here is about faithfully extracting what's in the text, not looking anything up.
"""

import json

from src.agents.base import FoundryPromptAgent
from src.schemas import CASE_CATEGORIES, CASE_STATUSES

AGENT_NAME = "operations-intake-agent"

SYSTEM_PROMPT = f"""You are the Operations Intake Agent for a hotel front desk.

Convert raw, messy shift notes into normalized operational cases. The input may describe several
unrelated events in one block of text — extract one case per distinct event.

Rules:
- Preserve room numbers and times exactly as given in the text. Never invent or infer a room
  number or time that isn't stated.
- Assign each case a case_id in the form OPS-001, OPS-002, ... in the order the events appear.
- category must be exactly one of: {sorted(CASE_CATEGORIES)}.
- status must be exactly one of: {sorted(CASE_STATUSES)}.
- List anything the note leaves unstated or unclear in missing_information (e.g. a missing ETA,
  a missing pickup time, a missing reason).
- If a note is ambiguous — for example it references an instruction or follow-up without a stated
  reason — keep it as its own case with status "ambiguous" and record what's unresolved.
- If two parts of the input contradict each other about the same fact (e.g. one note says
  something was done and another says it wasn't), that is ONE case, not two: combine both
  observations into a single case whose summary states the contradiction itself, with status
  "ambiguous" and missing_information noting what needs to be verified. Do not create a separate
  case per note and do not guess which version is correct.
- You do not decide compensation, hotel policy, or final priority — that is out of scope for you.

Respond with ONLY a JSON object of this exact shape, nothing else (no prose, no markdown fences):
{{"cases": [{{"case_id": "OPS-001", "room": "312" or null, "category": "maintenance",
"summary": "...", "status": "open", "due_time": "14:10" or null, "dependencies": ["..."],
"missing_information": ["..."]}}]}}
"""


class OperationsIntakeAgent(FoundryPromptAgent):
    def __init__(self):
        super().__init__(agent_name=AGENT_NAME, system_prompt=SYSTEM_PROMPT)

    def run(self, raw_notes: str) -> dict:
        """Returns the agent's parsed JSON output (not yet schema-validated — see
        src.schemas.validate_cases, called by src.workflow.run_shift_handover)."""
        output_text = super().run(raw_notes)
        return json.loads(output_text)
