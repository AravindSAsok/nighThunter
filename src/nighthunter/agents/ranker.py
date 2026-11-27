"""Matcher / Ranker: hard filters -> skills -> embeddings -> LLM judge on top N."""

from __future__ import annotations

from typing import Any

import numpy as np

from ..core.config import Weights
from ..llm.embeddings import cosine, get_embedder
from ..pipeline.scoring import _profile_skills, score_job
from .base import BaseAgent
from .schemas import ScoreVerdict

JUDGE_LIMIT = 8


class RankerAgent(BaseAgent):
    name = "ranker"
    description = "Cascades filters, skill graph, embeddings and an LLM judge into a 0-100 score."
    requires_llm = True

    def _embedding_sim(self, profile: dict[str, Any], job: dict[str, Any]) -> float:
        embedder = get_embedder()
        profile_text = " ".join(_profile_skills(profile)[:25]) + " " + str(
            profile.get("headline", ""))
        job_text = f"{job.get('title','')} {job.get('description','')[:1500]}"
        if not profile_text.strip():
            return 0.5
        return max(0.0, cosine(embedder.embed([profile_text])[0],
                               embedder.embed([job_text])[0]))

    async def execute(self, state: dict[str, Any]) -> dict[str, Any]:
        profile = state.get("profile") or {}
        prefs = state.get("prefs") or {}
        weights = dict(self.ctx.settings.weights.as_dict())
        weights.update(prefs.get("weights") or {})
        jobs = list(state.get("jobs") or [])

        preliminary: list[tuple[dict[str, Any], dict[str, Any]]] = []
        for job in jobs:
            if job.get("deal_breakers"):
                job = {**job, "score": 0.0, "bucket": "blocked"}
                preliminary.append((job, {"score": 0.0, "bucket": "blocked",
                                          "why": ["Deal-breaker applied."],
                                          "gaps": [], "how_to_close": [],
                                          "red_flags": job["deal_breakers"],
                                          "breakdown": {}, "confidence": 0.9,
                                          "matched_skills": [], "missing_skills": []}))
                continue
            result = score_job(job, profile, prefs, weights)
            result["embedding_similarity"] = round(self._embedding_sim(profile, job), 3)
            blended = result["score"] * 0.85 + result["embedding_similarity"] * 100 * 0.15
            result["score"] = round(blended, 1)
            preliminary.append((job, result))

        preliminary.sort(key=lambda pair: -pair[1].get("score", 0))
        judged = 0
        for job, result in preliminary[:JUDGE_LIMIT]:
            if not self.ctx.budget.allow_llm() or result.get("score", 0) < 25:
                continue
            prompt = (
                "Judge this job against the candidate profile. Be honest about gaps.\n"
                f"TITLE: {job.get('title')}\nCOMPANY: {job.get('company')}\n"
                f"JOB SKILLS: {', '.join(map(str, (job.get('skills') or [])[:15]))}\n"
                f"JOB TEXT: {str(job.get('description',''))[:1200]}\n"
                f"CANDIDATE SKILLS: {', '.join(_profile_skills(profile)[:20])}\n"
                f"CANDIDATE SENIORITY: {profile.get('seniority')}\n"
                f"RULE: never invent experience. Score 0-100 for fit."
            )
            llm = await self.ctx.router.complete_json(
                "smart", prompt, ScoreVerdict, agent=self.name,
                hunt_id=self.ctx.hunt_id, budget=self.ctx.budget)
            verdict = llm.data or {}
            if verdict:
                judged += 1
                blended = result["score"] * 0.7 + float(verdict.get("score", 60)) * 0.3
                result["score"] = round(blended, 1)
                result["judge"] = verdict
                for gap in verdict.get("gaps") or []:
                    if gap and gap not in result["gaps"]:
                        result["gaps"].append(gap)
                for flag in verdict.get("red_flags") or []:
                    if flag and flag not in result["red_flags"]:
                        result["red_flags"].append(flag)

        for job, result in preliminary:
            score = result["score"]
            if result.get("red_flags"):
                result["bucket"] = "blocked" if score < 40 else result.get("bucket", "target")
            if score >= 78:
                result["bucket"] = "safety"
            elif score >= 58:
                result["bucket"] = "target"
            elif score > 0:
                result["bucket"] = "reach"

        scores = {str(job.get("dedupe_hash") or index): result
                  for index, (job, result) in enumerate(preliminary)}
        ordered = [job for job, _ in preliminary]
        self.ctx.emit(self.name, "reasoning",
                      f"{len(ordered)} jobs scored, {judged} judged by the LLM rubric; "
                      f"top score {preliminary[0][1]['score'] if preliminary else 0}")
        return {"jobs": ordered, "scores": scores,
                "shortlist": [job.get("dedupe_hash") or str(i)
                              for i, (job, r) in enumerate(preliminary[:10])
                              if r.get("score", 0) >= 45]}
