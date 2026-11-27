"""LLM layer: routing, mock mode, cache, budgets, failover, structured output, embeddings."""

from __future__ import annotations

import numpy as np
import pytest
from pydantic import BaseModel

from nighthunter.core.budgets import Budget
from nighthunter.llm.embeddings import HashEmbedder, cosine, get_embedder
from nighthunter.llm.mock import mock_json, mock_text
from nighthunter.llm.providers import ProviderError, ProviderResponse
from nighthunter.llm.rate_limit import LIMITER, RateLimiter
from nighthunter.llm.router import LLMRouter
from nighthunter.llm.structured import (
    StructuredError,
    extract_json,
    repair_prompt,
    validate_payload,
)


class Verdict(BaseModel):
    score: int
    verdict: str = "target"


@pytest.fixture()
def router(settings) -> LLMRouter:
    return LLMRouter(settings)


@pytest.mark.asyncio
async def test_mock_mode_is_deterministic(router) -> None:
    first = await router.complete("fast", "Classify this job")
    second = await router.complete("fast", "Classify this job", use_cache=False)
    assert first.provider == "mock"
    assert first.text and first.text == second.text


@pytest.mark.asyncio
async def test_cache_returns_hit(router) -> None:
    prompt = "cache-me: write a short note about Aurora Labs"
    await router.complete("smart", prompt)
    result = await router.complete("smart", prompt)
    assert result.cached is True


@pytest.mark.asyncio
async def test_budget_exhaustion_degrades_gracefully(router) -> None:
    result = await router.complete("fast", "hello", budget=Budget(llm_calls=0))
    assert result.degraded and "budget" in result.error.lower()


@pytest.mark.asyncio
async def test_structured_output_validates(router) -> None:
    result = await router.complete_json("judge", "score this job", Verdict)
    assert result.data is not None
    assert Verdict(**result.data).score >= 0


@pytest.mark.asyncio
async def test_text_falls_back_to_mock(router) -> None:
    result = await router.text("cover_letter", "Write a cover letter")
    assert result.text


@pytest.mark.asyncio
async def test_recorder_sees_every_call(router) -> None:
    seen: list[dict] = []
    router.recorder = seen.append
    await router.complete("fast", "record me", agent="tester", hunt_id=7, use_cache=False)
    assert seen and seen[-1]["agent"] == "tester"
    assert seen[-1]["status"] in {"ok", "cache_hit"}


@pytest.mark.asyncio
async def test_failover_moves_to_next_provider(settings, monkeypatch) -> None:
    settings.mock_llm = False
    settings.google_api_key = "test-google"
    settings.groq_api_key = "test-groq"
    calls: list[str] = []

    async def boom(*args, **kwargs):
        calls.append("google")
        raise ProviderError("429 quota", status=429, retry_after=5)

    async def good(provider, model, prompt, **kwargs):
        calls.append(provider)
        return ProviderResponse("fallback answer", 10, 5, provider, model)

    monkeypatch.setattr("nighthunter.llm.router.call_google", boom)
    monkeypatch.setattr("nighthunter.llm.router.call_openai_compatible", good)
    result = await LLMRouter(settings).complete("fast", "hello", use_cache=False)
    assert result.provider == "groq"
    assert result.text == "fallback answer"
    assert calls[:2] == ["google", "groq"]


@pytest.mark.asyncio
async def test_all_providers_failing_returns_degraded(settings, monkeypatch) -> None:
    settings.mock_llm = False
    settings.google_api_key = "k"
    settings.groq_api_key = "k"

    async def boom(*args, **kwargs):
        raise ProviderError("connection reset")

    monkeypatch.setattr("nighthunter.llm.router.call_google", boom)
    monkeypatch.setattr("nighthunter.llm.router.call_openai_compatible", boom)
    router = LLMRouter(settings)
    result = await router.complete("fast", "hello", use_cache=False)
    # Every remote provider failed: the deterministic mock keeps the hunt alive.
    assert result.provider == "mock" and result.text
    assert router.stats.errors >= 2


def test_local_only_privacy_filters_remote_providers(settings) -> None:
    settings.mock_llm = False
    settings.privacy_mode = "local-only"
    settings.google_api_key = "k"
    chain = LLMRouter(settings).candidates("smart")
    assert all(provider in {"ollama", "local", "mock"} for provider, _ in chain)


def test_candidates_include_mock_last(settings) -> None:
    settings.mock_llm = False
    settings.google_api_key = "k"
    chain = LLMRouter(settings).candidates("fast")
    assert chain[-1][0] == "mock"


def test_describe_exposes_routes(settings) -> None:
    described = LLMRouter(settings).describe()
    assert described["mode"] == "mock"
    assert described["tasks"]["fast"]


def test_key_pool_rotates(settings) -> None:
    settings.groq_api_key = "one,two,three"
    keys = {settings.provider_key("groq") for _ in range(12)}
    assert len(keys) > 1


def test_rate_limiter_cooldown_and_breaker() -> None:
    limiter = RateLimiter()
    limits = {"rpm": 2, "rpd": 10}
    assert limiter.can_call("groq", limits)
    limiter.report_error("groq", 120, limits)
    limiter.report_error("groq", None, limits)
    limiter.report_error("groq", None, limits)
    assert not limiter.can_call("groq", limits)
    limiter.report_success("groq", limits)
    assert limiter.can_call("groq", limits)


def test_rate_limiter_snapshot() -> None:
    LIMITER.record("unittest-provider", 42, {"rpm": 5})
    snapshot = LIMITER.snapshot()
    assert "unittest-provider" in snapshot


def test_hash_embedder_is_stable_and_normalised() -> None:
    embedder = HashEmbedder()
    a = embedder.embed(["python llm rag pipelines"])
    b = embedder.embed(["python llm rag pipelines"])
    assert a.shape == (1, embedder.dim)
    assert np.allclose(a, b)
    assert cosine(a[0], b[0]) == pytest.approx(1.0, abs=1e-5)
    other = embedder.embed(["payroll accounting tax"])
    assert cosine(a[0], other[0]) < 0.9


def test_embedder_factory_defaults_to_hash(settings) -> None:
    embedder = get_embedder(settings)
    assert embedder.embed(["hello"]).shape == (1, embedder.dim)


def test_extract_json_accepts_fences_and_rejects_garbage() -> None:
    assert extract_json('```json\n{"a": 1}\n```') == {"a": 1}
    with pytest.raises(StructuredError):
        extract_json("no json here")


def test_validate_payload_reports_errors() -> None:
    assert validate_payload(Verdict, {"score": 5}).score == 5
    with pytest.raises(StructuredError) as info:
        validate_payload(Verdict, {"score": "not-an-int"})
    assert info.value.errors
    assert "score" in repair_prompt(Verdict, "{}", info.value.errors)


def test_mock_helpers_cover_schemas() -> None:
    payload = mock_json(Verdict, "judge this")
    assert Verdict(**payload)
    assert mock_text("judge", "judge this")


def test_prompt_templates_load_and_fill() -> None:
    from nighthunter.llm.prompts import PromptError, list_prompts, load_prompt

    assert {"judge", "cover_letter"} <= set(list_prompts())
    filled = load_prompt("judge", title="Senior AI Engineer", company="Aurora Labs",
                        skills="Python", job_text="Build things", candidate_skills="Python",
                        seniority="senior")
    assert "Senior AI Engineer" in filled and "{title}" not in filled
    with pytest.raises(PromptError):
        load_prompt("judge")
    with pytest.raises(PromptError):
        load_prompt("../secrets")
    with pytest.raises(PromptError):
        load_prompt("no_such_prompt")
