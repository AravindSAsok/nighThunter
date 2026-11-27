"""Health, settings, sources, providers, agents, insights, profile and maintenance."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlmodel import select

from ... import __version__
from ...agents.registry import AGENT_CLASSES
from ...core.config import Settings, get_settings, reset_settings_cache
from ...core.db import col, session_scope
from ...core.models import (
    Application,
    Artifact,
    Feedback,
    Hunt,
    Job,
    JobScore,
    Resume,
    Setting,
    UserProfile,
    utcnow,
)
from ...core.security import validate_upload
from ...doctor import run_doctor
from ...documents.resume_parse import build_profile, parse_resume, synthetic_profile
from ...llm.router import get_router
from ...notify.dispatch import test_channel
from ...sources.registry import get_registry
from ..deps import require_token, settings_dep

router = APIRouter(prefix="/api/v1", tags=["system"])


@router.get("/health")
async def health(settings: Settings = Depends(settings_dep)) -> dict[str, Any]:
    return {"status": "ok", "version": __version__, "mode": "demo" if settings.mock_llm else "live",
            "privacy_mode": settings.privacy_mode, "database": str(settings.db_path),
            "time": utcnow().isoformat()}


@router.get("/version")
async def version() -> dict[str, str]:
    return {"name": "NightHunter", "version": __version__}


@router.get("/providers", dependencies=[Depends(require_token)])
async def providers() -> dict[str, Any]:
    describe = get_router().describe()
    describe["configured_providers"].pop("ollama", None)
    return describe


@router.get("/agents", dependencies=[Depends(require_token)])
async def agents() -> list[dict[str, str]]:
    return [{"id": cls.name, "label": cls.name.replace("_", " ").title(),
             "description": cls.description} for cls in AGENT_CLASSES.values()]


@router.get("/sources", dependencies=[Depends(require_token)])
async def sources(settings: Settings = Depends(settings_dep)) -> dict[str, Any]:
    registry = get_registry(settings)
    with session_scope(settings) as session:
        counts = Counter(job.source for job in session.exec(select(Job)).all())
        disabled = _disabled(settings)
    return {"sources": [{**row, "jobs": counts.get(row["id"], 0),
                         "enabled": row["enabled"] and row["id"] not in disabled}
                        for row in registry.describe()],
            "jobspy_notice": "JobSpy scraping is opt-in and may break or breach site terms."}


def _disabled(settings: Settings) -> set[str]:
    with session_scope(settings) as session:
        row = session.get(Setting, "disabled_sources")
        return set(row.value.get("ids", []) if row else [])


class SourceToggle(BaseModel):
    enabled: bool


@router.post("/sources/{source_id}/toggle", dependencies=[Depends(require_token)])
async def toggle_source(source_id: str, payload: SourceToggle,
                        settings: Settings = Depends(settings_dep)) -> dict[str, Any]:
    registry = get_registry(settings)
    if registry.get(source_id) is None:
        raise HTTPException(404, "unknown source")
    disabled = _disabled(settings)
    if payload.enabled:
        disabled.discard(source_id)
    else:
        disabled.add(source_id)
    with session_scope(settings) as session:
        row = session.get(Setting, "disabled_sources")
        if row is None:
            session.add(Setting(key="disabled_sources", value={"ids": sorted(disabled)}))
        else:
            row.value = {"ids": sorted(disabled)}
    return {"id": source_id, "enabled": payload.enabled}


@router.get("/sources/health", dependencies=[Depends(require_token)])
async def source_health(settings: Settings = Depends(settings_dep)) -> list[dict[str, Any]]:
    return await get_registry(settings).health()


@router.get("/doctor", dependencies=[Depends(require_token)])
async def doctor(live_sources: bool = False,
                 settings: Settings = Depends(settings_dep)) -> dict[str, Any]:
    report = await run_doctor(settings, live_sources=live_sources)
    return report.as_dict()


class SettingsPatch(BaseModel):
    privacy_mode: str | None = Field(default=None, pattern="^(strict|balanced|local-only)$")
    weights: dict[str, float] | None = None
    schedule: dict[str, Any] | None = None
    prefs: dict[str, Any] | None = None
    mock_llm: bool | None = None


@router.get("/settings", dependencies=[Depends(require_token)])
async def get_settings_route(settings: Settings = Depends(settings_dep)) -> dict[str, Any]:
    with session_scope(settings) as session:
        stored = {row.key: row.value for row in session.exec(select(Setting)).all()}
    return {"privacy_mode": settings.privacy_mode, "mock_llm": settings.mock_llm,
            "weights": settings.weights.model_dump(),
            "schedule": settings.hunt.model_dump(), "timezone": settings.timezone,
            "api_token_required": bool(settings.api_token), "var_dir": str(settings.var_path),
            "stored": {k: _loads(v) for k, v in stored.items() if k != "disabled_sources"},
            "providers": get_router().describe()["mode"],
            "notifications": {"telegram": bool(settings.telegram_bot_token),
                              "discord": bool(settings.discord_webhook_url),
                              "ntfy": bool(settings.ntfy_topic), "email": bool(settings.smtp_host)}}


def _loads(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return value


@router.patch("/settings", dependencies=[Depends(require_token)])
async def patch_settings(payload: SettingsPatch,
                         settings: Settings = Depends(settings_dep)) -> dict[str, Any]:
    updates = {k: v for k, v in payload.model_dump(exclude_none=True).items()}
    with session_scope(settings) as session:
        for key, value in updates.items():
            row = session.get(Setting, key)
            if row is None:
                session.add(Setting(key=key, value={"value": value}))
            else:
                row.value = {"value": value}
        if "prefs" in updates:
            profile = session.exec(select(UserProfile).limit(1)).first()
            if profile is not None:
                profile.preferences = updates["prefs"]
    reset_settings_cache()
    return {"ok": True, "updated": sorted(updates)}


@router.get("/profile", dependencies=[Depends(require_token)])
async def get_profile(settings: Settings = Depends(settings_dep)) -> dict[str, Any]:
    with session_scope(settings) as session:
        profile = session.exec(select(UserProfile).limit(1)).first()
        resumes = session.exec(select(Resume).order_by(col(Resume.id).desc())).all()
        if profile is None:
            return {"mode": "D", "profile": {}, "resumes": []}
        return {"mode": profile.mode, "profile": profile.enriched or {},
                "preferences": profile.preferences,
                "json_resume": profile.json_resume,
                "resumes": [{"id": r.id, "label": r.label, "is_base": r.is_base,
                             "format": r.format} for r in resumes]}


class ProfileBody(BaseModel):
    prefs: dict[str, Any] = Field(default_factory=dict)
    json_resume: dict[str, Any] | None = None
    github: str = ""


@router.post("/profile", dependencies=[Depends(require_token)])
async def save_profile(payload: ProfileBody,
                       settings: Settings = Depends(settings_dep)) -> dict[str, Any]:
    json_resume = payload.json_resume
    mode = "A" if json_resume else ("C" if payload.prefs else "D")
    enriched = build_profile(json_resume) if json_resume else synthetic_profile(payload.prefs)
    if not json_resume and not payload.prefs:
        enriched = synthetic_profile({})
    with session_scope(settings) as session:
        profile = session.exec(select(UserProfile).limit(1)).first()
        if profile is None:
            profile = UserProfile(mode=mode, json_resume=json_resume or {},
                                  enriched=enriched, preferences=payload.prefs)
            session.add(profile)
        else:
            profile.mode = mode
            profile.json_resume = json_resume or profile.json_resume
            profile.enriched = enriched
            profile.preferences = payload.prefs or profile.preferences
        session.flush()
        profile_id = profile.id
    return {"ok": True, "mode": mode, "profile_id": profile_id, "enriched": enriched}


@router.post("/resume", dependencies=[Depends(require_token)])
async def upload_resume(file: UploadFile = File(...),
                        settings: Settings = Depends(settings_dep)) -> dict[str, Any]:
    data = await file.read()
    check = validate_upload(file.filename or "resume", len(data))
    if not check.ok:
        raise HTTPException(400, check.reason)
    json_resume, fmt = parse_resume(data, file.filename or "resume.txt")
    enriched = build_profile(json_resume)
    settings.ensure_dirs()
    target = settings.uploads_dir / f"{utcnow().strftime('%Y%m%d%H%M%S')}-{Path(file.filename or 'resume').name}"
    target.write_bytes(data)
    with session_scope(settings) as session:
        for existing in session.exec(select(Resume)).all():
            existing.is_base = False
        resume = Resume(label=Path(file.filename or "resume").stem, format=fmt,
                        filename=file.filename or "", json_resume=json_resume, is_base=True,
                        file_path=str(target))
        session.add(resume)
        profile = session.exec(select(UserProfile).limit(1)).first()
        if profile is None:
            session.add(UserProfile(mode="A", json_resume=json_resume, enriched=enriched))
        else:
            profile.mode = "A"
            profile.json_resume = json_resume
            profile.enriched = enriched
        session.flush()
        resume_id = resume.id
    return {"ok": True, "resume_id": resume_id, "format": fmt, "enriched": enriched,
            "json_resume": json_resume}


class NotifyTest(BaseModel):
    channel: str = Field(pattern="^(telegram|discord|ntfy|email|desktop)$")


@router.post("/notifications/test", dependencies=[Depends(require_token)])
async def notification_test(payload: NotifyTest,
                            settings: Settings = Depends(settings_dep)) -> dict[str, Any]:
    return await test_channel(settings, payload.channel)


@router.get("/insights", dependencies=[Depends(require_token)])
async def insights(settings: Settings = Depends(settings_dep)) -> dict[str, Any]:
    job_rows: list[dict[str, Any]] = []
    with session_scope(settings) as session:
        for job in session.exec(select(Job)).all():
            job_rows.append({"source": job.source, "skills": list(job.skills or []),
                             "salary_min": job.salary_min,
                             "salary_currency": job.salary_currency})
        scores = [{"bucket": row.bucket} for row in session.exec(select(JobScore)).all()]
        applications = [{"stage": row.stage}
                        for row in session.exec(select(Application)).all()]
        feedback = [{"action": row.action} for row in session.exec(select(Feedback)).all()]
        hunts = [{"id": h.id, "status": h.status, "jobs_found": h.jobs_found,
                  "summary": h.summary}
                 for h in session.exec(select(Hunt).order_by(col(Hunt.id).desc()).limit(10)).all()]
    skills = Counter(skill for row in job_rows for skill in row["skills"])
    sources = Counter(row["source"] for row in job_rows)
    salaries: dict[str, list[float]] = {}
    for row in job_rows:
        if row["salary_min"] and row["salary_currency"]:
            salaries.setdefault(row["salary_currency"], []).append(float(row["salary_min"]))
    bands = {currency: {"min": min(values), "median": sorted(values)[len(values) // 2],
                        "max": max(values), "n": len(values)}
             for currency, values in salaries.items()}
    funnel = Counter(application["stage"] for application in applications)
    buckets = Counter(score["bucket"] for score in scores)
    return {
        "jobs": len(job_rows),
        "skills": [{"skill": skill, "count": count} for skill, count in skills.most_common(20)],
        "sources": [{"source": source, "jobs": count} for source, count in sources.most_common()],
        "salary_bands": bands,
        "funnel": dict(funnel),
        "buckets": dict(buckets),
        "feedback": dict(Counter(item["action"] for item in feedback)),
        "hunts": hunts,
        "learning": _learning_summary(settings),
    }


def _learning_summary(settings: Settings) -> dict[str, Any]:
    with session_scope(settings) as session:
        row = session.get(Setting, "learning_model")
        return _loads(row.value) if row else {}


@router.get("/export", dependencies=[Depends(require_token)])
async def export_all(settings: Settings = Depends(settings_dep)) -> dict[str, Any]:
    with session_scope(settings) as session:
        return {
            "exported_at": utcnow().isoformat(),
            "hunts": [{"id": h.id, "mode": h.mode, "status": h.status, "plan": h.plan,
                       "stats": h.stats, "summary": h.summary}
                      for h in session.exec(select(Hunt)).all()],
            "jobs": [{"title": j.title, "company": j.company, "source": j.source, "url": j.url}
                     for j in session.exec(select(Job)).all()],
            "artifacts": [{"title": a.title, "kind": a.kind, "body": a.body}
                          for a in session.exec(select(Artifact)).all()],
            "applications": [{"job_id": a.job_id, "stage": a.stage}
                             for a in session.exec(select(Application)).all()],
            "feedback": [{"job_id": f.job_id, "action": f.action} for f in
                         session.exec(select(Feedback)).all()],
        }


@router.delete("/data", dependencies=[Depends(require_token)])
async def delete_all(settings: Settings = Depends(settings_dep)) -> dict[str, Any]:
    with session_scope(settings) as session:
        removed = {}
        for model in (JobScore, Artifact, Application, Feedback, Job, Hunt, Resume,
                      UserProfile, Setting):
            rows = session.exec(select(model)).all()
            removed[model.__name__] = len(rows)
            for row in rows:
                session.delete(row)
    return {"ok": True, "removed": removed}


__all__ = ["router", "get_settings"]
