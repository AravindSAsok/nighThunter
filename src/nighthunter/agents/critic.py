"""Critic / QA: independent review of every generated artifact, one bounded retry."""

from __future__ import annotations

import re
from typing import Any

from .base import BaseAgent
from .schemas import CriticVerdict

BANNED_PATTERNS = [
    (r"\b(i|we) (single[- ]handedly|revolutionized|transformed) the (entire|whole) (company|industry)\b",
     "grandiose unverifiable claim"),
    (r"\b\d{3,}%\s*(growth|increase|improvement)\b", "implausible percentage claim"),
    (r"\b(worked at|employee of) (google|meta|amazon|microsoft|apple)\b", "unverified employer claim"),
]


class CriticAgent(BaseAgent):
    name = "critic"
    description = "Reviews artifacts for grounding, tone, length and duplicates; may reject once."
    requires_llm = True

    async def review(self, artifact: dict[str, Any], base_resume: dict[str, Any]) -> dict[str, Any]:
        body = str(artifact.get("body") or "")
        issues: list[str] = []
        for pattern, label in BANNED_PATTERNS:
            if re.search(pattern, body, re.IGNORECASE):
                issues.append(label)
        if artifact.get("kind") == "outreach" and len(body) > 300:
            issues.append(f"LinkedIn note is {len(body)} characters (limit 300)")
        if artifact.get("kind") == "cover_letter":
            if len(body.split()) < 60:
                issues.append("Cover letter is too short to be useful")
            if len(body.split()) > 450:
                issues.append("Cover letter is too long; recruiters skim")
            company = str(artifact.get("title", "")).split(" - ")[-1]
            if company and company.lower() not in body.lower():
                issues.append("Cover letter never names the company")
        truth = artifact.get("truth_check") or {}
        if truth and not truth.get("ok", True):
            issues.extend(str(v) for v in (truth.get("violations") or [])[:3])
        resume_text = " ".join(
            str(h) for job in base_resume.get("work") or []
            for h in (job.get("highlights") or [])
        )
        for metric in re.findall(r"\b\d[\d,.]*\s*(?:%|x|ms|k)\b", body):
            if metric.strip() and metric.strip().lower() not in resume_text.lower() and \
                    artifact.get("kind") in {"resume", "cover_letter"}:
                issues.append(f"Metric {metric} does not appear in the source résumé")
        verdict = CriticVerdict(approved=not issues, issues=issues[:8],
                                tone="direct" if issues else "neutral",
                                feedback="; ".join(issues[:5]))
        if issues:
            prompt = (
                "A generated document failed review. Name the single most important fix in "
                f"one sentence. Issues: {'; '.join(issues[:5])}"
            )
            llm = await self.ctx.router.complete_json(
                "fast", prompt, CriticVerdict, agent=self.name, hunt_id=self.ctx.hunt_id,
                budget=self.ctx.budget)
            if llm.data:
                verdict.feedback = str(llm.data.get("feedback") or verdict.feedback)
        return verdict.model_dump()

    async def execute(self, state: dict[str, Any]) -> dict[str, Any]:
        base = state.get("json_resume") or (state.get("profile") or {}).get("json_resume") or {}
        artifacts = list(state.get("artifacts") or [])
        reviews = []
        approved = rejected = 0
        for artifact in artifacts:
            verdict = await self.review(artifact, base)
            reviews.append({"artifact": artifact.get("title"), "kind": artifact.get("kind"),
                            **verdict})
            if verdict["approved"]:
                approved += 1
            else:
                rejected += 1
                self.ctx.emit(self.name, "reasoning",
                              f"rejected {artifact.get('title')}: {verdict['feedback'][:120]}")
        return {"reviews": reviews, "critic": {"approved": approved, "rejected": rejected,
                                               "retry_allowed": rejected > 0}}
