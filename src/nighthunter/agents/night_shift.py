"""Night Shift: diffs new jobs against history, builds and delivers the Morning Briefing."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from ..core.db import session_scope
from ..core.models import Application, Briefing, utcnow
from .base import BaseAgent


class NightShiftAgent(BaseAgent):
    name = "night_shift"
    description = "Nightly diff, Morning Briefing, Daily Apply Plan and optional delivery."

    def freshness_factor(self, job: dict[str, Any]) -> float:
        posted = job.get("posted_at")
        if not isinstance(posted, datetime):
            return 0.6
        age = max(0, (utcnow() - posted).days)
        return max(0.2, 1.0 - age / 30)

    async def execute(self, state: dict[str, Any]) -> dict[str, Any]:
        jobs = list(state.get("jobs") or [])
        scores = state.get("scores") or {}
        ranked: list[dict[str, Any]] = []
        for index, job in enumerate(jobs):
            key = str(job.get("dedupe_hash") or index)
            result = scores.get(key) or {}
            if float(result.get("score", 0)) <= 0:
                continue
            ranked.append({"job": job, "score": float(result.get("score", 0)),
                           "bucket": result.get("bucket", "target"),
                           "why": result.get("why", []),
                           "gaps": result.get("gaps", [])})
        ranked.sort(key=lambda item: -item["score"])
        top = ranked[:5]
        apply_plan = sorted(
            ranked, key=lambda item: -(item["score"] * self.freshness_factor(item["job"]))
        )[:5]
        expiring = [
            {"title": item["job"].get("title"), "company": item["job"].get("company"),
             "posted": str(item["job"].get("posted_at") or item["job"].get("posted_raw")),
             "reason": "Older postings close sooner"}
            for item in ranked
            if isinstance(item["job"].get("posted_at"), datetime)
            and (utcnow() - item["job"]["posted_at"]).days >= 21
        ][:5]
        with session_scope(self.ctx.settings) as session:
            followups = [
                {"application_id": row.id, "job_id": row.job_id, "stage": row.stage,
                 "due": row.next_action_at.isoformat() if row.next_action_at else ""}
                for row in session.query(Application).all()
                if row.next_action_at and row.next_action_at <= utcnow() + timedelta(days=2)
            ]
            new_count = sum(1 for item in ranked if item["job"].get("times_seen", 1) <= 1)
            headline = (f"{len(top)} strong matches from {len(jobs)} postings"
                        + (f", {new_count} new since your last hunt" if new_count else ""))
            briefing = Briefing(
                hunt_id=self.ctx.hunt_id, date=utcnow().date().isoformat(), headline=headline,
                top_jobs=[{"title": i["job"].get("title"), "company": i["job"].get("company"),
                           "score": i["score"], "bucket": i["bucket"],
                           "why": i["why"][:2]} for i in top],
                expiring=expiring, followups=followups,
                apply_plan=[{"title": i["job"].get("title"),
                             "company": i["job"].get("company"), "score": i["score"],
                             "apply_url": i["job"].get("apply_url")} for i in apply_plan],
                stats={"jobs": len(jobs), "scored": len(ranked),
                       "degraded": self.ctx.budget.degraded, "notes": self.ctx.budget.notes})
            session.add(briefing)
            session.flush()
            briefing_id = briefing.id
            top_payload = list(briefing.top_jobs or [])
            apply_payload = list(briefing.apply_plan or [])
            headline_payload = str(briefing.headline)
        headline = headline_payload
        self.ctx.emit(self.name, "result", f"Morning Briefing ready: {headline}",
                      {"briefing_id": briefing_id})
        delivered: list[str] = []
        if any(self.ctx.settings.notify_toggles.values()):
            from ..notify.dispatch import deliver_briefing

            delivered = await deliver_briefing(self.ctx.settings, headline,
                                               top_jobs=list(top_payload or []))
        return {"briefing": {"id": briefing_id, "headline": headline,
                             "top_jobs": top_payload, "apply_plan": apply_payload,
                             "expiring": expiring, "followups": followups},
                "delivered": delivered}
