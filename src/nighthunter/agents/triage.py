"""Triage and Trust: scam radar, ghost radar and deal-breakers applied to every job."""

from __future__ import annotations

from typing import Any

from ..pipeline.triage import apply_deal_breakers, assess_trust
from .base import BaseAgent


class TriageAgent(BaseAgent):
    name = "triage"
    description = "Scores trust, flags scams and ghost jobs, applies deal-breakers."

    async def execute(self, state: dict[str, Any]) -> dict[str, Any]:
        prefs = state.get("prefs") or {}
        jobs = list(state.get("jobs") or [])
        scam = ghost = blocked = 0
        out = []
        for job in jobs:
            trust = assess_trust(job)
            breakers = apply_deal_breakers(job, prefs)
            job = {**job, "trust_score": trust.trust_score, "ghost_score": trust.ghost_score,
                   "trust_flags": trust.scam_flags, "ghost_flags": trust.ghost_flags,
                   "trust_reasons": trust.reasons, "verdict": trust.verdict,
                   "deal_breakers": breakers}
            if trust.scam_flags:
                scam += 1
            if trust.ghost_flags:
                ghost += 1
            if breakers:
                blocked += 1
            out.append(job)
        self.ctx.emit(self.name, "reasoning",
                      f"{scam} postings flagged by the scam radar, {ghost} by the ghost radar, "
                      f"{blocked} hit deal-breakers")
        return {"jobs": out, "triage": {"scam": scam, "ghost": ghost, "blocked": blocked}}
