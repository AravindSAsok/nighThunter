"""Database engine, session helpers and migrations bootstrap."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from sqlalchemy import event
from sqlalchemy.engine import Engine
from sqlmodel import Session, SQLModel, create_engine

from .config import Settings, get_settings

_ENGINE: Engine | None = None
_ENGINE_URL: str | None = None


def _prepare_sqlite(url: str) -> str:
    if url.startswith("sqlite:///"):
        path = Path(url.replace("sqlite:///", "", 1))
        path.parent.mkdir(parents=True, exist_ok=True)
    return url


def build_engine(url: str, echo: bool = False) -> Engine:
    url = _prepare_sqlite(url)
    connect_args: dict[str, Any] = {}
    if url.startswith("sqlite"):
        connect_args = {"check_same_thread": False}
    engine = create_engine(url, echo=echo, connect_args=connect_args, pool_pre_ping=True)
    if url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_conn: Any, _rec: Any) -> None:
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA busy_timeout=5000")
            cursor.close()

    return engine


def get_engine(settings: Settings | None = None, *, fresh: bool = False) -> Engine:
    global _ENGINE, _ENGINE_URL
    settings = settings or get_settings()
    url = settings.resolved_database_url
    if fresh or _ENGINE is None or url != _ENGINE_URL:
        if _ENGINE is not None and url == _ENGINE_URL and fresh:
            _ENGINE.dispose()
        _ENGINE = build_engine(url)
        _ENGINE_URL = url
    return _ENGINE


def init_db(settings: Settings | None = None, *, drop: bool = False) -> Engine:
    """Create all tables. Alembic owns upgrades; this keeps a fresh clone runnable."""
    from . import models  # noqa: F401  (register mappers)

    engine = get_engine(settings)
    if drop:
        SQLModel.metadata.drop_all(engine)
    SQLModel.metadata.create_all(engine)
    return engine


@contextmanager
def session_scope(settings: Settings | None = None) -> Iterator[Session]:
    engine = get_engine(settings)
    # expire_on_commit=False keeps attributes readable after the scope closes.
    session = Session(engine, expire_on_commit=False)
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def sqlite_integrity(settings: Settings | None = None) -> str:
    settings = settings or get_settings()
    url = settings.resolved_database_url
    if not url.startswith("sqlite"):
        return "postgres"
    path = url.replace("sqlite:///", "", 1)
    try:
        conn = sqlite3.connect(path)
        result = conn.execute("PRAGMA integrity_check").fetchone()
        conn.close()
        return str(result[0]) if result else "unknown"
    except Exception as exc:  # pragma: no cover
        return f"error: {exc}"


def reset_engine() -> None:
    global _ENGINE, _ENGINE_URL
    if _ENGINE is not None:
        _ENGINE.dispose()
    _ENGINE = None
    _ENGINE_URL = None


def col(expression: object) -> Any:
    """Return a SQLModel column expression unchanged.

    SQLModel types class attributes as their *value* type, so ``Model.field.desc()``
    and ``Model.flag.is_(True)`` look wrong to mypy. Wrapping the attribute in this
    no-op keeps the runtime SQL identical and the type checker honest.
    """
    return expression
