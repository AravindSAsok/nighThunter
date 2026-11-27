"""Every agent exists, is typed, and behaves sanely in isolation."""

from __future__ import annotations

import pytest

from nighthunter.agents.base import AgentContext, BaseAgent
from nighthunter.agents.registry import AGENT_CLASSES, AGENT_ORDER, build_agents, describe_agents
from nighthunter.core.budgets import Budget

REQUIRED = {
    "commander", "profile", "strategist", "scouts", "company_discovery", "normalizer",
    "triage", "ranker", "researcher", "tailor", "writer", "coach", "tracker",
    "critic", "learner", "analyst", "copilot", "night_shift",
}


def test_all_eighteen_agents_registered() -> None:
    assert len(AGENT_CLASSES) == 18
    assert set(AGENT_CLASSES) >= REQUIRED
    assert len(AGENT_ORDER) == 18


def test_every_agent_is_documented() -> None:
    described = describe_agents()
    assert len(described) == 18
    for entry in described:
        assert entry["description"]
        assert isinstance(entry["requires_llm"], bool)


def test_agents_are_base_agents(settings) -> None:
    agents = build_agents(AgentContext(settings=settings, budget=Budget()))
    assert set(agents) == set(AGENT_CLASSES)
    assert all(isinstance(agent, BaseAgent) for agent in agents.values())


@pytest.mark.asyncio
async def test_agent_failure_is_contained(settings) -> None:
    class Exploding(BaseAgent):
        name = "exploding"

        async def execute(self, state):
            raise RuntimeError("kaboom")

    agent = Exploding(AgentContext(settings=settings))
    output = await agent.run({})
    assert "kaboom" in output["error"]


@pytest.mark.asyncio
async def test_budget_blocks_llm_agents(settings) -> None:
    agents = build_agents(AgentContext(settings=settings, budget=Budget(llm_calls=0)))
    llm_agents = [a for a in agents.values() if a.requires_llm]
    assert llm_agents, "at least one agent should depend on the LLM"
    output = await llm_agents[0].run({})
    assert output.get("degraded") is True


@pytest.mark.asyncio
async def test_commander_plans_a_hunt(settings) -> None:
    agents = build_agents(AgentContext(settings=settings, budget=Budget()))
    state = {"mode": "A", "prefs": {"roles": ["Senior AI Engineer"],
                                    "locations": ["Remote - India"]}}
    plan = await agents["commander"].run(state)
    assert plan and "error" not in plan


@pytest.mark.asyncio
async def test_strategist_expands_roles(settings) -> None:
    agents = build_agents(AgentContext(settings=settings, budget=Budget()))
    output = await agents["strategist"].run({"prefs": {"roles": ["Senior AI Developer"]},
                                             "plan": {}})
    assert "error" not in output


@pytest.mark.asyncio
async def test_learner_builds_model_from_feedback(settings) -> None:
    agents = build_agents(AgentContext(settings=settings, budget=Budget()))
    output = await agents["learner"].run({"feedback": [
        {"kind": "like", "job": {"title": "Senior AI Engineer", "company": "Aurora Labs"}},
        {"kind": "hide", "job": {"title": "Sales Executive", "company": "Pitch Co"}},
    ]})
    assert "error" not in output


@pytest.mark.asyncio
async def test_copilot_answers_offline(settings) -> None:
    agents = build_agents(AgentContext(settings=settings, budget=Budget()))
    output = await agents["copilot"].run({"message": "why is this job a good match?"})
    assert output
    assert "error" not in output
