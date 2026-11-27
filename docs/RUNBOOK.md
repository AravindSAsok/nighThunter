# Day-one runbook

Follow this exactly, in order. It is the path I verified end to end on 27 Nov 2026 (Linux VM,
Python 3.12, Node 24); Windows steps mirror it and are documented in
[SETUP-WINDOWS.md](SETUP-WINDOWS.md).

## 0. Before you start

- Python 3.11+ and (optionally) Node 18+ installed, Git available.
- No API keys, credit card or account is needed for any step below.
- Free disk: ~500 MB for the venv and `node_modules`.

## 1. Clean clone and setup

```bash
git clone https://github.com/AravindSAsok/nighThunter.git
cd nighThunter
python scripts/setup.py
```

Expected: venv created, package installed, `web/dist` built, `.env` and `nighthunter.yaml`
created, doctor prints a table ending `{'ok': 25, 'skip': 5} - ready` (skip = optional keys,
Ollama, opt-in JobSpy).

Windows: `.\scripts\setup.ps1`.

## 2. Start it

```bash
python scripts/run.py
```

Open <http://127.0.0.1:8765>. You should see the dark Mission Control with an empty state and
"Run demo hunt". Windows: `.\scripts\run.ps1`.

## 3. Run the demo hunt

Click **Run demo hunt** (or `curl -X POST http://127.0.0.1:8765/api/v1/hunts/demo`). Within a
few seconds you get:

- 16 synthetic jobs, ranked with explanations, buckets and gaps;
- a Morning Briefing headline ("5 strong matches from 16 postings…") and a five-job Daily Apply
  Plan;
- seven artifacts (tailored résumés, cover letters, outreach);
- all 18 agents in the Agent Console timeline.

Check the Job Board (j/k to move, t to tailor), the Agent Console, Application Studio and
Pipeline. This is the Definition of Done item 1.

## 4. Confirm exports

In Application Studio (or via API):

```bash
curl -X POST "http://127.0.0.1:8765/api/v1/artifacts/1/export?fmt=pdf,docx,md"
```

Files land under `var/exports/` and open as text-selectable, single-column documents.

## 5. Command-line equivalents

```bash
.venv/bin/nighthunter demo        # fresh isolated demo hunt, prints the summary
.venv/bin/nighthunter jobs        # ranked jobs table
.venv/bin/nighthunter doctor      # environment + providers + sources
.venv/bin/nighthunter eval        # golden sets, all gates
.venv/bin/nighthunter mcp         # MCP server over stdio (8 tools)
```

Windows: replace `.venv/bin/` with `.venv\Scripts\`.

## 6. Add a free model key (optional)

1. Get a key from one provider in [PROVIDERS.md](PROVIDERS.md) (Google AI Studio is the
   simplest).
2. Put it in `.env`: `GOOGLE_API_KEY=...` and set `MOCK_LLM=0`.
3. Run `nighthunter doctor` — the provider row turns OK and lists models.
4. Run a real hunt: `nighthunter hunt --mode C --prefs-file prefs.json` with roles and
   locations in that JSON (no source keys means the no-key sources and ATS boards are used; add
   Adzuna/Jooble/Careerjet keys in `.env` for aggregator coverage).
5. If quota is exhausted mid-hunt, the UI shows degraded mode; results still come from
   heuristics and local embeddings.

## 7. Schedule the Night Shift

```bash
.venv/bin/python -m nighthunter.cli daemon --once   # try it now
.venv/bin/python -m nighthunter.cli daemon          # nightly scheduler in the foreground
```

Windows Task Scheduler: `.\scripts\install-task.ps1 -Time 02:30`.

## 8. Verify everything

```bash
python scripts/verify.py
```

Expected tail: `all checks passed`. Windows: `.\scripts\verify.ps1`.

## 9. Back up and clean up

- Your data: everything is in `var/` (DB, uploads, caches, logs, exports). Copy that folder.
- Export: `GET /api/v1/export` returns a JSON dump.
- Delete everything: `DELETE /api/v1/data` (Settings has the same button).
- Stop the server: Ctrl+C in its window. Nothing else runs in the background.

## 10. If something looks wrong

| Symptom | First check |
|---------|-------------|
| Blank page | `web/dist` missing → `cd web && npm run build` |
| `MOCK_LLM` still on | `.env` has `MOCK_LLM=1`; set 0 |
| No live jobs | All sources disabled in Settings, or no keys and every no-key source is rate-limited; run `nighthunter doctor --live-sources` |
| Scores look flat | LLM budget exhausted (Usage/doctor) — expected degradation |
| Port busy | `--port 8770` |
| Anything else | `nighthunter doctor`, then `var/logs/*.log` |
