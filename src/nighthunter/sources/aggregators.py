"""Tier 2: free/no-key aggregator APIs (Remotive, RemoteOK, Arbeitnow, Jobicy,
Himalayas, The Muse) and RSS (We Work Remotely). All documented public endpoints."""

from __future__ import annotations

import re
from collections.abc import AsyncIterator
from typing import Any

from ..core.types import RawJob, SourceQuery
from .base import SourceConnector, SourceContext, keyword_match, stable_id


class RemotiveConnector(SourceConnector):
    id = "remotive"
    label = "Remotive"
    tier = 2
    terms_note = "Free public API; attribution requested (link back to remotive.com)."

    async def search(self, query: SourceQuery, ctx: SourceContext) -> AsyncIterator[RawJob]:
        http = self.http(ctx)
        data = await http.get_json(
            "https://remotive.com/api/remote-jobs",
            params={"search": query.primary_role(), "limit": ctx.max_jobs}, ttl=3600)
        for item in (data or {}).get("jobs", [])[: ctx.max_jobs]:
            yield RawJob(
                source=self.id, title=str(item.get("title", "")),
                company=str(item.get("company_name", "")),
                location=str(item.get("candidate_required_location", "Remote")),
                description=str(item.get("description", "")),
                url=str(item.get("url", "")), apply_url=str(item.get("url", "")),
                external_id=str(item.get("id", "")),
                posted_raw=str(item.get("publication_date", "")),
                employment_type=str(item.get("job_type", "")),
                salary_raw=str(item.get("salary", "")))

    async def health(self, ctx: SourceContext | None = None) -> dict[str, Any]:
        ctx = ctx or SourceContext()
        try:
            data = await self.http(ctx).get_json(
                "https://remotive.com/api/remote-jobs", params={"limit": 1}, ttl=60)
            return {"source": self.id, "status": "ok",
                    "detail": f"{data.get('job-count', '?')} jobs total"}
        except Exception as exc:
            return {"source": self.id, "status": "down", "detail": str(exc)[:200]}


class RemoteOKConnector(SourceConnector):
    id = "remoteok"
    label = "RemoteOK"
    tier = 2
    terms_note = "Free public API; the first array element is a legal notice, not a job."

    async def search(self, query: SourceQuery, ctx: SourceContext) -> AsyncIterator[RawJob]:
        data = await self.http(ctx).get_json("https://remoteok.com/api", ttl=3600)
        rows = [row for row in (data or []) if isinstance(row, dict) and row.get("position")]
        emitted = 0
        for item in rows:
            title = str(item.get("position", ""))
            tags = " ".join(str(t) for t in (item.get("tags") or []))
            if not keyword_match(f"{title} {tags} {item.get('description', '')}", query):
                continue
            location = str(item.get("location") or "Remote")
            yield RawJob(
                source=self.id, title=title, company=str(item.get("company", "")),
                location=location, description=str(item.get("description", ""))[:12000],
                url=str(item.get("url", "")),
                apply_url=str(item.get("apply_url") or item.get("url", "")),
                external_id=str(item.get("id", "")), posted_raw=str(item.get("date", "")),
                salary_raw=str(item.get("salary_min", "")) + " " +
                str(item.get("salary_max", "")),
                company_domain=str(item.get("company_url", "")),
                extra={"tags": item.get("tags") or []})
            emitted += 1
            if emitted >= ctx.max_jobs:
                break


class ArbeitnowConnector(SourceConnector):
    id = "arbeitnow"
    label = "Arbeitnow"
    tier = 2
    terms_note = "Free public job board API (mostly Germany/remote)."

    async def search(self, query: SourceQuery, ctx: SourceContext) -> AsyncIterator[RawJob]:
        data = await self.http(ctx).get_json(
            "https://www.arbeitnow.com/api/job-board-api", ttl=3600)
        emitted = 0
        for item in (data or {}).get("data", []):
            title = str(item.get("title", ""))
            if not keyword_match(f"{title} {item.get('description', '')}", query):
                continue
            yield RawJob(
                source=self.id, title=title, company=str(item.get("company_name", "")),
                location=str(item.get("location", "")),
                description=str(item.get("description", ""))[:12000],
                url=str(item.get("url", "")), apply_url=str(item.get("url", "")),
                external_id=stable_id(str(item.get("url", "")), title),
                posted_raw=str(item.get("created_at", "")),
                extra={"remote": item.get("remote"), "tags": item.get("tags") or []})
            emitted += 1
            if emitted >= ctx.max_jobs:
                break


class JobicyConnector(SourceConnector):
    id = "jobicy"
    label = "Jobicy"
    tier = 2
    terms_note = "Free public remote-jobs API. Attribution appreciated."

    async def search(self, query: SourceQuery, ctx: SourceContext) -> AsyncIterator[RawJob]:
        params: dict[str, Any] = {"count": min(ctx.max_jobs, 50), "tag": query.primary_role()}
        geo = (query.locations[0] if query.locations else "").lower()
        if "india" in geo:
            params["geo"] = "india"
        data = await self.http(ctx).get_json("https://jobicy.com/api/v2/remote-jobs",
                                             params=params, ttl=3600)
        for item in (data or {}).get("jobs", []):
            yield RawJob(
                source=self.id, title=str(item.get("jobTitle", "")),
                company=str(item.get("companyName", "")),
                location=str(item.get("jobGeo") or "Remote"),
                description=str(item.get("jobDescription", "")),
                url=str(item.get("url", "")), apply_url=str(item.get("url", "")),
                external_id=str(item.get("id", "")),
                posted_raw=str(item.get("pubDate", "")),
                employment_type=str((item.get("jobType") or [""])[0]),
                salary_raw=str(item.get("annualSalaryMin", "")) + " " +
                str(item.get("annualSalaryMax", "")) + " " +
                str(item.get("salaryCurrency", "")))


class HimalayasConnector(SourceConnector):
    id = "himalayas"
    label = "Himalayas"
    tier = 2
    terms_note = "Free public API with attribution."

    async def search(self, query: SourceQuery, ctx: SourceContext) -> AsyncIterator[RawJob]:
        data = await self.http(ctx).get_json(
            "https://himalayas.app/jobs/api", params={"limit": min(ctx.max_jobs, 50)}, ttl=3600)
        for item in (data or {}).get("jobs", []):
            title = str(item.get("title", ""))
            if not keyword_match(f"{title} {item.get('description', '')}", query):
                continue
            yield RawJob(
                source=self.id, title=title, company=str(item.get("companyName", "")),
                location=str(item.get("locationRestrictions") or "Remote"),
                description=str(item.get("description", ""))[:12000],
                url=str(item.get("applicationLink") or item.get("guid", "")),
                apply_url=str(item.get("applicationLink") or item.get("guid", "")),
                external_id=str(item.get("guid", "")),
                posted_raw=str(item.get("pubDate", "")),
                salary_raw=str(item.get("minSalary", "")) + " " + str(item.get("maxSalary", "")))


class MuseConnector(SourceConnector):
    id = "themuse"
    label = "The Muse"
    tier = 2
    terms_note = "Free public API (www.themuse.com/api/public/jobs)."

    async def search(self, query: SourceQuery, ctx: SourceContext) -> AsyncIterator[RawJob]:
        data = await self.http(ctx).get_json(
            "https://www.themuse.com/api/public/jobs",
            params={"page": 1, "category": "Software Engineering"}, ttl=3600)
        emitted = 0
        for item in (data or {}).get("results", []):
            title = str(item.get("name", ""))
            if not keyword_match(title, query):
                continue
            locations = ", ".join(str(loc.get("name", "")) for loc in item.get("locations") or [])
            yield RawJob(
                source=self.id, title=title,
                company=str((item.get("company") or {}).get("name", "")),
                location=locations or "Unspecified",
                description=str(item.get("contents", ""))[:12000],
                url=str((item.get("refs") or {}).get("landing_page", "")),
                apply_url=str((item.get("refs") or {}).get("landing_page", "")),
                external_id=str(item.get("id", "")),
                posted_raw=str(item.get("publication_date", "")))
            emitted += 1
            if emitted >= ctx.max_jobs:
                break


class WWRConnector(SourceConnector):
    id = "wwr"
    label = "We Work Remotely (RSS)"
    tier = 2
    terms_note = "Public RSS feed; poll infrequently and link to the original post."
    feed = "https://weworkremotely.com/categories/remote-programming-jobs.rss"

    async def search(self, query: SourceQuery, ctx: SourceContext) -> AsyncIterator[RawJob]:
        text = await self.http(ctx).get_text(self.feed, ttl=3600)
        for item in re.findall(r"<item>(.*?)</item>", text, re.DOTALL)[: ctx.max_jobs]:
            def tag(name: str, blk: str = item) -> str:
                match = re.search(rf"<{name}>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</{name}>",
                                  blk, re.DOTALL)
                if not match:
                    return ""
                raw = match.group(1).strip()
                return re.sub(r"<[^>]+>", " ", raw)

            title = tag("title")
            if not title or not keyword_match(title, query):
                continue
            link = tag("link")
            yield RawJob(
                source=self.id, title=title, company="See posting", location="Remote",
                description=tag("description")[:10000], url=link, apply_url=link,
                external_id=stable_id(link, title), posted_raw=tag("pubDate"))
