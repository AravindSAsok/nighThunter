"""Query Strategist: role synonyms, per-source query syntax, learned query priors."""

from __future__ import annotations

from typing import Any

from ..core.types import SourceQuery
from .base import BaseAgent

SYNONYMS = {
    "ai": ["GenAI Engineer", "LLM Engineer", "Applied ML Engineer", "AI Platform Engineer",
           "Agent Engineer", "Machine Learning Engineer"],
    "ml": ["Machine Learning Engineer", "Applied Scientist", "MLOps Engineer"],
    "backend": ["Backend Engineer", "Platform Engineer", "Software Engineer, Backend"],
    "frontend": ["Frontend Engineer", "UI Engineer", "Software Engineer, Frontend"],
    "data": ["Data Engineer", "Analytics Engineer", "Data Platform Engineer"],
    "devops": ["DevOps Engineer", "Site Reliability Engineer", "Platform Engineer"],
    "security": ["Security Engineer", "Application Security Engineer"],
    "product": ["Product Manager", "Technical Product Manager"],
    "full": ["Full Stack Engineer", "Software Engineer"],
}


class StrategistAgent(BaseAgent):
    name = "strategist"
    description = "Expands roles into synonyms, location variants and per-source queries."

    def expand(self, roles: list[str]) -> list[str]:
        expanded: list[str] = []
        for role in roles:
            lowered = role.lower()
            if role not in expanded:
                expanded.append(role)
            for key, variants in SYNONYMS.items():
                if key in lowered:
                    for variant in variants:
                        if variant.lower() not in {r.lower() for r in expanded}:
                            expanded.append(variant)
        return expanded[:10]

    def location_variants(self, locations: list[str]) -> list[str]:
        out: list[str] = []
        for location in locations or ["Remote - India"]:
            out.append(location)
            lowered = location.lower()
            if "bengaluru" in lowered or "bangalore" in lowered:
                out += ["Bangalore", "Bengaluru"]
            if "remote" in lowered and "india" not in lowered:
                out.append(location)
            if "remote" in lowered:
                out += ["Remote - India", "Remote"]
        return list(dict.fromkeys(out))[:6]

    async def execute(self, state: dict[str, Any]) -> dict[str, Any]:
        prefs = state.get("prefs") or {}
        profile = state.get("profile") or {}
        roles = list(prefs.get("roles") or [])
        if not roles and profile.get("inferred_prefs"):
            roles = list(profile["inferred_prefs"].get("roles") or [])
        if not roles:
            roles = [str(profile.get("headline") or "software engineer")]
        locations = self.location_variants(list(prefs.get("locations") or []))
        priors = state.get("query_priors") or {}
        expanded = sorted(self.expand(roles),
                          key=lambda r: -float(priors.get(r.lower(), 0)))
        queries = []
        for role in expanded[:4]:
            queries.append(role)
            for location in locations[:2]:
                queries.append(f"{role} {location}")
        query = SourceQuery(roles=expanded[:6], locations=locations,
                            keywords=list(dict.fromkeys(queries)), remote_only=True)
        self.ctx.emit(self.name, "reasoning",
                      f"{len(query.keywords)} query variants across {len(locations)} locations")
        return {"query": query.__dict__, "search_queries": list(dict.fromkeys(queries))[:12]}
