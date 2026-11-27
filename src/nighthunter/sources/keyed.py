"""Tier 2: keyed-but-free aggregator APIs (Adzuna incl. India, Jooble, Careerjet)."""

from __future__ import annotations

import re
from collections.abc import AsyncIterator
from typing import Any

import httpx

from ..core.types import RawJob, SourceQuery
from .base import SourceConnector, SourceContext, USER_AGENT


class AdzunaConnector(SourceConnector):
    id = "adzuna"
    label = "Adzuna (IN/US/GB/...)"
    tier = 2
    requires_key = True
    terms_note = "Free developer tier with app id + key. Attribution required by terms."

    def has_credentials(self) -> bool:
        return bool(self.settings.adzuna_app_id and self.settings.adzuna_app_key)

    def country(self) -> str:
        geo = " ".join((self.settings.source_toggles.get("adzuna_countries") or [])).lower()
        if "us" in geo:
            return "us"
        if "gb" in geo or "uk" in geo:
            return "gb"
        return "in"

    async def search(self, query: SourceQuery, ctx: SourceContext) -> AsyncIterator[RawJob]:
        country = self.country()
        data = await self.http(ctx).get_json(
            f"https://api.adzuna.com/v1/api/jobs/{country}/search/1",
            params={
                "app_id": self.settings.adzuna_app_id,
                "app_key": self.settings.adzuna_app_key,
                "results_per_page": min(ctx.max_jobs, 50),
                "what": query.primary_role(),
                "content-type": "application/json",
            }, ttl=3600)
        for item in (data or {}).get("results", []):
            yield RawJob(
                source=self.id, title=str(item.get("title", "")),
                company=str((item.get("company") or {}).get("display_name", "")),
                location=str((item.get("location") or {}).get("display_name", "")),
                description=str(item.get("description", "")),
                url=str(item.get("redirect_url", "")),
                apply_url=str(item.get("redirect_url", "")),
                external_id=str(item.get("id", "")),
                posted_raw=str(item.get("created", "")),
                employment_type=str(item.get("contract_time") or item.get("contract_type") or ""),
                salary_raw=str(item.get("salary_min", "")) + " " +
                str(item.get("salary_max", "")))

    async def health(self, ctx: SourceContext | None = None) -> dict[str, Any]:
        if not self.has_credentials():
            return {"source": self.id, "status": "no-key",
                    "detail": "add ADZUNA_APP_ID and ADZUNA_APP_KEY to .env"}
        ctx = ctx or SourceContext()
        try:
            data = await self.http(ctx).get_json(
                f"https://api.adzuna.com/v1/api/jobs/{self.country()}/search/1",
                params={"app_id": self.settings.adzuna_app_id,
                        "app_key": self.settings.adzuna_app_key,
                        "results_per_page": 1, "what": "engineer"}, ttl=60)
            return {"source": self.id, "status": "ok",
                    "detail": f"{data.get('count', '?')} matches in {self.country()}"}
        except Exception as exc:
            return {"source": self.id, "status": "down", "detail": str(exc)[:200]}


class JoobleConnector(SourceConnector):
    id = "jooble"
    label = "Jooble"
    tier = 2
    requires_key = True
    terms_note = "Free API key on request. POST search per documented schema."

    def has_credentials(self) -> bool:
        return bool(self.settings.jooble_api_key)

    async def search(self, query: SourceQuery, ctx: SourceContext) -> AsyncIterator[RawJob]:
        url = f"https://jooble.org/api/{self.settings.jooble_api_key}"
        payload = {"keywords": query.primary_role(),
                   "location": query.locations[0] if query.locations else ""}
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(url, json=payload,
                                         headers={"User-Agent": USER_AGENT})
        response.raise_for_status()
        if ctx.budget is not None:
            ctx.budget.spend_http()
        for item in (response.json() or {}).get("jobs", [])[: ctx.max_jobs]:
            yield RawJob(
                source=self.id, title=str(item.get("title", "")),
                company=str(item.get("company", "")), location=str(item.get("location", "")),
                description=str(item.get("snippet", "")), url=str(item.get("link", "")),
                apply_url=str(item.get("link", "")), external_id=str(item.get("id", "")),
                posted_raw=str(item.get("updated", "")), employment_type=str(item.get("type", "")))


class CareerjetConnector(SourceConnector):
    id = "careerjet"
    label = "Careerjet"
    tier = 2
    requires_key = True
    terms_note = "Free affiliate API key. Attribution and link-back required."

    def has_credentials(self) -> bool:
        return bool(self.settings.careerjet_affid)

    async def search(self, query: SourceQuery, ctx: SourceContext) -> AsyncIterator[RawJob]:
        data = await self.http(ctx).get_json(
            "https://public.api.careerjet.net/search",
            params={"locale_code": "en_IN", "keywords": query.primary_role(),
                    "location": query.locations[0] if query.locations else "",
                    "affid": self.settings.careerjet_affid, "pagesize": min(ctx.max_jobs, 50),
                    "user_ip": "127.0.0.1", "user_agent": "NightHunter"}, ttl=3600)
        for item in (data or {}).get("jobs", []):
            yield RawJob(
                source=self.id, title=str(item.get("title", "")),
                company=str(item.get("company", "")), location=str(item.get("locations", "")),
                description=str(item.get("description", "")), url=str(item.get("url", "")),
                apply_url=str(item.get("url", "")),
                external_id=str(item.get("url", "")), posted_raw=str(item.get("date", "")),
                salary_raw=str(item.get("salary", "")))


KEYED_CONNECTORS = [AdzunaConnector, JoobleConnector, CareerjetConnector]
__all__ = ["AdzunaConnector", "JoobleConnector", "CareerjetConnector", "KEYED_CONNECTORS"]
_ = re  # keep import surface stable
