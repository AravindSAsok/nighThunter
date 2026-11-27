"""Typed inputs/outputs shared by agents (all schema-validated)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class HuntPlan(BaseModel):
    mode: str = "D"
    roles: list[str] = Field(default_factory=list)
    locations: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    queries: list[str] = Field(default_factory=list)
    max_jobs_per_source: int = 60
    llm_budget_calls: int = 120
    http_budget_requests: int = 400
    stop_rules: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class ScoreVerdict(BaseModel):
    score: int = 60
    confidence: float = 0.6
    must_have_coverage: float = 0.5
    gaps: list[str] = Field(default_factory=list)
    red_flags: list[str] = Field(default_factory=list)
    upside: list[str] = Field(default_factory=list)
    reasoning: str = ""


class CompanyBrief(BaseModel):
    summary: str = ""
    size: str = ""
    stage: str = ""
    industry: str = ""
    risk_flags: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    unknown: list[str] = Field(default_factory=list)


class TailorResult(BaseModel):
    summary: str = ""
    headline: str = ""
    highlighted_skills: list[str] = Field(default_factory=list)
    keywords_added: list[str] = Field(default_factory=list)


class CriticVerdict(BaseModel):
    approved: bool = True
    issues: list[str] = Field(default_factory=list)
    tone: str = "neutral"
    feedback: str = ""


class CopilotAnswer(BaseModel):
    answer: str = ""
    tool_calls: list[str] = Field(default_factory=list)
    needs_confirmation: bool = False


class AnalystReport(BaseModel):
    top_skills: list[str] = Field(default_factory=list)
    salary_bands: dict[str, str] = Field(default_factory=dict)
    hiring_companies: list[str] = Field(default_factory=list)
    trends: list[str] = Field(default_factory=list)
    skill_gaps: list[str] = Field(default_factory=list)
    learning_priorities: list[str] = Field(default_factory=list)


JsonDict = dict[str, Any]
