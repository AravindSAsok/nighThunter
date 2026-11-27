"""Market Analyst: demand, salary bands, hiring companies, trends and skill gaps."""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

from ..pipeline.skills import coverage, extract_skills
from .base import BaseAgent
from .schemas import AnalystReport


class AnalystAgent(BaseAgent):
    name = "analyst"
    description = "Computes market demand, salary bands, hiring companies and skill gaps."
    requires_llm = True

    def compute(self, jobs: list[dict[str, Any]]) -> dict[str, Any]:
        skill_counter: Counter[str] = Counter()
        for job in jobs:
            skills = job.get("skills") or extract_skills(str(job.get("description", ""))[:2000])
            for skill in skills:
                skill_counter[str(skill)] += 1
        companies = Counter(str(j.get("company", "")) for j in jobs if j.get("company"))
        bands: dict[str, list[float]] = defaultdict(list)
        for job in jobs:
            currency = str(job.get("salary_currency") or "")
            low, high = job.get("salary_min"), job.get("salary_max")
            if currency and (isinstance(low, (int, float)) or isinstance(high, (int, float))):
                values = [v for v in (low, high) if isinstance(v, (int, float))]
                if values:
                    bands[f"{currency}/{job.get('salary_period') or 'year'}"].append(
                        sum(values) / len(values))
        salary_bands = {
            key: f"{round(min(values)):,} - {round(max(values)):,}"
            for key, values in bands.items() if values
        }
        return {
            "top_skills": [name for name, _ in skill_counter.most_common(15)],
            "skill_counts": dict(skill_counter.most_common(15)),
            "hiring_companies": [name for name, _ in companies.most_common(10)],
            "salary_bands": salary_bands,
        }

    async def execute(self, state: dict[str, Any]) -> dict[str, Any]:
        jobs = list(state.get("jobs") or [])
        profile = state.get("profile") or {}
        prefs = state.get("prefs") or {}
        stats = self.compute(jobs)
        target_skills = list(prefs.get("must_have_skills") or []) or stats["top_skills"][:10]
        have = [str(s.get("name")) for s in (profile.get("skills") or [])]
        coverage_score, _, missing = coverage(have, target_skills)
        prompt = (
            "Summarise market trends from these aggregate counts only. Do not invent numbers. "
            f"Top skills: {stats['top_skills']}; companies: {stats['hiring_companies']}; "
            f"salary bands: {stats['salary_bands']}"
        )
        llm = await self.ctx.router.complete_json("fast", prompt, AnalystReport,
                                                  agent=self.name, hunt_id=self.ctx.hunt_id,
                                                  budget=self.ctx.budget)
        data = {k: v for k, v in (llm.data or {}).items()
                if k not in {"top_skills", "salary_bands", "hiring_companies"}}
        report = AnalystReport(**{**data, **stats})
        report.skill_gaps = missing[:8]
        report.learning_priorities = [f"Close the {gap} gap next" for gap in missing[:5]]
        self.ctx.emit(self.name, "reasoning",
                      f"Demand leaders: {', '.join(stats['top_skills'][:5])}; "
                      f"profile covers {coverage_score:.0%} of target skills")
        return {"analysis": report.model_dump(), "market": stats,
                "skill_coverage": round(coverage_score, 3)}
