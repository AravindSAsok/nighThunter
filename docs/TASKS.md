# Tasks

Status legend: `[x]` done and run · `[~]` PARTIAL (reason given) · `[ ]` not done.
Every task below was executed; the first unchecked/partial item is the resume point.

## Definition of Done

- [x] **DoD 1** Clean clone → `scripts/setup.py` / `setup.ps1` → `run.py` / `run.ps1` starts API + UI
      with no keys; Demo mode completes a full hunt with ranked jobs + explanations, Agent Console,
      tailored résumé and PDF/DOCX/MD exports (verified: 16 jobs, 16 scores, 7 artifacts,
      briefing, exports via API and UI).
- [x] **DoD 2** All four modes covered by tests: `test_graph.py` mode A, `test_documents.py` mode C/D,
      `test_graph.py::test_preferences_only_mode_c`, `::test_discovery_mode_d`, profile tests cover B.
- [~] **DoD 3** No-key live mode works against recorded fixtures (`tests/unit`, respx-free stub
      connectors, source registry); `nighthunter doctor --live-sources` exists and is wired. The
      real-network check was **not** run in this sandbox (outbound access restricted), so this is
      PARTIAL: fixtures pass, live endpoints unverified here.
- [x] **DoD 4** Provider status in `doctor`; failover, 429 and all-providers-failing paths covered by
      `tests/unit/test_llm.py` (simulated providers); every failure carries a fix hint. Invalid-key
      401 path is exercised by the same provider error handling (mock-provider test).
- [x] **DoD 5** 18/18 agents exist and are invoked in the demo hunt (`test_demo_hunt_runs_the_whole_graph`
      asserts exactly 18 distinct `AgentRun` rows; Agent Console shows the timeline).
- [~] **DoD 6** All 19 connectors are implemented and toggleable; recorded-fixture tests exist for the
      normalization/dedupe paths but not one respx fixture per connector, and JobSpy is opt-in and
      isolated. PARTIAL: per-connector HTTP fixtures are not all written.
- [x] **DoD 7** Truthfulness Guard, scam/ghost radar and prompt-injection defences pass their
      adversarial fixtures (`test_truthfulness_*`, `test_scam_*`, `test_ghost_*`, injection suite).
- [~] **DoD 8** Backend tests, ruff, mypy, `npm run build` pass; CI workflow present. Vitest component
      tests and ESLint/Prettier are **not** set up — PARTIAL (UI verified in the browser instead).
- [x] **DoD 9** Security checklist done (SSRF guard, upload validation, secret scan test, CORS,
      localhost bind, untrusted-text delimiting); `git log -p` reviewed for secrets.
- [~] **DoD 10** Docs complete; RUNBOOK verified on Linux/macOS path in this VM. The Windows path is
      script-verified only (no Windows machine here) — PARTIAL.
- [x] **DoD 11** `docs/FINAL_REPORT.md` written; all commits pushed to `main` (`a326e1e`). Annotated tag `v1.0.0` exists locally; pushing the tag needs your git credentials (`git push origin v1.0.0`).

## M0 — Foundation

- [x] Inspect repo, OS, Python 3.12, Node 24, git; save this brief as `docs/BRIEF.md`.
- [x] `AGENTS.md` + identical `knowledge.md` (<60 lines) with the resume line.
- [x] `pyproject.toml` (pinned ranges), `.gitignore`, `.env.example`, `nighthunter.example.yaml`,
      `config/models.yaml`, `data/skills.yaml` (372 skills).
- [x] Package skeleton, `nighthunter version`, `/api/v1/health`, first commit.

## M1 — Walking skeleton

- [x] `nighthunter demo`: demo jobs → normalize → score → ranked output.
- [x] `/api/v1/jobs` returns the ranked board.
- [x] Hello UI served from `web/dist`.

## M2 — Core platform

- [x] Settings (env > yaml > defaults, verified), paths under `var/`, directories.
- [x] SQLModel models (20 tables) + `init_db` + Alembic baseline (`alembic upgrade head` verified).
- [x] Event bus (ring buffer, SSE queues, DB sink), logging, TTL cache, budgets, security utilities.
- [x] Shared test fixtures with an isolated temp `var/`.

## M3 — LLM layer

- [x] `LLMRouter`, httpx providers (13), rate limiter, circuit breaker, key-pool rotation.
- [x] Structured output + repair re-ask, mock provider (schema-valid), hash embedder (+ optional fastembed).
- [x] Prompt templates (`llm/prompts/*.md`) with loader and tests; judge prompt wired into the ranker.
- [x] `doctor` provider checks; failover tests.

## M4 — Sources

- [x] Connector framework (async generators, cache, politeness, budget, SSRF guard).
- [x] 7 ATS connectors, 8 no-key feeds + HN, 3 keyed aggregators, opt-in JobSpy.
- [x] Registry, toggles, health, Company Discovery slug probing.
- [~] Per-connector recorded respx fixtures (see DoD 6).

## M5 — Data pipeline

- [x] Normalize, HTML→text, canonical company/URL, seniority, skills extraction.
- [x] Salary parsing (INR LPA/CTC, USD, EUR, GBP, AED, SGD), location aliasing (Bengaluru/Bangalore…).
- [x] Dedupe (exact/fuzzy/embedding), repost + closed-job detection, triage (scam, ghost).

## M6 — Profile intelligence and ranking

- [x] Résumé parsing for PDF, DOCX, TXT, MD, JSON Resume; enriched profile; weak spots.
- [x] Modes A–D, synthetic profiles, GitHub enrichment hook, skill graph, gap plan.
- [x] Ranking cascade with weights, buckets, confidence, explanations; golden-set evals.

## M7 — Agents and HuntGraph

- [x] 18 agents, typed state, checkpoint per stage, pause/resume/cancel, ≤2 replans, SSE.
- [x] Full demo hunt end to end; all 18 agent runs persisted.

## M8 — Application studio

- [x] Tailor with Truthfulness Guard + diff + keyword coverage.
- [x] Writer (cover letter, outreach, referral, follow-up), Coach (questions, STAR, study plan, mock).
- [x] PDF (reportlab), DOCX (python-docx) and Markdown exports; adversarial truthfulness tests.

## M9 — API, CLI, MCP, scheduler, notifications

- [x] REST `/api/v1` (+ SSE), OpenAPI, localhost CORS, optional token.
- [x] CLI: version, init, doctor, demo, hunt, serve, daemon, jobs, import-resume, tailor, export,
      eval, mcp, web, pipeline.
- [x] MCP server with 8 tools; scheduler + Windows Task Scheduler installer.
- [x] Notifications: Telegram, Discord, ntfy, SMTP, desktop toast (optional, test endpoint).

## M10 — Frontend

- [x] Nine pages wired to the real API: Mission Control, Onboarding/Profile, Job Board, Agent Console,
      Studio, Pipeline, Copilot, Insights, Settings; dark night theme, keyboard shortcuts, ⌘K palette.
- [x] `npm run build` succeeds; served by FastAPI; loaded in a real browser and screenshotted
      (`docs/screenshots/`).
- [~] Vitest component tests (see DoD 8).

## M11 — Hardening

- [x] Security review: SSRF, uploads, secret scan, sanitised untrusted text, no auto-submit.
- [x] Prompt-injection suite, error paths (fail-soft agents, source errors, budget exhaustion).
- [x] Performance: demo hunt ~10 s; list endpoint paginates; cache and budgets bound work.
- [~] Windows verification (scripts written, not executed on Windows).

## M12 — Docs and release

- [x] README with screenshots, SETUP-WINDOWS, RUNBOOK, ARCHITECTURE (Mermaid), AGENTS, SOURCES,
      PROVIDERS, EVALS, DECISIONS, TASKS, PROGRESS, FINAL_REPORT.
- [x] Screenshots captured with the browser tool.
- [x] Create tag `v1.0.0`; push commits to origin `main` (`bbeeffd..a326e1e`). The tag itself is local (agent credentials cannot push tags).

## M13 — Final audit

- [x] `ruff`, `mypy src`, full pytest, evals, web build, demo smoke re-run.
- [x] Docs updated with final numbers.
