# NightHunter

**You sleep. NightHunter hunts.**

NightHunter is a local-first, agentic job-hunting app for one person. It hunts jobs across free
sources, ranks every match with a plain-language explanation, sniffs out scams and ghost jobs,
researches the companies, prepares truthful application kits, tracks your pipeline, and hands
you a Morning Briefing with a five-job Daily Apply Plan. Eighteen cooperative agents do the
work on free-tier models (or fully offline). Nothing leaves your machine unless you add a key.

![Mission Control](docs/screenshots/mission-control.png)

## What it does

- **A team of 18 agents** — Commander, Profile Intelligence, Query Strategist, Source Scouts,
  Company Discovery, Normalizer/Deduper, Triage & Trust, Ranker, Company Intel, Tailor, Writer,
  Coach, Tracker, Critic, Learner, Analyst, Copilot and Night Shift — each one visible live in
  the Agent Console.
- **Free sources only** — first-party ATS boards (Greenhouse, Lever, Ashby, Workable,
  SmartRecruiters, Recruitee, Personio), no-key feeds (Remotive, RemoteOK, Arbeitnow, Jobicy,
  Himalayas, The Muse, We Work Remotely, Hacker News "Who is hiring?"), optional Adzuna/Jooble/
  Careerjet keys, and an opt-in JobSpy scraper that is off by default.
- **Explainable ranking** — weights you can edit, Reach/Target/Safety buckets, why/gaps/
  how-to-close-them, confidence that drops when data is missing.
- **Truthfulness Guard** — every tailored résumé is checked against your real history; invented
  employers, titles, degrees, skills or metrics are flagged and stripped.
- **Scam & ghost radar** — fee requests, WhatsApp-only recruiters, domain mismatch, evergreen
  postings, stale reposts.
- **Four modes** — résumé + preferences, résumé only, preferences only, or pure discovery.
- **Morning Briefing** — Night Shift diffs each run against what you have seen, lists expiring
  jobs and follow-ups, and delivers to the UI (optionally Telegram, Discord, ntfy, email, toast).
- **Assisted, never automatic** — NightHunter prepares the kit and opens the apply page; you
  press submit.

![Job board](docs/screenshots/job-board.png)

## Quick start (no keys, no network)

```powershell
python scripts/setup.py        # or .\scripts\setup.ps1 on Windows
python scripts/run.py          # or .\scripts\run.ps1
```

Open <http://127.0.0.1:8765>, click **Run demo hunt**, and everything works offline against the
bundled synthetic jobs and fictional résumé. For a command-line taste:

```bash
nighthunter demo        # full hunt, printed summary
nighthunter doctor      # environment, providers, sources, port
nighthunter eval        # golden-set evals (NDCG, scam/ghost F1, truthfulness, injection)
nighthunter mcp         # expose the 8 MCP tools over stdio
```

Add free model keys to `.env` (see [docs/PROVIDERS.md](docs/PROVIDERS.md)) for live LLM
reasoning; without them ranking falls back to heuristics plus local embeddings, and the UI says
so. Sources and keys are documented in [docs/SOURCES.md](docs/SOURCES.md).

## Architecture at a glance

FastAPI + SQLModel (SQLite/WAL by default, Postgres via `DATABASE_URL`) serve the REST API, SSE
event stream and the built React UI from one process. A checkpointed, sequential `HuntGraph`
supervised by the Commander runs 18 agents over a typed `HuntState`; every model call goes
through `LLMRouter` (key pools, rate limits, failover, cache, budgets, mock provider). See
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

```
src/nighthunter/   core · llm · agents · graph · sources · pipeline · documents · api · notify
web/               React 18 + TypeScript + Vite (served from web/dist)
data/              skills taxonomy, demo data, eval goldens
scripts/           setup · run · dev · doctor · verify · install-task (.ps1 + Python)
```

## Quality

- 136 tests (~86% coverage on `core`, `llm`, `pipeline`, `agents`), golden-set evals with hard
  gates, API tests, four complete hunt runs in CI-friendly isolation.
- `ruff`, `mypy src`, `npm run build`, and a demo smoke hunt all run in `scripts/verify.py`
  and in GitHub Actions on Ubuntu and Windows.
- No telemetry. No paid services. Tests never call a live provider.

## More docs

[SETUP-WINDOWS](docs/SETUP-WINDOWS.md) · [RUNBOOK](docs/RUNBOOK.md) · [AGENTS](docs/AGENTS.md) ·
[SOURCES](docs/SOURCES.md) · [PROVIDERS](docs/PROVIDERS.md) · [EVALS](docs/EVALS.md) ·
[ARCHITECTURE](docs/ARCHITECTURE.md) · [DECISIONS](docs/DECISIONS.md) ·
[FINAL_REPORT](docs/FINAL_REPORT.md) · [TASKS](docs/TASKS.md) · [PROGRESS](docs/PROGRESS.md)

MIT licensed. NightHunter never fabricates experience and never submits an application for you.
