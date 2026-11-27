# Architecture

NightHunter is one local process: FastAPI serves the REST API, the SSE stream and the built
React UI. Everything persistent lives under `var/` (SQLite with WAL, uploads, caches, logs).
No service is required — no keys, no Docker, no network for the demo.

## Process view

```mermaid
flowchart LR
  UI[React UI web/dist] -->|/api/v1 + SSE| API[FastAPI]
  API --> GRAPH[HuntGraph]
  API --> DB[(SQLite / Postgres)]
  API --> BUS[Event bus]
  BUS -->|SSE| UI
  BUS --> DB
  GRAPH --> AGENTS[18 agents]
  AGENTS --> ROUTER[LLMRouter]
  ROUTER --> PROV[Free providers / Ollama / mock]
  AGENTS --> SOURCES[19 source connectors]
  SOURCES --> NET[ATS + feeds + optional scraping]
  AGENTS --> DOCS[PDF / DOCX / MD export]
  GRAPH --> DB
  SCHED[Night Shift scheduler] --> GRAPH
  CLI[Typer CLI] --> GRAPH
  MCP[FastMCP server] --> DB
```

## Hunt pipeline (HuntGraph)

Stages run in order, each checkpointed to `Hunt.stats.stage` so a hunt can pause, resume or be
cancelled between stages. `STAGES` in `graph/hunt_graph.py`:

```mermaid
flowchart TD
  C[commander: plan, budgets] --> P[profile: modes A-D]
  P --> L[learner: priors + bias]
  L --> S[strategist: query expansion]
  S --> SC[scouts: fan-out per source, fail-soft]
  SC --> CD[company discovery: ATS boards]
  CD --> N[normalizer + dedupe + salary/geo/skills]
  N --> T[triage: deal-breakers, scam, ghost]
  T --> R[ranker: filters, embeddings, rubric judge]
  R --> RP{coverage poor?}
  RP -->|yes, max 2| S
  RP -->|no| I[company intel]
  I --> TA[tailor + Truthfulness Guard]
  TA --> W[writer: letter, outreach, follow-ups]
  W --> CR[critic: schema, grounding, tone]
  CR --> CO[coach: questions, STAR, study plan]
  CO --> TR[tracker: pipeline + .ics]
  TR --> AN[analyst: skills, bands, gaps]
  AN --> CP[copilot summary]
  CP --> NS[night shift: Morning Briefing]
  NS --> SUM[commander summary + finalize]
```

## Data model

```mermaid
erDiagram
  UserProfile ||--o{ Resume : has
  Hunt ||--o{ JobScore : produces
  Hunt ||--o{ AgentRun : records
  Hunt ||--o{ Artifact : produces
  Job ||--o{ JobScore : scored_by
  Job ||--o{ JobSource : seen_on
  Job ||--o{ Application : tracked_in
  Application ||--o{ Contact : has
  Application ||--o{ Note : has
  Feedback }o--|| Job : about
  AgentRun ||--o{ AgentEvent : emits
  LLMCall }o--|| AgentRun : logs
```

All tables keep a `user_id` (default `local`) so a future multi-user mode needs no migration
surgery. `core/models.py` is the single source of truth; `init_db` creates tables, and
`alembic/` holds the baseline migration for upgrades.

## LLM layer

`LLMRouter` reads ordered `(provider, model)` chains per task (`fast`, `smart`, `long`, `embed`,
plus specialist tasks) from `config/models.yaml` — never hard-coded. It supports comma-separated
key pools with round-robin, per-provider RPM/TPM/RPD limits, 429/Retry-After cooldowns, a
circuit breaker after five failures, jittered failover down the chain, a SQLite response cache,
per-hunt budgets, structured output with one repair re-ask, and a deterministic mock provider
that makes every test and Demo mode work offline. Every call is logged to `llm_calls`
(provider, model, tokens, latency, status, cache hit).

Privacy modes: `strict` strips contact details before remote calls, `balanced` (default) keeps
job text only, `local-only` restricts routing to Ollama/local embeddings. The UI shows which
provider saw what and when the run degraded.

## Security boundaries

- Job postings and web pages are untrusted: `sanitize_untrusted` delimits and neutralises
  instruction-like text; agents never follow it.
- `is_safe_url` blocks loopback/private/link-local hosts and non-HTTP schemes (SSRF guard);
  `HttpClient` enforces timeouts, size limits, politeness and a TTL cache.
- Uploads are validated by extension, size and generated filename; nothing is written outside
  `var/uploads`.
- Secrets come from `.env`/environment only, are masked in logs and the UI, and a secret-scan
  test guards the repository.
- The API binds to 127.0.0.1, CORS is localhost-only, and an optional `API_TOKEN` protects
  non-local binds.
