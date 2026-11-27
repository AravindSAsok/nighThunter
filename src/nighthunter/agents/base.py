"""Agent contract: one responsibility, typed I/O, budgets, events, fail-soft."""

from __future__ import annotations

import time
import traceback
from dataclasses import dataclass, field
from typing import Any

from ..core.budgets import Budget
from ..core.config import Settings, get_settings
from ..core.db import session_scope
from ..core.events import BUS, EventBus
from ..core.logging import get_logger
from ..core.models import AgentRun, utcnow
from ..llm.router import LLMRouter, get_router

log = get_logger(__name__)


@dataclass
class AgentContext:
    """Everything an agent may touch. No agent reaches outside this context."""

    settings: Settings = field(default_factory=get_settings)
    router: LLMRouter = field(default_factory=get_router)
    bus: EventBus = field(default_factory=lambda: BUS)
    budget: Budget = field(default_factory=Budget)
    hunt_id: int | None = None
    user_id: str = "local"

    def emit(self, agent: str, kind: str, message: str = "",
             data: dict[str, Any] | None = None) -> None:
        self.bus.emit(agent=agent, kind=kind, message=message, data=data or {},
                      hunt_id=self.hunt_id)


class BaseAgent:
    """Template method wrapper: events, timing, budget guard and typed result."""

    name = "base"
    description = ""
    requires_llm = False

    def __init__(self, ctx: AgentContext | None = None) -> None:
        self.ctx = ctx or AgentContext()

    async def execute(self, state: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError

    async def run(self, state: dict[str, Any]) -> dict[str, Any]:
        started = time.perf_counter()
        self.ctx.emit(self.name, "started", f"{self.name} started")
        run_id: int | None = None
        if self.ctx.hunt_id is not None:
            try:
                with session_scope(self.ctx.settings) as session:
                    row = AgentRun(hunt_id=self.ctx.hunt_id, agent=self.name,
                                   input={"keys": sorted(state.keys())[:20]})
                    session.add(row)
                    session.flush()
                    run_id = row.id
            except Exception:  # persistence is best-effort, agents still run
                run_id = None
        try:
            if self.requires_llm and not self.ctx.budget.allow_llm():
                self.ctx.emit(self.name, "budget", "LLM budget exhausted; degraded mode")
                output = {"degraded": True, "reason": "LLM budget exhausted"}
            else:
                output = await self.execute(state)
        except Exception as exc:  # one agent must never fail the hunt
            log.error("agent %s failed: %s", self.name, exc)
            self.ctx.emit(self.name, "error", f"{self.name} failed: {exc}",
                          {"trace": traceback.format_exc()[-1200:]})
            output = {"error": str(exc)[:500]}
        elapsed = int((time.perf_counter() - started) * 1000)
        self.ctx.emit(self.name, "result", f"{self.name} finished in {elapsed}ms",
                      {"summary": _summarize(output), "ms": elapsed})
        if run_id is not None:
            try:
                with session_scope(self.ctx.settings) as session:
                    stored: AgentRun | None = session.get(AgentRun, run_id)
                    if stored is not None:
                        stored.status = "error" if output.get("error") else "done"
                        stored.output = _summarize(output)
                        stored.error = str(output.get("error", ""))[:500]
                        stored.finished_at = utcnow()
            except Exception:
                pass
        return output


def _summarize(output: dict[str, Any]) -> dict[str, Any]:
    summary: dict[str, Any] = {}
    for key, value in output.items():
        if isinstance(value, (int, float, bool, str)):
            summary[key] = value[:300] if isinstance(value, str) else value
        elif isinstance(value, list):
            summary[key] = {"count": len(value)}
        elif isinstance(value, dict):
            summary[key] = {"keys": list(value.keys())[:10]}
    return summary
