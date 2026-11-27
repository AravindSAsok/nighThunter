"""Deterministic mock provider.

First-class feature: powers all tests, offline eval runs and Demo mode. It never
touches the network and always returns schema-valid, prompt-informed output.
"""

from __future__ import annotations

import hashlib
import re
from typing import Any, get_args, get_origin

from pydantic import BaseModel

_STOP = {
    "the", "and", "for", "with", "that", "this", "from", "your", "you", "have", "will",
    "are", "our", "who", "job", "role", "work", "team", "about", "into", "their", "they",
}


def _seed(*parts: str) -> int:
    raw = "|".join(parts).encode("utf-8")
    return int(hashlib.sha256(raw).hexdigest()[:8], 16)


def keywords(text: str, limit: int = 12) -> list[str]:
    tokens = re.findall(r"[A-Za-z][A-Za-z0-9+#.\-]{2,}", text.lower())
    seen: list[str] = []
    for token in tokens:
        token = token.strip(".-")
        if token in _STOP or len(token) < 3 or token in seen:
            continue
        seen.append(token)
        if len(seen) >= limit:
            break
    return seen


def _pick(seed: int, options: list[str]) -> str:
    return options[seed % len(options)] if options else ""


def _string_for(name: str, seed: int, prompt: str) -> str:
    name = name.lower()
    words = keywords(prompt, 8)
    joined = ", ".join(words[:5]) or "the role"
    if name in {"score", "fit_score"}:
        return str(60 + seed % 35)
    if name in {"summary", "brief", "overview"}:
        return (f"Focused on {joined}. Signals come from the user profile, the job "
                f"description and public company pages.")
    if name in {"headline", "title"}:
        return f"Strong match around {joined}"
    if name in {"why", "reason", "rationale", "note", "message"}:
        return f"Direct overlap on {joined}."
    if name in {"gap", "missing"}:
        return "Deep production experience with the exact stack is not evidenced."
    if name in {"how_to_close", "next_step", "action"}:
        return "Ship one small public project using the stack and cite it in the résumé."
    if name in {"name", "company", "candidate"}:
        return _pick(seed, ["Aurora Labs", "Northwind", "Helios Systems", "Lumen Data"])
    if name in {"seniority", "level"}:
        return _pick(seed, ["senior", "mid", "lead"])
    if name in {"tone", "status"}:
        return "ok"
    if name in {"email"}:
        return ""
    if name in {"location"}:
        return "Remote"
    if name in {"currency"}:
        return "INR"
    if name in {"period"}:
        return "year"
    return f"{name.replace('_', ' ').capitalize()} based on {joined}."


def _value(annotation: Any, name: str, seed: int, prompt: str, depth: int = 0) -> Any:
    origin = get_origin(annotation)
    args = get_args(annotation)
    if origin in (list, set, tuple) or annotation in (list, set, tuple):
        inner = args[0] if args else str
        if inner is bool:
            return [True]
        if inner is int or inner is float:
            return [60 + seed % 35, 40 + seed % 50]
        if isinstance(inner, type) and issubclass(inner, BaseModel):
            return [_model_dict(inner, prompt, seed + 1)] if depth < 2 else []
        items = keywords(prompt, 4) or ["python", "sql"]
        if name.endswith("s") and "skill" in name:
            return items[:3]
        # Judge-style verdict lists must stay empty in mock mode: the rule engine
        # already produced real gaps and red flags, and prompt keywords are not
        # findings. Empty is honest; invented bullets are not.
        if name in {"gaps", "red_flags", "upside"}:
            return []
        return [item.capitalize() for item in items[:3]]
    if origin is dict or annotation is dict:
        return {}
    if args and type(None) in args:  # Optional[X]
        inner = next(a for a in args if a is not type(None))
        return None if seed % 7 == 0 else _value(inner, name, seed, prompt, depth + 1)
    if annotation is bool:
        return seed % 2 == 0
    if annotation is int:
        return 60 + seed % 35 if "score" in name else seed % 5
    if annotation is float:
        return round((60 + seed % 35) / 100, 2) if "score" in name else float(seed % 5)
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return _model_dict(annotation, prompt, seed) if depth < 2 else {}
    if origin is not None:  # Literal / Union leftovers
        literals = [a for a in args if isinstance(a, str)]
        return _pick(seed, literals) if literals else None
    return _string_for(name, seed, prompt)


def _model_dict(model: type[BaseModel], prompt: str, seed: int) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for index, (field_name, field) in enumerate(model.model_fields.items()):
        field_seed = _seed(prompt[:400], model.__name__, field_name, str(seed + index))
        out[field_name] = _value(field.annotation, field_name, field_seed, prompt)
    return out


def mock_json(schema: type[BaseModel], prompt: str) -> dict[str, Any]:
    return _model_dict(schema, prompt, _seed(prompt[:400], schema.__name__))


def mock_text(task: str, prompt: str) -> str:
    words = keywords(prompt, 10)
    topic = ", ".join(words[:6]) or "the role"
    if task == "writer":
        return (
            "Dear Hiring Team,\n\n"
            f"I am applying for the role described in this posting. My work has centred on {topic}, "
            "and I can point to shipped systems rather than claims: the projects in my résumé were "
            "built, measured and maintained by me.\n\n"
            "What I would bring on day one is a bias for small, verifiable increments and clear "
            "written reasoning about trade-offs. I would like to understand which outcome matters "
            "most in the first ninety days and how success is measured.\n\n"
            "Thank you for your time.\n\nBest regards"
        )
    if task == "coach":
        return (
            f"Practice plan for {topic}:\n"
            "1. Rehearse two STAR stories with real numbers.\n"
            "2. Whiteboard one system design end to end, including failure modes.\n"
            "3. Prepare three questions about the team's current bottleneck."
        )
    if task == "copilot":
        return (
            f"Here is what I found for {topic}. The strongest matches combine the skills on your "
            "profile with recent postings. Ask me to tailor a résumé or explain a ranking."
        )
    return f"Analysis for {topic}: consistent signals, medium confidence, no fabricated claims."
