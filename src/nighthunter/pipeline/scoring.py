"""Matcher / Ranker: weighted, explainable 0-100 scoring with confidence."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from ..core.config import Weights
from ..core.models import utcnow
from .geo import GeoInfo, location_matches
from .skills import coverage, normalize_skills

DEFAULT_WEIGHTS = Weights()


def _profile_skills(profile: dict[str, Any]) -> list[str]:
    raw = profile.get("skills") or []
    names: list[str] = []
    for item in raw:
        if isinstance(item, dict):
            name = item.get("name") or item.get("skill")
            if name:
                names.append(str(name))
        else:
            names.append(str(item))
    return names


def _seniority_fit(profile_level: str, job_level: str) -> float:
    order = ["junior", "mid", "senior", "lead", "executive"]
    if profile_level not in order or job_level not in order:
        return 0.6
    delta = order.index(job_level) - order.index(profile_level)
    return {0: 1.0, 1: 0.75, -1: 0.7, 2: 0.4, -2: 0.3}.get(delta, 0.2)


def _role_fit(title: str, roles: list[str]) -> float:
    if not roles:
        return 0.6
    title_tokens = set(re.findall(r"[a-z0-9+#.]+", title.lower()))
    best = 0.0
    for role in roles:
        role_tokens = set(re.findall(r"[a-z0-9+#.]+", str(role).lower()))
        if not role_tokens:
            continue
        overlap = len(title_tokens & role_tokens) / len(role_tokens)
        best = max(best, overlap)
    return min(1.0, best)


def _freshness(posted_at: Any, window_days: int = 30) -> float:
    if not isinstance(posted_at, datetime):
        return 0.5
    age = max(0, (utcnow() - posted_at).days)
    if age <= 3:
        return 1.0
    if age <= 7:
        return 0.9
    if age <= window_days:
        return 0.7
    if age <= window_days * 2:
        return 0.4
    return 0.15


def _comp_fit(job: dict[str, Any], prefs: dict[str, Any]) -> tuple[float, bool]:
    floor = prefs.get("salary_floor")
    job_max = job.get("salary_max") or job.get("salary_min")
    if not floor or not job_max:
        return 0.5, False
    job_currency = str(job.get("salary_currency") or "")
    pref_currency = str(prefs.get("salary_currency") or "INR")
    if job_currency and pref_currency and job_currency != pref_currency:
        # Never convert silently: mark the signal unknown and lower confidence.
        return 0.5, False
    try:
        ratio = float(job_max) / float(floor)
    except (TypeError, ValueError, ZeroDivisionError):
        return 0.5, False
    if ratio >= 1.15:
        return 1.0, True
    if ratio >= 0.95:
        return 0.8, True
    if ratio >= 0.8:
        return 0.45, True
    return 0.1, True


def score_job(
    job: dict[str, Any], profile: dict[str, Any], prefs: dict[str, Any],
    weights: dict[str, float] | None = None,
) -> dict[str, Any]:
    weight_model = Weights(**(weights or {})) if weights else DEFAULT_WEIGHTS
    weights_norm = weight_model.normalized()

    required = normalize_skills(
        list(prefs.get("must_have_skills") or []) + list(job.get("skills") or [])[:12]
    )
    profile_skills = _profile_skills(profile)
    skill_cov, matched, missing = coverage(profile_skills, required)

    nice = normalize_skills(list(prefs.get("nice_to_have_skills") or []))
    nice_cov = coverage(profile_skills, nice)[0] if nice else 0.0
    skills_component = min(1.0, skill_cov * 0.85 + nice_cov * 0.15)

    role_component = (
        _role_fit(str(job.get("title", "")), list(prefs.get("roles") or [])) * 0.55
        + _seniority_fit(str(profile.get("seniority", "")), str(job.get("seniority", ""))) * 0.45
    )

    geo = GeoInfo(
        normalized=str(job.get("location", "")),
        countries=list(job.get("countries") or []),
        work_mode=str(job.get("work_mode") or "unknown"),
    )
    location_component = location_matches(geo, list(prefs.get("locations") or []))
    modes = prefs.get("work_modes") or []
    if modes and geo.work_mode not in {"unknown", *modes}:
        location_component *= 0.5

    job_text = f"{job.get('title','')} {job.get('description','')}".lower()
    domains = [str(d).lower() for d in (profile.get("domains") or [])]
    if not domains:
        domain_component = 0.6
    elif any(d and d in job_text for d in domains):
        domain_component = 1.0
    else:
        domain_component = 0.35
    excluded = [str(i).lower() for i in (prefs.get("industries_exclude") or [])]
    if any(i and i in job_text for i in excluded):
        domain_component = 0.05

    comp_component, salary_known = _comp_fit(job, prefs)
    trust_component = max(0.0, min(1.0, float(job.get("trust_score", 100)) / 100))
    ghost_penalty = float(job.get("ghost_score", 0)) / 100
    trust_component = max(0.0, trust_component - ghost_penalty * 0.6)
    freshness_component = _freshness(job.get("posted_at"),
                                     int(prefs.get("posted_within_days", 30)))

    components = {
        "skills": skills_component,
        "role": role_component,
        "location": location_component,
        "domain": domain_component,
        "compensation": comp_component,
        "company": trust_component,
        "freshness": freshness_component,
    }
    score = sum(components[k] * weights_norm[k] for k in components)

    # ------------------------------------------------------- deal breakers
    red_flags: list[str] = []
    company = str(job.get("company", "")).lower()
    for blocked in prefs.get("company_block") or []:
        if str(blocked).lower() and str(blocked).lower() in company:
            red_flags.append(f"Company is on your block list ({blocked}).")
    for avoid in prefs.get("avoid_skills") or []:
        if str(avoid).lower() and re.search(
            rf"(?<![a-z0-9]){re.escape(str(avoid).lower())}(?![a-z0-9])", job_text
        ):
            red_flags.append(f"Contains something you asked to avoid: {avoid}.")
    if red_flags:
        score = 0.0
    if float(job.get("trust_score", 100)) < 40:
        red_flags.append("Scam radar flags this posting; verify before applying.")

    confidence = 0.55
    confidence += 0.15 if salary_known else -0.1
    confidence += 0.1 if job.get("skills") else -0.05
    confidence += 0.1 if job.get("posted_at") else -0.05
    confidence += 0.05 if profile_skills else -0.15
    confidence = round(max(0.05, min(1.0, confidence)), 2)

    why: list[str] = []
    if matched:
        why.append(f"Skill overlap on {', '.join(matched[:5])}.")
    if role_component >= 0.7:
        why.append(f"Title and seniority line up ({job.get('title', '')}).")
    if location_component >= 0.8:
        why.append(f"Location works: {job.get('location') or 'remote'}.")
    if comp_component >= 0.8 and salary_known:
        why.append("Compensation meets your floor.")
    if freshness_component >= 0.9:
        why.append("Posted in the last few days.")
    if not why:
        why.append("Partial overlap only; kept for coverage.")

    gaps = [f"No evidence of {skill} in your profile." for skill in missing[:5]]
    how_to_close = [
        f"Close the {skill} gap with one small shipped project, then add it to your "
        f"résumé once it is true."
        for skill in missing[:3]
    ]
    if not salary_known:
        gaps.append("Salary is not disclosed, so the compensation score is a neutral guess.")
        how_to_close.append("Ask for the band in the first recruiter call before investing time.")

    if red_flags:
        bucket = "blocked"
    elif score >= 78:
        bucket = "safety"
    elif score >= 58:
        bucket = "target"
    else:
        bucket = "reach"

    breakdown = {k: round(v * weights_norm[k], 1) for k, v in components.items()}
    return {
        "score": round(score, 1),
        "confidence": confidence,
        "bucket": bucket,
        "breakdown": breakdown,
        "component_scores": {k: round(v, 3) for k, v in components.items()},
        "why": why,
        "gaps": gaps,
        "how_to_close": how_to_close,
        "red_flags": red_flags,
        "matched_skills": matched,
        "missing_skills": missing,
    }


def apply_learning_bias(result: dict[str, Any], bias: dict[str, Any] | None) -> dict[str, Any]:
    """Nudge scores using the Learner's taste model (bounded, reasons preserved)."""
    if not bias:
        return result
    title = str(result.get("title", "")).lower()
    for token, weight in (bias.get("title_weights") or {}).items():
        if token and token in title:
            result["score"] = round(min(100.0, max(0.0, float(result["score"])
                                                + float(weight))), 1)
    for company, weight in (bias.get("company_weights") or {}).items():
        if company and company in title:
            result["score"] = round(min(100.0, max(0.0, float(result["score"])
                                                + float(weight))), 1)
    result["learning_applied"] = True
    return result
