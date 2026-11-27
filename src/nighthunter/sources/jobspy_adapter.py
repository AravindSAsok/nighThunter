"""Tier 3: opt-in best-effort scraping through python-jobspy.

Off by default. It can break, get rate-limited or conflict with a site's terms, so it
is isolated behind the same interface and every failure stays inside this module.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from ..core.types import RawJob, SourceQuery
from .base import SourceConnector, SourceContext

NOTICE = (
    "Opt-in best-effort scraping via python-jobspy. It may break or be blocked, and "
    "some sites' terms forbid automated access. Use at your own discretion."
)


class JobSpyConnector(SourceConnector):
    id = "jobspy"
    tier = 3
    label = "JobSpy (opt-in scraping: LinkedIn, Indeed, Naukri, ...)"
    terms_note = NOTICE

    async def search(self, query: SourceQuery, ctx: SourceContext) -> AsyncIterator[RawJob]:
        try:
            from jobspy import scrape_jobs  # type: ignore
        except Exception as exc:  # dependency not installed -> explicit, contained failure
            raise RuntimeError(
                "python-jobspy is not installed. Install it with "
                "`pip install python-jobspy` to enable opt-in scraping."
            ) from exc
        sites = self.settings.source_toggles.get("jobspy_sites") or ["linkedin", "indeed"]
        location = query.locations[0] if query.locations else "India"
        frame = scrape_jobs(
            site_name=list(sites), search_term=query.primary_role(), location=location,
            results_wanted=min(ctx.max_jobs, 30), linkedin_fetch_description=False,
        )
        for _, row in frame.iterrows():
            yield RawJob(
                source=self.id, title=str(row.get("title", "")),
                company=str(row.get("company", "")), location=str(row.get("location", "")),
                description=str(row.get("description", "") or ""),
                url=str(row.get("job_url", "")), apply_url=str(row.get("job_url", "")),
                external_id=str(row.get("id", "")), posted_raw=str(row.get("date_posted", "")),
                employment_type=str(row.get("job_type", "")),
                salary_raw=str(row.get("min_amount", "")) + " " + str(row.get("max_amount", "")),
                extra={"site": row.get("site", "")})

    async def health(self, ctx: SourceContext | None = None) -> dict[str, Any]:
        try:
            import jobspy  # noqa: F401

            return {"source": self.id, "status": "ok", "detail": "python-jobspy installed"}
        except Exception:
            return {"source": self.id, "status": "no-key",
                    "detail": "pip install python-jobspy to enable this opt-in source"}
