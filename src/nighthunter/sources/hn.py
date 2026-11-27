"""Hacker News "Who is hiring?" via the Algolia HN API (no key)."""

from __future__ import annotations

import re
from collections.abc import AsyncIterator
from typing import Any

from ..core.security import strip_html
from ..core.types import RawJob, SourceQuery
from .base import SourceConnector, SourceContext, keyword_match

MONTH_RE = re.compile(r"who is hiring", re.IGNORECASE)


class HNWhoIsHiringConnector(SourceConnector):
    id = "hn"
    label = "Hacker News - Who is hiring?"
    tier = 2
    terms_note = "Algolia HN search API, public and free. Attribute news.ycombinator.com."

    async def _latest_thread(self, ctx: SourceContext) -> int | None:
        data = await self.http(ctx).get_json(
            "https://hn.algolia.com/api/v1/search",
            params={"query": "Ask HN: Who is hiring?", "tags": "story,ask_hn", "hitsPerPage": 5},
            ttl=1800)
        for hit in (data or {}).get("hits", []):
            title = str(hit.get("title", ""))
            if MONTH_RE.search(title):
                return int(hit.get("objectID"))
        return None

    async def search(self, query: SourceQuery, ctx: SourceContext) -> AsyncIterator[RawJob]:
        story_id = await self._latest_thread(ctx)
        if story_id is None:
            return
        data = await self.http(ctx).get_json(
            f"https://hn.algolia.com/api/v1/items/{story_id}", ttl=1800)
        children = (data or {}).get("children") or []
        emitted = 0
        for comment in children:
            text = strip_html(str(comment.get("text") or ""))
            if len(text) < 80 or not keyword_match(text, query):
                continue
            first_line = text.splitlines()[0][:120] if text else "HN posting"
            location = ""
            for line in text.splitlines()[1:4]:
                if re.search(r"remote|onsite|hybrid|india|usa|europe", line, re.IGNORECASE):
                    location = line.strip()[:120]
                    break
            yield RawJob(
                source=self.id, title=f"HN: {first_line}", company="See HN comment",
                location=location or "See posting", description=text[:9000],
                url=f"https://news.ycombinator.com/item?id={comment.get('id')}",
                apply_url=f"https://news.ycombinator.com/item?id={comment.get('id')}",
                external_id=str(comment.get("id")),
                posted_raw=str(comment.get("created_at", "")))
            emitted += 1
            if emitted >= ctx.max_jobs:
                break

    async def health(self, ctx: SourceContext | None = None) -> dict[str, Any]:
        ctx = ctx or SourceContext()
        try:
            story = await self._latest_thread(ctx)
            return {"source": self.id, "status": "ok" if story else "degraded",
                    "detail": f"latest thread {story}" if story else "no thread found"}
        except Exception as exc:
            return {"source": self.id, "status": "down", "detail": str(exc)[:200]}
