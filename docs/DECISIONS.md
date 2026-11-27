# Decisions

Format: decision — reason — alternative considered. Newest last.

- **D-001 Python package `nighthunter`, repo `nighThunter`** — the brief fixes both names; the
  repo is never renamed, and imports use the package name. Alternative: rename the repo (rejected).
- **D-002 Internal `LLMRouter` over httpx instead of LiteLLM** — LiteLLM's dependency tree is
  heavy, its free-provider behaviour changes often, and the brief's resilience features (key
  pools, per-provider RPM/TPM/RPD, cooldowns, circuit breaker, cache, budgets, mock) are small
  and fully testable here. Same observable behaviour and `config/models.yaml` routing. Alternative:
  LiteLLM (revisit if provider breadth becomes the bottleneck).
- **D-003 Sequential checkpointed `HuntGraph` instead of LangGraph** — the graph needs typed
  state, fan-out scouts, bounded replans, pause/resume/cancel and SQLite checkpoints; a ~350-line
  stage machine delivers that with exact control and no heavyweight dependency that cannot be
  verified offline. Alternative: LangGraph (documented deviation, interface kept narrow).
- **D-004 Hand-written CSS design system instead of Tailwind/shadcn** — one 250-line stylesheet
  gives the exact "night" theme, keeps the bundle small and avoids a build-tool dependency
  chain; components are typed React. Alternative: Tailwind + shadcn/ui.
- **D-005 Native HTML5 drag-and-drop and a custom ⌘K palette instead of dnd-kit/cmdk** — same UX
  for the Kanban and command palette with zero extra dependencies and full keyboard support.
  Alternative: dnd-kit + cmdk (revisit if drag interactions get more complex).
- **D-006 Hash embedder by default, fastembed opt-in** — deterministic, offline, fast, and good
  enough for dedupe/rerank; ONNX BGE is available via the `embeddings` extra and is never
  downloaded in tests. Alternative: fastembed default (rejected: first-run model download).
- **D-007 Timezone-aware datetimes everywhere** — SQLModel rejects naive datetimes on SQLite;
  `utcnow()` returns aware UTC and `parse_posted_date` normalises to aware UTC.
- **D-008 `expire_on_commit=False` sessions** — agents read model attributes after commit;
  avoiding detached-instance errors keeps the graph simple.
- **D-009 Unprefixed env vars (`MOCK_LLM`, `PRIVACY_MODE`, `DATABASE_URL`, `PORT`)** — shorter,
  conventional; only `NIGHTHUNTER_VAR_DIR` keeps the prefix because it relocates all user data
  (used by tests and portable installs). Alternative: a uniform prefix.
- **D-010 Environment beats `nighthunter.yaml`** — documented precedence is env/.env > yaml >
  defaults; a bug where yaml overrode env was found by `test_env_override` and fixed.
- **D-011 Alembic baseline only** — `init_db` creates the schema for a fresh install; the
  baseline migration exists for upgrades, and later schema changes get their own revisions.
- **D-012 Mock judge returns empty gap/red-flag lists** — prompt keywords are not findings; the
  rule engine already produces real gaps and red flags, so the mock stays honest rather than
  inventing bullets (seen in the UI before the fix).
