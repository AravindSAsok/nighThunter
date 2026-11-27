"""Profile Intelligence: résumé -> JSON Resume, enrichment, synthetic profiles, modes A-D."""

from __future__ import annotations

from typing import Any

from ..documents.resume_parse import (
    build_profile, github_signals, parse_resume, parse_resume_text, synthetic_profile,
)
from .base import BaseAgent


class ProfileAgent(BaseAgent):
    name = "profile"
    description = "Turns a résumé or preferences into a canonical, enriched profile."

    def detect_mode(self, has_resume: bool, has_prefs: bool) -> str:
        if has_resume and has_prefs:
            return "A"
        if has_resume:
            return "B"
        if has_prefs:
            return "C"
        return "D"

    async def execute(self, state: dict[str, Any]) -> dict[str, Any]:
        prefs = state.get("prefs") or {}
        resume_bytes: bytes | None = state.get("resume_bytes")
        filename = str(state.get("resume_filename") or "")
        json_resume = state.get("json_resume")
        mode = str(state.get("mode") or self.detect_mode(bool(resume_bytes or json_resume),
                                                         bool(prefs)))

        if json_resume:
            profile = build_profile(json_resume)
        elif resume_bytes:
            parsed, fmt = parse_resume(resume_bytes, filename or "resume.txt")
            profile = build_profile(parsed)
            profile["resume_format"] = fmt
        else:
            github = None
            username = str(prefs.get("github_username") or "")
            if username:
                github = github_signals(username)
                if "error" in github:
                    self.ctx.emit(self.name, "log",
                                  f"GitHub enrichment skipped: {github['error']}")
                    github = None
            profile = synthetic_profile(prefs, github)
            profile["resume_format"] = "synthetic"

        if mode == "B" or (mode in {"C", "D"} and not prefs.get("roles")):
            inferred = self.infer_preferences(profile)
            profile["inferred_prefs"] = inferred
            self.ctx.emit(self.name, "reasoning",
                          "Inferred preferences for one-click editing: "
                          + ", ".join(inferred.get("roles", [])[:3]))
        profile["mode"] = mode
        self.ctx.emit(self.name, "reasoning",
                      f"Mode {mode}: {len(profile.get('skills', []))} skills, "
                      f"seniority {profile.get('seniority')}, "
                      f"{profile.get('years_experience')} years")
        return {"profile": profile, "mode": mode}

    def infer_preferences(self, profile: dict[str, Any]) -> dict[str, Any]:
        json_resume = profile.get("json_resume") or {}
        titles = [str(j.get("position", "")) for j in json_resume.get("work") or []]
        locations: list[str] = []
        for job in json_resume.get("work") or []:
            location = str(job.get("location") or "")
            if location and location not in locations:
                locations.append(location)
        return {
            "roles": list(dict.fromkeys([t for t in titles if t]))[:3],
            "seniority": [profile.get("seniority") or "senior"],
            "locations": locations[:2] or ["Remote - India"],
            "must_have_skills": [s["name"] for s in profile.get("skills", [])
                                 if s.get("level") in {"expert", "advanced", "strong"}][:6],
            "inferred": True,
        }
