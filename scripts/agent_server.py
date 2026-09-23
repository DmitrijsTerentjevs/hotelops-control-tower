"""HTTP-hosted Agent Framework workflow for Foundry Toolkit Agent Inspector."""

from __future__ import annotations

import asyncio
import logging
import os
import sys
from pathlib import Path
from typing import Never

import uvicorn
from agent_framework import Executor, Message, WorkflowBuilder, WorkflowContext, handler
from starlette.applications import Starlette

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agentdev.localdebug import configure_agent_server  # noqa: E402
from src.agents.coordinator import ShiftCoordinatorAgent, render_handover  # noqa: E402
from src.agents.intake import OperationsIntakeAgent  # noqa: E402
from src.agents.policy_context import PolicyContextAgent  # noqa: E402
from src.schemas import OperationalCase, PolicyContext, validate_cases  # noqa: E402
from src.telemetry import setup_tracing  # noqa: E402

logger = logging.getLogger("hotelops.agent_server")


class IntakeExecutor(Executor):
    def __init__(self, agent: OperationsIntakeAgent):
        super().__init__(id="operations-intake")
        self.agent = agent

    @handler
    async def process(self, message: Message, ctx: WorkflowContext[dict]) -> None:
        raw_cases = await asyncio.to_thread(self.agent.run, message.text)
        cases = validate_cases(raw_cases)
        await ctx.send_message({"raw_notes": message.text, "cases": [case.to_dict() for case in cases]})


class PolicyContextExecutor(Executor):
    def __init__(self, agent: PolicyContextAgent):
        super().__init__(id="policy-context")
        self.agent = agent

    @handler
    async def process(self, payload: dict, ctx: WorkflowContext[dict]) -> None:
        cases = validate_cases({"cases": payload["cases"]})
        enriched = []
        for case in cases:
            context = await asyncio.to_thread(self.agent.run, case)
            enriched.append({"case": case.to_dict(), "context": context.to_dict()})
        await ctx.send_message({"cases": [case.to_dict() for case in cases], "enriched": enriched})


class CoordinatorExecutor(Executor):
    def __init__(self, agent: ShiftCoordinatorAgent):
        super().__init__(id="shift-coordinator")
        self.agent = agent

    @handler
    async def process(self, payload: dict, ctx: WorkflowContext[Never, str]) -> None:
        cases = validate_cases({"cases": payload["cases"]})
        actions = await asyncio.to_thread(self.agent.run, [
            {
                "case": OperationalCase.from_dict(item["case"]),
                "context": PolicyContext.from_dict(item["context"]),
            }
            for item in payload["enriched"]
        ])
        # The CLI and HTTP paths use the same stable renderer.
        contexts = [PolicyContext.from_dict(item["context"]) for item in payload["enriched"]]
        await ctx.yield_output(render_handover(cases, actions, contexts))


def create_app() -> Starlette:
    """Create the Inspector-compatible Starlette app and its workflow entity."""
    setup_tracing()

    intake_agent = OperationsIntakeAgent()
    policy_agent = PolicyContextAgent()
    coordinator_agent = ShiftCoordinatorAgent()
    for agent in (intake_agent, policy_agent, coordinator_agent):
        agent.create()

    intake = IntakeExecutor(intake_agent)
    policy = PolicyContextExecutor(policy_agent)
    coordinator = CoordinatorExecutor(coordinator_agent)
    workflow = (
        WorkflowBuilder(
            start_executor=intake,
            name="hotelops-control-tower",
            description="Normalize, ground, and coordinate a hotel front-desk shift handover.",
            output_executors=[coordinator],
        )
        .add_edge(intake, policy)
        .add_edge(policy, coordinator)
        .build()
    )

    app = Starlette()
    # agentdev.localdebug discovers the workflow through this attribute and mounts the
    # Inspector-compatible /agentdev/* endpoints on the Starlette app.
    app._agent = workflow
    configure_agent_server(app)
    return app


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    port = int(os.getenv("PORT", "8088"))
    uvicorn.run(create_app(), host="127.0.0.1", port=port, log_level="info")