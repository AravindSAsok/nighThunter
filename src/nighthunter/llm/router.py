"""LLMRouter: task-based routing, failover, budgets, cache, call logging.

Agents never import a provider directly. Every call goes through here.
"""

from __future__ import annotations

import contextlib
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel

from ..core.budgets import Budget
from ..core.cache import get_cache
from ..core.config import Settings, get_settings, load_models_config
from ..core.logging import get_logger
from ..core.security import mask_secret
from .mock import mock_json, mock_text
from .providers import (
    ProviderError,
    ProviderResponse,
    call_cloudflare,
    call_google,
    call_ollama,
    call_openai_compatible,
)
from .rate_limit import LIMITER
from .structured import StructuredError, extract_json, repair_prompt, validate_payload

log = get_logger(__name__)

NO_KEY_HINT = (
    "No model key configured. Add a free key to .env (see docs/PROVIDERS.md) "
    "or keep NIGHTHUNTER_MOCK_LLM=1 for offline mode."
)


@dataclass
class LLMResult:
    text: str
    data: dict[str, Any] | None = None
    provider: str = "mock"
    model: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cached: bool = False
    degraded: bool = False
    error: str = ""

    @property
    def tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens


@dataclass
class RouterStats:
    calls: int = 0
    cache_hits: int = 0
    errors: int = 0
    by_provider: dict[str, int] = field(default_factory=dict)

    def snapshot(self) -> dict[str, Any]:
        return {
            "calls": self.calls, "cache_hits": self.cache_hits, "errors": self.errors,
            "by_provider": dict(self.by_provider),
        }


class LLMRouter:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.config = load_models_config()
        self.stats = RouterStats()
        self.recorder: Callable[[dict[str, Any]], None] | None = None

    # ------------------------------------------------------------- internals
    def candidates(self, task: str) -> list[tuple[str, str]]:
        tasks = self.config.get("tasks", {})
        chain = tasks.get(task) or tasks.get("fast", [])
        out = [(str(pair[0]), str(pair[1])) for pair in chain if len(pair) == 2]
        if self.settings.mock_llm:
            return [("mock", f"mock-{task}")]
        if self.settings.privacy_mode == "local-only":
            local = [c for c in out if c[0] in {"ollama", "local"}]
            return local or [("mock", f"mock-{task}")]
        available = []
        for provider, model in out:
            if provider == "mock":
                available.append((provider, model))
                continue
            if not self.settings.provider_key(provider):
                continue
            available.append((provider, model))
        if not available:
            log.warning("no provider keys found - using mock provider")
            return [("mock", f"mock-{task}")]
        if not any(p == "mock" for p, _ in available):
            available.append(("mock", f"mock-{task}"))
        return available

    def _limits(self, provider: str) -> dict[str, int]:
        providers = self.config.get("providers", {})
        raw = providers.get(provider) or {}
        return {k: int(v) for k, v in raw.items() if isinstance(v, (int, float))}

    async def _call_provider(
        self, provider: str, model: str, prompt: str, system: str | None, json_mode: bool
    ) -> ProviderResponse:
        if provider == "mock":
            return ProviderResponse(mock_text(model.replace("mock-", ""), prompt),
                                    len(prompt) // 4, 120, "mock", model)
        if provider == "google":
            return await call_google(model, prompt, api_key=self.settings.provider_key("google"),
                                     system=system, json_mode=json_mode)
        if provider == "ollama":
            return await call_ollama(model, prompt, base_url=self.settings.ollama_base_url,
                                     system=system, json_mode=json_mode)
        if provider == "cloudflare":
            return await call_cloudflare(
                model, prompt, api_key=self.settings.provider_key("cloudflare"),
                account_id=self.settings.cloudflare_account_id, system=system,
                json_mode=json_mode,
            )
        base_url = None
        if provider == "openai":
            base_url = self.settings.openai_base_url or None
        return await call_openai_compatible(
            provider, model, prompt, api_key=self.settings.provider_key(provider),
            system=system, json_mode=json_mode, base_url=base_url,
        )

    def _record(self, payload: dict[str, Any]) -> None:
        if callable(self.recorder):
            # never let telemetry break a call
            with contextlib.suppress(Exception):
                self.recorder(payload)

    # ----------------------------------------------------------------- public
    async def complete(
        self, task: str, prompt: str, *, system: str | None = None,
        agent: str = "system", hunt_id: int | None = None,
        budget: Budget | None = None, cache_ttl: int = 3600,
        use_cache: bool = True,
    ) -> LLMResult:
        chain = self.candidates(task)
        cache = get_cache() if use_cache else None
        cache_key = cache.make_key("llm", task, prompt, system, chain[0][0], chain[0][1]) if cache else ""
        if cache and cache_key:
            hit = cache.get(cache_key)
            if hit:
                self.stats.cache_hits += 1
                self._record({"task": task, "agent": agent, "provider": hit.get("provider", ""),
                              "model": hit.get("model", ""), "status": "cache_hit",
                              "cache_hit": True, "hunt_id": hunt_id})
                return LLMResult(text=hit.get("text", ""), data=hit.get("data"),
                                 provider=hit.get("provider", ""), model=hit.get("model", ""),
                                 cached=True)
        if budget is not None and not budget.allow_llm():
            return LLMResult(text="", provider="none", degraded=True,
                             error="LLM budget exhausted")
        errors: list[str] = []
        for provider, model in chain:
            limits = self._limits(provider)
            if provider not in {"mock"} and not LIMITER.can_call(provider, limits):
                errors.append(f"{provider}: rate limited / cooling down")
                continue
            started = time.perf_counter()
            try:
                response = await self._call_provider(provider, model, prompt, system, False)
            except ProviderError as exc:
                LIMITER.report_error(provider, exc.retry_after, limits)
                errors.append(f"{provider}/{model}: {exc}")
                self.stats.errors += 1
                self._record({"task": task, "agent": agent, "provider": provider,
                              "model": model, "status": "error", "error": str(exc)[:400],
                              "hunt_id": hunt_id})
                log.warning("provider %s failed: %s", provider, exc)
                continue
            except Exception as exc:  # network, DNS, malformed body
                LIMITER.report_error(provider, None, limits)
                errors.append(f"{provider}/{model}: {exc}")
                self.stats.errors += 1
                log.warning("provider %s crashed: %s", provider, exc)
                continue
            elapsed_ms = int((time.perf_counter() - started) * 1000)
            LIMITER.record(provider, response.prompt_tokens + response.completion_tokens, limits)
            LIMITER.report_success(provider, limits)
            self.stats.calls += 1
            self.stats.by_provider[provider] = self.stats.by_provider.get(provider, 0) + 1
            if budget is not None:
                budget.spend_llm(response.prompt_tokens + response.completion_tokens)
            if cache and cache_key:
                cache.set(cache_key, {"text": response.text, "provider": provider,
                                      "model": model}, ttl=cache_ttl)
            self._record({"task": task, "agent": agent, "provider": provider, "model": model,
                          "prompt_tokens": response.prompt_tokens,
                          "completion_tokens": response.completion_tokens,
                          "latency_ms": elapsed_ms, "status": "ok", "hunt_id": hunt_id})
            return LLMResult(text=response.text, provider=provider, model=model,
                             prompt_tokens=response.prompt_tokens,
                             completion_tokens=response.completion_tokens)
        message = "; ".join(errors) or NO_KEY_HINT
        return LLMResult(text="", provider="none", degraded=True, error=message)

    async def complete_json(
        self, task: str, prompt: str, schema: type[BaseModel], *, system: str | None = None,
        agent: str = "system", hunt_id: int | None = None, budget: Budget | None = None,
        use_cache: bool = True, retries: int = 1,
    ) -> LLMResult:
        """Return an LLMResult whose `.data` validates against `schema`."""
        current_prompt = prompt
        last_error = ""
        for attempt in range(retries + 1):
            result = await self.complete(
                task, current_prompt, system=system, agent=agent, hunt_id=hunt_id,
                budget=budget, use_cache=use_cache and attempt == 0,
            )
            if result.degraded and not result.text:
                if attempt == 0 and "budget" not in result.error.lower():
                    # deterministic mock keeps every agent working offline
                    payload = mock_json(schema, prompt)
                    result.data = payload
                    result.provider = "mock"
                    result.model = f"mock-{task}"
                    result.degraded = True
                    return result
                result.error = result.error or last_error
                return result
            try:
                payload = extract_json(result.text)
                model_obj = validate_payload(schema, payload)
                result.data = model_obj.model_dump()
                return result
            except StructuredError as exc:
                last_error = f"{exc} {exc.errors}"
                current_prompt = prompt + "\n\n" + repair_prompt(schema, exc.raw or result.text,
                                                                 exc.errors)
                continue
        fallback = mock_json(schema, prompt)
        return LLMResult(text="", data=fallback, provider="mock", model=f"mock-{task}",
                         degraded=True, error=f"structured output failed: {last_error[:300]}")

    async def text(
        self, task: str, prompt: str, *, system: str | None = None, agent: str = "system",
        hunt_id: int | None = None, budget: Budget | None = None,
    ) -> LLMResult:
        result = await self.complete(task, prompt, system=system, agent=agent, hunt_id=hunt_id,
                                     budget=budget)
        if not result.text:
            result.text = mock_text(task, prompt)
            result.provider = result.provider or "mock"
        return result

    def describe(self) -> dict[str, Any]:
        return {
            "mode": "mock" if self.settings.mock_llm else "live",
            "privacy_mode": self.settings.privacy_mode,
            "tasks": {task: [f"{p}:{m}" for p, m in self.candidates(task)]
                      for task in (self.config.get("tasks") or {})},
            "configured_providers": {
                p: mask_secret(self.settings.provider_key(p))
                for p in ("google", "groq", "openrouter", "cerebras", "mistral", "github",
                          "cloudflare", "nvidia", "sambanova", "huggingface", "cohere", "ollama")
                if self.settings.provider_key(p)
            },
            "stats": self.stats.snapshot(),
        }


_ROUTER: LLMRouter | None = None


def get_router() -> LLMRouter:
    global _ROUTER
    if _ROUTER is None:
        _ROUTER = LLMRouter()
    return _ROUTER


def reset_router() -> None:
    global _ROUTER
    _ROUTER = None
