"""Environment and integration doctor: one table, every check with a fix hint."""

from __future__ import annotations

import platform
import shutil
import socket
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .core.config import Settings, get_settings
from .core.db import init_db, session_scope
from .core.models import Job, Setting
from .llm.router import get_router
from .sources.registry import get_registry


@dataclass
class Check:
    area: str
    status: str  # ok | warn | fail | skip
    detail: str
    fix: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {"area": self.area, "status": self.status, "detail": self.detail,
                "fix": self.fix}


@dataclass
class DoctorReport:
    checks: list[Check] = field(default_factory=list)

    def add(self, area: str, status: str, detail: str, fix: str = "") -> None:
        self.checks.append(Check(area, status, detail, fix))

    @property
    def ok(self) -> bool:
        return not any(c.status == "fail" for c in self.checks)

    def counts(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for check in self.checks:
            out[check.status] = out.get(check.status, 0) + 1
        return out

    def as_dict(self) -> dict[str, Any]:
        return {"ok": self.ok, "counts": self.counts(),
                "checks": [c.as_dict() for c in self.checks]}


def port_free(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.4)
        return sock.connect_ex((host, port)) != 0


async def run_doctor(settings: Settings | None = None, live_sources: bool = False) -> DoctorReport:
    settings = settings or get_settings()
    report = DoctorReport()
    version = sys.version_info
    report.add("Python", "ok" if version >= (3, 11) else "fail",
               f"{platform.python_version()} on {platform.system()} {platform.release()}",
               "" if version >= (3, 11) else "Install Python 3.12 (scripts/setup.ps1 does this).")
    node = shutil.which("node")
    report.add("Node", "ok" if node else "warn",
               f"{node}" if node else "node not found on PATH",
               "" if node else "Install Node 20+ to build the web UI; the API works without it.")
    try:
        settings.ensure_dirs()
        init_db(settings)
        with session_scope(settings) as session:
            jobs = session.query(Job).count()
            settings_rows = session.query(Setting).count()
        report.add("Database", "ok",
                   f"{settings.db_path} ({jobs} jobs, {settings_rows} settings)")
    except Exception as exc:  # pragma: no cover - defensive
        report.add("Database", "fail", f"{type(exc).__name__}: {exc}",
                   "Delete var/nighthunter.db to re-initialise, or fix permissions.")
    for label, path in (("var/", settings.var_path), ("uploads/", settings.uploads_dir),
                        ("cache/", settings.cache_dir), ("logs/", settings.logs_dir)):
        writable = False
        try:
            probe = path / ".doctor"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
            writable = True
        except OSError:
            writable = False
        report.add(f"Folder {label}", "ok" if writable else "fail", str(path),
                   "" if writable else "Create the folder or fix its permissions.")
    router = get_router()
    describe = router.describe()
    report.add("LLM mode", "ok" if describe["mode"] == "mock" else "ok",
               "mock provider (offline, deterministic)" if describe["mode"] == "mock"
               else "live providers configured",
               "" if describe["mode"] != "mock" else
               "Add any provider key to .env to use real models; everything works without it.")
    for provider, masked in describe["configured_providers"].items():
        report.add(f"Provider {provider}", "ok", f"key configured ({masked})")
    if describe["mode"] == "live" and not describe["configured_providers"]:
        report.add("Providers", "warn", "no provider keys found; falling back to mock",
                   "Copy .env.example to .env and add a free key (see docs/PROVIDERS.md).")
    registry = get_registry(settings)
    for row in registry.describe():
        state = "ok" if row["enabled"] else "skip"
        detail = f"{row['label']} (tier {row['tier']})"
        if row["requires_key"] and not row["has_credentials"]:
            state, detail = "skip", f"{detail} - needs a free API key"
        report.add(f"Source {row['id']}", state, detail,
                   "" if state == "ok" else "See docs/SOURCES.md for the signup steps.")
    if live_sources:
        health = await registry.health()
        for row in health:
            report.add(f"Live {row['id']}", "ok" if row["ok"] else "warn",
                       f"{row['jobs']} jobs in {row['latency_ms']} ms"
                       if row["ok"] else str(row.get("error", ""))[:160],
                       "" if row["ok"] else "Source may be down or rate-limited; retry later.")
    report.add("API port", "ok" if port_free("127.0.0.1", settings.port) else "warn",
               f"127.0.0.1:{settings.port} "
               + ("free" if port_free("127.0.0.1", settings.port) else "already in use"),
               "" if port_free("127.0.0.1", settings.port) else
               "Stop the other process or set NIGHTHUNTER_PORT to another port.")
    ollama = shutil.which("ollama")
    report.add("Ollama", "ok" if ollama else "skip",
               "installed (local LLM fallback available)" if ollama
               else "not installed - optional offline LLM fallback",
               "" if ollama else "Install from https://ollama.com for local-only privacy mode.")
    return report


def format_checks(report: DoctorReport) -> list[str]:
    icons = {"ok": "OK  ", "warn": "WARN", "fail": "FAIL", "skip": "SKIP"}
    lines = []
    for check in report.checks:
        lines.append(f"{icons.get(check.status, '?')} {check.area:<22} {check.detail}")
        if check.fix and check.status != "ok":
            lines.append(f"     -> {check.fix}")
    return lines


def exports_dir(settings: Settings) -> Path:
    path = settings.var_path / "exports"
    path.mkdir(parents=True, exist_ok=True)
    return path
