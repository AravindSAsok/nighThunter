"""Shared typed HuntState and the run-control registry (pause/resume/cancel)."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any, TypedDict


class HuntState(TypedDict, total=False):
    hunt_id: int
    mode: str
    is_demo: bool
    trigger: str
    prefs: dict[str, Any]
    json_resume: dict[str, Any] | None
    resume_bytes: bytes | None
    resume_filename: str
    plan: dict[str, Any]
    profile: dict[str, Any]
    query: dict[str, Any]
    query_priors: dict[str, Any]
    bias: dict[str, Any]
    search_queries: list[str]
    raw_jobs: list[dict[str, Any]]
    first_party_jobs: list[dict[str, Any]]
    source_results: list[dict[str, Any]]
    jobs: list[dict[str, Any]]
    scores: dict[str, dict[str, Any]]
    shortlist: list[str]
    artifacts: list[dict[str, Any]]
    reviews: list[dict[str, Any]]
    company_briefs: dict[str, dict[str, Any]]
    boards: list[dict[str, Any]]
    briefing: dict[str, Any]
    analysis: dict[str, Any]
    market: dict[str, Any]
    copilot: dict[str, Any]
    interview_prep: list[dict[str, Any]]
    ics: str
    tracker: dict[str, Any]
    dedupe: dict[str, Any]
    diff: dict[str, Any]
    triage: dict[str, Any]
    summary: str
    budget: dict[str, Any]
    tailor_top_k: int
    writer_top_k: int
    coach_top_k: int
    intel_top_k: int
    tracker_top_k: int
    replans: int
    stage: str
    errors: list[str]


def new_state() -> HuntState:
    return HuntState(
        mode="D", is_demo=False, trigger="manual", prefs={}, json_resume=None,
        resume_bytes=None, resume_filename="", raw_jobs=[], first_party_jobs=[],
        jobs=[], scores={}, artifacts=[], reviews=[], company_briefs={},
        replans=0, stage="init", errors=[],
    )


@dataclass
class HuntControl:
    """Per-hunt pause/cancel switches, honoured between stages."""

    cancelled: bool = False
    paused: bool = False
    _resume: asyncio.Event = field(default_factory=asyncio.Event)

    def __post_init__(self) -> None:
        self._resume.set()

    def pause(self) -> None:
        self.paused = True
        self._resume.clear()

    def resume(self) -> None:
        self.paused = False
        self._resume.set()

    def cancel(self) -> None:
        self.cancelled = True
        self.resume()

    async def wait_if_paused(self, wait_seconds: float = 300.0) -> None:
        if self.paused:
            try:
                await asyncio.wait_for(self._resume.wait(), timeout=wait_seconds)
            except TimeoutError:
                self.cancelled = True


CONTROL: dict[int, HuntControl] = {}


def control_for(hunt_id: int) -> HuntControl:
    if hunt_id not in CONTROL:
        CONTROL[hunt_id] = HuntControl()
    return CONTROL[hunt_id]


def cleanup_control(hunt_id: int) -> None:
    CONTROL.pop(hunt_id, None)
