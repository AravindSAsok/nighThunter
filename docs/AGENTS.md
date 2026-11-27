# The 18 agents

Every agent lives in its own module under `src/nighthunter/agents/`, is registered in
`registry.py`, and follows the same contract (`agents/base.py`):

- one responsibility, one `execute(state) -> dict` output merged into the typed `HuntState`;
- events (`started`, `reasoning`, `result`, `error`, `budget`) on the bus → `agent_events` → SSE;
- one `AgentRun` row per invocation (status, tokens, timing, error);
- LLM access only through `LLMRouter`, always with the hunt's `Budget`;
- fail-soft: an exception is recorded and the hunt continues;
- runnable on its own through the CLI, the API, MCP tools, or directly in tests.

The mock provider makes every agent work offline with schema-valid output, so the demo hunt
invokes all 18 with zero keys and zero network.

| # | Agent | Module | Responsibility | LLM |
|---|-------|--------|----------------|-----|
| 1 | `commander` | `commander.py` | Detects mode A–D, writes the plan (sources, queries, budgets, stop rules), decides replans (max 2, never in demo), writes the run summary. | yes |
| 2 | `profile` | `profile.py` | Résumé (PDF/DOCX/TXT/MD/JSON/LinkedIn export) → canonical JSON Resume + enriched profile: evidenced skills, seniority, years, domains, achievements, weak spots. Builds synthetic profiles for modes C/D; optional GitHub enrichment. | yes |
| 3 | `strategist` | `strategist.py` | Expands roles into synonyms/adjacent titles, adds location variants and per-source query syntax, applies learner query priors and source yield. | yes |
| 4 | `scouts` | `scouts.py` | Fans out one async scout per enabled connector with a per-source budget; merges normalized raw jobs and health; one broken source never fails the hunt. | no |
| 5 | `company_discovery` | `company_discovery.py` | Picks likely employers from seeds/HN/feeds, probes ATS slugs (Greenhouse first, then others) to pull first-party jobs. | no |
| 6 | `normalizer` | `normalizer.py` | Unified schema, HTML→text, canonical company/URL, salary/currency/period, location aliasing, remote detection, skills and seniority extraction, dedupe (exact → fuzzy → embeddings), repost and closed-job detection. | fallback |
| 7 | `triage` | `triage.py` | Deal-breakers; scam radar (fees, WhatsApp-only, free-mail recruiter, domain mismatch, implausible pay); ghost radar (age, evergreen phrasing, talent-pool spam). Emits trust score plus reasons. | no |
| 8 | `ranker` | `ranker.py` | Hard filters → skill overlap → embedding similarity → LLM rubric judge on the top N → 0–100 score with confidence, Reach/Target/Safety bucket, why/gaps/how-to-close/red flags. | yes |
| 9 | `researcher` | `researcher.py` | Company brief for the top K: site, careers page, GitHub org, news/HN, size/funding signals, layoff flags; says "unknown" rather than guessing. | yes |
| 10 | `tailor` | `tailor.py` | Per job: reorder and rephrase only real experience, ATS-safe, diff against the base résumé, keyword coverage, Truthfulness Guard verification and stripping. | yes |
| 11 | `writer` | `writer.py` | Cover letter, recruiter/hiring-manager outreach (≤300-char LinkedIn note), referral request, follow-ups, common answers; grounded facts only, tone control. | yes |
| 12 | `coach` | `coach.py` | Technical, behavioural and system-design questions, STAR stories from real achievements, study plan for gaps (free resources), deterministic mock-interview feedback. | yes |
| 13 | `tracker` | `tracker.py` | Pipeline stages Saved → Preparing → Applied → Screening → Interview → Offer → Closed, contacts, notes, follow-ups, `.ics` export, stale-application nudges. | no |
| 14 | `critic` | `critic.py` | Independent review of every artifact: schema, grounding, hallucination, tone, length, duplicates; can reject with feedback for one bounded retry. | yes |
| 15 | `learner` | `learner.py` | Turns feedback (like/dislike/save/hide/applied/reason) into title/company weights, query priors and a bias the ranker applies; explains what changed; editable and resettable. | no |
| 16 | `analyst` | `analyst.py` | In-demand skills, salary bands, hiring companies, trends, skill-gap report against target roles, learning priorities. | yes |
| 17 | `copilot` | `copilot.py` | Chat over the whole system with tool calls (`search_jobs`, `explain_match`, `tailor_resume`, `get_briefing`, …), streaming answers, confirmation before outward actions. | yes |
| 18 | `night_shift` | `night_shift.py` | Scheduler agent: diffs the run against seen jobs, builds the Morning Briefing, top matches, expiring jobs, follow-ups due and the five-job Daily Apply Plan; hands off to notifiers. | yes |

## Orchestration

`graph/hunt_graph.py` runs the stages in `STAGES` (commander → profile → learner → strategist →
scouts → company_discovery → normalizer → triage → ranker → researcher → tailor → writer →
critic → coach → tracker → analyst → copilot → night_shift → summary), checkpointing
`Hunt.stats.stage` after every stage, honouring `HuntControl` pause/cancel, capping replans at
two, and persisting jobs, scores, artifacts, agent runs and events as it goes. `resume_hunt`
restarts from the last checkpoint without redoing finished work.

## Adding an agent

1. Subclass `BaseAgent`, set `name`, `description`, `requires_llm`, implement `execute`.
2. Register it in `AGENT_CLASSES` and add a stage in `STAGES` (plus the stage body).
3. Add a unit test (registered, documented, behaves in isolation) and a row in this table.
