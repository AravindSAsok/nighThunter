"""Dedupe: exact hash -> token-set fuzzy -> embedding, with source preference."""

from __future__ import annotations

import re
from typing import Any

import numpy as np

from ..llm.embeddings import cosine, get_embedder

SOURCE_PRIORITY = {
    "greenhouse": 10, "lever": 10, "ashby": 10, "workable": 9, "smartrecruiters": 9,
    "recruitee": 9, "personio": 9, "adzuna": 7, "jooble": 6, "careerjet": 6,
    "remotive": 6, "remoteok": 6, "arbeitnow": 6, "jobicy": 6, "himalayas": 6,
    "themuse": 6, "wwr": 6, "hn": 7, "jobspy": 3, "demo": 8,
}
_TOKEN_RE = re.compile(r"[a-z0-9+#.]{2,}")


def _tokens(text: str) -> set[str]:
    return set(_TOKEN_RE.findall((text or "").lower()))


def fuzzy_similarity(a: str, b: str) -> float:
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def _vector(text: str) -> np.ndarray:
    return get_embedder().embed([text])[0]


def is_duplicate(a: dict[str, Any], b: dict[str, Any], threshold: float = 0.86) -> bool:
    if a.get("dedupe_hash") and a.get("dedupe_hash") == b.get("dedupe_hash"):
        return True
    if (a.get("company_canonical", "").lower() == b.get("company_canonical", "").lower()
            and fuzzy_similarity(str(a.get("title", "")), str(b.get("title", ""))) >= 0.9):
        return True
    text_a = f"{a.get('title','')} {a.get('company','')} {a.get('location','')}"
    text_b = f"{b.get('title','')} {b.get('company','')} {b.get('location','')}"
    return cosine(_vector(text_a), _vector(text_b)) >= threshold


def _better(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    """Pick the record to keep: first-party ATS beats aggregators, then richer text."""
    score_a = (SOURCE_PRIORITY.get(str(a.get("source", "")), 1),
               len(str(a.get("description", ""))) > 200,
               bool(a.get("apply_url")))
    score_b = (SOURCE_PRIORITY.get(str(b.get("source", "")), 1),
               len(str(b.get("description", ""))) > 200,
               bool(b.get("apply_url")))
    return a if score_a >= score_b else b


def merge_job(keep: dict[str, Any], other: dict[str, Any]) -> dict[str, Any]:
    merged = dict(keep)
    merged["also_seen_on"] = sorted({
        *(keep.get("also_seen_on") or []), str(other.get("source", "")),
    } - {str(keep.get("source", ""))})
    for field in ("salary_min", "salary_max", "salary_currency", "posted_at"):
        if merged.get(field) in (None, "") and other.get(field) not in (None, ""):
            merged[field] = other[field]
    if len(str(other.get("description", ""))) > len(str(merged.get("description", ""))):
        merged["description"] = other["description"]
        merged["skills"] = other.get("skills") or merged.get("skills")
    if not merged.get("apply_url") and other.get("apply_url"):
        merged["apply_url"] = other["apply_url"]
    merged["report_count"] = int(merged.get("report_count", 1)) + 1
    return merged


def dedupe_jobs(jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Hash bucketing with fuzzy confirmation inside narrowed candidate sets."""
    by_hash: dict[str, dict[str, Any]] = {}
    leftovers: list[dict[str, Any]] = []
    for job in jobs:
        key = str(job.get("dedupe_hash") or "")
        if key and key in by_hash:
            by_hash[key] = merge_job(by_hash[key], job)
        elif key:
            by_hash[key] = job
        else:
            leftovers.append(job)
    unique = list(by_hash.values())
    for job in leftovers:
        match_index = next(
            (i for i, existing in enumerate(unique) if is_duplicate(existing, job)), None
        )
        if match_index is None:
            unique.append(job)
        else:
            keep = _better(unique[match_index], job)
            other = job if keep is unique[match_index] else unique[match_index]
            unique[match_index] = merge_job(keep, other)
    for job in unique:
        job.setdefault("also_seen_on", [])
    return unique
