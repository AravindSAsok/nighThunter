"""Agent registry: the 18 agents, discoverable by the CLI, API, MCP and the graph."""

from __future__ import annotations

from .analyst import AnalystAgent
from .base import AgentContext, BaseAgent
from .coach import CoachAgent
from .commander import CommanderAgent
from .company_discovery import CompanyDiscoveryAgent
from .copilot import CopilotAgent
from .critic import CriticAgent
from .learner import LearnerAgent
from .night_shift import NightShiftAgent
from .normalizer import NormalizerAgent
from .profile import ProfileAgent
from .ranker import RankerAgent
from .researcher import CompanyIntelAgent
from .scouts import ScoutsAgent
from .strategist import StrategistAgent
from .tailor import TailorAgent
from .tracker import TrackerAgent
from .triage import TriageAgent
from .writer import WriterAgent

AGENT_CLASSES: dict[str, type[BaseAgent]] = {
    cls.name: cls for cls in [
        CommanderAgent, ProfileAgent, StrategistAgent, ScoutsAgent,
        CompanyDiscoveryAgent, NormalizerAgent, TriageAgent, RankerAgent,
        CompanyIntelAgent, TailorAgent, WriterAgent, CoachAgent, TrackerAgent,
        CriticAgent, LearnerAgent, AnalystAgent, CopilotAgent, NightShiftAgent,
    ]
}

AGENT_ORDER = list(AGENT_CLASSES.keys())


def build_agents(ctx: AgentContext) -> dict[str, BaseAgent]:
    return {name: cls(ctx) for name, cls in AGENT_CLASSES.items()}


def describe_agents() -> list[dict[str, object]]:
    return [{"name": name, "description": cls.description, "requires_llm": cls.requires_llm}
            for name, cls in AGENT_CLASSES.items()]
