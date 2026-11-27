"""Writer: cover letters, recruiter outreach, referral asks and follow-ups. Facts only."""

from __future__ import annotations

import re
from typing import Any

from ..core.security import sanitize_untrusted
from .base import BaseAgent


class WriterAgent(BaseAgent):
    name = "writer"
    description = "Writes grounded cover letters and outreach with tone control."
    requires_llm = True

    async def execute(self, state: dict[str, Any]) -> dict[str, Any]:
        jobs = list(state.get("jobs") or [])[: int(state.get("writer_top_k") or 2)]
        profile = state.get("profile") or {}
        tone = str(state.get("tone") or "warm, direct")
        artifacts: list[dict[str, Any]] = []
        facts = "; ".join(str(a) for a in (profile.get("achievements") or [])[:5])
        skills = ", ".join(str(s.get("name")) for s in (profile.get("skills") or [])[:10])
        for job in jobs:
            prompt = (
                f"Write a cover letter for this job. Tone: {tone}. "
                "Use ONLY these true facts about the candidate; invent nothing, "
                "no fake metrics, no fake employers.\n"
                f"FACTS: {facts or 'no quantified achievements available'}\n"
                f"SKILLS: {skills}\n"
                f"JOB: {job.get('title')} at {job.get('company')}\n"
                f"JOB TEXT: {sanitize_untrusted(str(job.get('description','')), 1500)}"
            )
            letter = await self.ctx.router.text("writer", prompt, agent=self.name,
                                                hunt_id=self.ctx.hunt_id,
                                                budget=self.ctx.budget)
            note_prompt = (
                f"Write a LinkedIn connection note of at most 300 characters for a "
                f"recruiter at {job.get('company')} about the {job.get('title')} role. "
                f"Ground it in these skills: {skills}. No flattery, no invented facts."
            )
            note = await self.ctx.router.text("fast", note_prompt, agent=self.name,
                                              hunt_id=self.ctx.hunt_id,
                                              budget=self.ctx.budget)
            note_text = re.sub(r"\s+", " ", note.text).strip()[:300]
            artifacts.append({
                "kind": "cover_letter", "job_id": job.get("id"),
                "title": f"Cover letter - {job.get('company')}",
                "body": letter.text, "format": "md",
                "provenance": {"grounded_facts": facts, "tone": tone,
                               "provider": letter.provider},
            })
            artifacts.append({
                "kind": "outreach", "job_id": job.get("id"),
                "title": f"Recruiter note - {job.get('company')}",
                "body": note_text, "format": "txt",
                "provenance": {"max_chars": 300, "channel": "linkedin"},
            })
            self.ctx.emit(self.name, "artifact",
                          f"cover letter + 300-char note for {job.get('company')}")
        return {"artifacts": artifacts}
