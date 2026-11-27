"""Job board, scores, feedback, tailoring, artifacts and the pipeline."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import select

from ...agents.base import AgentContext
from ...agents.tailor import TailorAgent
from ...agents.tracker import TrackerAgent
from ...core.config import Settings
from ...core.db import col, session_scope
from ...core.models import (
    Application,
    Artifact,
    Feedback,
    Job,
    JobScore,
    Resume,
    UserProfile,
    utcnow,
)
from ...documents.resume_render import export_resume
from ..deps import require_token, settings_dep

router = APIRouter(prefix="/api/v1", tags=["jobs"], dependencies=[Depends(require_token)])


def _job_payload(job: Job, score: JobScore | None) -> dict[str, Any]:
    return {
        "id": job.id, "title": job.title, "company": job.company, "location": job.location,
        "work_mode": job.work_mode, "source": job.source, "url": job.url,
        "apply_url": job.apply_url or job.url, "seniority": job.seniority,
        "employment_type": job.employment_type, "skills": job.skills or [],
        "salary": {"min": job.salary_min, "max": job.salary_max,
                   "currency": job.salary_currency, "period": job.salary_period,
                   "is_estimated": job.salary_is_estimated},
        "posted_at": job.posted_at.isoformat() if job.posted_at else "",
        "trust_score": job.trust_score, "trust_flags": job.trust_flags or [],
        "ghost_score": job.ghost_score, "ghost_flags": job.ghost_flags or [],
        "is_repost": job.is_repost, "times_seen": job.times_seen,
        "closed_at": job.closed_at.isoformat() if job.closed_at else "",
        "score": score.score if score else 0.0,
        "confidence": score.confidence if score else 0.0,
        "bucket": score.bucket if score else "unscored",
        "why": score.why if score else [],
        "gaps": score.gaps if score else [],
        "how_to_close": score.how_to_close if score else [],
        "red_flags": score.red_flags if score else [],
        "breakdown": score.breakdown if score else {},
        "judge": score.judge if score else {},
    }


@router.get("/jobs")
async def list_jobs(q: str = "", bucket: str = "", source: str = "", remote: bool = False,
                    min_score: float = 0, include_closed: bool = False, limit: int = 100,
                    offset: int = 0, settings: Settings = Depends(settings_dep)) -> dict:
    limit = max(1, min(limit, 500))
    with session_scope(settings) as session:
        jobs = session.exec(select(Job)).all()
        latest: dict[int, JobScore] = {}
        for row_score in session.exec(
                select(JobScore).order_by(col(JobScore.id).asc())).all():
            latest[int(row_score.job_id or 0)] = row_score
        rows = []
        for job in jobs:
            score = latest.get(int(job.id or 0))
            if job.closed_at and not include_closed:
                continue
            if q:
                haystack = f"{job.title} {job.company} {job.location} {' '.join(job.skills or [])}".lower()
                if q.lower() not in haystack:
                    continue
            if bucket and (score.bucket if score else "") != bucket:
                continue
            if source and job.source != source:
                continue
            if remote and job.work_mode != "remote":
                continue
            if score and score.score < min_score:
                continue
            rows.append(_job_payload(job, score))
        rows.sort(key=lambda r: -float(r["score"]))
        return {"total": len(rows), "limit": limit, "offset": offset,
                "jobs": rows[offset:offset + limit]}


@router.get("/jobs/{job_id}")
async def get_job(job_id: int, settings: Settings = Depends(settings_dep)) -> dict:
    with session_scope(settings) as session:
        job = session.get(Job, job_id)
        if job is None:
            raise HTTPException(404, "job not found")
        score = session.exec(select(JobScore).where(JobScore.job_id == job_id)
                             .order_by(col(JobScore.id).desc()).limit(1)).first()
        artifacts = session.exec(select(Artifact).where(Artifact.job_id == job_id)).all()
        application = session.exec(select(Application).where(Application.job_id == job_id)).first()
        payload = _job_payload(job, score)
        payload["description"] = job.description
        payload["artifacts"] = [{"id": a.id, "kind": a.kind, "title": a.title,
                                 "keyword_coverage": a.keyword_coverage,
                                 "truth_check": a.truth_check} for a in artifacts]
        payload["application"] = ({"id": application.id, "stage": application.stage}
                                  if application else None)
        return payload


class FeedbackRequest(BaseModel):
    action: str = Field(pattern="^(like|dislike|save|hide|applied|reason)$")
    reason: str = ""


@router.post("/jobs/{job_id}/feedback")
async def leave_feedback(job_id: int, payload: FeedbackRequest,
                         settings: Settings = Depends(settings_dep)) -> dict:
    with session_scope(settings) as session:
        job = session.get(Job, job_id)
        if job is None:
            raise HTTPException(404, "job not found")
        session.add(Feedback(job_id=job_id, action=payload.action, reason=payload.reason,
                             payload={"title": job.title, "company": job.company,
                                      "skills": job.skills or []}))
        if payload.action == "hide":
            job.closed_at = utcnow()
    return {"ok": True, "job_id": job_id, "action": payload.action}


class TailorRequest(BaseModel):
    job_id: int
    tone: str = "warm, direct"


@router.post("/tailor")
async def tailor(payload: TailorRequest, settings: Settings = Depends(settings_dep)) -> dict:
    with session_scope(settings) as session:
        job = session.get(Job, payload.job_id)
        if job is None:
            raise HTTPException(404, "job not found")
        resume = session.exec(select(Resume).where(col(Resume.is_base).is_(True))).first()
        profile = session.exec(select(UserProfile).limit(1)).first()
        job_payload = _job_payload(job, None)
        base = (resume.json_resume if resume else None) or (
            profile.json_resume if profile else {}) or {}
    if not base.get("work"):
        raise HTTPException(400, "No base résumé stored yet. Upload one first.")
    agent = TailorAgent(AgentContext(settings=settings))
    result = await agent.execute({"json_resume": base, "jobs": [job_payload],
                                  "profile": profile.json_resume if profile else {}})
    artifacts = result.get("artifacts") or []
    if not artifacts:
        raise HTTPException(400, "Tailoring produced no artifact")
    artifact = artifacts[0]
    from ...documents.resume_render import render_markdown

    with session_scope(settings) as session:
        row = Artifact(job_id=payload.job_id, kind="resume", format="md",
                       title=artifact["title"], body=render_markdown(artifact["json_resume"]),
                       provenance={"json_resume": artifact["json_resume"], "diff": artifact["diff"]},
                       truth_check=artifact["truth_check"],
                       keyword_coverage=artifact["keyword_coverage"])
        session.add(row)
        session.flush()
        artifact_id = row.id
    return {"artifact_id": artifact_id, **artifact}


@router.get("/artifacts")
async def list_artifacts(job_id: int | None = None, kind: str = "",
                         settings: Settings = Depends(settings_dep)) -> list[dict]:
    with session_scope(settings) as session:
        query = select(Artifact)
        if job_id:
            query = query.where(Artifact.job_id == job_id)
        if kind:
            query = query.where(Artifact.kind == kind)
        rows = session.exec(query.order_by(col(Artifact.id).desc()).limit(100)).all()
        return [{"id": a.id, "job_id": a.job_id, "kind": a.kind, "title": a.title,
                 "format": a.format, "body": a.body, "truth_check": a.truth_check,
                 "critic": a.critic, "keyword_coverage": a.keyword_coverage,
                 "created_at": a.created_at.isoformat()} for a in rows]


@router.get("/artifacts/{artifact_id}")
async def get_artifact(artifact_id: int, settings: Settings = Depends(settings_dep)) -> dict:
    with session_scope(settings) as session:
        row = session.get(Artifact, artifact_id)
        if row is None:
            raise HTTPException(404, "artifact not found")
        return {"id": row.id, "job_id": row.job_id, "kind": row.kind, "title": row.title,
                "format": row.format, "body": row.body, "provenance": row.provenance,
                "truth_check": row.truth_check, "critic": row.critic,
                "keyword_coverage": row.keyword_coverage}


@router.post("/artifacts/{artifact_id}/export")
async def export_artifact(artifact_id: int, fmt: str = "pdf",
                          settings: Settings = Depends(settings_dep)) -> dict:
    formats = tuple(f.strip() for f in fmt.split(",") if f.strip() in {"pdf", "docx", "md"})
    if not formats:
        raise HTTPException(400, "supported formats: pdf, docx, md")
    with session_scope(settings) as session:
        row = session.get(Artifact, artifact_id)
        if row is None:
            raise HTTPException(404, "artifact not found")
        title, body, provenance = row.title, row.body, row.provenance or {}
    out_dir = Path(settings.var_path) / "exports"
    json_resume = provenance.get("json_resume")
    if json_resume:
        from ...documents.truthfulness import GroundingReport

        report = GroundingReport(ok=bool((row_truth := (row.truth_check or {})).get("ok", True)),
                                 violations=list(row_truth.get("violations") or []))
        written = export_resume(json_resume, out_dir, stem=f"artifact-{artifact_id}",
                                formats=formats, report=report)
    else:
        from ...documents.resume_render import write_docx, write_pdf

        written = {}
        stem = out_dir / f"artifact-{artifact_id}"
        out_dir.mkdir(parents=True, exist_ok=True)
        if "md" in formats:
            target = stem.with_suffix(".md")
            target.write_text(body, encoding="utf-8")
            written["md"] = str(target)
        if "pdf" in formats:
            written["pdf"] = str(write_pdf(body, stem.with_suffix(".pdf"), title=title))
        if "docx" in formats:
            written["docx"] = str(write_docx(body, stem.with_suffix(".docx")))
    return {"artifact_id": artifact_id, "title": title, "files": written}


@router.get("/pipeline")
async def pipeline(settings: Settings = Depends(settings_dep)) -> dict:
    with session_scope(settings) as session:
        applications = session.exec(select(Application)
                                    .order_by(col(Application.position).asc())).all()
        jobs = {job.id: job for job in session.exec(select(Job)).all()}
        columns: dict[str, list[dict[str, Any]]] = {
            stage: [] for stage in ["saved", "preparing", "applied", "screening",
                                    "interview", "offer", "closed"]}
        for application in applications:
            job = jobs.get(application.job_id)
            columns.setdefault(application.stage, []).append({
                "id": application.id, "job_id": application.job_id,
                "title": job.title if job else "", "company": job.company if job else "",
                "stage": application.stage,
                "next_action_at": (application.next_action_at.isoformat()
                                   if application.next_action_at else ""),
            })
        return {"columns": columns}


class PipelineMove(BaseModel):
    stage: str


@router.patch("/pipeline/{application_id}")
async def move_application(application_id: int, payload: PipelineMove,
                           settings: Settings = Depends(settings_dep)) -> dict:
    agent = TrackerAgent(AgentContext(settings=settings))
    result = agent.move(application_id, payload.stage)
    if result.get("error"):
        raise HTTPException(400, result["error"])
    return result


@router.get("/pipeline/ics")
async def pipeline_ics(settings: Settings = Depends(settings_dep)) -> dict:
    with session_scope(settings) as session:
        applications = session.exec(select(Application)).all()
        jobs = {job.id: job for job in session.exec(select(Job)).all()}
        events = []
        for application in applications:
            job = jobs.get(application.job_id)
            if application.next_action_at:
                events.append({"title": f"Follow up: {job.title if job else 'application'}",
                               "description": f"Stage: {application.stage}",
                               "when": application.next_action_at.strftime("%Y%m%dT%H%M%SZ")})
    from ...agents.tracker import to_ics

    return {"ics": to_ics(events), "count": len(events)}


__all__ = ["router"]
