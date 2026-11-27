"""Night Shift scheduler: nightly hunts, Morning Briefing delivery, Windows task helper."""

from __future__ import annotations

import asyncio
from typing import Any

from .core.config import Settings, get_settings
from .core.db import init_db
from .core.logging import get_logger
from .graph.hunt_graph import HuntOptions, run_hunt
from .notify.dispatch import deliver_briefing

log = get_logger(__name__)


async def run_night_shift(settings: Settings | None = None, is_demo: bool = False,
                          deliver: bool = True) -> dict[str, Any]:
    settings = settings or get_settings()
    init_db(settings)
    state = await run_hunt(HuntOptions(mode="D", is_demo=is_demo, trigger="schedule"), settings)
    briefing = state.get("briefing") or {}
    delivered: dict[str, Any] = {}
    if deliver and briefing.get("headline"):
        delivered = await deliver_briefing(settings, str(briefing["headline"]),
                                           body=str(briefing.get("body", "")),
                                           briefing=briefing)
    return {"hunt_id": state.get("hunt_id"), "summary": state.get("summary", ""),
            "briefing": briefing.get("headline", ""), "delivered": delivered}


def build_scheduler(settings: Settings | None = None) -> Any:
    """APScheduler cron job on the configured local-time cron expression."""
    from apscheduler.schedulers.asyncio import AsyncIOScheduler
    from apscheduler.triggers.cron import CronTrigger

    settings = settings or get_settings()
    scheduler = AsyncIOScheduler(timezone=settings.timezone)
    trigger = CronTrigger.from_crontab(settings.hunt.schedule_cron, timezone=settings.timezone)

    def _job() -> None:
        asyncio.create_task(run_night_shift(settings))

    scheduler.add_job(_job, trigger, id="night_shift", replace_existing=True,
                      max_instances=1, coalesce=True)
    return scheduler


def start_daemon(settings: Settings | None = None) -> None:
    from apscheduler.schedulers.blocking import BlockingScheduler
    from apscheduler.triggers.cron import CronTrigger

    settings = settings or get_settings()
    scheduler = BlockingScheduler(timezone=settings.timezone)
    scheduler.add_job(lambda: asyncio.run(run_night_shift(settings)),
                      CronTrigger.from_crontab(settings.hunt.schedule_cron,
                                               timezone=settings.timezone),
                      id="night_shift", max_instances=1, coalesce=True)
    log.info("Night Shift daemon started (%s %s)", settings.hunt.schedule_cron, settings.timezone)
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):  # pragma: no cover - interactive stop
        log.info("Night Shift daemon stopped")
