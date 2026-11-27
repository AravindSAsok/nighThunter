"""MCP server (FastMCP): expose NightHunter's tools to any MCP client."""

from __future__ import annotations

import json
from typing import Any

from mcp.server.fastmcp import FastMCP

from .agents.base import AgentContext
from .agents.researcher import CompanyIntelAgent
from .agents.tailor import TailorAgent
from .agents.tracker import TrackerAgent
from .core.config import get_settings
from .core.db import col, init_db, session_scope
from .core.models import Artifact, Briefing, Job, JobScore

mcp = FastMCP("NightHunter", instructions="Local-first job hunting: search, explain, tailor, track.")


def _jobs(limit: int = 10, query: str = "") -> list[dict[str, Any]]:
    settings = get_settings()
    init_db(settings)
    with session_scope(settings) as session:
        scores = {}
        for row in session.exec(__import__("sqlmodel").select(JobScore)).all():
            scores[int(row.job_id or 0)] = row
        out = []
        for job in session.exec(__import__("sqlmodel").select(Job)).all():
            if job.closed_at:
                continue
            haystack = f"{job.title} {job.company} {job.location}".lower()
            if query and query.lower() not in haystack:
                continue
            score = scores.get(int(job.id or 0))
            out.append({"id": job.id, "title": job.title, "company": job.company,
                        "location": job.location, "url": job.apply_url or job.url,
                        "score": score.score if score else 0,
                        "bucket": score.bucket if score else "",
                        "why": score.why if score else []})
        out.sort(key=lambda row: -float(row["score"]))
        return out[:limit]


@mcp.tool()
def search_jobs(query: str = "", limit: int = 10) -> str:
    """Search stored jobs by title, company or location."""
    return json.dumps(_jobs(limit, query), ensure_ascii=False)


@mcp.tool()
def get_top_matches(limit: int = 5) -> str:
    """Return the highest-scoring current matches."""
    return json.dumps(_jobs(limit), ensure_ascii=False)


@mcp.tool()
def explain_match(job_id: int) -> str:
    """Explain a job's score: reasons, gaps and how to close them."""
    settings = get_settings()
    with session_scope(settings) as session:
        score = session.query(JobScore).filter(col(JobScore.job_id) == job_id).first()
        job = session.get(Job, job_id)
        if score is None or job is None:
            return json.dumps({"error": "no score for that job yet"})
        return json.dumps({"title": job.title, "company": job.company, "score": score.score,
                           "bucket": score.bucket, "why": score.why, "gaps": score.gaps,
                           "how_to_close": score.how_to_close, "breakdown": score.breakdown},
                          ensure_ascii=False)


@mcp.tool()
async def tailor_resume(job_id: int) -> str:
    """Tailor the base résumé to one job with the Truthfulness Guard applied."""
    settings = get_settings()
    with session_scope(settings) as session:
        job = session.get(Job, job_id)
        if job is None:
            return json.dumps({"error": "job not found"})
        from .core.models import Resume

        resume = session.query(Resume).filter(col(Resume.is_base).is_(True)).first()
        if resume is None:
            return json.dumps({"error": "no base résumé stored; import one first"})
        base = dict(resume.json_resume)
        payload = {"title": job.title, "company": job.company, "skills": job.skills or [],
                   "description": job.description}
    result = await TailorAgent(AgentContext(settings=settings)).execute(
        {"json_resume": base, "jobs": [payload]})
    return json.dumps(result.get("artifacts", [])[:1], ensure_ascii=False)


@mcp.tool()
async def research_company(name: str) -> str:
    """Build a short, cited company brief from free sources (or say unknown)."""
    result = await CompanyIntelAgent(AgentContext()).execute(
        {"jobs": [{"company": name, "title": "", "description": ""}]})
    return json.dumps(result.get("company_briefs", {}).get(name, {}), ensure_ascii=False)


@mcp.tool()
def add_to_pipeline(job_id: int, stage: str = "saved") -> str:
    """Add a job to the pipeline (Saved → Preparing → Applied → …)."""
    settings = get_settings()
    result = TrackerAgent(AgentContext(settings=settings)).add(job_id, stage=stage)
    return json.dumps(result, ensure_ascii=False)


@mcp.tool()
def get_briefing() -> str:
    """Return the latest Morning Briefing."""
    settings = get_settings()
    with session_scope(settings) as session:
        row = session.query(Briefing).order_by(col(Briefing.id).desc()).first()
        if row is None:
            return json.dumps({"headline": "No briefing yet. Run a hunt first."})
        return json.dumps({"headline": row.headline, "top_jobs": row.top_jobs,
                           "apply_plan": row.apply_plan, "date": row.date}, ensure_ascii=False)


@mcp.tool()
def list_artifacts(limit: int = 10) -> str:
    """List generated application artifacts (résumés, letters, outreach)."""
    settings = get_settings()
    with session_scope(settings) as session:
        rows = session.query(Artifact).order_by(col(Artifact.id).desc()).limit(limit).all()
        return json.dumps([{"id": r.id, "kind": r.kind, "title": r.title} for r in rows])


def run() -> None:
    mcp.run()
