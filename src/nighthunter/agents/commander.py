"""Commander: reads the mode + goal, writes the plan, enforces budgets, replans twice max."""

from __future__ import annotations

from typing import Any

from ..core.types import SourceQuery
from .base import BaseAgent
from .schemas import HuntPlan


class CommanderAgent(BaseAgent):
    name = "commander"
    description = "Plans the hunt, delegates agents, replans at most twice, writes the summary."

    def build_plan(self, state: dict[str, Any]) -> HuntPlan:
        profile = state.get("profile") or {}
        prefs = state.get("prefs") or {}
        settings = self.ctx.settings
        roles = list(prefs.get("roles") or []) or list(profile.get("inferred_roles") or [])
        if not roles:
            roles = [str(profile.get("headline") or "software engineer")]
        locations = list(prefs.get("locations") or []) or ["Remote - India"]
        sources = [s for s in settings.hunt.sources if settings.source_enabled(s)]
        if state.get("is_demo"):
            sources = ["demo"]
        queries = []
        for role in roles[:3]:
            queries.append(role)
            queries.append(f"{role} remote")
        return HuntPlan(
            mode=str(state.get("mode", "D")), roles=roles[:5], locations=locations[:3],
            sources=sources,
            queries=list(dict.fromkeys(queries))[: max(2, settings.hunt.queries_per_source * 2)],
            max_jobs_per_source=settings.hunt.max_jobs_per_source,
            llm_budget_calls=settings.hunt.llm_budget_calls,
            http_budget_requests=settings.hunt.http_budget_requests,
            stop_rules=[
                "stop after 2 replans",
                "stop when 8 sources answered or the HTTP budget is spent",
                "never block on one failing source",
            ],
            notes=[f"mode {state.get('mode', 'D')}"],
        )

    async def execute(self, state: dict[str, Any]) -> dict[str, Any]:
        plan = self.build_plan(state)
        self.ctx.budget.llm_calls = max(self.ctx.budget.llm_calls, plan.llm_budget_calls)
        self.ctx.budget.http_requests = max(self.ctx.budget.http_requests,
                                           plan.http_budget_requests)
        self.ctx.emit(self.name, "reasoning",
                      f"Plan: {len(plan.sources)} sources, {len(plan.queries)} queries, "
                      f"mode {plan.mode}")
        query = SourceQuery(roles=plan.roles, locations=plan.locations,
                            keywords=plan.queries, remote_only=True)
        return {"plan": plan.model_dump(), "query": query.__dict__}

    def should_replan(self, state: dict[str, Any]) -> tuple[bool, str]:
        if int(state.get("replans", 0)) >= 2:
            return False, ""
        jobs = state.get("jobs") or []
        scores = [s.get("score", 0) for s in (state.get("scores") or {}).values()]
        strong = [s for s in scores if s >= 65]
        if len(jobs) < 10:
            return True, "coverage too small"
        if len(strong) < 3:
            return True, "few strong matches"
        trusts = [j.get("trust_score", 100) for j in jobs]
        if trusts and sum(1 for t in trusts if t < 50) / len(trusts) > 0.35:
            return True, "high scam rate in results"
        companies = {str(j.get("company", "")).lower() for j in jobs}
        if len(companies) < max(3, len(jobs) // 4):
            return True, "low company diversity"
        return False, ""

    async def summarize(self, state: dict[str, Any]) -> str:
        plan = state.get("plan") or {}
        scores = state.get("scores") or {}
        top = max(scores.values(), key=lambda s: s.get("score", 0), default={"score": 0})
        return (
            f"Hunt {state.get('mode', 'D')} over {len(plan.get('sources', []))} sources: "
            f"{len(state.get('jobs') or [])} jobs normalized, {len(scores)} scored, best "
            f"match {top.get('score', 0)}/100. "
            f"{'Degraded mode: ' + '; '.join(self.ctx.budget.notes) if self.ctx.budget.degraded else 'All budgets within limits.'}"
        )
