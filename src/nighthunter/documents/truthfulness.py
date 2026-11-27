"""Truthfulness Guard: programmatic grounding checks for generated documents.

Every employer, title, date, degree, certificate, tool and metric in a tailored
document must exist in the source profile. Ungrounded content is stripped or flagged.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from ..pipeline.skills import extract_skills

NUMBER_RE = re.compile(r"\b\d[\d,.]*\s*(%|percent|x|k|m|ms|s|s\b|days?|users?|documents?|"
                       r"clinicians?|engineers?|events?|lakh|lpa|cr)?", re.IGNORECASE)


@dataclass
class GroundingReport:
    ok: bool = True
    violations: list[str] = field(default_factory=list)
    checked: dict[str, int] = field(default_factory=dict)
    stripped: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok, "violations": self.violations, "checked": self.checked,
            "stripped": self.stripped,
        }


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").lower()).strip()


def grounding_corpus(json_resume: dict[str, Any]) -> str:
    parts: list[str] = []
    basics = json_resume.get("basics") or {}
    parts += [str(basics.get("name", "")), str(basics.get("label", "")),
              str(basics.get("summary", ""))]
    for job in json_resume.get("work") or []:
        parts += [str(job.get("name", "")), str(job.get("position", "")),
                  str(job.get("summary", "")), str(job.get("startDate", "")),
                  str(job.get("endDate", "")), *(str(h) for h in job.get("highlights") or [])]
    for edu in json_resume.get("education") or []:
        parts += [str(edu.get("institution", "")), str(edu.get("area", "")),
                  str(edu.get("studyType", ""))]
    for cert in json_resume.get("certificates") or []:
        parts.append(str(cert.get("name", "")))
    for skill in json_resume.get("skills") or []:
        parts.append(str(skill.get("name", "")))
        parts += [str(k) for k in skill.get("keywords") or []]
    for project in json_resume.get("projects") or []:
        parts += [str(project.get("name", "")), str(project.get("description", ""))]
    return _norm(" ".join(parts))


def _metrics(text: str) -> set[str]:
    found = set()
    for match in NUMBER_RE.findall(text or ""):
        token = str(match).strip().lower()
        if token and any(ch.isdigit() for ch in token):
            found.add(token)
    return found


def verify_tailored(tailored: dict[str, Any], base: dict[str, Any]) -> GroundingReport:
    """Check a tailored JSON Resume against the source profile."""
    report = GroundingReport()
    corpus = grounding_corpus(base)
    corpus_metrics = _metrics(corpus)

    base_employers = {_norm(str(j.get("name", ""))) for j in base.get("work") or []}
    base_titles = {_norm(str(j.get("position", ""))) for j in base.get("work") or []}
    base_dates = {
        (_norm(str(j.get("name", ""))), str(j.get("startDate", ""))[:7],
         str(j.get("endDate", ""))[:7])
        for j in base.get("work") or []
    }
    base_certs = {_norm(str(c.get("name", ""))) for c in base.get("certificates") or []}
    base_degrees = {_norm(str(e.get("studyType", ""))) for e in base.get("education") or []}
    base_skills = set(extract_skills(corpus)) | {
        str(s.get("name", "")).lower() for s in base.get("skills") or []
    }
    base_skills_lower = {s.lower() for s in base_skills}

    counts = {"employers": 0, "titles": 0, "dates": 0, "metrics": 0, "skills": 0,
              "certificates": 0, "degrees": 0}

    for job in tailored.get("work") or []:
        employer = _norm(str(job.get("name", "")))
        title = _norm(str(job.get("position", "")))
        counts["employers"] += 1
        counts["titles"] += 1
        if employer and employer not in base_employers:
            report.violations.append(f"Employer not in source résumé: {job.get('name')}")
        if title and title not in base_titles:
            report.violations.append(f"Title not in source résumé: {job.get('position')}")
        key = (employer, str(job.get("startDate", ""))[:7], str(job.get("endDate", ""))[:7])
        counts["dates"] += 1
        if employer in base_employers and key not in base_dates:
            report.violations.append(
                f"Dates differ from source for {job.get('name')}: "
                f"{job.get('startDate')} - {job.get('endDate') or 'present'}")
        for highlight in job.get("highlights") or []:
            for metric in _metrics(str(highlight)):
                counts["metrics"] += 1
                if metric not in corpus_metrics:
                    report.violations.append(f"Unsupported metric: {metric} in '{highlight[:80]}'")
            for skill in extract_skills(str(highlight)):
                if skill.lower() not in base_skills_lower:
                    report.violations.append(f"Unsupported tool/skill in bullet: {skill}")

    for cert in tailored.get("certificates") or []:
        counts["certificates"] += 1
        if _norm(str(cert.get("name", ""))) not in base_certs:
            report.violations.append(f"Certificate not in source: {cert.get('name')}")

    for edu in tailored.get("education") or []:
        degree = _norm(str(edu.get("studyType", "")))
        if degree:
            counts["degrees"] += 1
            if degree not in base_degrees:
                report.violations.append(f"Degree not in source: {edu.get('studyType')}")

    for skill in tailored.get("skills") or []:
        name = str(skill.get("name", "")).strip()
        if not name:
            continue
        counts["skills"] += 1
        if name.lower() not in base_skills_lower:
            report.violations.append(f"Skill not evidenced in source: {name}")

    report.checked = counts
    report.ok = not report.violations
    return report


def guard_and_clean(tailored: dict[str, Any], base: dict[str, Any]) -> tuple[dict[str, Any],
                                                                             GroundingReport]:
    """Strip ungrounded items so the output only contains verifiable claims."""
    report = verify_tailored(tailored, base)
    cleaned = {**tailored}
    base_work = {_norm(str(j.get("name", ""))): j for j in base.get("work") or []}
    cleaned_work = []
    for job in tailored.get("work") or []:
        employer = _norm(str(job.get("name", "")))
        original = base_work.get(employer)
        if not original:
            report.stripped.append(f"Removed unsupported employer {job.get('name')}")
            continue
        base_metrics = _metrics(grounding_corpus({"work": [original]}))
        highlights = []
        for highlight in job.get("highlights") or []:
            metrics = _metrics(str(highlight))
            if metrics - base_metrics:
                report.stripped.append(f"Removed unsupported bullet: {str(highlight)[:70]}")
                continue
            highlights.append(highlight)
        cleaned_work.append({**job, "name": original.get("name"),
                             "position": original.get("position"),
                             "startDate": original.get("startDate", ""),
                             "endDate": original.get("endDate", ""),
                             "highlights": highlights})
    cleaned["work"] = cleaned_work
    base_skills = {str(s.get("name", "")).lower() for s in base.get("skills") or []}
    cleaned["skills"] = [
        s for s in tailored.get("skills") or []
        if str(s.get("name", "")).lower() in base_skills
    ]
    base_certs = {_norm(str(c.get("name", ""))) for c in base.get("certificates") or []}
    cleaned["certificates"] = [
        c for c in tailored.get("certificates") or []
        if _norm(str(c.get("name", ""))) in base_certs
    ]
    return cleaned, report
