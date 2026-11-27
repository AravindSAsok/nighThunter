"""Versioned prompt templates.

Templates live next to this module as `*.md` files with `{placeholders}`. Agents load them
through `load_prompt`, so wording changes are reviewable, testable and never buried in Python.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

PROMPT_DIR = Path(__file__).resolve().parent


class PromptError(KeyError):
    """Raised when a prompt template is missing or a placeholder is unfilled."""


@lru_cache(maxsize=64)
def _read(name: str) -> str:
    if not name.replace("_", "").isalnum():
        raise PromptError(f"invalid prompt name: {name!r}")
    path = PROMPT_DIR / f"{name}.md"
    if not path.exists():
        raise PromptError(f"unknown prompt: {name}")
    return path.read_text(encoding="utf-8")


def load_prompt(name: str, **values: object) -> str:
    """Return the template with placeholders filled, or raise a clear PromptError."""
    template = _read(name)
    try:
        return template.format(**values)
    except KeyError as exc:  # missing placeholder
        raise PromptError(f"prompt {name!r} is missing a value for {exc}") from exc


def list_prompts() -> list[str]:
    return sorted(path.stem for path in PROMPT_DIR.glob("*.md"))
