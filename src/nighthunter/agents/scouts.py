"""Source Scouts: one async scout per connector, fail-soft, provenance preserved."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..core.types import RawJob, SourceQuery
from ..sources.base import SourceContext
from ..sources.registry import SourceRegistry
from .base import BaseAgent

DEMO_JOBS = Path(__file__).resolve().parents[3] / "data" / "demo" / "jobs.json"


def load_demo_jobs() -> list[RawJob]:
    if not DEMO_JOBS.exists():
        return []
    payload = json.loads(DEMO_JOBS.read_text(encoding="utf-8"))
    jobs = []
    for item in payload.get("jobs", []):
        jobs.append(RawJob(
            source="demo", title=str(item.get("title", "")),
            company=str(item.get("company", "")), location=str(item.get("location", "")),
            description=str(item.get("description", "")), url=str(item.get("url", "")),
            apply_url=str(item.get("url", "")), posted_raw=str(item.get("posted_raw", "")),
            employment_type=str(item.get("employment_type", "")),
            salary_raw=str(item.get("salary_raw", "")),
            extra={"demo": True}))
    return jobs


class ScoutsAgent(BaseAgent):
    name = "scouts"
    description = "Fans out to every enabled source in parallel; a broken source never fails."

    async def execute(self, state: dict[str, Any]) -> dict[str, Any]:
        plan = state.get("plan") or {}
        query_dict = state.get("query") or {}
        query = SourceQuery(
            roles=list(query_dict.get("roles") or plan.get("roles") or []),
            locations=list(query_dict.get("locations") or plan.get("locations") or []),
            keywords=list(query_dict.get("keywords") or plan.get("queries") or []),
            remote_only=True)
        if state.get("is_demo"):
            jobs = load_demo_jobs()
            self.ctx.emit(self.name, "tool_call", "demo inventory scanned",
                          {"source": "demo", "count": len(jobs)})
            return {"raw_jobs": [job.__dict__ for job in jobs], "source_results": [
                {"source": "demo", "count": len(jobs), "error": ""}]}

        registry = SourceRegistry(self.ctx.settings)
        ctx = SourceContext(settings=self.ctx.settings, budget=self.ctx.budget,
                            max_jobs=int(plan.get("max_jobs_per_source", 60)))
        results = await registry.fan_out(query, ctx, source_ids=plan.get("sources"))
        raw: list[dict[str, Any]] = []
        summary: list[dict[str, Any]] = []
        for result in results:
            summary.append({"source": result.source, "count": len(result.jobs),
                            "error": result.error, "ms": result.latency_ms})
            self.ctx.emit(self.name, "tool_call",
                          f"{result.source}: {len(result.jobs)} jobs"
                          + (f" (failed: {result.error[:120]})" if result.error else ""),
                          {"source": result.source, "count": len(result.jobs)})
            raw.extend(job.__dict__ for job in result.jobs)
            if self.ctx.budget.http_remaining <= 0:
                self.ctx.budget.degrade("HTTP budget exhausted mid-hunt")
                break
        return {"raw_jobs": raw, "source_results": summary}
