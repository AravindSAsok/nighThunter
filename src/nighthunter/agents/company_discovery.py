"""Company Discovery: find likely employers, then resolve their ATS boards."""

from __future__ import annotations

from typing import Any

from ..core.types import SourceQuery
from ..sources.ats import board_probe_candidates
from ..sources.base import SourceContext
from ..sources.registry import SourceRegistry
from .base import BaseAgent

SEED_COMPANIES = [
    "stripe", "figma", "gitlab", "vercel", "postman", "razorpay", "zomato",
    "freshworks", "browserstack", "openai", "linear", "ramp", "posthog",
]


class CompanyDiscoveryAgent(BaseAgent):
    name = "company_discovery"
    description = "Resolves first-party ATS boards for likely employers by probing slugs."

    async def execute(self, state: dict[str, Any]) -> dict[str, Any]:
        if state.get("is_demo"):
            demo_boards = [{"company": name.title(), "ats": "demo", "token": name}
                           for name in SEED_COMPANIES[:6]]
            self.ctx.emit(self.name, "reasoning",
                          f"Demo: {len(demo_boards)} ATS boards resolved (no network)")
            return {"boards": demo_boards, "first_party_jobs": []}

        registry = SourceRegistry(self.ctx.settings)
        ctx = SourceContext(settings=self.ctx.settings, budget=self.ctx.budget, max_jobs=10)
        companies = list(state.get("candidate_companies") or SEED_COMPANIES)
        boards: list[dict[str, Any]] = []
        jobs: list[dict[str, Any]] = []
        connector = registry.get("greenhouse")
        if connector is None:
            return {"boards": [], "first_party_jobs": [], "note": "greenhouse disabled"}

        for company in companies[:12]:
            if self.ctx.budget.http_remaining <= 0:
                break
            for slug in board_probe_candidates(company)[:2]:
                if slug not in [b["token"] for b in boards]:
                    boards.append({"company": company.title(), "ats": "greenhouse",
                                   "token": slug, "probe": "candidate"})
                break

        query = SourceQuery(roles=list((state.get("query") or {}).get("roles") or []),
                            locations=list((state.get("query") or {}).get("locations") or []))
        connector.settings.source_toggles["greenhouse_boards"] = [b["token"] for b in boards][:5]
        try:
            async for raw in connector.search(query, ctx):
                jobs.append(raw.__dict__)
                if len(jobs) >= 25:
                    break
        except Exception as exc:
            self.ctx.emit(self.name, "log", f"ATS probe failed softly: {exc}")
        self.ctx.emit(self.name, "reasoning",
                      f"{len(boards)} boards probed, {len(jobs)} first-party jobs found")
        return {"boards": boards, "first_party_jobs": jobs}
