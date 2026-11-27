"""Hunt persistence: jobs, scores, artifacts, briefings and resume checkpoints."""

from __future__ import annotations

from typing import Any

from ..core.config import Settings
from ..core.db import session_scope
from ..core.models import Artifact, Hunt, Job, JobScore, utcnow

JOB_FIELDS = {
    "source", "external_id", "dedupe_hash", "title", "company", "company_domain", "location",
    "work_mode", "countries", "description", "url", "apply_url", "posted_at", "posted_raw",
    "employment_type", "seniority", "skills", "salary_min", "salary_max", "salary_currency",
    "salary_period", "salary_is_estimated", "trust_score", "trust_flags", "ghost_score",
    "ghost_flags", "is_repost", "raw",
}


def upsert_jobs(settings: Settings, jobs: list[dict[str, Any]], *,
                is_demo: bool) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Persist normalised jobs; return them with database ids and diff stats."""
    stats = {"new": 0, "seen": 0, "repost": 0, "closed": 0}
    stored: list[dict[str, Any]] = []
    with session_scope(settings) as session:
        existing = {row.dedupe_hash: row for row in session.query(Job).all()}
        seen_hashes: set[str] = set()
        for job in jobs:
            key = str(job.get("dedupe_hash") or "")
            payload = {k: v for k, v in job.items() if k in JOB_FIELDS}
            row = existing.get(key)
            if row is None:
                row = Job(user_id="local", is_demo=is_demo, **payload)
                session.add(row)
                session.flush()
                stats["new"] += 1
            else:
                for field_name, value in payload.items():
                    if value not in (None, "", [], {}) or field_name in {"trust_score",
                                                                        "ghost_score"}:
                        setattr(row, field_name, value)
                row.last_seen_at = utcnow()
                row.times_seen = int(row.times_seen or 1) + 1
                row.is_repost = row.times_seen > 2
                if row.is_repost:
                    stats["repost"] += 1
                stats["seen"] += 1
            seen_hashes.add(key)
            stored.append({**job, "id": row.id, "times_seen": row.times_seen,
                           "first_seen_at": row.first_seen_at})
        for key, row in existing.items():
            if key and key not in seen_hashes and row.last_seen_at and \
                    (utcnow() - row.last_seen_at).days >= 4 and row.closed_at is None:
                row.closed_at = utcnow()
                stats["closed"] += 1
    return stored, stats


def save_scores(settings: Settings, hunt_id: int, jobs: list[dict[str, Any]],
                scores: dict[str, dict[str, Any]]) -> int:
    saved = 0
    with session_scope(settings) as session:
        for index, job in enumerate(jobs):
            if not job.get("id"):
                continue
            key = str(job.get("dedupe_hash") or index)
            result = scores.get(key)
            if not result:
                continue
            session.add(JobScore(
                job_id=int(job["id"]), hunt_id=hunt_id, score=float(result.get("score", 0)),
                confidence=float(result.get("confidence", 0.5)),
                bucket=str(result.get("bucket", "target")),
                breakdown=result.get("breakdown") or {},
                why=result.get("why") or [], gaps=result.get("gaps") or [],
                how_to_close=result.get("how_to_close") or [],
                red_flags=result.get("red_flags") or [],
                matched_skills=result.get("matched_skills") or [],
                missing_skills=result.get("missing_skills") or [],
                judge=result.get("judge") or {}))
            saved += 1
    return saved


def save_artifacts(settings: Settings, artifacts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    with session_scope(settings) as session:
        for artifact in artifacts:
            body = artifact.get("body") or ""
            if not body and artifact.get("json_resume"):
                from ..documents.resume_render import render_markdown

                body = render_markdown(artifact["json_resume"])
            row = Artifact(
                job_id=artifact.get("job_id"), kind=str(artifact.get("kind", "resume")),
                format=str(artifact.get("format", "md")), title=str(artifact.get("title", "")),
                body=body, provenance=artifact.get("provenance") or {},
                truth_check=artifact.get("truth_check") or {},
                keyword_coverage=float(artifact.get("keyword_coverage") or 0),
                critic=artifact.get("critic") or {})
            session.add(row)
            session.flush()
            out.append({**artifact, "id": row.id, "body": body})
    return out


def append_stage(settings: Settings, hunt_id: int, stage: str,
                 extra: dict[str, Any] | None = None) -> None:
    """Checkpoint the graph: the current stage is durable so a run can resume."""
    with session_scope(settings) as session:
        hunt = session.get(Hunt, hunt_id)
        if hunt is None:
            return
        stats = dict(hunt.stats or {})
        stats["stage"] = stage
        stats["checkpoint_at"] = utcnow().isoformat()
        if extra:
            stats.update(extra)
        hunt.stats = stats
        hunt.updated_at = utcnow()


def finalize(settings: Settings, hunt_id: int, *, status: str, summary: str = "",
             stats: dict[str, Any] | None = None, error: str = "",
             jobs_found: int = 0, jobs_ranked: int = 0) -> None:
    with session_scope(settings) as session:
        hunt = session.get(Hunt, hunt_id)
        if hunt is None:
            return
        hunt.status = status
        hunt.summary = summary[:4000]
        hunt.error = error[:1000]
        hunt.jobs_found = jobs_found
        hunt.jobs_ranked = jobs_ranked
        hunt.finished_at = utcnow()
        merged = dict(hunt.stats or {})
        if stats:
            merged.update(stats)
        hunt.stats = merged
