"""Tiny SQLite-backed TTL cache shared by HTTP connectors and the LLM layer."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

from .config import get_settings


class TTLCache:
    def __init__(self, path: Path | str | None = None, default_ttl: int = 3600) -> None:
        settings = get_settings()
        self.path = Path(path) if path else settings.cache_dir / "cache.db"
        self.default_ttl = default_ttl
        self._lock = threading.Lock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=10)
        conn.execute(
            "CREATE TABLE IF NOT EXISTS cache ("
            " key TEXT PRIMARY KEY, value TEXT NOT NULL, expires REAL NOT NULL,"
            " created REAL NOT NULL)"
        )
        return conn

    def _init(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM cache WHERE expires < ?", (time.time(),))

    @staticmethod
    def make_key(*parts: Any) -> str:
        raw = json.dumps(parts, sort_keys=True, default=str, ensure_ascii=False)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def get(self, key: str) -> Any | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT value, expires FROM cache WHERE key = ?", (key,)
            ).fetchone()
        if not row:
            return None
        value, expires = row
        if expires < time.time():
            self.delete(key)
            return None
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return None

    def set(self, key: str, value: Any, ttl: int | None = None) -> None:
        ttl = self.default_ttl if ttl is None else ttl
        payload = json.dumps(value, ensure_ascii=False, default=str)
        now = time.time()
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO cache (key, value, expires, created) VALUES (?,?,?,?)",
                (key, payload, now + ttl, now),
            )

    def delete(self, key: str) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM cache WHERE key = ?", (key,))

    def clear(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM cache")


_CACHE: TTLCache | None = None


def get_cache() -> TTLCache:
    global _CACHE
    if _CACHE is None:
        _CACHE = TTLCache()
    return _CACHE


def reset_cache() -> None:
    global _CACHE
    _CACHE = None
