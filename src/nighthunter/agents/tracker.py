"""Pipeline Tracker: kanban stages, contacts, notes, follow-ups and .ics export."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from ..core.db import col, session_scope
from ..core.models import Application, utcnow
from .base import BaseAgent

STAGES = ["saved", "preparing", "applied", "screening", "interview", "offer", "closed"]


def _as_datetime(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value
    if isinstance(value, str) and value:
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            return None
    return None


def to_ics(events: list[dict[str, Any]]) -> str:
    """Minimal RFC 5545 calendar for follow-up reminders."""
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//NightHunter//EN",
             "CALSCALE:GREGORIAN"]
    for event in events:
        when: datetime = _as_datetime(event.get("when")) or (utcnow() + timedelta(days=1))
        stamp = when.strftime("%Y%m%dT%H%M%SZ")
        lines += [
            "BEGIN:VEVENT",
            f"UID:nighthunter-{abs(hash(str(event.get('title', ''))))}@localhost",
            f"DTSTAMP:{utcnow().strftime('%Y%m%dT%H%M%SZ')}",
            f"DTSTART:{stamp}", f"DTEND:{stamp}",
            f"SUMMARY:{event.get('title', 'Follow up')}",
            f"DESCRIPTION:{event.get('description', '')}",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines)


class TrackerAgent(BaseAgent):
    name = "tracker"
    description = "Tracks the application pipeline, follow-ups and stale applications."

    async def execute(self, state: dict[str, Any]) -> dict[str, Any]:
        jobs = list(state.get("jobs") or [])[: int(state.get("tracker_top_k") or 5)]
        created = 0
        with session_scope(self.ctx.settings) as session:
            existing = {row.job_id for row in session.query(Application).all()}
            for position, job in enumerate(jobs):
                if not job.get("id") or job["id"] in existing:
                    continue
                session.add(Application(
                    job_id=int(job["id"]), stage="saved", position=position,
                    next_action_at=utcnow() + timedelta(days=2),
                    notes="Added by the tracker after ranking."))
                created += 1
            session.flush()
            applications = session.query(Application).all()
            followups = [
                {"id": row.id, "job_id": row.job_id, "stage": row.stage,
                 "when": row.next_action_at.isoformat() if row.next_action_at else ""}
                for row in applications
                if row.next_action_at and row.next_action_at <= utcnow() + timedelta(days=2)
            ]
            stale = [
                {"id": row.id, "job_id": row.job_id, "stage": row.stage}
                for row in applications
                if row.stage == "applied" and row.applied_at and
                (utcnow() - row.applied_at) > timedelta(days=10)
            ]
        self.ctx.emit(self.name, "reasoning",
                      f"{created} applications staged, {len(followups)} follow-ups due, "
                      f"{len(stale)} stale")
        return {"tracker": {"created": created, "stages": STAGES,
                            "followups": followups, "stale": stale},
                "ics": to_ics(followups)}

    def add(self, job_id: int, stage: str = "saved") -> dict[str, Any]:
        """Add one job to the pipeline (idempotent)."""
        with session_scope(self.ctx.settings) as session:
            existing = (session.query(Application)
                        .filter(col(Application.job_id) == job_id).first())
            if existing is not None:
                return {"application_id": existing.id, "stage": existing.stage,
                        "created": False}
            row = Application(job_id=job_id, stage=stage, position=0,
                              next_action_at=utcnow() + timedelta(days=2),
                              notes="Added manually.")
            session.add(row)
            session.flush()
            return {"application_id": row.id, "stage": row.stage, "created": True}

    def move(self, application_id: int, stage: str) -> dict[str, Any]:
        if stage not in STAGES:
            return {"error": f"unknown stage {stage}"}
        with session_scope(self.ctx.settings) as session:
            row = session.get(Application, application_id)
            if row is None:
                return {"error": "application not found"}
            row.stage = stage
            row.updated_at = utcnow()
            if stage == "applied":
                row.applied_at = utcnow()
                row.next_action_at = utcnow() + timedelta(days=7)
            return {"id": row.id, "stage": row.stage}
