"""Database entities (SQLModel). One local user, but every row keeps user_id."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Column, Text
from sqlalchemy.types import JSON
from sqlmodel import Field, SQLModel

DEFAULT_USER = "local"


def utcnow() -> datetime:
    """Timezone-aware UTC. SQLModel refuses naive datetimes, so always aware."""
    return datetime.now(UTC)


def _json_col() -> Any:
    return Column(JSON, nullable=True)


class TimestampMixin(SQLModel):
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class UserProfile(TimestampMixin, table=True):
    __tablename__ = "user_profiles"

    id: int | None = Field(default=None, primary_key=True)
    user_id: str = Field(default=DEFAULT_USER, index=True)
    mode: str = "D"  # A..D
    display_name: str = ""
    headline: str = ""
    summary: str = Field(default="", sa_column=Column(Text))
    location: str = ""
    email: str = ""
    github_username: str = ""
    portfolio_url: str = ""
    seniority: str = ""
    years_experience: float = 0.0
    domains: list[str] = Field(default_factory=list, sa_column=_json_col())
    skills: list[dict[str, Any]] = Field(default_factory=list, sa_column=_json_col())
    json_resume: dict[str, Any] = Field(default_factory=dict, sa_column=_json_col())
    enriched: dict[str, Any] = Field(default_factory=dict, sa_column=_json_col())
    preferences: dict[str, Any] = Field(default_factory=dict, sa_column=_json_col())
    inferred: dict[str, Any] = Field(default_factory=dict, sa_column=_json_col())
    weak_spots: list[str] = Field(default_factory=list, sa_column=_json_col())


class Resume(TimestampMixin, table=True):
    __tablename__ = "resumes"

    id: int | None = Field(default=None, primary_key=True)
    user_id: str = Field(default=DEFAULT_USER, index=True)
    version: int = 1
    label: str = "base"
    filename: str = ""
    format: str = "jsonresume"
    json_resume: dict[str, Any] = Field(default_factory=dict, sa_column=_json_col())
    raw_text: str = Field(default="", sa_column=Column(Text))
    file_path: str = ""
    is_base: bool = True


class Preference(TimestampMixin, table=True):
    __tablename__ = "preferences"

    id: int | None = Field(default=None, primary_key=True)
    user_id: str = Field(default=DEFAULT_USER, index=True)
    roles: list[str] = Field(default_factory=list, sa_column=_json_col())
    seniority: list[str] = Field(default_factory=list, sa_column=_json_col())
    must_have_skills: list[str] = Field(default_factory=list, sa_column=_json_col())
    nice_to_have_skills: list[str] = Field(default_factory=list, sa_column=_json_col())
    avoid_skills: list[str] = Field(default_factory=list, sa_column=_json_col())
    locations: list[str] = Field(default_factory=list, sa_column=_json_col())
    work_modes: list[str] = Field(default_factory=list, sa_column=_json_col())
    employment_types: list[str] = Field(default_factory=list, sa_column=_json_col())
    industries_include: list[str] = Field(default_factory=list, sa_column=_json_col())
    industries_exclude: list[str] = Field(default_factory=list, sa_column=_json_col())
    company_allow: list[str] = Field(default_factory=list, sa_column=_json_col())
    company_block: list[str] = Field(default_factory=list, sa_column=_json_col())
    salary_floor: float | None = None
    salary_target: float | None = None
    salary_currency: str = "INR"
    salary_period: str = "year"
    visa_required: bool = False
    relocation: bool = False
    notice_period_days: int = 30
    posted_within_days: int = 30
    deal_breakers: list[str] = Field(default_factory=list, sa_column=_json_col())
    weights: dict[str, float] = Field(default_factory=dict, sa_column=_json_col())


class Company(TimestampMixin, table=True):
    __tablename__ = "companies"

    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(index=True)
    canonical_name: str = Field(default="", index=True)
    domain: str = ""
    ats: str = ""
    ats_token: str = ""
    careers_url: str = ""
    github_org: str = ""
    size: str = ""
    stage: str = ""
    industry: str = ""
    hq: str = ""
    brief: str = Field(default="", sa_column=Column(Text))
    brief_sources: list[str] = Field(default_factory=list, sa_column=_json_col())
    risk_flags: list[str] = Field(default_factory=list, sa_column=_json_col())
    meta: dict[str, Any] = Field(default_factory=dict, sa_column=_json_col())


class Job(TimestampMixin, table=True):
    __tablename__ = "jobs"

    id: int | None = Field(default=None, primary_key=True)
    user_id: str = Field(default=DEFAULT_USER, index=True)
    source: str = Field(default="", index=True)
    external_id: str = Field(default="", index=True)
    dedupe_hash: str = Field(default="", index=True)
    title: str = ""
    company: str = Field(default="", index=True)
    company_domain: str = ""
    location: str = ""
    work_mode: str = ""  # remote | hybrid | onsite | unknown
    countries: list[str] = Field(default_factory=list, sa_column=_json_col())
    description: str = Field(default="", sa_column=Column(Text))
    url: str = Field(default="", sa_column=Column(Text))
    apply_url: str = Field(default="", sa_column=Column(Text))
    posted_at: datetime | None = None
    posted_raw: str = ""
    employment_type: str = ""
    seniority: str = ""
    skills: list[str] = Field(default_factory=list, sa_column=_json_col())
    salary_min: float | None = None
    salary_max: float | None = None
    salary_currency: str = ""
    salary_period: str = ""
    salary_is_estimated: bool = False
    trust_score: float = 100.0
    trust_flags: list[str] = Field(default_factory=list, sa_column=_json_col())
    ghost_score: float = 0.0
    ghost_flags: list[str] = Field(default_factory=list, sa_column=_json_col())
    is_repost: bool = False
    times_seen: int = 1
    first_seen_at: datetime = Field(default_factory=utcnow)
    last_seen_at: datetime = Field(default_factory=utcnow)
    closed_at: datetime | None = None
    is_demo: bool = False
    embedding: bytes | None = None
    raw: dict[str, Any] = Field(default_factory=dict, sa_column=_json_col())


class JobScore(TimestampMixin, table=True):
    __tablename__ = "job_scores"

    id: int | None = Field(default=None, primary_key=True)
    job_id: int = Field(index=True)
    hunt_id: int | None = Field(default=None, index=True)
    user_id: str = Field(default=DEFAULT_USER, index=True)
    score: float = 0.0
    confidence: float = 0.5
    bucket: str = "target"  # reach | target | safety
    breakdown: dict[str, float] = Field(default_factory=dict, sa_column=_json_col())
    why: list[str] = Field(default_factory=list, sa_column=_json_col())
    gaps: list[str] = Field(default_factory=list, sa_column=_json_col())
    how_to_close: list[str] = Field(default_factory=list, sa_column=_json_col())
    red_flags: list[str] = Field(default_factory=list, sa_column=_json_col())
    matched_skills: list[str] = Field(default_factory=list, sa_column=_json_col())
    missing_skills: list[str] = Field(default_factory=list, sa_column=_json_col())
    judge: dict[str, Any] = Field(default_factory=dict, sa_column=_json_col())


class Hunt(TimestampMixin, table=True):
    __tablename__ = "hunts"

    id: int | None = Field(default=None, primary_key=True)
    user_id: str = Field(default=DEFAULT_USER, index=True)
    mode: str = "D"
    status: str = "pending"  # pending | running | paused | done | failed | cancelled
    trigger: str = "manual"  # manual | scheduled | demo
    is_demo: bool = False
    plan: dict[str, Any] = Field(default_factory=dict, sa_column=_json_col())
    summary: str = Field(default="", sa_column=Column(Text))
    stats: dict[str, Any] = Field(default_factory=dict, sa_column=_json_col())
    replans: int = 0
    jobs_found: int = 0
    jobs_ranked: int = 0
    started_at: datetime | None = None
    finished_at: datetime | None = None
    error: str = ""


class AgentRun(TimestampMixin, table=True):
    __tablename__ = "agent_runs"

    id: int | None = Field(default=None, primary_key=True)
    hunt_id: int | None = Field(default=None, index=True)
    agent: str = Field(index=True)
    status: str = "running"
    input: dict[str, Any] = Field(default_factory=dict, sa_column=_json_col())
    output: dict[str, Any] = Field(default_factory=dict, sa_column=_json_col())
    tokens: int = 0
    llm_calls: int = 0
    error: str = ""
    started_at: datetime = Field(default_factory=utcnow)
    finished_at: datetime | None = None


class AgentEvent(SQLModel, table=True):
    __tablename__ = "agent_events"

    id: int | None = Field(default=None, primary_key=True)
    hunt_id: int | None = Field(default=None, index=True)
    agent_run_id: int | None = None
    agent: str = Field(default="system", index=True)
    kind: str = "log"  # started | reasoning | tool_call | result | error | log
    message: str = Field(default="", sa_column=Column(Text))
    data: dict[str, Any] = Field(default_factory=dict, sa_column=_json_col())
    created_at: datetime = Field(default_factory=utcnow, index=True)


class LLMCall(SQLModel, table=True):
    __tablename__ = "llm_calls"

    id: int | None = Field(default=None, primary_key=True)
    hunt_id: int | None = Field(default=None, index=True)
    agent: str = ""
    task: str = ""
    provider: str = ""
    model: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_ms: int = 0
    status: str = "ok"  # ok | error | cache_hit | budget_blocked
    cache_hit: bool = False
    error: str = ""
    created_at: datetime = Field(default_factory=utcnow, index=True)


class Application(TimestampMixin, table=True):
    __tablename__ = "applications"

    id: int | None = Field(default=None, primary_key=True)
    user_id: str = Field(default=DEFAULT_USER, index=True)
    job_id: int | None = Field(default=None, index=True)
    stage: str = "saved"  # saved|preparing|applied|screening|interview|offer|closed
    position: int = 0
    applied_at: datetime | None = None
    next_action_at: datetime | None = None
    notes: str = Field(default="", sa_column=Column(Text))
    outcome: str = ""


class Contact(TimestampMixin, table=True):
    __tablename__ = "contacts"

    id: int | None = Field(default=None, primary_key=True)
    company: str = ""
    name: str = ""
    role: str = ""
    email: str = ""
    linkedin: str = ""
    notes: str = Field(default="", sa_column=Column(Text))
    application_id: int | None = None


class Note(TimestampMixin, table=True):
    __tablename__ = "notes"

    id: int | None = Field(default=None, primary_key=True)
    job_id: int | None = Field(default=None, index=True)
    application_id: int | None = None
    body: str = Field(default="", sa_column=Column(Text))


class Artifact(TimestampMixin, table=True):
    __tablename__ = "artifacts"

    id: int | None = Field(default=None, primary_key=True)
    user_id: str = Field(default=DEFAULT_USER, index=True)
    job_id: int | None = Field(default=None, index=True)
    kind: str = "resume"  # resume | cover_letter | outreach | follow_up | prep | brief
    format: str = "md"
    title: str = ""
    body: str = Field(default="", sa_column=Column(Text))
    provenance: dict[str, Any] = Field(default_factory=dict, sa_column=_json_col())
    truth_check: dict[str, Any] = Field(default_factory=dict, sa_column=_json_col())
    keyword_coverage: float = 0.0
    critic: dict[str, Any] = Field(default_factory=dict, sa_column=_json_col())


class Feedback(SQLModel, table=True):
    __tablename__ = "feedback"

    id: int | None = Field(default=None, primary_key=True)
    user_id: str = Field(default=DEFAULT_USER, index=True)
    job_id: int | None = Field(default=None, index=True)
    action: str = "like"  # like | dislike | save | hide | applied | reason
    reason: str = ""
    payload: dict[str, Any] = Field(default_factory=dict, sa_column=_json_col())
    created_at: datetime = Field(default_factory=utcnow)


class SourceHealth(SQLModel, table=True):
    __tablename__ = "source_health"

    id: int | None = Field(default=None, primary_key=True)
    source: str = Field(index=True)
    status: str = "unknown"  # ok | degraded | down | unknown
    jobs_last_run: int = 0
    total_jobs: int = 0
    avg_latency_ms: int = 0
    last_error: str = ""
    last_checked_at: datetime | None = None


class Setting(SQLModel, table=True):
    __tablename__ = "settings"

    id: int | None = Field(default=None, primary_key=True)
    key: str = Field(index=True, unique=True)
    value: dict[str, Any] = Field(default_factory=dict, sa_column=_json_col())
    updated_at: datetime = Field(default_factory=utcnow)


class Notification(SQLModel, table=True):
    __tablename__ = "notifications"

    id: int | None = Field(default=None, primary_key=True)
    channel: str = "ui"
    title: str = ""
    body: str = Field(default="", sa_column=Column(Text))
    payload: dict[str, Any] = Field(default_factory=dict, sa_column=_json_col())
    sent: bool = False
    created_at: datetime = Field(default_factory=utcnow, index=True)


class Briefing(SQLModel, table=True):
    __tablename__ = "briefings"

    id: int | None = Field(default=None, primary_key=True)
    user_id: str = Field(default=DEFAULT_USER, index=True)
    hunt_id: int | None = Field(default=None, index=True)
    date: str = ""
    headline: str = ""
    top_jobs: list[dict[str, Any]] = Field(default_factory=list, sa_column=_json_col())
    expiring: list[dict[str, Any]] = Field(default_factory=list, sa_column=_json_col())
    followups: list[dict[str, Any]] = Field(default_factory=list, sa_column=_json_col())
    apply_plan: list[dict[str, Any]] = Field(default_factory=list, sa_column=_json_col())
    stats: dict[str, Any] = Field(default_factory=dict, sa_column=_json_col())
    created_at: datetime = Field(default_factory=utcnow)
