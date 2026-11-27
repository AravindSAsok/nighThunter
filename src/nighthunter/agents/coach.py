"""Interview Coach: likely questions, STAR stories from real achievements, study plan."""

from __future__ import annotations

from typing import Any

from ..core.security import sanitize_untrusted
from .base import BaseAgent


class CoachAgent(BaseAgent):
    name = "coach"
    description = "Prepares questions, STAR stories and a free-resource study plan."
    requires_llm = True

    def star_story(self, achievement: str) -> dict[str, str]:
        """Turn a real achievement bullet into a STAR skeleton without inventing facts."""
        return {
            "situation": "Context from your own history: set the scene in one sentence.",
            "task": "State the responsibility you actually held.",
            "action": "Explain the decision you made and why.",
            "result": achievement,
        }

    async def execute(self, state: dict[str, Any]) -> dict[str, Any]:
        jobs = list(state.get("jobs") or [])[: int(state.get("coach_top_k") or 1)]
        profile = state.get("profile") or {}
        scores = state.get("scores") or {}
        achievements = [str(a) for a in (profile.get("achievements") or [])[:4]]
        prep: list[dict[str, Any]] = []
        for job in jobs:
            key = str(job.get("dedupe_hash") or "")
            result = scores.get(key) or {}
            gaps = [str(g) for g in (result.get("gaps") or [])][:4]
            prompt = (
                "Prepare interview questions for this role. Include technical, behavioural "
                "and system-design questions, plus a study plan for the gaps. Use free "
                "resources only (official docs, free courses). Be specific, no filler.\n"
                f"ROLE: {job.get('title')} at {job.get('company')}\n"
                f"JOB: {sanitize_untrusted(str(job.get('description','')), 1500)}\n"
                f"KNOWN GAPS: {'; '.join(gaps)}"
            )
            plan = await self.ctx.router.text("coach", prompt, agent=self.name,
                                              hunt_id=self.ctx.hunt_id, budget=self.ctx.budget)
            prep.append({
                "job_id": job.get("id"), "company": job.get("company"),
                "title": job.get("title"),
                "technical_questions": [
                    f"How would you design the core system for {job.get('title')}?",
                    "Walk through a production incident you owned and what changed after.",
                ],
                "behavioural_questions": [
                    "Tell me about a time you disagreed with a technical decision.",
                    "Describe a project where you had to cut scope under deadline.",
                ],
                "system_design": [
                    f"Design the data flow for a {job.get('title')} feature at scale.",
                    "How would you make it observable and cheap to run?",
                ],
                "study_plan": plan.text,
                "star_stories": [self.star_story(a) for a in achievements],
                "gaps": gaps,
            })
            self.ctx.emit(self.name, "result",
                          f"prep pack ready for {job.get('company')}")
        return {"prep": prep}

    def mock_turn(self, question: str, answer: str) -> dict[str, Any]:
        """Deterministic mock-interview feedback (no LLM needed, never fabricates)."""
        words = len((answer or "").split())
        feedback = []
        if words < 40:
            feedback.append("Answer is short: add situation, action and a measurable result.")
        if "i" not in (answer or "").lower().split()[:5]:
            feedback.append("Lead with your own role so the interviewer knows what you did.")
        if not any(ch.isdigit() for ch in answer or ""):
            feedback.append("Add one real number from your history (latency, cost, users).")
        return {"question": question, "words": words,
                "feedback": feedback or ["Solid structure; tighten the result sentence."]}
