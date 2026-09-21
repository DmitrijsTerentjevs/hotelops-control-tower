"""Shared Foundry prompt-agent scaffolding for the three HotelOps agents.

Generalizes the create/run/cleanup + function-call loop pattern confirmed in the FrontierWeekHack
reference (factory/challenge-1-build/agents.py) so each agent only supplies a name, a system
prompt, and (optionally) tools. All azure.ai.projects / azure.identity / openai imports are
deferred into the methods that need them, so this module — and every module that only imports the
*Agent classes without calling .create() — stays importable without the Azure SDKs installed.
"""

from __future__ import annotations

import json
from typing import Callable, Optional


class FoundryPromptAgent:
    def __init__(
        self,
        agent_name: str,
        system_prompt: str,
        tools_factory: Optional[Callable[[], list]] = None,
        tool_handlers: Optional[dict[str, Callable[[dict], str]]] = None,
    ):
        self.agent_name = agent_name
        self.system_prompt = system_prompt
        self.tools_factory = tools_factory or (lambda: [])
        self.tool_handlers = tool_handlers or {}
        self.agent = None
        self.client = None
        self.openai = None

    def create(self):
        """Create (or version-bump) this agent in the configured Foundry project."""
        from azure.ai.projects import AIProjectClient
        from azure.ai.projects.models import PromptAgentDefinition
        from azure.identity import DefaultAzureCredential

        from src.config import get_foundry_settings

        settings = get_foundry_settings()
        if not settings.project_connection_string:
            raise RuntimeError(
                "PROJECT_CONNECTION_STRING is not set. Configure .env (see .env.example) with a "
                "provisioned Foundry project before creating agents."
            )
        if not settings.model_deployment_name:
            raise RuntimeError("MODEL_DEPLOYMENT_NAME is not set. Configure .env before creating agents.")

        self.client = AIProjectClient(
            endpoint=settings.project_connection_string,
            credential=DefaultAzureCredential(),
        )
        self.openai = self.client.get_openai_client()

        definition_kwargs = {"model": settings.model_deployment_name, "instructions": self.system_prompt}
        tools = self.tools_factory()
        if tools:
            definition_kwargs["tools"] = tools

        self.agent = self.client.agents.create_version(
            agent_name=self.agent_name,
            definition=PromptAgentDefinition(**definition_kwargs),
        )
        return self.agent

    def run(self, input_text: str) -> str:
        """Send input_text to this agent, resolving any function-call round-trips, and return
        the final response's output_text."""
        from openai.types.responses.response_input_param import FunctionCallOutput

        if self.agent is None:
            raise RuntimeError(f"{self.agent_name} has not been created yet — call .create() first.")

        conversation = self.openai.conversations.create()
        response = self.openai.responses.create(
            input=input_text,
            conversation=conversation.id,
            extra_body={"agent_reference": {"name": self.agent.name, "type": "agent_reference"}},
        )

        while True:
            function_calls = [item for item in response.output if item.type == "function_call"]
            if not function_calls:
                break

            input_list = []
            for item in function_calls:
                handler = self.tool_handlers.get(item.name)
                if handler is None:
                    result = json.dumps({"error": f"Unknown tool '{item.name}'"})
                else:
                    result = handler(json.loads(item.arguments))
                input_list.append(
                    FunctionCallOutput(type="function_call_output", call_id=item.call_id, output=result)
                )

            response = self.openai.responses.create(
                input=input_list,
                conversation=conversation.id,
                extra_body={"agent_reference": {"name": self.agent.name, "type": "agent_reference"}},
            )

        self.openai.conversations.delete(conversation_id=conversation.id)
        return response.output_text

    def cleanup(self):
        """Delete this agent's version and close the client connection."""
        if self.agent is not None:
            self.client.agents.delete_version(agent_name=self.agent.name, agent_version=self.agent.version)
        if self.client is not None:
            self.client.close()
