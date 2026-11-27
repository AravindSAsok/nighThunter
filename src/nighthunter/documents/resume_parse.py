"""Résumé parsing (PDF, DOCX, TXT, MD, JSON Resume) and profile intelligence."""

from __future__ import annotations

import io
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from ..pipeline.skills import extract_skills, normalize_skills

SECTION_RE = re.compile(
    r"^(summary|profile|experience|work experience|employment|education|skills|"
    r"projects|certifications|certificates|awards|publications)\s*:?$", re.IGNORECASE)
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
YEAR_RANGE_RE = re.compile(r"(19|20)\d{2}\s*(?:-|–|to)\s*((19|20)\d{2}|present|current)",
                           re.IGNORECASE)
BULLET_RE = re.compile(r"^\s*[-•*·]\s+")


def extract_text(data: bytes, filename: str) -> tuple[str, str]:
    """Return (text, format) for a supported résumé file."""
    suffix = Path(filename).suffix.lower()
    if suffix == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        text = "\n".join((page.extract_text() or "") for page in reader.pages)
        return text, "pdf"
    if suffix == ".docx":
        from docx import Document

        document = Document(io.BytesIO(data))
        parts = [p.text for p in document.paragraphs]
        for table in document.tables:
            for row in table.rows:
                parts.append(" | ".join(cell.text for cell in row.cells))
        return "\n".join(parts), "docx"
    if suffix == ".json":
        return data.decode("utf-8", errors="replace"), "jsonresume"
    return data.decode("utf-8", errors="replace"), suffix.lstrip(".") or "txt"


def _split_sections(text: str) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {}
    current = "header"
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if SECTION_RE.match(line):
            current = line.lower().rstrip(":")
            sections.setdefault(current, [])
            continue
        sections.setdefault(current, []).append(line)
    return sections


def parse_resume_text(text: str) -> dict[str, Any]:
    """Heuristic résumé text -> JSON Resume (never invents anything not in the text)."""
    sections = _split_sections(text)
    header = sections.get("header", [])
    name = ""
    for line in header[:3]:
        candidate = line.strip()
        if 2 <= len(candidate.split()) <= 5 and not EMAIL_RE.search(candidate) and \
                not re.search(r"\d{4}", candidate):
            name = candidate
            break
    email_match = EMAIL_RE.search(text)
    summary_lines = sections.get("summary") or sections.get("profile") or []
    summary = " ".join(summary_lines)[:1200]
    skills_section = sections.get("skills") or []
    skill_tokens: list[str] = []
    for line in skills_section:
        for token in re.split(r"[,|/;•]", line):
            token = token.strip(" -")
            if 1 < len(token) < 40:
                skill_tokens.append(token)
    found_in_text = extract_skills(" ".join(skills_section) or text)
    skills = normalize_skills(skill_tokens + found_in_text)

    work: list[dict[str, Any]] = []
    experience_lines = sections.get("experience") or sections.get("work experience") or []
    current: dict[str, Any] | None = None
    for line in experience_lines:
        if BULLET_RE.match(line):
            if current is None:
                continue
            current["highlights"].append(BULLET_RE.sub("", line).strip())
            continue
        header_match = re.match(
            r"^(?P<title>[^|,–-]{3,80}?)\s*(?:[-|,–]\s*)(?P<company>[^|,–(]{2,60})"
            r"\s*(?:\((?P<dates>[^)]+)\))?", line)
        year_range = YEAR_RANGE_RE.search(line)
        if header_match and (year_range or " at " in line.lower()):
            dates = header_match.group("dates") or (year_range.group(0) if year_range else "")
            current = {
                "name": header_match.group("company").strip(),
                "position": header_match.group("title").strip(),
                "startDate": "", "endDate": "",
                "summary": "", "highlights": [],
            }
            _apply_dates(current, dates)
            work.append(current)
        elif current is not None and len(line) > 25 and not current["summary"]:
            current["summary"] = line[:400]
    education: list[dict[str, Any]] = []
    for line in sections.get("education") or []:
        year = re.search(r"(19|20)\d{2}", line)
        education.append({
            "institution": line[:120],
            "area": "", "studyType": "",
            "endDate": year.group(0) if year else "",
        })
    certificates = [
        {"name": line[:160]} for line in (sections.get("certifications")
                                         or sections.get("certificates") or [])
    ]
    return {
        "basics": {"name": name, "label": header[1] if len(header) > 1 and not name == header[1]
                   else "", "email": email_match.group(0) if email_match else "",
                   "summary": summary, "location": {"city": "", "countryCode": ""}},
        "work": work, "education": education, "skills": [{"name": s} for s in skills],
        "certificates": certificates, "projects": [],
    }


def _apply_dates(entry: dict[str, Any], dates: str) -> None:
    match = YEAR_RANGE_RE.search(dates or "")
    if not match:
        return
    entry["startDate"] = match.group(0)[:4]
    end = match.group(2)
    entry["endDate"] = "" if end.lower() in {"present", "current"} else end


def parse_resume(data: bytes, filename: str) -> tuple[dict[str, Any], str]:
    text, fmt = extract_text(data, filename)
    if fmt == "jsonresume":
        try:
            parsed = json.loads(text)
            if isinstance(parsed, dict) and ("basics" in parsed or "work" in parsed):
                return parsed, "jsonresume"
        except json.JSONDecodeError:
            pass
    return parse_resume_text(text), fmt


def _years_experience(json_resume: dict[str, Any]) -> float:
    total = 0.0
    now = datetime.now()
    for job in json_resume.get("work") or []:
        start = str(job.get("startDate") or "")
        end = str(job.get("endDate") or "")
        try:
            start_year = int(start[:4])
        except (ValueError, TypeError):
            continue
        end_year = now.year if not end else int(end[:4] or now.year)
        total += max(0, end_year - start_year)
    return round(total, 1)


def infer_seniority(years: float, titles: list[str]) -> str:
    joined = " ".join(titles).lower()
    if re.search(r"\b(staff|principal|director|head|vp)\b", joined):
        return "lead"
    if re.search(r"\b(manager|architect|lead)\b", joined):
        return "lead"
    if years >= 6 or re.search(r"\bsenior\b", joined):
        return "senior"
    if years >= 3:
        return "mid"
    return "junior"


def build_profile(json_resume: dict[str, Any]) -> dict[str, Any]:
    """Enrich a JSON Resume into NightHunter's working profile, with evidence."""
    basics = json_resume.get("basics") or {}
    work = json_resume.get("work") or []
    skills: list[dict[str, Any]] = []
    seen: set[str] = set()
    for skill in json_resume.get("skills") or []:
        name = normalize_skills([str(skill.get("name", ""))])
        canonical = name[0] if name else str(skill.get("name", ""))
        if not canonical or canonical.lower() in seen:
            continue
        seen.add(canonical.lower())
        evidence: list[str] = []
        for job in work:
            blob = f"{job.get('summary','')} {' '.join(job.get('highlights') or [])}".lower()
            if canonical.lower() in blob:
                evidence.append(f"{job.get('position','')} at {job.get('name','')}")
        skills.append({
            "name": canonical, "level": skill.get("level", "unspecified"),
            "keywords": skill.get("keywords") or [], "evidence": evidence[:3],
            "recency_years": 0,
            "proficiency": "strong" if evidence else "claimed",
        })
    for job in work:
        for extracted in extract_skills(f"{job.get('summary','')} "
                                        f"{' '.join(job.get('highlights') or [])}"):
            if extracted.lower() not in seen:
                seen.add(extracted.lower())
                skills.append({"name": extracted, "level": "unspecified", "keywords": [],
                               "evidence": [f"{job.get('position','')} at {job.get('name','')}"],
                               "proficiency": "evidenced"})
    years = _years_experience(json_resume)
    titles = [str(j.get("position", "")) for j in work]
    all_text = " ".join(
        [str(basics.get("summary", ""))]
        + [f"{j.get('summary','')} {' '.join(j.get('highlights') or [])}" for j in work]
    ).lower()
    domains: list[str] = []
    for keyword, domain in [
        ("llm", "ai"), ("machine learning", "ai"), ("health", "healthtech"),
        ("developer", "devtools"), ("analytics", "analytics"), ("retail", "retail"),
        ("fintech", "fintech"), ("payments", "fintech"), ("security", "security"),
    ]:
        if keyword in all_text and domain not in domains:
            domains.append(domain)
    achievements = [
        line for job in work for line in (job.get("highlights") or [])
        if re.search(r"\d", str(line))
    ]
    weak_spots: list[str] = []
    if len(achievements) < 3:
        weak_spots.append("Few quantified achievements; add numbers to your bullets.")
    if not json_resume.get("certificates"):
        weak_spots.append("No certifications listed (fine, but some filters look for them).")
    if any(not str(j.get("endDate")) for j in work[:-1]):
        weak_spots.append("An older role has no end date; fix that for ATS parsers.")
    if not basics.get("summary"):
        weak_spots.append("No professional summary; recruiters skim for it.")
    return {
        "display_name": str(basics.get("name", "")),
        "headline": str(basics.get("label", "")) or (titles[0] if titles else ""),
        "summary": str(basics.get("summary", "")),
        "location": str((basics.get("location") or {}).get("city", "")),
        "email": str(basics.get("email", "")),
        "github_username": next(
            (str(p.get("username")) for p in basics.get("profiles") or []
             if str(p.get("network", "")).lower() == "github"), ""),
        "seniority": infer_seniority(years, titles),
        "years_experience": years,
        "domains": domains,
        "skills": skills,
        "json_resume": json_resume,
        "achievements": achievements[:12],
        "weak_spots": weak_spots,
    }


def synthetic_profile(prefs: dict[str, Any], github: dict[str, Any] | None = None) -> dict[str, Any]:
    """Modes C and D: build a profile from stated preferences (+ optional GitHub)."""
    skills = normalize_skills(
        list(prefs.get("must_have_skills") or []) + list(prefs.get("nice_to_have_skills") or [])
        + list((github or {}).get("top_skills") or [])
    )
    roles = prefs.get("roles") or ["Software Engineer"]
    years = float(prefs.get("years_experience") or 0)
    return {
        "display_name": str((github or {}).get("name") or "You"),
        "headline": roles[0],
        "summary": "",
        "location": (prefs.get("locations") or [""])[0],
        "email": "",
        "github_username": str((github or {}).get("login") or ""),
        "seniority": str((prefs.get("seniority") or ["mid"])[0])
        if isinstance(prefs.get("seniority"), list) else str(prefs.get("seniority") or "mid"),
        "years_experience": years,
        "domains": [str(d).lower() for d in (prefs.get("industries_include") or [])],
        "skills": [{"name": s, "level": "stated", "keywords": [], "evidence": [],
                    "proficiency": "stated"} for s in skills],
        "json_resume": {
            "basics": {"name": str((github or {}).get("name") or ""), "label": roles[0],
                       "summary": ""},
            "work": [], "education": [], "skills": [{"name": s} for s in skills],
            "certificates": [], "projects": [],
        },
        "achievements": [],
        "weak_spots": ["Synthetic profile: add a résumé for grounded tailoring."],
        "inferred": bool(github),
    }


def github_signals(username: str) -> dict[str, Any]:
    """Optional public GitHub enrichment. Never required, never raises."""
    import httpx

    try:
        with httpx.Client(timeout=15.0, follow_redirects=True) as client:
            user = client.get(f"https://api.github.com/users/{username}",
                              headers={"Accept": "application/vnd.github+json"})
            if user.status_code != 200:
                return {"login": username, "error": f"HTTP {user.status_code}"}
            repos = client.get(
                f"https://api.github.com/users/{username}/repos",
                params={"per_page": 30, "sort": "updated"},
                headers={"Accept": "application/vnd.github+json"},
            )
        profile = user.json()
        languages: dict[str, int] = {}
        for repo in repos.json() if repos.status_code == 200 else []:
            if isinstance(repo, dict) and repo.get("language"):
                languages[str(repo["language"])] = languages.get(str(repo["language"]), 0) + 1
        top = sorted(languages, key=lambda k: -languages[k])[:8]
        return {
            "login": profile.get("login", username), "name": profile.get("name") or "",
            "bio": profile.get("bio") or "", "location": profile.get("location") or "",
            "public_repos": profile.get("public_repos", 0), "top_skills": top,
        }
    except Exception as exc:
        return {"login": username, "error": str(exc)[:200]}
