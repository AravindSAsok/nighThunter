# Progress log

## 2026-11-27 — build session (M0–M13)

**Done.** Full application: 18 agents on a checkpointed HuntGraph; 19 source connectors (7 ATS,
9 no-key feeds/HN, 3 keyed, opt-in JobSpy); pipeline (normalize, dedupe, salary, geo, skills,
scoring, triage); résumé parsing/rendering with Truthfulness Guard; PDF/DOCX/MD export; REST +
SSE API; CLI; MCP server; scheduler + Windows task installer; notifications; React UI (9 pages)
served by FastAPI; golden-set evals; 136 tests; Alembic baseline; cross-platform scripts; CI;
complete docs and screenshots.

**Next.** Commits are pushed to `main` (`bbeeffd..a326e1e`); tag `v1.0.0` is local and needs `git push origin v1.0.0` with your credentials. Then the honest PARTIAL items in
`docs/TASKS.md`: per-connector respx fixtures, Vitest component tests + ESLint/Prettier, a real
`doctor --live-sources` run and a Windows smoke test.

**Risks.** Free provider limits change constantly — treat `config/models.yaml` as editable and
re-run `doctor` after adding keys. Live scraping (JobSpy) can break or be blocked; it stays
opt-in. The hash embedder is good enough for dedupe/rerank but weaker than BGE; enable the
`embeddings` extra if quality matters more than zero downloads. Windows paths are scripted but
unverified on a real Windows box.

**How to run.** `python scripts/setup.py` → `python scripts/run.py` → open
<http://127.0.0.1:8765> → Run demo hunt. CLI: `nighthunter demo`, `doctor`, `eval`, `mcp`.
Verify: `python scripts/verify.py`.

**Commits.** `bbeeffd` initial · `e97f008` core hunt graph/API/CLI/MCP · `ba81516` tests + bug
fixes · `2fb1907` scripts + CI · `b209b26` docs + Alembic + prompt templates (tag `v1.0.0`),
pushed to origin `main`.

## Resume protocol

1. Read `AGENTS.md`, this file and `docs/TASKS.md`.
2. `git status` and `git log -20 --oneline`.
3. Continue from the first `[ ]`/`[~]` item in `docs/TASKS.md`; do not redo finished work.
4. Update this file and TASKS after every task; commit with Conventional Commits.
