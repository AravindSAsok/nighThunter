"""Company Intel: a short, cited brief from free sources. Says "unknown" instead of guessing."""

from __future__ import annotations

from typing import Any

from ..core.security import is_safe_url, sanitize_untrusted, strip_html
from .base import BaseAgent
from .schemas import CompanyBrief


class CompanyIntelAgent(BaseAgent):
    name = "researcher"
    description = "Builds a cited company brief with size, funding signals and risk flags."
    requires_llm = True

    async def _site_text(self, url: str) -> str:
        if not is_safe_url(url):
            return ""
        try:
            import httpx

            async with httpx.AsyncClient(timeout=12.0, follow_redirects=True) as client:
                response = await client.get(url, headers={"User-Agent": "NightHunter/1.0"})
            if response.status_code >= 400:
                return ""
            return strip_html(response.text)[:2500]
        except Exception:
            return ""

    async def execute(self, state: dict[str, Any]) -> dict[str, Any]:
        jobs = list(state.get("jobs") or [])[: int(state.get("intel_top_k") or 6)]
        briefs: dict[str, dict[str, Any]] = {}
        for job in jobs:
            company = str(job.get("company", "")).strip()
            if not company or company.lower() in briefs:
                continue
            sources: list[str] = []
            facts: list[str] = []
            unknown: list[str] = ["funding stage", "headcount", "revenue"]
            site = await self._site_text(f"https://{company.lower().replace(' ', '')}.com")
            if site:
                sources.append(f"https://{company.lower().replace(' ', '')}.com")
                facts.append(site[:600])
            description = str(job.get("description", ""))
            prompt = (
                "Summarise ONLY the facts provided about this company. If a fact is missing, "
                "put it in `unknown` rather than guessing.\n"
                f"COMPANY: {company}\n"
                f"JOB POSTING TEXT: {sanitize_untrusted(description, 1500)}\n"
                f"WEBSITE TEXT: {sanitize_untrusted(site[:1200], 1200) if site else 'none'}"
            )
            llm = await self.ctx.router.complete_json(
                "fast", prompt, CompanyBrief, agent=self.name, hunt_id=self.ctx.hunt_id,
                budget=self.ctx.budget)
            data = llm.data or {}
            summary = str(data.get("summary") or "")
            if not site and not data.get("sources"):
                summary = (summary + " (Based only on the job posting; no public page "
                           "was reachable, so verify independently.)").strip()
            briefs[company.lower()] = {
                "company": company,
                "summary": summary or "No public information gathered; treat as unknown.",
                "size": str(data.get("size") or "unknown"),
                "stage": str(data.get("stage") or "unknown"),
                "industry": str(data.get("industry") or "unknown"),
                "risk_flags": list(data.get("risk_flags") or []),
                "sources": sources + [s for s in (data.get("sources") or []) if s][:3],
                "unknown": list(data.get("unknown") or unknown),
            }
            self.ctx.emit(self.name, "tool_call", f"brief built for {company}",
                          {"sources": briefs[company.lower()]["sources"]})
        return {"company_briefs": briefs}
