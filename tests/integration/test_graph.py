"""End-to-end HuntGraph: a full demo hunt, checkpoints, replans and controls."""

from __future__ import annotations

import asyncio

import pytest
from sqlmodel import select

from nighthunter.core.db import session_scope
from nighthunter.core.models import AgentRun, Artifact, Hunt, Job, JobScore
from nighthunter.graph.hunt_graph import STAGES, HuntOptions, resume_hunt, run_hunt
from nighthunter.graph.state import HuntControl

DEMO_PREFS = {"roles": ["Senior AI Engineer"], "locations": ["Remote - India"],
              "must_have_skills": ["Python", "LLM"], "salary_floor": 2000000,
              "salary_currency": "INR", "salary_period": "year"}


async def _demo_hunt(settings, demo_resume, prefs, mode: str = "A") -> dict:
    return await run_hunt(HuntOptions(mode=mode, is_demo=True, prefs=prefs or DEMO_PREFS,
                                      json_resume=demo_resume), settings)


@pytest.mark.asyncio
async def test_demo_hunt_runs_the_whole_graph(settings, demo_resume, prefs) -> None:
    result = await _demo_hunt(settings, demo_resume, prefs)
    assert result["stage"] == "summary"
    assert result["summary"]
    assert len(result["jobs"]) >= 10
    assert len(result["scores"]) == len(result["jobs"])
    assert result["artifacts"], "tailor must produce at least one artifact"
    assert result["briefing"]["headline"]
    assert result["analysis"] and result["market"]
    assert result["interview_prep"], "coach must prepare the top match"
    assert not result["errors"] or all("error" not in str(e) for e in result["errors"])

    with session_scope(settings) as session:
        hunt = session.get(Hunt, result["hunt_id"])
        assert hunt is not None and hunt.status == "done"
        assert hunt.stats["stage"] == "summary"
        jobs = session.exec(select(Job)).all()
        scores = session.exec(select(JobScore)).all()
        artifacts = session.exec(select(Artifact)).all()
        runs = session.exec(select(AgentRun)).all()
    assert len(jobs) >= 10
    assert len(scores) == len(jobs)
    assert len(artifacts) >= 3
    invoked = {run.agent for run in runs}
    assert invoked >= {"commander", "profile", "strategist", "scouts", "normalizer",
                       "triage", "ranker", "researcher", "tailor", "writer", "critic",
                       "coach", "tracker", "analyst", "copilot", "night_shift", "learner",
                       "company_discovery"}
    assert len(invoked) == 18, f"all 18 agents must run, missing: {18 - len(invoked)}"


@pytest.mark.asyncio
async def test_second_hunt_diffs_against_seen_jobs(settings, demo_resume, prefs) -> None:
    await _demo_hunt(settings, demo_resume, prefs)
    second = await _demo_hunt(settings, demo_resume, prefs)
    assert second["diff"]["seen"] == len(second["jobs"])
    assert second["diff"]["new"] == 0


@pytest.mark.asyncio
async def test_ranked_jobs_have_explanations(settings, demo_resume, prefs) -> None:
    result = await _demo_hunt(settings, demo_resume, prefs)
    top = max(result["scores"].values(), key=lambda score: score["score"])
    assert top["why"] and top["breakdown"]
    assert 0 <= top["score"] <= 100
    assert top["bucket"] in {"reach", "target", "safety"}
    assert len(result["shortlist"]) <= len(result["jobs"])


@pytest.mark.asyncio
async def test_preferences_only_mode_c(settings) -> None:
    result = await run_hunt(HuntOptions(mode="C", is_demo=True, prefs=DEMO_PREFS), settings)
    assert result["profile"]["mode"] in {"C", "D"}
    assert result["jobs"]


@pytest.mark.asyncio
async def test_discovery_mode_d(settings) -> None:
    result = await run_hunt(HuntOptions(mode="D", is_demo=True), settings)
    assert result["jobs"]
    assert result["profile"]


@pytest.mark.asyncio
async def test_resume_is_checkpointed_and_resumable(settings, demo_resume, prefs) -> None:
    run = await _demo_hunt(settings, demo_resume, prefs)
    resumed = await resume_hunt(run["hunt_id"], settings)
    assert resumed["stage"] == "summary"
    assert resumed["hunt_id"] == run["hunt_id"]


def test_stage_list_covers_every_agent() -> None:
    assert STAGES[0] == "commander" and STAGES[-1] == "summary"
    for agent in ("coach", "tracker", "analyst", "night_shift"):
        assert agent in STAGES


@pytest.mark.asyncio
async def test_pause_and_cancel_control() -> None:
    control = HuntControl()
    control.pause()
    waiter = asyncio.create_task(control.wait_if_paused(wait_seconds=5))
    await asyncio.sleep(0.01)
    assert not waiter.done()
    control.resume()
    await asyncio.wait_for(waiter, timeout=2)
    control.cancel()
    assert control.cancelled and not control.paused


@pytest.mark.asyncio
async def test_resume_unknown_hunt_is_safe(settings) -> None:
    assert "error" in await resume_hunt(999_999, settings)
