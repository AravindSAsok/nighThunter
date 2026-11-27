"""Tier 1: first-party ATS public APIs.

Greenhouse, Lever, Ashby, Workable, SmartRecruiters, Recruitee, Personio.
All are public, unauthenticated, documented endpoints. Polite, cached, fail-soft.
"""

from __future__ import annotations

import re
from collections.abc import AsyncIterator
from typing import Any

from ..core.types import RawJob, SourceQuery
from .base import SourceConnector, SourceContext, keyword_match


class GreenhouseConnector(SourceConnector):
    id = "greenhouse"
    label = "Greenhouse"
    tier = 1
    terms_note = "Public boards API. Free, no key; attribute the source link."
    default_boards = ["stripe", "figma", "gitlab", "vercel", "postman", "razorpay",
                      "groww", "zomato", "freshworks", "browserstack"]

    def boards(self) -> list[Any]:
        raw = self.settings.source_toggles.get("greenhouse_boards")
        return list(raw) if isinstance(raw, list) else self.default_boards

    async def search(self, query: SourceQuery, ctx: SourceContext) -> AsyncIterator[RawJob]:
        http, emitted = self.http(ctx), 0
        for board in self.boards():
            if emitted >= ctx.max_jobs:
                break
            data = await http.get_json(
                f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs",
                params={"content": "true"}, ttl=3600)
            for item in (data or {}).get("jobs", []):
                title = str(item.get("title", ""))
                content = str(item.get("content", ""))
                if not keyword_match(f"{title} {content}", query):
                    continue
                yield RawJob(
                    source=self.id, title=title, company=str(board).replace("-", " ").title(),
                    location=str((item.get("location") or {}).get("name", "")),
                    description=content, url=str(item.get("absolute_url", "")),
                    apply_url=str(item.get("absolute_url", "")),
                    external_id=str(item.get("id", "")),
                    posted_raw=str(item.get("updated_at", "")),
                    company_domain=f"{board}.com", extra={"board": board})
                emitted += 1
                if emitted >= ctx.max_jobs:
                    break

    async def health(self, ctx: SourceContext | None = None) -> dict[str, Any]:
        ctx = ctx or SourceContext()
        board = str(self.boards()[0])
        try:
            data = await self.http(ctx).get_json(
                f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs", ttl=60)
            return {"source": self.id, "status": "ok",
                    "detail": f"{len((data or {}).get('jobs', []))} jobs on {board}"}
        except Exception as exc:
            return {"source": self.id, "status": "down", "detail": str(exc)[:200]}


class LeverConnector(SourceConnector):
    id = "lever"
    label = "Lever"
    tier = 1
    terms_note = "Public postings API. No key; keep polling low-frequency."
    default_boards = ["netflix", "attentive", "plaid", "kraken", "meesho"]

    def boards(self) -> list[Any]:
        raw = self.settings.source_toggles.get("lever_boards")
        return list(raw) if isinstance(raw, list) else self.default_boards

    async def search(self, query: SourceQuery, ctx: SourceContext) -> AsyncIterator[RawJob]:
        http, emitted = self.http(ctx), 0
        for board in self.boards():
            if emitted >= ctx.max_jobs:
                break
            data = await http.get_json(
                f"https://api.lever.co/v0/postings/{board}", params={"mode": "json"}, ttl=3600)
            for item in data or []:
                title = str(item.get("text", ""))
                description = str(item.get("descriptionPlain") or item.get("description", ""))
                if not keyword_match(f"{title} {description}", query):
                    continue
                categories = item.get("categories") or {}
                yield RawJob(
                    source=self.id, title=title,
                    company=str(item.get("company") or board).replace("-", " ").title(),
                    location=str(categories.get("location", "")), description=description,
                    url=str(item.get("hostedUrl", "")),
                    apply_url=str(item.get("applyUrl") or item.get("hostedUrl", "")),
                    external_id=str(item.get("id", "")),
                    posted_raw=str(item.get("createdAt", "")),
                    employment_type=str(categories.get("commitment", "")),
                    company_domain=f"{board}.com", extra={"board": board})
                emitted += 1
                if emitted >= ctx.max_jobs:
                    break


class AshbyConnector(SourceConnector):
    id = "ashby"
    label = "Ashby"
    tier = 1
    terms_note = "Public posting API (api.ashbyhq.com/posting-api/job-board)."
    default_boards = ["openai", "linear", "ramp", "posthog", "warp"]

    def boards(self) -> list[Any]:
        raw = self.settings.source_toggles.get("ashby_boards")
        return list(raw) if isinstance(raw, list) else self.default_boards

    async def search(self, query: SourceQuery, ctx: SourceContext) -> AsyncIterator[RawJob]:
        http, emitted = self.http(ctx), 0
        for board in self.boards():
            if emitted >= ctx.max_jobs:
                break
            data = await http.get_json(
                f"https://api.ashbyhq.com/posting-api/job-board/{board}",
                params={"includeCompensation": "true"}, ttl=3600)
            for item in (data or {}).get("jobs", []):
                title = str(item.get("title", ""))
                description = str(item.get("descriptionPlain") or item.get("descriptionHtml", ""))
                if not keyword_match(f"{title} {description}", query):
                    continue
                compensation = item.get("compensation") or {}
                salary = (str(compensation.get("compensationTierSummary") or "")
                          if isinstance(compensation, dict) else "")
                yield RawJob(
                    source=self.id, title=title, company=str(board).replace("-", " ").title(),
                    location=str(item.get("location", "")), description=description,
                    url=str(item.get("jobUrl", "")),
                    apply_url=str(item.get("applyUrl") or item.get("jobUrl", "")),
                    external_id=str(item.get("id", "")),
                    posted_raw=str(item.get("publishedAt", "")),
                    employment_type=str(item.get("employmentType", "")), salary_raw=salary,
                    company_domain=f"{board}.com", extra={"board": board})
                emitted += 1
                if emitted >= ctx.max_jobs:
                    break


class WorkableConnector(SourceConnector):
    id = "workable"
    label = "Workable"
    tier = 1
    terms_note = "Public widget API (apply.workable.com/api/v1/widget/accounts)."
    default_boards = ["workable", "toggl", "hotjar"]

    async def search(self, query: SourceQuery, ctx: SourceContext) -> AsyncIterator[RawJob]:
        http, emitted = self.http(ctx), 0
        boards = self.settings.source_toggles.get("workable_boards") or self.default_boards
        for board in list(boards):
            if emitted >= ctx.max_jobs:
                break
            data = await http.get_json(
                f"https://apply.workable.com/api/v1/widget/accounts/{board}",
                params={"details": "true"}, ttl=3600)
            for item in (data or {}).get("jobs", []):
                title = str(item.get("title", ""))
                location = str((item.get("location") or {}).get("location_str", ""))
                if not keyword_match(f"{title} {location}", query):
                    continue
                yield RawJob(
                    source=self.id, title=title, company=str(item.get("company", board)),
                    location=location,
                    description=f"{item.get('description', '')} {item.get('requirements', '')}",
                    url=str(item.get("url", "")), apply_url=str(item.get("url", "")),
                    external_id=str(item.get("shortcode", "")),
                    posted_raw=str(item.get("published_on", "")),
                    employment_type=str(item.get("employment_type", "")),
                    company_domain=f"{board}.com", extra={"board": board})
                emitted += 1
                if emitted >= ctx.max_jobs:
                    break


class SmartRecruitersConnector(SourceConnector):
    id = "smartrecruiters"
    label = "SmartRecruiters"
    tier = 1
    terms_note = "Public postings API. Keep page size small."
    default_companies = ["Visa", "Bosch", "McDonalds"]

    async def search(self, query: SourceQuery, ctx: SourceContext) -> AsyncIterator[RawJob]:
        http, emitted = self.http(ctx), 0
        companies = (self.settings.source_toggles.get("smartrecruiters_companies")
                     or self.default_companies)
        for company in list(companies):
            if emitted >= ctx.max_jobs:
                break
            data = await http.get_json(
                f"https://api.smartrecruiters.com/v1/companies/{company}/postings",
                params={"limit": 50}, ttl=3600)
            for item in (data or {}).get("content", []):
                title = str(item.get("name", ""))
                loc = item.get("location") or {}
                location = ", ".join(filter(None, [loc.get("city", ""), loc.get("country", "")]))
                if not keyword_match(f"{title} {location}", query):
                    continue
                job_id = str(item.get("id", ""))
                yield RawJob(
                    source=self.id, title=title, company=str(company), location=location,
                    description=f"{title} at {company}.",
                    url=f"https://jobs.smartrecruiters.com/{company}/{job_id}",
                    apply_url=f"https://jobs.smartrecruiters.com/{company}/{job_id}",
                    external_id=job_id, posted_raw=str(item.get("releasedDate", "")),
                    employment_type=str((item.get("typeOfEmployment") or {}).get("label", "")),
                    extra={"company": company})
                emitted += 1
                if emitted >= ctx.max_jobs:
                    break


class RecruiteeConnector(SourceConnector):
    id = "recruitee"
    label = "Recruitee"
    tier = 1
    terms_note = "Public careers API ({company}.recruitee.com/api/offers/)."

    async def search(self, query: SourceQuery, ctx: SourceContext) -> AsyncIterator[RawJob]:
        http, emitted = self.http(ctx), 0
        boards = self.settings.source_toggles.get("recruitee_boards") or ["recruitee"]
        for board in list(boards):
            if emitted >= ctx.max_jobs:
                break
            data = await http.get_json(f"https://{board}.recruitee.com/api/offers/", ttl=3600)
            for item in (data or {}).get("offers", []):
                title = str(item.get("title", ""))
                if not keyword_match(title, query):
                    continue
                yield RawJob(
                    source=self.id, title=title, company=str(board).title(),
                    location=str(item.get("location", "")),
                    description=str(item.get("description", "")),
                    url=str(item.get("careers_url", "")),
                    apply_url=str(item.get("careers_apply_url") or item.get("careers_url", "")),
                    external_id=str(item.get("id", "")),
                    posted_raw=str(item.get("published_at", "")),
                    employment_type=str(item.get("employment_type_code", "")),
                    extra={"board": board})
                emitted += 1
                if emitted >= ctx.max_jobs:
                    break


class PersonioConnector(SourceConnector):
    id = "personio"
    label = "Personio"
    tier = 1
    terms_note = "Public XML feed ({company}.jobs.personio.de/xml)."

    async def search(self, query: SourceQuery, ctx: SourceContext) -> AsyncIterator[RawJob]:
        http, emitted = self.http(ctx), 0
        companies = self.settings.source_toggles.get("personio_companies") or ["personio"]
        for company in list(companies):
            if emitted >= ctx.max_jobs:
                break
            text = await http.get_text(f"https://{company}.jobs.personio.de/xml", ttl=3600)
            for block in re.findall(r"<position>(.*?)</position>", text, re.DOTALL)[:60]:
                def tag(name: str, blk: str = block) -> str:
                    match = re.search(rf"<{name}>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</{name}>",
                                      blk, re.DOTALL)
                    return match.group(1).strip() if match else ""

                title = tag("name")
                if not title or not keyword_match(title, query):
                    continue
                job_id = tag("id")
                yield RawJob(
                    source=self.id, title=title, company=tag("subcompany") or str(company).title(),
                    location=tag("office"), description=tag("jobDescription")[:8000],
                    url=f"https://{company}.jobs.personio.de/job/{job_id}" if job_id else "",
                    external_id=job_id, posted_raw=tag("createdAt"),
                    employment_type=tag("employmentType"), extra={"board": company})
                emitted += 1
                if emitted >= ctx.max_jobs:
                    break


ATS_CONNECTORS = [
    GreenhouseConnector, LeverConnector, AshbyConnector, WorkableConnector,
    SmartRecruitersConnector, RecruiteeConnector, PersonioConnector,
]


def board_probe_candidates(company: str) -> list[str]:
    slug = "".join(ch for ch in company.lower() if ch.isalnum() or ch == "-")
    compact = slug.replace("-", "")
    return list(dict.fromkeys([slug, compact, f"{compact}hq"]))
