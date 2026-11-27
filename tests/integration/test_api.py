"""REST surface: health, job board, tailoring, exports, settings and pipeline."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from nighthunter.api.app import create_app
from nighthunter.graph.hunt_graph import HuntOptions, run_hunt

PREFS = {"roles": ["Senior AI Engineer"], "locations": ["Remote - India"],
         "must_have_skills": ["Python", "LLM"], "salary_floor": 2000000,
         "salary_currency": "INR", "salary_period": "year"}


@pytest.fixture()
def hunted(settings, demo_resume):
    import asyncio

    asyncio.run(run_hunt(HuntOptions(mode="A", is_demo=True, prefs=PREFS,
                                     json_resume=demo_resume), settings))
    return settings


@pytest.fixture()
def client(hunted):
    with TestClient(create_app(hunted)) as api:
        yield api


def test_health_and_version(client) -> None:
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    body = health.json()
    assert body["status"] in {"ok", "degraded"}
    assert client.get("/api/v1/version").json()["version"]


def test_agents_endpoint_lists_eighteen(client) -> None:
    payload = client.get("/api/v1/agents").json()
    agents = payload["agents"] if isinstance(payload, dict) else payload
    assert len(agents) == 18


def test_job_board_and_detail(client) -> None:
    listed = client.get("/api/v1/jobs", params={"limit": 50})
    assert listed.status_code == 200
    body = listed.json()
    jobs = body["jobs"] if isinstance(body, dict) else body
    assert len(jobs) >= 10
    top = jobs[0]
    assert top["title"] and top["score"] >= jobs[-1]["score"] - 100
    assert "why" in top and "breakdown" in top

    detail = client.get(f"/api/v1/jobs/{top['id']}")
    assert detail.status_code == 200
    assert detail.json()["description"]
    assert client.get("/api/v1/jobs/999999").status_code == 404


def test_filters_and_feedback(client) -> None:
    remote = client.get("/api/v1/jobs", params={"remote": True, "min_score": 0})
    assert remote.status_code == 200
    job_id = remote.json()["jobs"][0]["id"]
    liked = client.post(f"/api/v1/jobs/{job_id}/feedback", json={"action": "like"})
    assert liked.status_code == 200 and liked.json()["ok"]
    assert client.post("/api/v1/jobs/999999/feedback",
                       json={"action": "like"}).status_code == 404
    assert client.post(f"/api/v1/jobs/{job_id}/feedback", json={"action": "nope"}).status_code == 422


def test_tailor_and_export(client) -> None:
    job_id = client.get("/api/v1/jobs").json()["jobs"][0]["id"]
    tailored = client.post("/api/v1/tailor", json={"job_id": job_id})
    assert tailored.status_code == 200
    payload = tailored.json()
    assert payload["artifact_id"] and payload["json_resume"]["work"]
    assert payload["keyword_coverage"] >= 0

    exported = client.post(f"/api/v1/artifacts/{payload['artifact_id']}/export",
                           params={"fmt": "pdf,docx,md"})
    assert exported.status_code == 200
    files = exported.json()
    written = files.get("files") or files
    assert set(written) == {"pdf", "docx", "md"}
    assert client.post(f"/api/v1/artifacts/{payload['artifact_id']}/export",
                       params={"fmt": "exe"}).status_code == 400


def test_artifacts_and_briefing(client) -> None:
    artifacts = client.get("/api/v1/artifacts").json()
    assert artifacts and artifacts[0]["title"]
    briefing = client.get("/api/v1/briefings/latest").json()
    assert briefing["headline"]
    assert briefing["apply_plan"] is not None


def test_pipeline_endpoints(client) -> None:
    pipeline = client.get("/api/v1/pipeline")
    assert pipeline.status_code == 200
    ics = client.get("/api/v1/pipeline/ics")
    assert ics.status_code == 200
    assert "BEGIN:VCALENDAR" in ics.text


def test_insights_and_settings(client) -> None:
    insights = client.get("/api/v1/insights").json()
    assert insights
    settings_payload = client.get("/api/v1/settings").json()
    patched = client.patch("/api/v1/settings", json={"weights": {"skills": 40}})
    assert patched.status_code == 200
    assert settings_payload


def test_sources_toggle(client) -> None:
    sources = client.get("/api/v1/sources").json()
    rows = sources["sources"] if isinstance(sources, dict) else sources
    assert rows
    source_id = rows[0]["id"]
    toggled = client.post(f"/api/v1/sources/{source_id}/toggle", json={"enabled": False})
    assert toggled.status_code == 200
    assert toggled.json()["enabled"] is False


def test_resume_upload_validation(client) -> None:
    bad = client.post("/api/v1/resume", files={"file": ("cv.exe", b"MZ", "application/octet-stream")})
    assert bad.status_code in {400, 415, 422}
    good = client.post("/api/v1/resume",
                       files={"file": ("cv.txt", b"Aarav Menon\nSenior AI Engineer\nPython, LLM",
                                       "text/plain")})
    assert good.status_code == 200


def test_demo_hunt_can_be_started(client) -> None:
    started = client.post("/api/v1/hunts/demo", json={"mode": "A", "prefs": PREFS})
    assert started.status_code == 200
    assert started.json()["hunt_id"]
