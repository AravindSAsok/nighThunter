# Sources

All connectors implement `SourceConnector` (`sources/base.py`): `id`, `tier`, `capabilities`,
`search(query, ctx) -> AsyncIterator[RawJob]`, `health`, `terms_note`. The registry
auto-discovers them, each is toggleable in Settings and `nighthunter.yaml`, and every failure is
isolated to that source. Requests use an honest User-Agent, a 30 s timeout, a 0.3 s politeness
delay, a TTL cache and the hunt's HTTP budget.

## Tier 1 — first-party ATS APIs (best quality)

| id | Endpoint | Notes |
|----|----------|-------|
| `greenhouse` | `boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true` | Public job board API; board tokens supplied in `greenhouse_boards` or discovered by Company Discovery. |
| `lever` | `api.lever.co/v0/postings/{company}?mode=json` | Public postings API. |
| `ashby` | `api.ashbyhq.com/posting-api/job-board/{name}` | Public job board API. |
| `workable` | `apply.workable.com/api/v1/widget/accounts/{board}` | Public widget API; default boards in `workable_boards`. |
| `smartrecruiters` | `api.smartrecruiters.com/v1/companies/{company}/postings` | Public postings API. |
| `recruitee` | `{company}.recruitee.com/api/offers/` | Public offers API. |
| `personio` | `{company}.jobs.personio.de/xml` | Public XML feed. |

## Tier 2 — free aggregators and feeds

| id | Needs key | Notes |
|----|-----------|-------|
| `remotive` | no | `remotive.com/api/remote-jobs`, remote-first roles. |
| `remoteok` | no | `remoteok.com/api`, JSON feed; attribution requested. |
| `arbeitnow` | no | `arbeitnow.com/api/job-board-api`, EU-heavy. |
| `jobicy` | no | `jobicy.com/api/v2/remote-jobs`. |
| `himalayas` | no | `himalayas.app/jobs/api`. |
| `themuse` | no | `themuse.com/api/public/jobs`. |
| `wwr` | no | We Work Remotely RSS feed. |
| `hn` | no | Hacker News "Who is hiring?" via the Algolia HN API, parsed per top-level comment. |
| `adzuna` | yes (free) | `ADZUNA_APP_ID` + `ADZUNA_APP_KEY`; supports India (`in`), US, GB; attribution required. Set `adzuna_countries` to a list. |
| `jooble` | yes (free) | `JOOBLE_API_KEY`; POST endpoint, India supported. |
| `careerjet` | yes (free) | `CAREERJET_AFFID`; affiliate id, attribution required. |

Signup: Adzuna <https://developer.adzuna.com/>, Jooble <https://jooble.org/api/about>, Careerjet
<https://www.careerjet.com/partners/>. Keys are free; terms require attribution and modest
polling — NightHunter caches aggressively and never exceeds the configured limits.

## Tier 3 — opt-in scraping

`jobspy` wraps `python-jobspy` (LinkedIn, Indeed, Glassdoor, Google, ZipRecruiter, Bayt,
Naukri). It is **off by default** behind a Settings toggle with a visible notice: scraping can
break, be blocked, or conflict with a site's terms. Install the optional dependency
(`pip install python-jobspy`), enable the source, and keep limits conservative. The adapter is
isolated: any failure becomes a source error, never a failed hunt.

## Behaviour

- Sources are cached per query (default 30 min) and budgeted per hunt (`http_budget_requests`).
- `nighthunter doctor --live-sources` performs a real health check per enabled source.
- `SourceHealth` tracks last success, latency, count and error, shown in Settings and used by the
  Strategist to prioritise high-yield sources.
- To add one: subclass `SourceConnector`, implement `search` as an async generator, register it
  in `sources/registry.py`, add a recorded-fixture test, and document it in this table.
