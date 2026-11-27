"""Shared API dependencies: settings, database, optional bearer token."""

from __future__ import annotations

from typing import Any

from fastapi import Depends, Header, HTTPException

from ..core.config import Settings, get_settings
from ..core.models import DEFAULT_USER
from ..core.security import compare_token


def settings_dep() -> Settings:
    return get_settings()


def require_token(authorization: str = Header(default=""),
                  settings: Settings = Depends(settings_dep)) -> None:
    """Only enforced when an API token is configured (non-loopback binding)."""
    if not settings.api_token:
        return
    provided = authorization.replace("Bearer ", "").strip()
    if not compare_token(provided, settings.api_token):
        raise HTTPException(status_code=401, detail="invalid or missing API token")


def user_dep() -> str:
    return DEFAULT_USER


def pagination(limit: int = 50, offset: int = 0) -> tuple[int, int]:
    return max(1, min(limit, 500)), max(0, offset)


def as_dict(model: Any) -> dict[str, Any]:
    return {key: getattr(model, key) for key in model.__dict__ if not key.startswith("_")}
