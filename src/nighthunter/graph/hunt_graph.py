"""HuntGraph: the Commander-supervised, checkpointed hunt pipeline.

Deviation from the brief (see docs/DECISIONS.md #D-003): the graph is a typed,
sequential stage machine with a SQLite checkpoint after every stage and explicit
pause/cancel interrupts, instead of a LangGraph dependency. Same observable
behaviour (shared state, fan-out scouts, bounded replans, resumable runs) without
a heavyweight dependency that cannot be verified offline.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..agents.base import AgentContext
from ..agents.registry import build_agents
from ..core.budgets import Budget
from ..core.config import Settings, get_settings
from ..core.db import init_db, session_scope
from ..core.logging import get_logger
from ..core.models import Hunt, Job, JobScore, utcnow
from ..pipeline.scoring import apply_learning_bias
from .persistence import (
    append_stage, finalize, save_artifacts, save_scores, upsert_jobs,
)
from .state import HuntState, cleanup_control, control_for, new_state

log = get_logger(__name__)

STAGES = [
    "commander", "profile", "learner", "strategist", "scouts", "company_discovery",
    "normalizer", "triage", "ranker", "researcher", "tailor", "writer", "critic",
    "tracker", "analyst", "copilot", "night_shift", "summary",
]


@dataclass
class HuntOptions:
    mode: str = "D"
    is_demo: bool = False
    trigger: str = "manual"
    prefs: dict[str, Any] = field(default_factory=dict)
    json_resume: dict[str, Any] | None = None
    resume_bytes: bytes | None = None
    resume_filename: str = ""
    tailor_top_k: int = 3
    writer_top_k: int = 2
    coach_top_k: int = 1
    intel_top_k: int = 5
    tracker_top_k: int = 5

    def public(self) -> dict[str, Any]:
        return {"mode": self.mode, "is_demo": self.is_demo, "trigger": self.trigger,
                "prefs": self.prefs, "tailor_top_k": self.tailor_top_k,
                "writer_top_k": self.writer_top_k, "has_resume": bool(
                    self.json_resume or self.resume_bytes)}


def create_hunt(settings: Settings, options: HuntOptions) -> int:
    with session_scope(settings) as session:
        hunt = Hunt(mode=options.mode, trigger=options.trigger, is_demo=options.is_demo,
                    status="pending", plan=options.public(), started_at=utcnow())
        session.add(hunt)
        session.flush()
        return int(hunt.id or 0)


def _persist_profile(settings: Settings, state: HuntState) -> None:
    """Store the richer profile so tailoring, exports and the UI can reuse it."""
    from ..core.models import Resume, UserProfile

    enriched = state.get("profile") or {}
    json_resume = state.get("json_resume") or {}
    if not enriched:
        return
    with session_scope(settings) as session:
        profile = session.query(UserProfile).first()
        if profile is None:
            session.add(UserProfile(mode=str(state.get("mode", "D")), json_resume=json_resume,
                                    enriched=enriched, preferences=state.get("prefs") or {}))
        else:
            profile.mode = str(state.get("mode", profile.mode))
            profile.enriched = enriched
            profile.preferences = state.get("prefs") or profile.preferences
            if json_resume:
                profile.json_resume = json_resume
        if json_resume and json_resume.get("work"):
            existing = session.query(Resume).filter(Resume.is_base.is_(True)).first()
            if existing is None:
                session.add(Resume(label="Base résumé", format="jsonresume",
                                   json_resume=json_resume, is_base=True))


def _load_persisted(settings: Settings, hunt_id: int) -> tuple[list[dict[str, Any]],
                                                              dict[str, dict[str, Any]]]:
    with session_scope(settings) as session:
        jobs = session.query(Job).filter(Job.closed_at.is_(None)).all()
        scores = session.query(JobScore).filter(JobScore.hunt_id == hunt_id).all()
        job_rows = [{"id": job.id, "dedupe_hash": job.dedupe_hash, "title": job.title,
                     "company": job.company, "location": job.location,
                     "work_mode": job.work_mode, "countries": job.countries or [],
                     "description": job.description, "skills": job.skills or [],
                     "url": job.url, "apply_url": job.apply_url, "source": job.source,
                     "seniority": job.seniority, "posted_at": job.posted_at,
                     "salary_min": job.salary_min, "salary_max": job.salary_max,
                     "salary_currency": job.salary_currency,
                     "salary_period": job.salary_period,
                     "trust_score": job.trust_score, "ghost_score": job.ghost_score,
                     "employment_type": job.employment_type}
                    for job in jobs]
    hashes = {job["id"]: job["dedupe_hash"] for job in job_rows}
    score_map: dict[str, dict[str, Any]] = {}
    for row in scores:
        key = str(hashes.get(row.job_id) or "")
        score_map[key] = {"score": row.score, "bucket": row.bucket, "why": row.why or [],
                          "gaps": row.gaps or [], "breakdown": row.breakdown or {},
                          "confidence": row.confidence, "red_flags": row.red_flags or [],
                          "how_to_close": row.how_to_close or []}
    for job in job_rows:
        score_map.setdefault(str(job["dedupe_hash"]), {})
    return job_rows, score_map


async def run_hunt(options: HuntOptions, settings: Settings | None = None,
                   hunt_id: int | None = None, resume_from: str | None = None) -> dict[str, Any]:
    settings = settings or get_settings()
    init_db(settings)
    hunt_id = hunt_id or create_hunt(settings, options)
    control = control_for(hunt_id)
    ctx = AgentContext(settings=settings, budget=Budget(
        llm_calls=settings.hunt.llm_budget_calls,
        http_requests=settings.hunt.http_budget_requests), hunt_id=hunt_id)
    agents = build_agents(ctx)
    state: HuntState = new_state()
    state.update({"hunt_id": hunt_id, "mode": options.mode, "is_demo": options.is_demo,
                  "trigger": options.trigger, "prefs": options.prefs,
                  "json_resume": options.json_resume, "resume_bytes": options.resume_bytes,
                  "resume_filename": options.resume_filename,
                  "tailor_top_k": options.tailor_top_k,  # type: ignore[typeddict-unknown-key]
                  "writer_top_k": options.writer_top_k,  # type: ignore[typeddict-unknown-key]
                  "coach_top_k": options.coach_top_k,  # type: ignore[typeddict-unknown-key]
                  "intel_top_k": options.intel_top_k,  # type: ignore[typeddict-unknown-key]
                  "tracker_top_k": options.tracker_top_k})  # type: ignore[typeddict-unknown-key]

    start_index = STAGES.index(resume_from) if resume_from in STAGES else 0
    if start_index > STAGES.index("normalizer"):
        jobs, scores = _load_persisted(settings, hunt_id)
        state["jobs"], state["scores"] = jobs, scores

    with session_scope(settings) as session:
        hunt = session.get(Hunt, hunt_id)
        if hunt is not None:
            hunt.status = "running"
            hunt.started_at = hunt.started_at or utcnow()
    ctx.emit("commander", "run_started",
             f"Hunt {'demo' if options.is_demo else 'live'} started in mode {options.mode}",
             {"hunt_id": hunt_id, "mode": options.mode})

    async def stage(name: str) -> bool:
        if name in STAGES and STAGES.index(name) < start_index:
            return True
        await control.wait_if_paused()
        if control.cancelled:
            finalize(settings, hunt_id, status="cancelled", summary="Cancelled by the user.",
                     stats={"stage": name}, error="cancelled")
            ctx.emit("commander", "done", "Hunt cancelled")
            cleanup_control(hunt_id)
            return False
        state["stage"] = name
        append_stage(settings, hunt_id, name)
        return True

    try:
        # 1. plan
        if await stage("commander"):
            result = await agents["commander"].run(dict(state))
            state.update({k: v for k, v in result.items() if v is not None})
        # 2. profile
        if await stage("profile"):
            result = await agents["profile"].run(dict(state))
            if result.get("profile"):
                state["profile"] = result["profile"]  # type: ignore[typeddict-unknown-key]
                state["mode"] = str(result.get("mode") or state.get("mode", "D"))
                if not state.get("json_resume"):
                    state["json_resume"] = (result["profile"].get("json_resume") or {})
                _persist_profile(settings, state)
        # 3. learner priors
        if await stage("learner"):
            result = await agents["learner"].run(dict(state))
            state["query_priors"] = result.get("query_priors", {})  # type: ignore[typeddict-unknown-key]
            state["bias"] = result.get("bias", {})  # type: ignore[typeddict-unknown-key]
        # 4. strategist
        if await stage("strategist"):
            result = await agents["strategist"].run(dict(state))
            state["query"] = result.get("query", {})
            state["search_queries"] = result.get("search_queries", [])
        # 5. scouts
        if await stage("scouts"):
            result = await agents["scouts"].run({**state, "query": state.get("query", {})})
            state["raw_jobs"] = result.get("raw_jobs", [])
            state["source_results"] = result.get("source_results", [])
        # 6. company discovery
        if await stage("company_discovery"):
            result = await agents["company_discovery"].run(dict(state))
            state["first_party_jobs"] = result.get("first_party_jobs", [])
            state["boards"] = result.get("boards", [])  # type: ignore[typeddict-unknown-key]
        # 7. normalize + dedupe + persist
        if await stage("normalizer"):
            result = await agents["normalizer"].run(dict(state))
            state["jobs"] = result.get("jobs", [])
            state["dedupe"] = result.get("dedupe", {})  # type: ignore[typeddict-unknown-key]
            stored, diff = upsert_jobs(settings, state["jobs"], is_demo=options.is_demo)
            state["jobs"] = stored
            state["diff"] = diff  # type: ignore[typeddict-unknown-key]
        # 8. triage
        if await stage("triage"):
            result = await agents["triage"].run(dict(state))
            state["jobs"] = result.get("jobs", [])
            state["triage"] = result.get("triage", {})  # type: ignore[typeddict-unknown-key]
        # 9. rank (with learning bias, then one bounded replan if coverage is poor)
        if await stage("ranker"):
            result = await agents["ranker"].run(dict(state))
            state["jobs"] = result.get("jobs", state["jobs"])
            state["scores"] = result.get("scores", {})
            state["shortlist"] = result.get("shortlist", [])
            bias = state.get("bias") or {}  # type: ignore[typeddict-item]
            if bias:
                for index, job in enumerate(state["jobs"]):
                    key = str(job.get("dedupe_hash") or index)
                    if key in state["scores"]:
                        merged = {**state["scores"][key], "title": job.get("title", "")}
                        state["scores"][key] = apply_learning_bias(merged, bias)
                order = {str(j.get("dedupe_hash") or i): i
                         for i, j in enumerate(state["jobs"])}
                state["jobs"].sort(key=lambda j: -float(
                    state["scores"].get(str(j.get("dedupe_hash") or ""), {}).get("score", 0)))
                _ = order
            replan, reason = agents["commander"].should_replan(dict(state))
            if replan and not options.is_demo and int(state.get("replans", 0)) < 2:
                state["replans"] = int(state.get("replans", 0)) + 1
                ctx.emit("commander", "reasoning", f"Replanning because {reason}")
                expanded = dict(state.get("query") or {})
                expanded["keywords"] = list(expanded.get("keywords", [])) + [
                    f"{role} hiring" for role in (expanded.get("roles") or [])[:2]]
                state["query"] = expanded
                replanned = await agents["scouts"].run({**state, "query": expanded})
                state["raw_jobs"] = list(state["raw_jobs"]) + list(
                    replanned.get("raw_jobs", []))
                normalized = await agents["normalizer"].run(dict(state))
                stored, diff = upsert_jobs(settings, normalized.get("jobs", []),
                                          is_demo=options.is_demo)
                state["jobs"] = stored
                triaged = await agents["triage"].run(dict(state))
                state["jobs"] = triaged.get("jobs", stored)
                reranked = await agents["ranker"].run(dict(state))
                state["jobs"] = reranked.get("jobs", state["jobs"])
                state["scores"] = reranked.get("scores", {})
            save_scores(settings, hunt_id, state["jobs"], state["scores"])
        # 10. company intel
        if await stage("researcher"):
            result = await agents["researcher"].run(dict(state))
            state["company_briefs"] = result.get("company_briefs", {})
        # 11-13. artifacts: tailor, write, review
        if await stage("tailor"):
            result = await agents["tailor"].run(dict(state))
            state["artifacts"] = result.get("artifacts", [])
        if await stage("writer"):
            result = await agents["writer"].run(dict(state))
            state["artifacts"] = list(state["artifacts"]) + list(result.get("artifacts", []))
        if await stage("critic"):
            result = await agents["critic"].run(dict(state))
            state["reviews"] = result.get("reviews", [])
            verdicts = {str(r.get("artifact")): r for r in state["reviews"]}
            kept = []
            for artifact in state["artifacts"]:
                verdict = verdicts.get(str(artifact.get("title"))) or {}
                artifact = {**artifact, "critic": verdict}
                if verdict and not verdict.get("approved", True):
                    artifact["body"] = (artifact.get("body") or "") + (
                        "\n\n[Reviewer note: " + str(verdict.get("feedback", ""))[:200] + "]")
                kept.append(artifact)
            state["artifacts"] = save_artifacts(settings, kept)
        # 14. tracker
        if await stage("tracker"):
            result = await agents["tracker"].run(dict(state))
            state["tracker"] = result.get("tracker", {})
            state["ics"] = result.get("ics", "")  # type: ignore[typeddict-unknown-key]
        # 15. analyst
        if await stage("analyst"):
            result = await agents["analyst"].run(dict(state))
            state["analysis"] = result.get("analysis", {})
            state["market"] = result.get("market", {})  # type: ignore[typeddict-unknown-key]
        # 16. copilot summary (also proves the chat agent is wired into the system)
        if await stage("copilot"):
            result = await agents["copilot"].run({
                "message": "Summarise the top matches and the single best next action.",
                "scores": state.get("scores", {}), "hunt_id": hunt_id})
            state["copilot"] = result  # type: ignore[typeddict-unknown-key]
        # 17. night shift / morning briefing
        if await stage("night_shift"):
            result = await agents["night_shift"].run(dict(state))
            state["briefing"] = result.get("briefing", {})
        # 18. commander summary
        if await stage("summary"):
            summary = await agents["commander"].summarize(dict(state))
            finalize(settings, hunt_id, status="done", summary=summary,
                     jobs_found=len(state.get("jobs") or []),
                     jobs_ranked=len(state.get("scores") or {}),
                     stats={"budget": ctx.budget.snapshot(),
                            "sources": state.get("source_results", []),
                            "triage": state.get("triage", {}),
                            "dedupe": state.get("dedupe", {}),
                            "diff": state.get("diff", {}),
                            "replans": state.get("replans", 0),
                            "mode": state.get("mode")})
            ctx.emit("commander", "done", summary, {"hunt_id": hunt_id})
            state["summary"] = summary  # type: ignore[typeddict-unknown-key]
    except Exception as exc:  # never leave a hunt running silently
        log.exception("hunt %s failed", hunt_id)
        finalize(settings, hunt_id, status="failed", error=str(exc),
                 stats={"stage": state.get("stage", "")})
        ctx.emit("commander", "error", f"Hunt failed: {exc}", {"hunt_id": hunt_id})
        state["errors"] = [*(state.get("errors") or []), str(exc)]
    finally:
        cleanup_control(hunt_id)
    state["budget"] = ctx.budget.snapshot()  # type: ignore[typeddict-unknown-key]
    state.pop("resume_bytes", None)
    return dict(state)


async def resume_hunt(hunt_id: int, settings: Settings | None = None) -> dict[str, Any]:
    settings = settings or get_settings()
    with session_scope(settings) as session:
        hunt = session.get(Hunt, hunt_id)
        if hunt is None:
            return {"error": "hunt not found"}
        plan = dict(hunt.plan or {})
        stage = str((hunt.stats or {}).get("stage", ""))
    options = HuntOptions(mode=str(plan.get("mode", "D")),
                          is_demo=bool(plan.get("is_demo")),
                          trigger="resume", prefs=plan.get("prefs") or {})
    resume_from = STAGES[STAGES.index(stage)] if stage in STAGES else "triage"
    return await run_hunt(options, settings, hunt_id=hunt_id, resume_from=resume_from)
