"""Shared fixtures: every test runs offline, in a throwaway var/ directory."""

from __future__ import annotations

import json
import os
from collections.abc import Iterator
from pathlib import Path

import pytest

from nighthunter.core import db as db_module
from nighthunter.core.cache import reset_cache
from nighthunter.core.config import REPO_ROOT, get_settings, reset_settings_cache
from nighthunter.graph.state import CONTROL
from nighthunter.llm.router import reset_router
from nighthunter.sources.registry import reset_registry


@pytest.fixture(autouse=True)
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    var = tmp_path / "var"
    var.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("NIGHTHUNTER_VAR_DIR", str(var))
    # Mock must win over any real .env so tests never reach a live provider.
    monkeypatch.setenv("MOCK_LLM", "1")
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("API_TOKEN", "")
    monkeypatch.setenv("PRIVACY_MODE", "balanced")
    reset_settings_cache()
    reset_router()
    reset_registry()
    reset_cache()
    db_module.reset_engine()
    CONTROL.clear()
    yield var
    db_module.reset_engine()
    reset_settings_cache()


@pytest.fixture()
def settings(isolated_env: Path):
    from nighthunter.core.db import init_db

    config = get_settings()
    config.ensure_dirs()
    init_db(config)
    return config


@pytest.fixture()
def demo_resume() -> dict:
    return json.loads((REPO_ROOT / "data" / "demo" / "resume.json").read_text(encoding="utf-8"))


@pytest.fixture()
def demo_jobs() -> list[dict]:
    return json.loads((REPO_ROOT / "data" / "demo" / "jobs.json").read_text(encoding="utf-8"))


@pytest.fixture()
def prefs() -> dict:
    return {
        "roles": ["Senior AI Engineer"], "seniority": ["senior"],
        "locations": ["Remote - India"], "must_have_skills": ["Python", "LLM"],
        "nice_to_have_skills": ["Kubernetes"], "work_modes": ["remote", "hybrid"],
        "salary_floor": 2000000, "salary_currency": "INR", "salary_period": "year",
        "posted_within_days": 30,
    }


@pytest.fixture()
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in list(os.environ):
        if key.startswith("NIGHTHUNTER_") and key != "NIGHTHUNTER_VAR_DIR":
            monkeypatch.delenv(key, raising=False)
