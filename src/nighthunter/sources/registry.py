"""Connector registry: auto-discovery, enable/disable, fail-soft fan-out, health."""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any

from ..core.config import Settings, get_settings
from ..core.logging import get_logger
from ..core.types import RawJob, SourceQuery
from .aggregators import (
    ArbeitnowConnector,
    HimalayasConnector,
    JobicyConnector,
    MuseConnector,
    RemoteOKConnector,
    RemotiveConnector,
    WWRConnector,
)
from .ats import ATS_CONNECTORS
from .base import SourceConnector, SourceContext
from .hn import HNWhoIsHiringConnector
from .jobspy_adapter import JobSpyConnector
from .keyed import KEYED_CONNECTORS

log = get_logger(__name__)


@dataclass
class SourceResult:
    source: str
    jobs: list[RawJob] = field(default_factory=list)
    error: str = ""
    latency_ms: int = 0

    @property
    def ok(self) -> bool:
        return not self.error


class SourceRegistry:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        connector_classes = [
            *ATS_CONNECTORS,
            RemotiveConnector, RemoteOKConnector, ArbeitnowConnector, JobicyConnector,
            HimalayasConnector, MuseConnector, WWRConnector, HNWhoIsHiringConnector,
            *KEYED_CONNECTORS, JobSpyConnector,
        ]
        self._connectors = {cls.id: cls(self.settings) for cls in connector_classes}  # type: ignore[abstract]

    # ------------------------------------------------------------------ read
    def all(self) -> list[SourceConnector]:
        return list(self._connectors.values())

    def get(self, source_id: str) -> SourceConnector | None:
        return self._connectors.get(source_id)

    def enabled(self) -> list[SourceConnector]:
        return [c for c in self._connectors.values() if c.enabled()]

    def describe(self) -> list[dict[str, Any]]:
        return [
            {
                "id": c.id, "label": c.label, "tier": c.tier, "enabled": c.enabled(),
                "requires_key": c.requires_key, "has_credentials": c.has_credentials(),
                "capabilities": sorted(c.capabilities), "terms": c.terms_note,
            }
            for c in self._connectors.values()
        ]

    # ------------------------------------------------------------------ run
    async def run_one(self, connector: SourceConnector, query: SourceQuery,
                       ctx: SourceContext) -> SourceResult:
        started = time.perf_counter()
        result = SourceResult(source=connector.id)
        try:
            async for job in connector.search(query, ctx):
                result.jobs.append(job)
                if len(result.jobs) >= ctx.max_jobs:
                    break
        except Exception as exc:  # fail-soft by design
            result.error = f"{type(exc).__name__}: {exc}"[:400]
            log.warning("source %s failed: %s", connector.id, result.error)
        result.latency_ms = int((time.perf_counter() - started) * 1000)
        return result

    async def fan_out(self, query: SourceQuery, ctx: SourceContext,
                      source_ids: list[str] | None = None) -> list[SourceResult]:
        connectors = [c for c in self.enabled() if not source_ids or c.id in source_ids]
        results = await asyncio.gather(
            *(self.run_one(c, query, ctx) for c in connectors), return_exceptions=False
        )
        return list(results)

    async def health(self, source_ids: list[str] | None = None) -> list[dict[str, Any]]:
        ctx = SourceContext(settings=self.settings, max_jobs=1)
        connectors = [c for c in self.all() if not source_ids or c.id in source_ids]
        rows = await asyncio.gather(
            *(c.health(ctx) for c in connectors), return_exceptions=True
        )
        out: list[dict[str, Any]] = []
        for connector, row in zip(connectors, rows, strict=False):
            if isinstance(row, BaseException):
                out.append({"source": connector.id, "status": "down", "detail": str(row)[:200]})
            else:
                out.append(row)
        return out


_REGISTRY: SourceRegistry | None = None


def get_registry(settings: Settings | None = None) -> SourceRegistry:
    global _REGISTRY
    if _REGISTRY is None or settings is not None:
        _REGISTRY = SourceRegistry(settings)
    return _REGISTRY


def reset_registry() -> None:
    global _REGISTRY
    _REGISTRY = None
