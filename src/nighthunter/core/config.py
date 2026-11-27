"""Typed, layered configuration.

Precedence: environment / .env  >  nighthunter.yaml  >  built-in defaults.
Everything is optional; with no keys at all the app runs in no-key live mode.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]

PrivacyMode = Literal["strict", "balanced", "local-only"]


class Weights(BaseModel):
    """Score weights; they always sum to 100 after normalisation."""

    skills: float = 35
    role: float = 20
    location: float = 15
    domain: float = 10
    compensation: float = 10
    company: float = 5
    freshness: float = 5

    def as_dict(self) -> dict[str, float]:
        return self.model_dump()

    def normalized(self) -> dict[str, float]:
        data = self.model_dump()
        total = sum(data.values()) or 1.0
        return {k: v * 100.0 / total for k, v in data.items()}


class HuntSettings(BaseModel):
    sources: list[str] = Field(
        default_factory=lambda: [
            "greenhouse", "lever", "ashby", "remotive", "remoteok",
            "arbeitnow", "jobicy", "hn",
        ]
    )
    queries_per_source: int = 2
    max_jobs_per_source: int = 60
    llm_budget_calls: int = 120
    http_budget_requests: int = 400
    schedule_cron: str = "0 2 * * *"


class Settings(BaseSettings):
    """Process-wide settings. All fields optional."""

    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"), env_file_encoding="utf-8",
        extra="ignore", case_sensitive=False,
    )

    # server
    host: str = "127.0.0.1"
    port: int = 8765
    api_token: str = ""

    # storage
    database_url: str = ""
    var_dir: str = ""
    timezone: str = "Asia/Kolkata"

    # behaviour
    privacy_mode: PrivacyMode = "balanced"
    mock_llm: bool = True
    log_json: bool = False
    log_level: str = "INFO"

    # free-tier provider keys
    google_api_key: str = ""
    groq_api_key: str = ""
    openrouter_api_key: str = ""
    cerebras_api_key: str = ""
    mistral_api_key: str = ""
    github_token: str = ""
    cloudflare_api_token: str = ""
    cloudflare_account_id: str = ""
    nvidia_api_key: str = ""
    sambanova_api_key: str = ""
    huggingface_api_key: str = ""
    cohere_api_key: str = ""
    ollama_base_url: str = "http://127.0.0.1:11434"
    openai_api_key: str = ""
    openai_base_url: str = ""

    # job sources
    adzuna_app_id: str = ""
    adzuna_app_key: str = ""
    jooble_api_key: str = ""
    careerjet_affid: str = ""

    # research
    tavily_api_key: str = ""
    serper_api_key: str = ""
    brave_api_key: str = ""

    # notifications
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    discord_webhook_url: str = ""
    ntfy_topic: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_to: str = ""

    # yaml-derived
    weights: Weights = Field(default_factory=Weights)
    hunt: HuntSettings = Field(default_factory=HuntSettings)
    source_toggles: dict[str, Any] = Field(default_factory=dict)
    notify_toggles: dict[str, bool] = Field(default_factory=dict)

    # ------------------------------------------------------------------ paths
    @property
    def var_path(self) -> Path:
        if self.var_dir:
            return Path(self.var_dir).expanduser().resolve()
        env = os.environ.get("NIGHTHUNTER_VAR_DIR")
        if env:
            return Path(env).expanduser().resolve()
        return REPO_ROOT / "var"

    @property
    def db_path(self) -> Path:
        return self.var_path / "nighthunter.db"

    @property
    def resolved_database_url(self) -> str:
        if self.database_url:
            return self.database_url
        return f"sqlite:///{self.db_path.as_posix()}"

    @property
    def uploads_dir(self) -> Path:
        return self.var_path / "uploads"

    @property
    def cache_dir(self) -> Path:
        return self.var_path / "cache"

    @property
    def logs_dir(self) -> Path:
        return self.var_path / "logs"

    @property
    def web_dist(self) -> Path:
        return REPO_ROOT / "web" / "dist"

    @property
    def is_local_only(self) -> bool:
        return self.privacy_mode == "local-only" or self.mock_llm

    def ensure_dirs(self) -> None:
        for path in (self.var_path, self.uploads_dir, self.cache_dir, self.logs_dir):
            path.mkdir(parents=True, exist_ok=True)

    def provider_key(self, provider: str) -> str:
        """Next key for a provider, rotating through a comma-separated pool."""
        mapping = {
            "google": self.google_api_key, "groq": self.groq_api_key,
            "openrouter": self.openrouter_api_key, "cerebras": self.cerebras_api_key,
            "mistral": self.mistral_api_key, "github": self.github_token,
            "cloudflare": self.cloudflare_api_token, "nvidia": self.nvidia_api_key,
            "sambanova": self.sambanova_api_key, "huggingface": self.huggingface_api_key,
            "cohere": self.cohere_api_key, "openai": self.openai_api_key,
            "ollama": self.ollama_base_url, "mock": "mock", "local": "local",
        }
        raw = mapping.get(provider, "")
        keys = [key.strip() for key in raw.split(",") if key.strip()]
        if not keys:
            return ""
        if len(keys) == 1:
            return keys[0]
        turn = _KEY_TURNS.get(provider, 0)
        _KEY_TURNS[provider] = turn + 1
        return keys[turn % len(keys)]

    def source_enabled(self, source_id: str) -> bool:
        return bool(self.source_toggles.get(source_id, True))


_KEY_TURNS: dict[str, int] = {}


def _load_yaml() -> dict[str, Any]:
    cfg_path = Path(os.environ.get("NIGHTHUNTER_CONFIG", REPO_ROOT / "nighthunter.yaml"))
    if not cfg_path.exists():
        cfg_path = Path(os.environ.get("NIGHTHUNTER_CONFIG", REPO_ROOT / "nighthunter.example.yaml"))
    if not cfg_path.exists():
        return {}
    try:
        data = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
    except Exception:  # pragma: no cover - defensive, bad yaml must not brick the app
        return {}
    return data if isinstance(data, dict) else {}


def build_settings() -> Settings:
    raw = _load_yaml()
    payload: dict[str, Any] = {}
    for key in ("privacy_mode", "timezone", "host", "port", "mock_llm", "database_url"):
        if key in raw:
            payload[key] = raw[key]
    if "weights" in raw and isinstance(raw["weights"], dict):
        payload["weights"] = Weights(**raw["weights"])
    if "hunt" in raw and isinstance(raw["hunt"], dict):
        payload["hunt"] = HuntSettings(**raw["hunt"])
    if isinstance(raw.get("sources"), dict):
        payload["source_toggles"] = {
            str(k): bool((v or {}).get("enabled", True)) for k, v in raw["sources"].items()
        }
    if isinstance(raw.get("notifications"), dict):
        payload["notify_toggles"] = {
            str(k): bool((v or {}).get("enabled", False))
            for k, v in raw["notifications"].items()
        }
    # Documented precedence: environment / .env  >  nighthunter.yaml  >  defaults.
    # Anything already present in the environment wins over the YAML file.
    merged = {key: value for key, value in payload.items() if key.upper() not in os.environ}
    settings = Settings(**merged)
    settings.ensure_dirs()
    return settings


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return build_settings()


def reset_settings_cache() -> None:
    get_settings.cache_clear()


def models_config_path() -> Path:
    return REPO_ROOT / "config" / "models.yaml"


def load_models_config() -> dict[str, Any]:
    path = models_config_path()
    if not path.exists():
        return {"tasks": {}, "providers": {}}
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}
