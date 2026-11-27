"""HTTP providers for free-tier LLM APIs. No provider SDKs, just httpx.

Every provider exposes the same tiny surface so the router can try them in order.
"""

from __future__ import annotations

from dataclasses import dataclass

import httpx

TIMEOUT = httpx.Timeout(45.0, connect=10.0)

OPENAI_COMPATIBLE: dict[str, str] = {
    "groq": "https://api.groq.com/openai/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "cerebras": "https://api.cerebras.ai/v1",
    "mistral": "https://api.mistral.ai/v1",
    "github": "https://models.inference.ai.azure.com",
    "nvidia": "https://integrate.api.nvidia.com/v1",
    "sambanova": "https://api.sambanova.ai/v1",
    "huggingface": "https://api-inference.huggingface.co/v1",
    "openai": "https://api.openai.com/v1",
}


class ProviderError(RuntimeError):
    def __init__(self, message: str, *, status: int | None = None,
                 retry_after: float | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.retry_after = retry_after


@dataclass
class ProviderResponse:
    text: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    provider: str = ""
    model: str = ""


def _retry_after(response: httpx.Response) -> float | None:
    raw = response.headers.get("retry-after")
    if not raw:
        return None
    try:
        return float(raw)
    except ValueError:
        return None


def _estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def usage_from(data: dict, prompt: str, text: str) -> tuple[int, int]:
    usage = data.get("usage") or data.get("usageMetadata") or {}
    prompt_tokens = int(usage.get("prompt_tokens") or usage.get("promptTokenCount") or 0)
    completion = int(
        usage.get("completion_tokens") or usage.get("candidatesTokenCount") or 0
    )
    return prompt_tokens or _estimate_tokens(prompt), completion or _estimate_tokens(text)


async def call_openai_compatible(
    provider: str, model: str, prompt: str, *, api_key: str, system: str | None = None,
    json_mode: bool = False, base_url: str | None = None,
) -> ProviderResponse:
    url = (base_url or OPENAI_COMPATIBLE.get(provider, "")).rstrip("/") + "/chat/completions"
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    payload: dict[str, object] = {
        "model": model, "messages": messages, "temperature": 0.2, "max_tokens": 1500,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    if provider == "openrouter":
        headers["HTTP-Referer"] = "http://localhost"
        headers["X-Title"] = "NightHunter"
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        response = await client.post(url, json=payload, headers=headers)
    if response.status_code >= 400:
        raise ProviderError(
            f"{provider} HTTP {response.status_code}: {response.text[:300]}",
            status=response.status_code, retry_after=_retry_after(response),
        )
    data = response.json()
    try:
        text = data["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError) as exc:
        raise ProviderError(f"{provider} malformed response: {str(data)[:300]}") from exc
    prompt_tokens, completion_tokens = usage_from(data, prompt, text)
    return ProviderResponse(text, prompt_tokens, completion_tokens, provider, model)


async def call_google(
    model: str, prompt: str, *, api_key: str, system: str | None = None,
    json_mode: bool = False,
) -> ProviderResponse:
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        f"?key={api_key}"
    )
    body: dict[str, object] = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 1500},
    }
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    if json_mode:
        body["generationConfig"] = {
            "temperature": 0.2, "maxOutputTokens": 1500,
            "responseMimeType": "application/json",
        }
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        response = await client.post(url, json=body)
    if response.status_code >= 400:
        raise ProviderError(f"google HTTP {response.status_code}: {response.text[:300]}",
                            status=response.status_code, retry_after=_retry_after(response))
    data = response.json()
    try:
        text = data["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError, TypeError) as exc:
        raise ProviderError("google malformed response") from exc
    prompt_tokens, completion_tokens = usage_from(data, prompt, text)
    return ProviderResponse(text, prompt_tokens, completion_tokens, "google", model)


async def call_ollama(
    model: str, prompt: str, *, base_url: str, system: str | None = None,
    json_mode: bool = False,
) -> ProviderResponse:
    url = base_url.rstrip("/") + "/api/chat"
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    payload: dict[str, object] = {"model": model, "messages": messages, "stream": False,
                                  "options": {"temperature": 0.2}}
    if json_mode:
        payload["format"] = "json"
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        response = await client.post(url, json=payload)
    if response.status_code >= 400:
        raise ProviderError(f"ollama HTTP {response.status_code}: {response.text[:200]}",
                            status=response.status_code)
    data = response.json()
    text = (data.get("message") or {}).get("content", "")
    return ProviderResponse(
        text, int(data.get("prompt_eval_count", 0)), int(data.get("eval_count", 0)),
        "ollama", model,
    )


async def call_cloudflare(model: str, prompt: str, *, api_key: str, account_id: str,
                          system: str | None = None, json_mode: bool = False) -> ProviderResponse:
    if not account_id:
        raise ProviderError("cloudflare account id missing (CLOUDFLARE_ACCOUNT_ID)")
    url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{model}"
    body: dict[str, object] = {
        "messages": ([{"role": "system", "content": system}] if system else [])
        + [{"role": "user", "content": prompt}]
    }
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        response = await client.post(
            url, json=body, headers={"Authorization": f"Bearer {api_key}"}
        )
    if response.status_code >= 400:
        raise ProviderError(f"cloudflare HTTP {response.status_code}",
                            status=response.status_code)
    data = response.json()
    result = data.get("result") or {}
    text = result.get("response") if isinstance(result, dict) else str(result)
    return ProviderResponse(text or "", _estimate_tokens(prompt), _estimate_tokens(text or ""),
                            "cloudflare", model)


PROVIDER_LABELS = {
    "google": "Google AI Studio", "groq": "Groq", "openrouter": "OpenRouter",
    "cerebras": "Cerebras", "mistral": "Mistral", "github": "GitHub Models",
    "cloudflare": "Cloudflare Workers AI", "nvidia": "NVIDIA NIM",
    "sambanova": "SambaNova", "huggingface": "Hugging Face", "cohere": "Cohere",
    "ollama": "Ollama (local)", "openai": "OpenAI-compatible", "mock": "Mock (offline)",
}

SIGNUP_URLS = {
    "google": "https://aistudio.google.com/app/apikey",
    "groq": "https://console.groq.com/keys",
    "openrouter": "https://openrouter.ai/keys",
    "cerebras": "https://cloud.cerebras.ai/",
    "mistral": "https://console.mistral.ai/api-keys/",
    "github": "https://github.com/settings/tokens",
    "cloudflare": "https://dash.cloudflare.com/profile/api-tokens",
    "nvidia": "https://build.nvidia.com/",
    "sambanova": "https://cloud.sambanova.ai/apis",
    "huggingface": "https://huggingface.co/settings/tokens",
    "cohere": "https://dashboard.cohere.com/api-keys",
    "ollama": "https://ollama.com/download",
}
