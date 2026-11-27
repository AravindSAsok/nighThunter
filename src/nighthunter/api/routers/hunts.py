"""Hunt endpoints, SSE event stream and Morning Briefings."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlmodel import select

from ...agents.base import AgentContext
from ...agents.copilot import CopilotAgent
from ...core.config import Settings
from ...core.db import col, session_scope
from ...core.events import BUS
from ...core.models import AgentEvent, Briefing, Hunt, utcnow
from ...graph.hunt_graph import HuntOptions, create_hunt, resume_hunt, run_hunt
from ...graph.state import control_for
from ..deps import require_token, settings_dep

router = APIRouter(prefix="/api/v1", tags=["hunts"], dependencies=[Depends(require_token)])
RUNNING: dict[int, asyncio.Task[Any]] = {}


class HuntRequest(BaseModel):
    mode: str = Field(default="D", pattern="^[ABCD]$")
    is_demo: bool = False
    prefs: dict[str, Any] = Field(default_factory=dict)
    json_resume: dict[str, Any] | None = None
    tailor_top_k: int = 3
    writer_top_k: int = 2


class HuntResponse(BaseModel):
    hunt_id: int
    status: str
    options: dict[str, Any]


async def _run(hunt_id: int, options: HuntOptions, settings: Settings) -> None:
    try:
        await run_hunt(options, settings, hunt_id=hunt_id)
    finally:
        RUNNING.pop(hunt_id, None)


@router.post("/hunts", response_model=HuntResponse)
async def start_hunt(payload: HuntRequest,
                     settings: Settings = Depends(settings_dep)) -> HuntResponse:
    options = HuntOptions(mode=payload.mode, is_demo=payload.is_demo,
                          prefs=payload.prefs, json_resume=payload.json_resume,
                          tailor_top_k=payload.tailor_top_k,
                          writer_top_k=payload.writer_top_k)
    hunt_id = create_hunt(settings, options)
    RUNNING[hunt_id] = asyncio.create_task(_run(hunt_id, options, settings))
    return HuntResponse(hunt_id=hunt_id, status="running", options=options.public())


def _load_demo_resume() -> dict[str, Any] | None:
    """Read the bundled fictional résumé (off the event loop)."""
    from pathlib import Path

    resume_path = Path(__file__).resolve().parents[4] / "data" / "demo" / "resume.json"
    if not resume_path.exists():
        return None
    return json.loads(resume_path.read_text(encoding="utf-8"))


@router.post("/hunts/demo", response_model=HuntResponse)
async def start_demo(settings: Settings = Depends(settings_dep)) -> HuntResponse:
    """Demo mode: bundled synthetic jobs and a fictional résumé, no network, no keys."""
    resume = await asyncio.to_thread(_load_demo_resume)
    options = HuntOptions(
        mode="A", is_demo=True, trigger="demo",
        prefs={"roles": ["Senior AI Engineer"], "locations": ["Remote - India"],
               "seniority": ["senior"], "must_have_skills": ["Python", "LLM"],
               "salary_floor": 2000000, "salary_currency": "INR", "salary_period": "year",
               "work_modes": ["remote", "hybrid"], "posted_within_days": 30},
        json_resume=resume)
    hunt_id = create_hunt(settings, options)
    RUNNING[hunt_id] = asyncio.create_task(_run(hunt_id, options, settings))
    return HuntResponse(hunt_id=hunt_id, status="running", options=options.public())


@router.get("/hunts")
async def list_hunts(limit: int = 20, settings: Settings = Depends(settings_dep)) -> list[dict]:
    with session_scope(settings) as session:
        rows = session.exec(select(Hunt).order_by(col(Hunt.id).desc()).limit(limit)).all()
        return [{"id": h.id, "mode": h.mode, "status": h.status, "trigger": h.trigger,
                 "is_demo": h.is_demo, "summary": h.summary, "jobs_found": h.jobs_found,
                 "jobs_ranked": h.jobs_ranked,
                 "started_at": h.started_at.isoformat() if h.started_at else "",
                 "finished_at": h.finished_at.isoformat() if h.finished_at else "",
                 "stats": h.stats} for h in rows]


@router.get("/hunts/{hunt_id}")
async def get_hunt(hunt_id: int, settings: Settings = Depends(settings_dep)) -> dict:
    with session_scope(settings) as session:
        hunt = session.get(Hunt, hunt_id)
        if hunt is None:
            raise HTTPException(404, "hunt not found")
        return {"id": hunt.id, "mode": hunt.mode, "status": hunt.status, "summary": hunt.summary,
                "plan": hunt.plan, "stats": hunt.stats, "error": hunt.error,
                "jobs_found": hunt.jobs_found, "jobs_ranked": hunt.jobs_ranked,
                "started_at": hunt.started_at.isoformat() if hunt.started_at else "",
                "finished_at": hunt.finished_at.isoformat() if hunt.finished_at else ""}


@router.post("/hunts/{hunt_id}/pause")
async def pause_hunt(hunt_id: int) -> dict:
    control_for(hunt_id).pause()
    return {"hunt_id": hunt_id, "paused": True}


@router.post("/hunts/{hunt_id}/resume")
async def resume(hunt_id: int, settings: Settings = Depends(settings_dep)) -> dict:
    control = control_for(hunt_id)
    if control.paused:
        control.resume()
        return {"hunt_id": hunt_id, "paused": False}
    state = await resume_hunt(hunt_id, settings)
    return {"hunt_id": hunt_id, "resumed_from": state.get("stage", ""),
            "summary": state.get("summary", "")}


@router.post("/hunts/{hunt_id}/cancel")
async def cancel(hunt_id: int) -> dict:
    control_for(hunt_id).cancel()
    task = RUNNING.get(hunt_id)
    if task is not None:
        task.cancel()
    return {"hunt_id": hunt_id, "cancelled": True}


@router.get("/hunts/{hunt_id}/events")
async def hunt_events(hunt_id: int, settings: Settings = Depends(settings_dep)) -> list[dict]:
    with session_scope(settings) as session:
        rows = session.exec(select(AgentEvent).where(AgentEvent.hunt_id == hunt_id)
                            .order_by(col(AgentEvent.id).asc()).limit(2000)).all()
        return [{"id": e.id, "agent": e.agent, "kind": e.kind, "message": e.message,
                 "data": e.data, "at": e.created_at.isoformat()} for e in rows]


@router.get("/events")
async def event_stream(since: int = 0) -> StreamingResponse:
    """Server-Sent Events feed for the Agent Console."""
    queue = BUS.subscribe()

    async def generator():
        try:
            for event in BUS.history(since=since):
                yield f"data: {json.dumps(event.to_dict(), default=str)}\n\n"
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15.0)
                except TimeoutError:
                    yield ": keep-alive\n\n"
                    continue
                yield f"data: {json.dumps(event.to_dict(), default=str)}\n\n"
        finally:
            BUS.unsubscribe(queue)

    return StreamingResponse(generator(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/briefings/latest")
async def latest_briefing(settings: Settings = Depends(settings_dep)) -> dict:
    with session_scope(settings) as session:
        row = session.exec(select(Briefing).order_by(col(Briefing.id).desc()).limit(1)).first()
        if row is None:
            return {"headline": "", "top_jobs": [], "apply_plan": [], "expiring": [],
                    "followups": [], "date": ""}
        return {"id": row.id, "date": row.date, "headline": row.headline,
                "top_jobs": row.top_jobs, "apply_plan": row.apply_plan,
                "expiring": row.expiring, "followups": row.followups, "stats": row.stats}


class ChatRequest(BaseModel):
    message: str
    job_id: int | None = None


@router.post("/copilot")
async def copilot(payload: ChatRequest,
                  settings: Settings = Depends(settings_dep)) -> dict:
    agent = CopilotAgent(AgentContext(settings=settings))
    result = await agent.respond(payload.message, {})
    with session_scope(settings) as session:
        session.add(AgentEvent(agent="copilot", kind="tool_call",
                               message=f"chat: {payload.message[:200]}",
                               data={"tool_calls": result["tool_calls"]},
                               created_at=utcnow()))
    return result
