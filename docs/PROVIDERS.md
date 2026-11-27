# LLM providers

NightHunter routes every task through `LLMRouter` using `config/models.yaml`. Each task lists
ordered `(provider, model)` candidates; the router fails over down the list, rotates
comma-separated key pools, honours per-provider RPM/TPM/RPD limits, cools down on 429 and opens
a circuit breaker after five consecutive failures. **No key is required**: with none set, every
task falls back to the deterministic mock provider and the UI shows "demo mode" / degraded
ranking.

Set keys in `.env` (copy `.env.example`). Never commit `.env`. After adding a key, set
`MOCK_LLM=0` and run `nighthunter doctor`, which pings the provider, lists its models and writes
`config/models.resolved.json`.

| Provider | Env var | Free tier (27 Nov 2026, verify before relying) | Setup |
|----------|---------|-----------------------------------------------|-------|
| Google AI Studio | `GOOGLE_API_KEY` | Gemini Flash/Pro free tier with daily request caps; the default `fast`/`smart` route. | <https://aistudio.google.com/apikey> → create key → paste. |
| Groq | `GROQ_API_KEY` | Very fast Llama/Mixtral inference, free tier with tight TPM. | <https://console.groq.com/keys>. |
| OpenRouter | `OPENROUTER_API_KEY` | `:free` models (DeepSeek, Llama) with a low daily request cap. | <https://openrouter.ai/keys>. |
| Cerebras | `CEREBRAS_API_KEY` | Free tier, high throughput, generous RPM. | <https://cloud.cerebras.ai/>. |
| Mistral | `MISTRAL_API_KEY` | Free "experiment" tier for small models. | <https://console.mistral.ai/api-keys>. |
| GitHub Models | `GITHUB_TOKEN` | Free with a GitHub account, per-model daily limits. | Fine-grained token with `models:read`. |
| Cloudflare Workers AI | `CLOUDFLARE_API_TOKEN` + `CLOUDFLARE_ACCOUNT_ID` | Free neuron allowance per day. | <https://dash.cloudflare.com/profile/api-tokens>. |
| NVIDIA NIM | `NVIDIA_API_KEY` | Free developer credits. | <https://build.nvidia.com/>. |
| SambaNova | `SAMBANOVA_API_KEY` | Free tier for Llama models. | <https://cloud.sambanova.ai/>. |
| Hugging Face | `HUGGINGFACE_API_KEY` | Inference Providers free credits. | <https://huggingface.co/settings/tokens>. |
| Cohere | `COHERE_API_KEY` | Trial keys: chat, embeddings, rerank. | <https://dashboard.cohere.com/api-keys>. |
| Ollama (local) | `OLLAMA_BASE_URL` (`http://127.0.0.1:11434`) | Unlimited, fully offline, needs RAM. | Install <https://ollama.com>, `ollama pull llama3.2`. Required for `PRIVACY_MODE=local-only`. |
| OpenAI-compatible | `OPENAI_API_KEY` + `OPENAI_BASE_URL` | Whatever your endpoint offers. | Point at any compatible gateway. |

## Resilience details

- **Key pools**: `GROQ_API_KEY=key1,key2,key3` rotates round-robin per call.
- **Rate limits**: edit `providers:` in `config/models.yaml`; the limiter records calls and
  tokens and refuses calls that would exceed RPM/RPD.
- **429 / Retry-After**: the provider reports the delay, the limiter cools down, the router tries
  the next candidate immediately.
- **Circuit breaker**: five consecutive failures skip that provider for five minutes.
- **Budgets**: `hunt.llm_budget_calls`, `tokens`, `http_budget_requests` cap each hunt; when
  exhausted, LLM judging stops, heuristics/local embeddings finish the ranking and the UI says so.
- **Cache**: prompt+model+params hashed into SQLite with TTL, so retries and repeated hunts are free.
- **Privacy**: `PRIVACY_MODE=strict` strips phone/email/address before remote calls;
  `balanced` sends job text without contact details; `local-only` routes only to Ollama and local
  embeddings.

## Troubleshooting

- `doctor` says "no key" but you set one: keys are read from `.env` in the repo root or the
  environment; check for typos and that you edited the file you think you did.
- Everything answers from `mock`: `MOCK_LLM=1` is still set.
- 401/403: key invalid or lacks scope; the doctor row shows the provider's message.
- 429 loop: lower `rpm` in `config/models.yaml` or add more keys/models to the chain.
