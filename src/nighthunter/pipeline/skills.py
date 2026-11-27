"""Skill taxonomy loading, extraction and gap analysis."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

TAXONOMY_PATH = Path(__file__).resolve().parents[3] / "data" / "skills.yaml"


@dataclass(frozen=True)
class Skill:
    name: str
    category: str
    aliases: tuple[str, ...] = ()
    implies: tuple[str, ...] = ()


@lru_cache(maxsize=1)
def load_taxonomy() -> dict[str, Skill]:
    if not TAXONOMY_PATH.exists():
        return {}
    data = yaml.safe_load(TAXONOMY_PATH.read_text(encoding="utf-8")) or {}
    skills: dict[str, Skill] = {}
    for entry in data.get("skills", []):
        skill = Skill(
            name=str(entry["name"]), category=str(entry.get("category", "general")),
            aliases=tuple(str(a) for a in entry.get("aliases", [])),
            implies=tuple(str(i) for i in entry.get("implies", [])),
        )
        skills[skill.name.lower()] = skill
    return skills


@lru_cache(maxsize=1)
def alias_index() -> dict[str, str]:
    index: dict[str, str] = {}
    for key, skill in load_taxonomy().items():
        index[key] = skill.name
        for alias in skill.aliases:
            index.setdefault(alias.lower(), skill.name)
    return index


def _pattern(alias: str) -> re.Pattern[str]:
    escaped = re.escape(alias)
    return re.compile(rf"(?<![A-Za-z0-9]){escaped}(?![A-Za-z0-9])", re.IGNORECASE)


def extract_skills(text: str, *, include_implied: bool = True, limit: int = 60) -> list[str]:
    """Rules-first extraction over the taxonomy. Deterministic and fast."""
    if not text:
        return []
    lowered = text.lower()
    found: list[str] = []
    seen: set[str] = set()
    for alias, canonical in alias_index().items():
        if len(alias) < 2:
            continue
        if _pattern(alias).search(lowered):
            key = canonical.lower()
            if key not in seen:
                seen.add(key)
                found.append(canonical)
    if include_implied:
        skills = load_taxonomy()
        for name in list(found):
            skill = skills.get(name.lower())
            if not skill:
                continue
            for implied in skill.implies:
                if implied.lower() not in seen and implied.lower() in skills:
                    seen.add(implied.lower())
                    found.append(implied)
    found.sort(key=lambda s: lowered.find(s.lower()) if s.lower() in lowered else 999)
    return found[:limit]


def canonical_skill(name: str) -> str | None:
    return alias_index().get(name.strip().lower())


def normalize_skills(names: list[str]) -> list[str]:
    out: list[str] = []
    for name in names:
        canonical = canonical_skill(name) or name.strip()
        if canonical and canonical.lower() not in {s.lower() for s in out}:
            out.append(canonical)
    return out


def coverage(profile_skills: list[str], required: list[str]) -> tuple[float, list[str], list[str]]:
    """Return (coverage 0..1, matched, missing) using canonical names."""
    have = {s.lower() for s in normalize_skills(profile_skills)}
    req = normalize_skills(required)
    if not req:
        return 1.0, [], []
    matched = [s for s in req if s.lower() in have]
    missing = [s for s in req if s.lower() not in have]
    return len(matched) / len(req), matched, missing


def gap_plan(missing: list[str], limit: int = 5) -> list[str]:
    plan = []
    for skill in missing[:limit]:
        plan.append(f"Learn {skill}: one focused project plus a written explainer, then add it to your résumé once true.")
    return plan


def skill_category(name: str) -> str:
    skill = load_taxonomy().get(name.lower())
    return skill.category if skill else "general"
