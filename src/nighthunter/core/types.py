"""Shared lightweight types used across sources, pipeline and agents."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class RawJob:
    """Whatever a connector produced, before normalisation."""

    source: str
    title: str
    company: str = ""
    location: str = ""
    description: str = ""
    url: str = ""
    apply_url: str = ""
    external_id: str = ""
    posted_raw: str = ""
    posted_at: datetime | None = None
    employment_type: str = ""
    salary_raw: str = ""
    company_domain: str = ""
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class SourceQuery:
    roles: list[str] = field(default_factory=list)
    locations: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    remote_only: bool = False

    def primary_role(self) -> str:
        return self.roles[0] if self.roles else "software engineer"
