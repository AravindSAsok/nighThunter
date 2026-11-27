"""Structured output: JSON extraction, schema validation, one repair re-ask."""

from __future__ import annotations

import json
import re
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)

_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL)


class StructuredError(RuntimeError):
    def __init__(self, message: str, raw: str = "", errors: list[str] | None = None) -> None:
        super().__init__(message)
        self.raw = raw
        self.errors = errors or []


def extract_json(text: str) -> Any:
    """Best-effort JSON extraction from model output (fences, prose, trailing commas)."""
    if not text:
        raise StructuredError("empty model output")
    candidates: list[str] = []
    fence = _FENCE_RE.search(text)
    if fence:
        candidates.append(fence.group(1))
    candidates.append(text.strip())
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        candidates.append(text[start:end + 1])
    start_b = text.find("[")
    end_b = text.rfind("]")
    if start_b != -1 and end_b > start_b:
        candidates.append(text[start_b:end_b + 1])
    for candidate in candidates:
        for attempt in (candidate, re.sub(r",\s*([}\]])", r"\1", candidate)):
            try:
                return json.loads(attempt)
            except json.JSONDecodeError:
                continue
    raise StructuredError("could not parse JSON from model output", raw=text[:800])


def validate_payload(schema: type[T], payload: Any) -> T:
    if isinstance(payload, list) and len(payload) == 1 and isinstance(payload[0], dict):
        payload = payload[0]
    if not isinstance(payload, dict):
        raise StructuredError(f"expected a JSON object, got {type(payload).__name__}")
    try:
        return schema.model_validate(payload)
    except ValidationError as exc:
        raise StructuredError(
            "schema validation failed", raw=json.dumps(payload)[:800],
            errors=[f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()],
        ) from exc


def repair_prompt(schema: type[BaseModel], raw: str, errors: list[str]) -> str:
    fields = ", ".join(f"{name}: {f.annotation}" for name, f in schema.model_fields.items())
    return (
        "Your previous answer was not valid JSON for the required schema.\n"
        f"Required fields -> {fields}\n"
        f"Validation errors: {'; '.join(errors) or 'unparseable JSON'}\n"
        f"Previous answer (truncated): {raw[:600]}\n"
        "Return ONLY the corrected JSON object. No prose, no markdown fences."
    )
