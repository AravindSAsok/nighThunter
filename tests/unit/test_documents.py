"""Documents: parsing every résumé format, rendering, and the Truthfulness Guard."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from nighthunter.core.security import validate_upload
from nighthunter.documents.resume_parse import (
    build_profile,
    extract_text,
    github_signals,
    infer_seniority,
    parse_resume,
    parse_resume_text,
    synthetic_profile,
)
from nighthunter.documents.resume_render import (
    export_resume,
    render_markdown,
    write_docx,
    write_pdf,
)
from nighthunter.documents.truthfulness import (
    grounding_corpus,
    guard_and_clean,
    verify_tailored,
)

PLAIN = """Aarav Menon
Senior AI Engineer | aarav.menon@example.com

Summary
Senior AI engineer with 7 years building production ML and LLM systems.

Experience
Fable Software - Senior AI Engineer (2021 - Present)
- Built a RAG assistant that cut support handling time by 35%
Nimbus Cloud - Machine Learning Engineer (2018 - 2021)
- Shipped a churn model that improved retention by 8%

Skills
Python, PyTorch, LLM, RAG, FastAPI

Education
B.Tech Computer Science, NIT Calicut, 2014 - 2018
"""


def test_parse_plain_text_resume() -> None:
    parsed = parse_resume_text(PLAIN)
    assert parsed["basics"]["name"] == "Aarav Menon"
    assert parsed["basics"]["email"] == "aarav.menon@example.com"
    assert len(parsed["work"]) >= 2
    assert any(skill["name"].lower() == "python" for skill in parsed["skills"])
    assert parsed["education"]


def test_extract_text_handles_txt_and_markdown(tmp_path: Path) -> None:
    text, fmt = extract_text(PLAIN.encode("utf-8"), "resume.txt")
    assert fmt == "txt" and "Aarav" in text
    md = tmp_path / "resume.md"
    md.write_text(PLAIN, encoding="utf-8")
    _, md_format = extract_text(md.read_bytes(), "resume.md")
    assert md_format in {"md", "markdown", "text"}


def test_parse_json_resume_roundtrip(demo_resume) -> None:
    parsed, fmt = parse_resume(json.dumps(demo_resume).encode("utf-8"), "resume.json")
    assert fmt == "jsonresume"
    assert parsed["basics"]["name"] == demo_resume["basics"]["name"]


def test_parse_pdf_roundtrip(tmp_path: Path) -> None:
    pdf = write_pdf(PLAIN, tmp_path / "resume.pdf", title="Résumé")
    data = pdf.read_bytes()
    parsed, fmt = parse_resume(data, "resume.pdf")
    assert fmt == "pdf"
    assert parsed["basics"]["name"].startswith("Aarav")


def test_parse_docx_roundtrip(tmp_path: Path) -> None:
    docx = write_docx(PLAIN, tmp_path / "resume.docx")
    parsed, fmt = parse_resume(docx.read_bytes(), "resume.docx")
    assert fmt == "docx"
    assert "Aarav" in parsed["basics"]["name"]


def test_build_profile_enriches_skills_and_weak_spots(demo_resume) -> None:
    profile = build_profile(demo_resume)
    assert profile["seniority"]
    assert profile["years_experience"] > 0
    assert profile["skills"] and all("name" in skill for skill in profile["skills"])
    assert isinstance(profile["weak_spots"], list)


def test_synthetic_profile_for_modes_c_and_d(prefs) -> None:
    profile = synthetic_profile(prefs)
    assert profile["skills"]
    names = [skill["name"].lower() for skill in profile["skills"]]
    assert "python" in names
    assert profile["headline"]
    empty = synthetic_profile({})
    assert empty["json_resume"] is not None and empty["weak_spots"] is not None


def test_infer_seniority() -> None:
    assert infer_seniority(9, ["Senior Engineer"]) == "senior"
    assert infer_seniority(1, ["Intern"]) == "junior"
    assert infer_seniority(4, ["Engineer"]) in {"mid", "senior"}


def test_github_signals_is_fail_soft_offline() -> None:
    # No network in tests: the helper must return an empty, safe payload.
    result = github_signals("")
    assert isinstance(result, dict)
    assert result.get("username", "") in {"", None}


def test_render_markdown_contains_contact_and_roles(demo_resume) -> None:
    text = render_markdown(demo_resume)
    assert demo_resume["basics"]["name"] in text
    assert "Experience" in text or "EXPERIENCE" in text


def test_export_resume_writes_all_formats(tmp_path: Path, demo_resume) -> None:
    written = export_resume(demo_resume, tmp_path, stem="cv", formats=("pdf", "docx", "md"))
    assert set(written) == {"pdf", "docx", "md"}
    for path in written.values():
        assert Path(path).exists() and Path(path).stat().st_size > 0


def test_export_flags_ungrounded_text(tmp_path: Path, demo_resume) -> None:
    from nighthunter.documents.truthfulness import GroundingReport

    report = GroundingReport(ok=False, violations=["Employer not in source résumé: Fake Co"])
    written = export_resume(demo_resume, tmp_path, stem="flagged", formats=("md",), report=report)
    body = Path(written["md"]).read_text(encoding="utf-8")
    assert "FLAGGED" in body


def test_grounding_corpus_includes_employers(demo_resume) -> None:
    corpus = grounding_corpus(demo_resume)
    assert demo_resume["work"][0]["name"].lower() in corpus


def test_truthfulness_accepts_honest_rewrite(demo_resume) -> None:
    tailored = json.loads(json.dumps(demo_resume))
    tailored["basics"]["summary"] = "Senior AI engineer focused on production LLM systems."
    report = verify_tailored(tailored, demo_resume)
    assert report.ok
    assert report.violations == []


def test_truthfulness_flags_invented_content(demo_resume) -> None:
    tailored = json.loads(json.dumps(demo_resume))
    tailored["work"].append({"name": "Imaginary Corp", "position": "VP of AI",
                             "startDate": "2019-01", "endDate": "2020-01",
                             "highlights": ["Grew revenue by 1200%"]})
    tailored["education"].append({"institution": "Oxford University", "studyType": "PhD"})
    tailored["skills"].append({"name": "Quantum Assembly"})
    report = verify_tailored(tailored, demo_resume)
    assert not report.ok
    joined = " ".join(report.violations).lower()
    assert "imaginary corp" in joined or "employer" in joined
    assert "oxford" in joined or "degree" in joined


def test_guard_strips_invented_employers(demo_resume) -> None:
    tailored = json.loads(json.dumps(demo_resume))
    tailored["work"].append({"name": "Imaginary Corp", "position": "VP of AI",
                             "startDate": "2019-01", "endDate": "2020-01",
                             "highlights": ["Did impossible things"]})
    cleaned, report = guard_and_clean(tailored, demo_resume)
    assert all("Imaginary" not in item["name"] for item in cleaned["work"])
    assert report.stripped or not report.ok


def test_upload_validation_for_resume_files() -> None:
    assert validate_upload("cv.pdf", 2048).ok
    assert not validate_upload("cv.png", 2048).ok


@pytest.mark.parametrize("filename", ["resume.pdf", "resume.docx", "resume.txt", "resume.md",
                                      "resume.json"])
def test_every_supported_resume_extension(filename: str) -> None:
    assert validate_upload(filename, 100).ok
