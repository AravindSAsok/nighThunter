"""Data pipeline: salary, geo, skills, normalise, dedupe, triage and scoring."""

from __future__ import annotations

from datetime import timedelta

import pytest

from nighthunter.core.models import utcnow
from nighthunter.core.types import RawJob
from nighthunter.pipeline.dedupe import dedupe_jobs, fuzzy_similarity, is_duplicate, merge_job
from nighthunter.pipeline.geo import location_matches, normalize_location
from nighthunter.pipeline.normalize import (
    canonical_company,
    canonical_url,
    dedupe_hash,
    detect_seniority,
    normalize_job,
    parse_posted_date,
)
from nighthunter.pipeline.salary import inr_to_lpa, parse_salary
from nighthunter.pipeline.scoring import apply_learning_bias, score_job
from nighthunter.pipeline.skills import (
    canonical_skill,
    coverage,
    extract_skills,
    gap_plan,
    load_taxonomy,
    normalize_skills,
)
from nighthunter.pipeline.triage import apply_deal_breakers, assess_trust


@pytest.mark.parametrize("text,low,high,currency,period", [
    ("12-18 LPA", 1200000, 1800000, "INR", "year"),
    ("CTC: 24 LPA", 2400000, 2400000, "INR", "year"),
    ("$120k-$150k", 120000, 150000, "USD", "year"),
    ("EUR 70,000 - 90,000 per year", 70000, 90000, "EUR", "year"),
    ("AED 20,000/month", 20000, 20000, "AED", "month"),
    ("£45,000", 45000, 45000, "GBP", "year"),
])
def test_salary_parsing(text, low, high, currency, period) -> None:
    result = parse_salary(text)
    assert result.currency == currency
    assert result.period == period
    assert result.min == pytest.approx(low, rel=0.02)
    assert result.max == pytest.approx(high, rel=0.02)


def test_salary_missing_returns_empty() -> None:
    result = parse_salary("Competitive salary, DOE")
    assert result.min is None and result.max is None
    assert result.currency == ""


def test_inr_to_lpa() -> None:
    assert inr_to_lpa(2_500_000) == pytest.approx(25.0)


@pytest.mark.parametrize("raw,countries,mode", [
    ("Remote - India", ["IN"], "remote"),
    ("Bengaluru, Karnataka", ["IN"], "unknown"),
    ("Bangalore", ["IN"], "unknown"),
    ("Remote (Worldwide)", [], "remote"),
    ("Hybrid - Hyderabad", ["IN"], "hybrid"),
    ("Gurgaon, India", ["IN"], "unknown"),
])
def test_geo_normalisation(raw, countries, mode) -> None:
    geo = normalize_location(raw)
    assert geo.work_mode == mode
    for country in countries:
        assert country in geo.countries


def test_city_aliases_collapse() -> None:
    assert normalize_location("Bangalore").cities == normalize_location("Bengaluru").cities
    assert normalize_location("Gurgaon, India").cities == ["Gurugram"]


def test_location_matches_preferences() -> None:
    geo = normalize_location("Remote - India")
    assert location_matches(geo, ["Remote - India"]) > 0.8
    assert location_matches(geo, ["Bengaluru"]) < 0.8
    assert location_matches(geo, []) < 1.0


def test_skills_taxonomy_and_extraction() -> None:
    taxonomy = load_taxonomy()
    assert len(taxonomy) >= 300
    skills = extract_skills("Built RAG pipelines in Python with FastAPI, k8s and Postgres")
    assert "python" in [skill.lower() for skill in skills]
    assert canonical_skill("reactjs") == "React"
    assert canonical_skill("not-a-real-skill-xyz") is None


def test_skill_coverage_and_gaps() -> None:
    covered, matched, missing = coverage(["python", "llm", "rag"], ["Python", "LLM", "Kubernetes"])
    assert 0 < covered < 1
    assert "Python" in matched or "python" in [m.lower() for m in matched]
    assert any("kubernetes" in item.lower() for item in missing)
    plan = gap_plan(missing)
    assert plan and all(isinstance(item, str) for item in plan)


def test_normalize_skills_dedupes_aliases() -> None:
    assert normalize_skills(["reactjs", "React", "python"]) == ["React", "Python"]


def test_canonical_helpers() -> None:
    assert canonical_company("Aurora Labs Pvt Ltd") == "aurora labs"
    assert canonical_company("Aurora Labs") == "aurora labs"
    assert canonical_url("https://Example.com/jobs/1/?utm_source=x#frag") == \
        "https://example.com/jobs/1"
    assert detect_seniority("Senior AI Engineer") == "senior"
    assert detect_seniority("Engineering Intern") in {"intern", "junior"}
    assert dedupe_hash("Aurora Labs", "Senior AI Engineer", "Remote - India")


@pytest.mark.parametrize("raw,delta_days", [("3 days ago", 3), ("today", 0), ("2 weeks ago", 14)])
def test_parse_posted_date_relative(raw, delta_days) -> None:
    parsed = parse_posted_date(raw)
    assert parsed is not None
    assert abs((utcnow() - parsed).days - delta_days) <= 1


def test_parse_posted_date_absolute_and_iso() -> None:
    assert parse_posted_date("2026-01-15") is not None
    assert parse_posted_date("2026-01-15T10:00:00Z").tzinfo is not None
    assert parse_posted_date("not a date") is None
    assert parse_posted_date(None) is None


def test_normalize_job_from_raw() -> None:
    raw = RawJob(source="demo", title="Senior AI Engineer", company="Aurora Labs",
                 location="Remote - India", description="Python, LLM and RAG. " * 20,
                 url="https://example.com/jobs/1", salary_raw="28-36 LPA",
                 posted_raw="2 days ago")
    job = normalize_job(raw)
    assert job["title"] == "Senior AI Engineer"
    assert job["company"] == "aurora labs" or job["company"] == "Aurora Labs"
    assert job["work_mode"] == "remote"
    assert job["salary_min"] and job["salary_currency"] == "INR"
    assert "python" in [skill.lower() for skill in job["skills"]]
    assert job["seniority"] == "senior"
    assert job["dedupe_hash"]


def test_dedupe_merges_same_role_across_sources() -> None:
    first = {"title": "Senior AI Engineer", "company": "aurora labs", "location": "Remote - India",
             "url": "https://a.example/1", "source": "greenhouse", "description": "Python LLM"}
    second = dict(first, url="https://b.example/2", source="lever", apply_url="https://b.example/2")
    assert is_duplicate(first, second)
    merged = dedupe_jobs([first, second])
    assert len(merged) == 1
    assert merged[0]["report_count"] == 2
    assert merged[0]["also_seen_on"] == ["greenhouse"]


def test_dedupe_keeps_different_roles() -> None:
    a = {"title": "Senior AI Engineer", "company": "aurora labs", "location": "Remote"}
    b = {"title": "Accountant", "company": "other co", "location": "Chennai"}
    assert not is_duplicate(a, b)
    assert fuzzy_similarity("python engineer", "python engineer") == pytest.approx(1.0)


def test_merge_job_prefers_direct_apply_url() -> None:
    keep = {"title": "X", "company": "c", "sources": ["a"], "trust_score": 80,
            "apply_url": ""}
    other = {"title": "X", "company": "c", "sources": ["b"], "trust_score": 90,
             "apply_url": "https://direct.example/apply"}
    merged = merge_job(keep, other)
    assert merged["apply_url"] == "https://direct.example/apply"
    assert merged["report_count"] == 2


def test_scam_detection_fixture() -> None:
    job = {"company": "QuickCash", "title": "Data Entry",
           "description": "Pay a refundable registration fee of Rs 2500. Contact on WhatsApp only."}
    result = assess_trust(job)
    assert result.trust_score < 60
    assert result.scam_flags
    assert any("fee" in flag for flag in result.scam_flags)


def test_honest_job_is_trusted() -> None:
    job = {"company": "Aurora Labs", "title": "Senior AI Engineer",
           "description": "Build RAG pipelines and evaluation harnesses in Python. " * 6,
           "posted_at": utcnow() - timedelta(days=2)}
    result = assess_trust(job)
    assert result.trust_score >= 80
    assert not result.scam_flags


def test_ghost_signals_for_evergreen_posting() -> None:
    job = {"company": "Ghostly Corp", "title": "Senior Developer",
           "description": "Evergreen opportunity. We are always looking for great talent "
                          "to join our talent pool for future roles. " * 3}
    result = assess_trust(job)
    assert result.ghost_score >= 30
    assert result.ghost_flags


def test_old_posting_ages_into_ghost() -> None:
    job = {"company": "Slow Co", "title": "Engineer",
           "description": "A detailed posting. " * 20,
           "posted_at": utcnow() - timedelta(days=90)}
    assert assess_trust(job).ghost_score >= 25


def test_deal_breakers_block_avoid_skills() -> None:
    reasons = apply_deal_breakers({"title": "X", "description": "We use PHP"},
                                  {"avoid_skills": ["PHP"]})
    assert reasons


def test_score_job_is_explainable(settings, demo_resume, prefs) -> None:
    job = {"title": "Senior AI Engineer", "company": "Aurora Labs",
           "location": "Remote - India", "work_mode": "remote", "countries": ["IN"],
           "skills": ["Python", "LLM", "RAG", "FastAPI"], "seniority": "senior",
           "description": "Python LLM RAG FastAPI. " * 20,
           "salary_min": 2800000, "salary_max": 3600000, "salary_currency": "INR",
           "salary_period": "year", "posted_at": utcnow() - timedelta(days=2),
           "trust_score": 92, "ghost_score": 5}
    profile = {"seniority": "senior", "skills": [{"name": "Python"}, {"name": "LLM"},
                                                 {"name": "RAG"}, {"name": "FastAPI"}]}
    result = score_job(job, profile, prefs)
    assert 0 <= result["score"] <= 100
    assert result["score"] > 60
    assert result["bucket"] in {"target", "reach", "safety"}
    assert result["why"] and isinstance(result["breakdown"], dict)
    assert result["confidence"] > 0


def test_score_job_penalises_mismatch(prefs) -> None:
    job = {"title": "Accountant", "company": "Ledger Co", "location": "Chennai",
           "work_mode": "onsite", "skills": ["Excel"], "seniority": "junior",
           "description": "Bookkeeping and tax filing. " * 10}
    profile = {"seniority": "senior", "skills": [{"name": "Python"}]}
    mismatch = score_job(job, profile, prefs)
    good = {"title": "Senior AI Engineer", "company": "Aurora Labs",
            "location": "Remote - India", "work_mode": "remote", "countries": ["IN"],
            "skills": ["Python", "LLM"], "seniority": "senior",
            "description": "Python LLM. " * 20, "salary_min": 3000000,
            "salary_max": 3600000, "salary_currency": "INR", "salary_period": "year"}
    assert mismatch["score"] < score_job(good, profile, prefs)["score"]


def test_learning_bias_moves_the_score() -> None:
    base = {"score": 70.0, "title": "Senior AI Engineer"}
    biased = apply_learning_bias(dict(base), {"title_weights": {"ai engineer": 6}})
    assert biased["score"] == pytest.approx(76.0)
    assert biased["learning_applied"]


def test_learning_bias_ignores_empty_model() -> None:
    base = {"score": 70.0, "title": "X"}
    assert apply_learning_bias(dict(base), None) == base
