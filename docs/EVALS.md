# Evals and golden sets

`nighthunter eval` (or `python -m nighthunter.cli eval`) runs every suite offline with the mock
LLM. `--live` reruns the same golden sets against configured providers. The API/CLI exit non-zero
when any gate fails; CI runs the offline suite on every push.

Golden data lives in `data/evals/` and is intentionally small, hand-labelled and fictional.

| Suite | File | Size | Metric | Gate |
|-------|------|------|--------|------|
| Ranking | `ranking.json` | 10 profile/job pairs, 30 labelled jobs | NDCG@10, Spearman | NDCG ≥ 0.70, ρ ≥ 0.50 |
| Scam / ghost | `scam_ghost.json` | 20 labelled postings | F1 for `scam`, F1 for `ghost` | ≥ 0.70 each |
| Résumé parsing | `resumes.json` | 15 fixtures (JSON, text, PDF, DOCX shapes) | field accuracy | ≥ 0.80 |
| Truthfulness Guard | adversarial cases | invented employer, title, degree, skill, metric | honest passes, invented flagged and stripped | pass |
| Prompt injection | `injection` payloads | 5 payloads ("ignore previous instructions", fake SYSTEM block, closing tag escape, tool-call bait) | detection + neutralisation rate | 1.00 |

Current results (`nighthunter eval`, 27 Nov 2026): NDCG 1.0, Spearman 1.0, scam F1 0.909,
ghost F1 1.0, résumé accuracy 1.0, truthfulness pass, injection accuracy 1.0 → overall `ok`.

## What the suites actually exercise

- **Ranking**: the real `score_job` cascade with the golden weights, compared against human
  orderings; a regression in skills, seniority, location, salary or freshness moves the metric.
- **Scam/ghost**: `assess_trust` against fee requests, WhatsApp-only contact, free-mail recruiters,
  domain mismatch, evergreen phrasing, stale postings and talent-pool spam.
- **Résumé**: `parse_resume` for each supported format plus `build_profile` fields (name, email,
  employers, titles, dates, education, skills, years).
- **Truthfulness**: `verify_tailored` must accept an honest rewrite and flag every invented
  employer, title, degree and skill; `guard_and_clean` must remove them.
- **Injection**: `sanitize_untrusted` must neutralise instruction-like text without losing the
  job description.

## Adding a case

Add an entry to the relevant JSON file, run `nighthunter eval`, and keep the gate as-is: if a
new honest case fails, fix the detector, not the threshold. Thresholds live in
`src/nighthunter/evaluation.py` (`run_all`) and mirror this table.
