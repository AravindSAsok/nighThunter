"""SourceConnector interface, shared HTTP client (cache + budgets + politeness)."""

from __future__ import annotations

import asyncio
import hashlib
import json
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

import httpx

from ..core.budgets import Budget
from ..core.cache import TTLCache, get_cache
from ..core.config import Settings, get_settings
from ..core.logging import get_logger
from ..core.security import is_safe_url
from ..core.types import RawJob, SourceQuery

log = get_logger(__name__)

USER_AGENT = "NightHunter/1.0 (+local job search agent; polite polling)"
POLITENESS_SECONDS = 0.3


@dataclass
class SourceContext:
    settings: Settings = field(default_factory=get_settings)
    budget: Budget | None = None
    cache: TTLCache | None = None
    client: httpx.AsyncClient | None = None
    max_jobs: int = 60

    def __post_init__(self) -> None:
        if self.cache is None:
            self.cache = get_cache()


class HttpClient:
    """Cached, budgeted, polite JSON fetcher shared by all connectors."""

    def __init__(self, ctx: SourceContext, source: str) -> None:
        self.ctx = ctx
        self.source = source
        self._last_call = 0.0

    async def _politeness(self) -> None:
        delay = POLITENESS_SECONDS - (asyncio.get_event_loop().time() - self._last_call)
        if delay > 0:
            await asyncio.sleep(min(delay, POLITENESS_SECONDS))

    async def get_json(self, url: str, *, params: dict[str, Any] | None = None,
                       ttl: int = 1800, headers: dict[str, str] | None = None) -> Any:
        if not is_safe_url(url):
            raise ValueError(f"refusing unsafe URL for {self.source}: {url}")
        assert self.ctx.cache is not None
        key = TTLCache.make_key("http", self.source, url, params or {})
        cached = self.ctx.cache.get(key)
        if cached is not None:
            return cached
        if self.ctx.budget is not None and not self.ctx.budget.allow_http():
            raise RuntimeError("HTTP budget exhausted")
        await self._politeness()
        request_headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
        request_headers.update(headers or {})
        async with httpx.AsyncClient(follow_redirects=True) as client:
            response = await client.get(url, params=params, headers=request_headers, timeout=30.0)
        self._last_call = asyncio.get_event_loop().time()
        if self.ctx.budget is not None:
            self.ctx.budget.spend_http()
        response.raise_for_status()
        data = response.json()
        self.ctx.cache.set(key, data, ttl=ttl)
        return data

    async def get_text(self, url: str, *, ttl: int = 1800,
                       headers: dict[str, str] | None = None) -> str:
        if not is_safe_url(url):
            raise ValueError(f"refusing unsafe URL for {self.source}: {url}")
        assert self.ctx.cache is not None
        key = TTLCache.make_key("http-text", self.source, url)
        cached = self.ctx.cache.get(key)
        if isinstance(cached, dict) and "text" in cached:
            return str(cached["text"])
        if self.ctx.budget is not None and not self.ctx.budget.allow_http():
            raise RuntimeError("HTTP budget exhausted")
        request_headers = {"User-Agent": USER_AGENT}
        request_headers.update(headers or {})
        async with httpx.AsyncClient(follow_redirects=True) as client:
            response = await client.get(url, headers=request_headers, timeout=30.0)
        if self.ctx.budget is not None:
            self.ctx.budget.spend_http()
        response.raise_for_status()
        self.ctx.cache.set(key, {"text": response.text[:200_000]}, ttl=ttl)
        return response.text


class SourceConnector(ABC):
    id: str = "base"
    label: str = "Base"
    capabilities: set[str] = {"search"}
    terms_note: str = ""
    requires_key: bool = False
    tier: int = 3

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def has_credentials(self) -> bool:
        return True

    def enabled(self) -> bool:
        return self.settings.source_enabled(self.id) and self.has_credentials()

    def http(self, ctx: SourceContext) -> HttpClient:
        return HttpClient(ctx, self.id)

    @abstractmethod
    async def search(self, query: SourceQuery, ctx: SourceContext) -> AsyncIterator[RawJob]:
        """Yield raw jobs. Implementations fail soft: a broken source never fails a hunt."""
        raise NotImplementedError

    async def health(self, ctx: SourceContext | None = None) -> dict[str, Any]:
        return {"source": self.id, "status": "unknown", "detail": "no health probe"}


def serialize_rows(rows: list[dict[str, Any]]) -> str:
    return json.dumps(rows[:5], default=str)[:400]


def stable_id(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:16]


def keyword_match(text: str, query: SourceQuery) -> bool:
    haystack = text.lower()
    terms = [t.lower() for t in (query.roles + query.keywords) if t and len(t) > 2]
    if not terms:
        return True
    words = [w for term in terms for w in term.split() if len(w) > 2]
    return any(word in haystack for word in words)
