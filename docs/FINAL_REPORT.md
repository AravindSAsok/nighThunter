# Final report — NightHunter v1.0.0 (27 Nov 2026)

## What is built

A complete, local-first job-hunting application for one person, running with zero keys and zero
network in Demo mode, and with free-tier model/source keys when you add them.

- **Backend** — FastAPI + SQLModel/SQLite (Postgres via `DATABASE_URL`), 20 tables, Alembic
  baseline, event bus with SSE, TTL cache, budgets, SSRF safety, request logging.
- **Agents** — 18 typed agents on a checkpointed `HuntGraph`: Commander, Profile, Strategist,
  Scouts, Company Discovery, Normalizer/Deduper, Triage, Ranker, Company Intel, Tailor, Writer,
  Coach, Tracker, Critic, Learner, Analyst, Copilot, Night Shift. Pause/resume/cancel and at most
  two replans per hunt.
- **Sources** — 19 connectors: Greenhouse, Lever, Ashby, Workable, SmartRecruiters, Recruitee,
  Personio; Remotive, RemoteOK, Arbeitnow, Jobicy, Himalayas, The Muse, We Work Remotely, Hacker
  News; Adzuna, Jooble, Careerjet (free keys); opt-in JobSpy. All toggleable, cached, rate-limited,
  fail-soft.
- **Pipeline** — normalization, dedupe, repost/closed detection, salary parsing (INR LPA/CTC, USD,
  EUR, GBP, AED, SGD), location aliasing (India first-class), 372-skill taxonomy, scoring with
  editable weights, scam and ghost radar.
- **Documents** — résumé parsing (PDF/DOCX/TXT/MD/JSON), JSON Resume output, tailoring with the
  Truthfulness Guard, cover letters and outreach, ATS-safe PDF/DOCX/Markdown export.
- **Interfaces** — REST `/api/v1` + SSE, Typer CLI (14 commands), MCP server (8 tools), Night Shift
  scheduler with a Windows Task Scheduler installer, five optional notification channels.
- **Frontend** — React 18 + TypeScript + Vite: Mission Control, Profile/Onboarding, Job Board,
  Agent Console, Application Studio, Pipeline, Copilot, Insights, Settings. Dark "night" theme,
  keyboard shortcuts, ⌘K palette, real API data.
- **Quality** — 136 tests, ~86% coverage on `core`/`llm`/`pipeline`/`agents`, golden-set evals,
  ruff and mypy clean, CI on Ubuntu + Windows, cross-platform scripts.

## Verified by running

| Check | Result |
|-------|--------|
| `nighthunter demo` | 16 jobs, 16 scores, 7 artifacts, briefing "5 strong matches from 16 postings", top match Senior AI Engineer 77.8 |
| `pytest` (unit, integration, evals) | 136 passed (runs split for the 5-minute sandbox limit; coverage combined 86%) |
| Coverage (`core`, `llm`, `pipeline`, `agents`) | 86% |
| `ruff check src tests alembic` | clean |
| `mypy src` | clean (79 files) |
| `npm run build` | succeeds (`web/dist`) |
| `nighthunter doctor` | 25 ok / 5 skip (optional keys, Ollama, JobSpy), API port free |
| `nighthunter eval` | NDCG 1.0, Spearman 1.0, scam F1 0.909, ghost F1 1.0, résumé 1.0, truthfulness pass, injection 1.0 → `ok` |
| `alembic upgrade head` on a fresh DB | 20 tables created |
| UI in a real browser | Mission Control and Job Board loaded with live demo data (screenshots in `docs/screenshots/`) |
| Exports | PDF, DOCX and MD written and parseable |

## Known limits (honest)

- **Windows scripts are unexecuted here** — written for PowerShell 5.1+/7 and mirrored by Python
  scripts that were run, but this VM is Linux. DoD 10 is PARTIAL for that reason.
- **Live networking was not exercised** in this sandbox: connectors, `doctor --live-sources` and
  provider pings are implemented and covered by simulated tests, but real endpoints/keys were not
  called (DoD 3 PARTIAL).
- **Per-connector recorded fixtures** exist for the pipeline, not one respx recording per source
  (DoD 6 PARTIAL).
- **No Vitest/ESLint/Prettier suite** for the frontend; the UI was verified by building it and
  loading it in a browser (DoD 8 PARTIAL).
- Free-tier limits change; `config/models.yaml` is editable and `doctor` re-resolves providers.
  Ranking quality with no keys relies on heuristics + the hash embedder (BGE via `embeddings` extra
  improves it).
- MCP tools are import- and schema-verified, not driven by an external MCP client.
- `tag v1.0.0` and the final push happen in the release step; if the push fails in this
  environment, the commits remain local (recorded in PROGRESS).

## Next ideas

1. Per-connector respx fixtures and a `doctor --live-sources` matrix in CI nightly.
2. Vitest + Testing Library for Job Board, Copilot and Studio; Playwright E2E for the demo flow.
3. Real ONNX BGE embeddings by default with a one-time download in `doctor`.
4. sqlite-vec or pgvector behind `VectorIndex` once volume grows; saved searches and alerts.
5. Richer Copilot tool-calling (multi-step actions with confirmation) and calendar integration.
