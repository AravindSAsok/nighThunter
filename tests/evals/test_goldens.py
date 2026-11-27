"""Golden-set evals run offline with the mock LLM and must meet their gates."""

from __future__ import annotations

import asyncio
import json

from nighthunter.core.config import REPO_ROOT
from nighthunter.evaluation import run_all

DATA = REPO_ROOT / "data" / "evals"
_REPORT: dict | None = None


def eval_report() -> dict:
    global _REPORT
    if _REPORT is None:
        _REPORT = asyncio.run(run_all())
    return _REPORT


def test_golden_files_have_enough_cases() -> None:
    ranking = json.loads((DATA / "ranking.json").read_text(encoding="utf-8"))
    scam = json.loads((DATA / "scam_ghost.json").read_text(encoding="utf-8"))
    resumes = json.loads((DATA / "resumes.json").read_text(encoding="utf-8"))
    assert len(ranking) >= 10
    assert len(scam) >= 20
    assert len(resumes) >= 15


def test_ranking_beats_the_baseline() -> None:
    report = eval_report()
    ranking = report["ranking"]
    assert ranking["ndcg"] >= 0.7
    assert ranking["spearman"] >= 0.5


def test_scam_and_ghost_detection() -> None:
    report = eval_report()
    assert report["triage"]["scam_f1"] >= 0.7
    assert report["triage"]["ghost_f1"] >= 0.7


def test_resume_parsing_and_truthfulness() -> None:
    report = eval_report()
    assert report["resume"]["accuracy"] >= 0.8
    assert report["truthfulness"]["passed"] is True
    assert report["injection"]["accuracy"] >= 0.9


def test_eval_suite_overall() -> None:
    assert eval_report()["ok"] is True
