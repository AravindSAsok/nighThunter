"""Résumé Tailor + Truthfulness Guard: reorders and rephrases real experience only."""

from __future__ import annotations

import copy
import re
from typing import Any

from ..documents.truthfulness import guard_and_clean, verify_tailored
from ..pipeline.skills import coverage, extract_skills
from .base import BaseAgent


def _overlap(text: str, terms: set[str]) -> int:
    lowered = text.lower()
    return sum(1 for term in terms if term and term in lowered)


class TailorAgent(BaseAgent):
    name = "tailor"
    description = "Tailors a résumé per job, shows a diff, and strips ungrounded claims."
    requires_llm = True

    def tailor(self, base: dict[str, Any], job: dict[str, Any],
               profile: dict[str, Any]) -> dict[str, Any]:
        tailored = copy.deepcopy(base)
        job_terms = {str(s).lower() for s in (job.get("skills") or [])}
        job_terms |= set(extract_skills(str(job.get("description", "")))[:15])
        job_terms_lower = {t.lower() for t in job_terms}

        # Reorder (never invent) work highlights by relevance to this posting.
        for job_entry in tailored.get("work") or []:
            highlights = list(job_entry.get("highlights") or [])
            highlights.sort(key=lambda h: -_overlap(str(h), job_terms_lower))
            job_entry["highlights"] = highlights

        # Reorder skills so the ones this job asks for come first.
        skills = list(tailored.get("skills") or [])
        skills.sort(key=lambda s: 0 if str(s.get("name", "")).lower() in job_terms_lower else 1)
        tailored["skills"] = skills

        # Compose a summary only from existing profile facts.
        years = profile.get("years_experience") or 0
        seniority = str(profile.get("seniority") or "").capitalize()
        matched = [s for s in skills
                   if str(s.get("name", "")).lower() in job_terms_lower][:4]
        if years and seniority:
            tailored.setdefault("basics", {})
            tailored["basics"]["summary"] = (
                f"{seniority} engineer with {years:g} years of experience"
                + (f", focused on {', '.join(str(s.get('name')) for s in matched)}"
                   if matched else "")
                + "."
            )
        return tailored

    async def execute(self, state: dict[str, Any]) -> dict[str, Any]:
        base = state.get("json_resume") or (state.get("profile") or {}).get("json_resume") or {}
        profile = state.get("profile") or {}
        jobs = list(state.get("jobs") or [])[: int(state.get("tailor_top_k") or 3)]
        artifacts: list[dict[str, Any]] = []
        if not base.get("work"):
            self.ctx.emit(self.name, "log",
                          "No base résumé with work history: tailoring skipped, "
                          "preferences-only mode cannot invent experience.")
            return {"artifacts": [], "truthfulness": {"ok": False, "reason": "no base résumé"}}

        for job in jobs:
            tailored = self.tailor(base, job, profile)
            cleaned, report = guard_and_clean(tailored, base)
            coverage_score, matched, missing = coverage(
                [str(s.get("name", "")) for s in base.get("skills") or []],
                [str(s) for s in (job.get("skills") or [])][:15])
            diff = self._diff(base, cleaned)
            artifacts.append({
                "kind": "resume", "job_id": job.get("id"), "title": (
                    f"Tailored résumé - {job.get('company')} - {job.get('title')}"),
                "json_resume": cleaned, "truth_check": report.to_dict(),
                "keyword_coverage": round(coverage_score, 3),
                "matched_keywords": matched, "missing_keywords": missing,
                "diff": diff, "diff_summary": f"{len(diff)} changes",
            })
            self.ctx.emit(self.name, "artifact",
                          f"tailored résumé for {job.get('company')} "
                          f"({coverage_score:.0%} keyword coverage, "
                          f"{'grounded' if report.ok else str(len(report.violations)) + ' flags'})",
                          {"job": job.get("title"), "coverage": coverage_score})
        return {"artifacts": artifacts}

    def _diff(self, base: dict[str, Any], tailored: dict[str, Any]) -> list[dict[str, str]]:
        changes: list[dict[str, str]] = []
        base_summary = str((base.get("basics") or {}).get("summary", ""))
        new_summary = str((tailored.get("basics") or {}).get("summary", ""))
        if base_summary != new_summary:
            changes.append({"field": "basics.summary", "before": base_summary[:200],
                            "after": new_summary[:200]})
        base_order = [str(s.get("name", "")) for s in base.get("skills") or []]
        new_order = [str(s.get("name", "")) for s in tailored.get("skills") or []]
        if base_order != new_order:
            changes.append({"field": "skills.order", "before": ", ".join(base_order[:8]),
                            "after": ", ".join(new_order[:8])})
        for base_job, new_job in zip(base.get("work") or [], tailored.get("work") or [],
                                     strict=False):
            if base_job.get("highlights") != new_job.get("highlights"):
                changes.append({
                    "field": f"work[{new_job.get('name')}].highlights",
                    "before": str((base_job.get("highlights") or [""])[0])[:160],
                    "after": str((new_job.get("highlights") or [""])[0])[:160],
                })
        return changes


def quick_verify(tailored: dict[str, Any], base: dict[str, Any]) -> bool:
    return verify_tailored(tailored, base).ok


__all__ = ["TailorAgent", "quick_verify", "re"]
