"""Normalisation: canonical company/URL/text, salary, geo, skills, seniority, hashing."""

from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from ..core.models import utcnow
from ..core.security import strip_html
from ..core.types import RawJob
from .geo import normalize_location
from .salary import parse_salary
from .skills import extract_skills

COMPANY_SUFFIXES = {
    "inc", "inc.", "llc", "ltd", "ltd.", "limited", "pvt", "pvt.", "private", "corp",
    "corp.", "corporation", "gmbh", "plc", "co", "co.", "technologies", "technology",
    "group", "holdings", "ventures",
    "the",
}
TRACKING_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "gh_src",
    "ref", "referrer", "source", "lever-source", "lever-origin", "jobboard", "src",
}
SENIORITY_PATTERNS: list[tuple[str, str]] = [
    (r"\b(?:vp|vice president|head of)\b", "executive"),
    (r"\b(?:director|principal|staff)\b", "lead"),
    (r"\b(?:lead|manager|architect)\b", "lead"),
    (r"\b(?:senior|sr\.?|snr)\b", "senior"),
    (r"\b(?:junior|jr\.?|entry|graduate|intern|trainee|associate)\b", "junior"),
    (r"\b(?:mid[- ]level|intermediate)\b", "mid"),
]
EMPLOYMENT_PATTERNS: list[tuple[str, str]] = [
    (r"\binternship\b|\bintern\b", "internship"),
    (r"\bpart[- ]time\b", "part_time"),
    (r"\bcontract(?:or)?\b|\bfreelance\b|\boutside ir35\b", "contract"),
    (r"\btemporary\b|\btemp\b", "temporary"),
    (r"\bfull[- ]time\b|\bpermanent\b", "full_time"),
]
_REL_RE = re.compile(r"(\d+)\s*(minute|hour|day|week|month)s?\s*ago", re.IGNORECASE)


def canonical_company(name: str) -> str:
    cleaned = re.sub(r"\(.*?\)", " ", (name or "").lower())
    cleaned = re.sub(r"[^a-z0-9 &+.-]", " ", cleaned)
    tokens = [t for t in cleaned.split() if t and t.strip(".") not in COMPANY_SUFFIXES]
    return " ".join(tokens).strip() or (name or "").strip().lower()


def canonical_domain(url: str) -> str:
    try:
        host = urlparse(url if "://" in url else f"https://{url}").netloc.lower()
    except ValueError:
        return ""
    host = host.split(":")[0]
    return host[4:] if host.startswith("www.") else host


def canonical_url(url: str) -> str:
    if not url:
        return ""
    try:
        parsed = urlparse(url.strip())
    except ValueError:
        return url.strip()
    if parsed.scheme not in {"http", "https"}:
        return url.strip()
    query = [(k, v) for k, v in parse_qsl(parsed.query, keep_blank_values=False)
             if k.lower() not in TRACKING_PARAMS]
    path = parsed.path.rstrip("/") or "/"
    return urlunparse((parsed.scheme, parsed.netloc.lower(), path, "", urlencode(query), ""))


def detect_seniority(title: str, description: str = "") -> str:
    haystack = f"{title} {description[:400]}".lower()
    for pattern, level in SENIORITY_PATTERNS:
        if re.search(pattern, haystack):
            return level
    return "mid" if title else "unknown"


def detect_employment_type(raw: str, text: str = "") -> str:
    haystack = f"{raw} {text[:400]}".lower()
    for pattern, kind in EMPLOYMENT_PATTERNS:
        if re.search(pattern, haystack):
            return kind
    return "full_time"


def parse_posted_date(value: str | None, now: datetime | None = None) -> datetime | None:
    """Parse every supported date shape into a timezone-aware UTC datetime."""
    if not value:
        return None
    now = now or utcnow()
    text = str(value).strip()
    lowered = text.lower()
    if lowered in {"today", "just posted", "new", "now"}:
        return now
    if lowered == "yesterday":
        return now - timedelta(days=1)
    match = _REL_RE.search(lowered)
    if match:
        amount = int(match.group(1))
        unit = match.group(2).lower()
        delta = {
            "minute": timedelta(minutes=amount), "hour": timedelta(hours=amount),
            "day": timedelta(days=amount), "week": timedelta(weeks=amount),
            "month": timedelta(days=30 * amount),
        }[unit]
        return now - delta
    cleaned = text.replace("Z", "+00:00")
    for attempt in (cleaned, cleaned.split("T")[0]):
        try:
            parsed = datetime.fromisoformat(attempt)
        except ValueError:
            continue
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        return parsed.astimezone(UTC)
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%b %d, %Y", "%d %b %Y", "%B %d, %Y"):
        try:
            return datetime.strptime(cleaned[:20], fmt).replace(tzinfo=UTC)
        except ValueError:
            continue
    return None


def dedupe_hash(company: str, title: str, location: str) -> str:
    normalized_title = re.sub(r"[^a-z0-9]+", " ", (title or "").lower()).strip()
    normalized_title = re.sub(r"\b(senior|sr|junior|jr|lead|staff|principal)\b", "", normalized_title)
    key = f"{canonical_company(company)}|{normalized_title.strip()}|{(location or '').lower()[:40]}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:20]


def normalize_job(raw: RawJob) -> dict[str, object]:
    description = strip_html(raw.description or "")
    geo = normalize_location(raw.location, description)
    salary = parse_salary(raw.salary_raw or description[:800])
    skills = extract_skills(f"{raw.title} {description}")
    posted_at = raw.posted_at or parse_posted_date(raw.posted_raw)
    apply_url = canonical_url(raw.apply_url or raw.url)
    company = (raw.company or "").strip()
    domain = raw.company_domain or canonical_domain(apply_url or raw.url)
    return {
        "source": raw.source,
        "external_id": raw.external_id or "",
        "dedupe_hash": dedupe_hash(company, raw.title, raw.location),
        "title": (raw.title or "").strip()[:250],
        "company": company[:200],
        "company_canonical": canonical_company(company),
        "company_domain": domain,
        "location": geo.normalized or (raw.location or "").strip()[:200],
        "work_mode": geo.work_mode,
        "countries": geo.countries,
        "description": description[:20000],
        "url": canonical_url(raw.url),
        "apply_url": apply_url,
        "posted_at": posted_at,
        "posted_raw": (raw.posted_raw or "")[:80],
        "employment_type": detect_employment_type(raw.employment_type, description),
        "seniority": detect_seniority(raw.title, description),
        "skills": skills,
        "salary_min": salary.min,
        "salary_max": salary.max,
        "salary_currency": salary.currency,
        "salary_period": salary.period,
        "salary_is_estimated": salary.is_estimated,
        "salary_display": salary.display(),
        "tz_hint": geo.tz_hint,
        "raw": {**(raw.extra or {}), "salary_raw": raw.salary_raw},
    }
