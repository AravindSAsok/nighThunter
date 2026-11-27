"""Triage and trust: scam radar, ghost-job radar, deal-breakers, trust score."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from ..core.models import utcnow

SCAM_RULES: list[tuple[str, str, float]] = [
    (r"\b(registration|processing|onboarding|training|security|refundable)\s+(fee|deposit|charge)\b",
     "asks for a fee or deposit", 45),
    (r"\b(pay|send|transfer)\b.{0,30}\b(money|amount|fee)\b", "requests payment", 40),
    (r"\b(whatsapp|telegram)\b.{0,40}\b(only|contact|interview|hr)\b",
     "WhatsApp/Telegram-only contact", 25),
    (r"\b(no experience|fresher[s]?)\b.{0,30}\b(high salary|earn up to|lakhs? per month)\b",
     "implausible pay for no experience", 35),
    (r"\b(earn|make)\b.{0,20}\b(\d{2,})\s*(k|lakh|crore)\b.{0,20}\b(per month|monthly|daily)\b",
     "implausible monthly pay", 30),
    (r"\b(work from home)\b.{0,30}\b(data entry|typing|copy paste)\b",
     "classic work-from-home scam pattern", 30),
    (r"\b(gift card|bitcoin|crypto payment|usdt)\b", "crypto/gift-card payment request", 40),
    (r"\b(urgent(ly)? hiring|immediate joining)\b.{0,40}\b(no interview)\b",
     "no-interview urgent hiring", 25),
    (r"\b(click here to claim|limited seats|only \d+ slots)\b", "pressure tactics", 10),
]
FREE_MAIL = {"gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "rediffmail.com",
             "protonmail.com", "icloud.com"}
GHOST_PATTERNS: list[tuple[str, str]] = [
    (r"\b(evergreen|always hiring|talent pool|talent pipeline|future opportunities)\b",
     "evergreen / pipeline posting"),
    (r"\b(general application|open application|speculative application)\b",
     "general application posting"),
    (r"\b(various locations|multiple positions|multiple roles)\b",
     "vague multi-role posting"),
]
STAFFING_HINTS = re.compile(
    r"\b(staffing|recruitment agency|placement services|manpower|consultancy for clients)\b",
    re.IGNORECASE,
)


@dataclass
class TrustResult:
    trust_score: float = 100.0
    ghost_score: float = 0.0
    scam_flags: list[str] = field(default_factory=list)
    ghost_flags: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "trust_score": round(self.trust_score, 1),
            "ghost_score": round(self.ghost_score, 1),
            "scam_flags": self.scam_flags,
            "ghost_flags": self.ghost_flags,
            "reasons": self.reasons,
        }

    @property
    def verdict(self) -> str:
        if self.trust_score < 40:
            return "likely-scam"
        if self.trust_score < 70:
            return "suspicious"
        if self.ghost_score >= 60:
            return "likely-ghost"
        return "ok"


def assess_trust(job: dict[str, Any], now: datetime | None = None) -> TrustResult:
    now = now or utcnow()
    text = f"{job.get('title', '')}\n{job.get('description', '')}".lower()
    result = TrustResult()
    for pattern, reason, penalty in SCAM_RULES:
        if re.search(pattern, text):
            result.scam_flags.append(reason)
            result.trust_score -= penalty
    company = str(job.get("company", "")).lower()
    if not company or company in {"confidential", "unknown", "a client of ours"}:
        result.scam_flags.append("company not disclosed")
        result.trust_score -= 20
        result.reasons.append("The employer is not named, which makes verification impossible.")
    emails = re.findall(r"[\w.+-]+@([\w-]+\.[\w.]+)", text)
    if emails:
        domain = str(job.get("company_domain", "")).lower()
        free_mail = [e for e in emails if e.lower() in FREE_MAIL]
        if free_mail and domain:
            result.scam_flags.append("free-mail recruiter address for a named company")
            result.trust_score -= 15
            result.reasons.append(
                "Recruiter writes from a free-mail address while claiming a company domain."
            )
    if re.search(r"(\d{4,})\s*(lakh|crore)", text) and "intern" in text:
        result.scam_flags.append("unrealistic pay for an internship")
        result.trust_score -= 20
    # ---------------------------------------------------------- ghost signals
    posted_at = job.get("posted_at")
    age_days = 0
    if isinstance(posted_at, datetime):
        age_days = max(0, (now - posted_at).days)
    elif job.get("posted_raw"):
        match = re.search(r"(\d+)\s*day", str(job.get("posted_raw")).lower())
        age_days = int(match.group(1)) if match else 0
    if age_days > 60:
        result.ghost_flags.append(f"posted {age_days} days ago")
        result.ghost_score += 25
    elif age_days > 45:
        result.ghost_flags.append(f"posted {age_days} days ago")
        result.ghost_score += 15
    for pattern, reason in GHOST_PATTERNS:
        if re.search(pattern, text):
            result.ghost_flags.append(reason)
            result.ghost_score += 30
    if not company or company in {"confidential", "unknown", "a client of ours"}:
        result.ghost_flags.append("employer not disclosed")
        result.ghost_score += 25
    if int(job.get("report_count") or 1) > 3:
        result.ghost_flags.append("reposted across multiple sources")
        result.ghost_score += 15
    if STAFFING_HINTS.search(text) and not job.get("company_domain"):
        result.ghost_flags.append("staffing-agency pattern with no first-party site")
        result.ghost_score += 20
    if len(str(job.get("description", ""))) < 140:
        result.ghost_flags.append("very little detail in the posting")
        result.ghost_score += 15
    result.ghost_score = min(100.0, result.ghost_score)
    result.trust_score = max(0.0, min(100.0, result.trust_score))
    if result.scam_flags:
        result.reasons.insert(0, "Scam signals: " + ", ".join(result.scam_flags) + ".")
    else:
        result.reasons.append("No scam patterns found in the posting text.")
    if result.ghost_flags:
        result.reasons.append("Ghost-job signals: " + ", ".join(result.ghost_flags) + ".")
    return result


def apply_deal_breakers(job: dict[str, Any], prefs: dict[str, Any]) -> list[str]:
    reasons: list[str] = []
    job_text = f"{job.get('title','')} {job.get('description','')}".lower()
    for skill in prefs.get("avoid_skills") or []:
        if str(skill).lower() and str(skill).lower() in job_text:
            reasons.append(f"Deal-breaker: avoids {skill}")
    company = str(job.get("company", "")).lower()
    for blocked in prefs.get("company_block") or []:
        if str(blocked).lower() in company:
            reasons.append(f"Deal-breaker: company block-list hit ({blocked})")
    employment = str(job.get("employment_type", ""))
    wanted = prefs.get("employment_types") or []
    if wanted and employment and employment not in wanted:
        reasons.append(f"Deal-breaker: employment type {employment} not wanted")
    return reasons
