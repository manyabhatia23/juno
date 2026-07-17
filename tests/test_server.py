"""Tests for the FastAPI REST server in :mod:`agora.server`.

Every endpoint is exercised through :class:`fastapi.testclient.TestClient`
against a project seeded under ``tmp_path``. The persona chat endpoint routes
through ``agora.server.build_llm``, which these tests monkeypatch to a scripted
:class:`~agora.llm.base.FakeLLM` so nothing touches the Claude CLI. Background
jobs run real ``python -m agora`` subprocesses against the seeded project.
"""

from __future__ import annotations

import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import agora.server as server
from agora.llm.base import FakeLLM
from agora.server import create_app
from agora.store.db import connect
from agora.store.deliverables import DeliverableStore
from agora.store.evidence import EvidenceStore
from agora.store.insights import ReportStore, ThemeStore
from agora.store.personas import PersonaStore
from agora.store.research import BriefStore, SegmentStore
from agora.store.social_pulse import SocialPulseStore
from agora.store.studies import StudyStore, TranscriptStore
from agora.types import Brief, Deliverable, Evidence, Persona, Report


def _profile(name: str) -> dict:
    """Build a persona profile with the fields the list view surfaces."""
    return {
        "name": name,
        "age": 41,
        "occupation": {"title": "Operations lead", "description": "Runs logistics."},
        "quote": "Show me the numbers.",
    }


def _seed(project: Path) -> None:
    """Seed a project with one of every store's records for endpoint tests."""
    conn = connect(project / "agora.db")
    try:
        EvidenceStore(conn).add(
            [Evidence(id="evi_1", source_type="file", text="Pricing pressure is real.")]
        )

        from agora.types import Segment

        BriefStore(conn).save(
            Brief(
                id="brf_1",
                company="Acme",
                markdown="# Market Brief\n\nPricing pressure.",
                meta={"mode": "deep"},
            )
        )
        SegmentStore(conn).save_many(
            [
                Segment(
                    id="seg_1",
                    brief_id="brf_1",
                    name="Solo builders",
                    description="Independent operators.",
                    jtbd="Ship fast without lock-in.",
                )
            ]
        )

        persona_store = PersonaStore(conn)
        persona_store.save(
            Persona(
                id="per_active",
                name="Dana Reyes",
                profile=_profile("Dana Reyes"),
                segment_id="seg_1",
                status="active",
                calibration={"adherence": 0.9, "consistency": 0.85},
            )
        )
        persona_store.save(
            Persona(
                id="per_draft",
                name="Sam Cole",
                profile=_profile("Sam Cole"),
                status="draft",
            )
        )
        persona_store.save(
            Persona(
                id="per_rej",
                name="Lee Park",
                profile=_profile("Lee Park"),
                status="rejected",
            )
        )

        from agora.types import Study, Theme, Transcript

        StudyStore(conn).create(
            Study(
                id="stu_1",
                kind="interview",
                goal="Understand pricing objections",
                guide=["What matters most in pricing?"],
                persona_ids=["per_active"],
                status="complete",
            )
        )
        TranscriptStore(conn).save(
            Transcript(
                id="tra_1",
                study_id="stu_1",
                persona_id="per_active",
                turns=[
                    {"role": "moderator", "text": "What matters most in pricing?"},
                    {"role": "persona", "text": "Transparency and no lock-in."},
                ],
                status="complete",
            )
        )
        ThemeStore(conn).save_many(
            [
                Theme(
                    id="thm_1",
                    study_id="stu_1",
                    label="Price transparency",
                    description="Users want clear pricing.",
                    quotes=[
                        {
                            "persona_id": "per_active",
                            "transcript_id": "tra_1",
                            "turn_idx": 1,
                            "text": "Transparency and no lock-in.",
                        }
                    ],
                    support=1,
                    agreement=1.0,
                )
            ]
        )
        ReportStore(conn).save(
            Report(id="rep_1", study_id="stu_1", markdown="# Report\n\nTransparency wins.")
        )

        DeliverableStore(conn).save(
            Deliverable(
                id="del_1",
                kind="exec_memo",
                markdown="# Exec Memo\n\nRecommendation.",
                study_id="stu_1",
                gate={"verdict": "PASS", "composite": 88, "vetoes": []},
                meta={"revision_of": "del_0"},
            )
        )

        from agora.types import SocialPulse

        SocialPulseStore(conn).save(
            SocialPulse(
                id="sop_1",
                query="acme widgets",
                markdown="# Social Pulse\n\nMostly positive.",
                stats={"total_mentions_deduped": 17, "directional": True},
                window_days=14,
            )
        )
    finally:
        conn.close()


@pytest.fixture()
def seeded_client(tmp_path: Path) -> TestClient:
    """A TestClient over a fully seeded project."""
    project = tmp_path / "proj"
    project.mkdir()
    _seed(project)
    return TestClient(create_app(project))


@pytest.fixture()
def empty_client(tmp_path: Path) -> TestClient:
    """A TestClient over an empty project (db created on first request)."""
    project = tmp_path / "empty"
    project.mkdir()
    return TestClient(create_app(project))


def test_status_reports_counts(seeded_client: TestClient) -> None:
    """``GET /api/status`` returns byte-exact counts across every store."""
    body = seeded_client.get("/api/status").json()

    assert body["evidence"] == 1
    assert body["briefs"] == 1
    assert body["personas"] == {"active": 1, "draft": 1, "rejected": 1}
    assert body["studies"] == 1
    assert body["transcripts"] == 1
    assert body["themes"] == 1
    assert body["reports"] == 1
    assert body["deliverables"] == 1
    assert body["pulses"] == 1
    assert body["company"] == "Acme"
    assert body["project"].endswith("proj")


def test_status_empty_project_has_null_company(empty_client: TestClient) -> None:
    """An empty project reports zero counts and a null company."""
    body = empty_client.get("/api/status").json()

    assert body["briefs"] == 0
    assert body["personas"] == {"active": 0, "draft": 0, "rejected": 0}
    assert body["company"] is None


def test_briefs_list_and_latest(seeded_client: TestClient) -> None:
    """Briefs list carries mode; latest returns the full brief."""
    listed = seeded_client.get("/api/briefs").json()
    assert listed == [
        {"id": "brf_1", "company": "Acme", "created_at": listed[0]["created_at"], "mode": "deep"}
    ]

    latest = seeded_client.get("/api/briefs/latest").json()
    assert latest["id"] == "brf_1"
    assert latest["company"] == "Acme"
    assert latest["markdown"].startswith("# Market Brief")
    assert latest["meta"] == {"mode": "deep"}


def test_brief_by_id_and_missing(seeded_client: TestClient) -> None:
    """A known brief resolves; an unknown one is a 404 with a detail."""
    assert seeded_client.get("/api/briefs/brf_1").json()["id"] == "brf_1"

    missing = seeded_client.get("/api/briefs/nope")
    assert missing.status_code == 404
    assert "detail" in missing.json()


def test_briefs_latest_404_when_empty(empty_client: TestClient) -> None:
    """``GET /api/briefs/latest`` is a 404 when no briefs exist."""
    response = empty_client.get("/api/briefs/latest")
    assert response.status_code == 404
    assert "detail" in response.json()


def test_personas_list_detail_and_segment_name(seeded_client: TestClient) -> None:
    """Personas list surfaces segment name, occupation, age; detail adds profile."""
    listed = seeded_client.get("/api/personas").json()
    active = next(item for item in listed if item["id"] == "per_active")
    assert active["name"] == "Dana Reyes"
    assert active["status"] == "active"
    assert active["version"] == 1
    assert active["segment_name"] == "Solo builders"
    assert active["occupation"] == "Operations lead"
    assert active["age"] == 41
    assert active["calibration"]["adherence"] == 0.9

    filtered = seeded_client.get("/api/personas", params={"status": "active"}).json()
    assert [item["id"] for item in filtered] == ["per_active"]

    detail = seeded_client.get("/api/personas/per_active").json()
    assert detail["profile"]["quote"] == "Show me the numbers."
    assert detail["provenance"] == []

    assert seeded_client.get("/api/personas/ghost").status_code == 404


def test_persona_chat_appends_turns(
    seeded_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Chat returns the persona reply and the appended conversation turns."""
    monkeypatch.setattr(
        server, "build_llm", lambda config, conn: FakeLLM(["Transparency, always."])
    )

    response = seeded_client.post(
        "/api/personas/per_active/chat",
        json={"message": "What do you value in pricing?", "turns": []},
    )
    body = response.json()

    assert body["reply"] == "Transparency, always."
    assert len(body["turns"]) == 2
    assert body["turns"][0] == {
        "role": "moderator",
        "text": "What do you value in pricing?",
    }
    assert body["turns"][1] == {"role": "persona", "text": "Transparency, always."}


def test_persona_chat_unknown_persona_404(
    seeded_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Chatting with an unknown persona is a 404."""
    monkeypatch.setattr(server, "build_llm", lambda config, conn: FakeLLM(["unused"]))
    response = seeded_client.post("/api/personas/ghost/chat", json={"message": "hi", "turns": []})
    assert response.status_code == 404


def test_studies_list_detail_themes_report(seeded_client: TestClient) -> None:
    """Studies expose panel counts, transcripts, themes, and the report."""
    listed = seeded_client.get("/api/studies").json()
    assert listed == [
        {
            "id": "stu_1",
            "kind": "interview",
            "goal": "Understand pricing objections",
            "status": "complete",
            "created_at": listed[0]["created_at"],
            "persona_count": 1,
            "transcript_count": 1,
            "has_report": True,
        }
    ]

    detail = seeded_client.get("/api/studies/stu_1").json()
    assert detail["study"]["id"] == "stu_1"
    assert detail["study"]["persona_count"] == 1
    assert len(detail["transcripts"]) == 1
    transcript = detail["transcripts"][0]
    assert transcript["persona_id"] == "per_active"
    assert transcript["persona_name"] == "Dana Reyes"
    assert transcript["status"] == "complete"
    assert len(transcript["turns"]) == 2

    themes = seeded_client.get("/api/studies/stu_1/themes").json()
    assert themes[0]["label"] == "Price transparency"
    assert themes[0]["support"] == 1
    assert themes[0]["agreement"] == 1.0
    assert themes[0]["quotes"][0]["text"] == "Transparency and no lock-in."

    report = seeded_client.get("/api/studies/stu_1/report").json()
    assert report["id"] == "rep_1"
    assert report["markdown"].startswith("# Report")


def test_study_detail_and_report_404s(seeded_client: TestClient, empty_client: TestClient) -> None:
    """Unknown studies 404; a study without a report 404s on its report."""
    assert seeded_client.get("/api/studies/ghost").status_code == 404
    assert empty_client.get("/api/studies/ghost/report").status_code == 404


def test_deliverables_list_and_detail(seeded_client: TestClient) -> None:
    """Deliverables list carries gate verdict/composite; detail adds markdown."""
    listed = seeded_client.get("/api/deliverables").json()
    assert listed == [
        {
            "id": "del_1",
            "kind": "exec_memo",
            "created_at": listed[0]["created_at"],
            "verdict": "PASS",
            "composite": 88,
            "revision_of": "del_0",
        }
    ]

    detail = seeded_client.get("/api/deliverables/del_1").json()
    assert detail["markdown"].startswith("# Exec Memo")
    assert detail["gate"]["verdict"] == "PASS"
    assert detail["meta"]["revision_of"] == "del_0"

    assert seeded_client.get("/api/deliverables/ghost").status_code == 404


def test_pulses_list_and_detail(seeded_client: TestClient) -> None:
    """Pulses list surfaces relevance and directional flag; detail adds stats."""
    listed = seeded_client.get("/api/pulses").json()
    assert listed == [
        {
            "id": "sop_1",
            "query": "acme widgets",
            "window_days": 14,
            "created_at": listed[0]["created_at"],
            "total_relevant": 17,
            "directional": True,
        }
    ]

    detail = seeded_client.get("/api/pulses/sop_1").json()
    assert detail["stats"]["total_mentions_deduped"] == 17
    assert detail["markdown"].startswith("# Social Pulse")

    assert seeded_client.get("/api/pulses/ghost").status_code == 404


def test_job_allowlisted_argv_runs_to_completion(seeded_client: TestClient) -> None:
    """An allowlisted job spawns, runs, and completes with returncode 0."""
    created = seeded_client.post("/api/jobs", json={"argv": ["personas", "list"]})
    assert created.status_code == 200
    body = created.json()
    assert body["status"] == "running"
    assert body["argv"] == ["personas", "list"]
    job_id = body["id"]

    record = None
    for _ in range(200):
        record = seeded_client.get(f"/api/jobs/{job_id}").json()
        if record["status"] in {"completed", "failed"}:
            break
        time.sleep(0.1)

    assert record is not None
    assert record["status"] == "completed", record["output_tail"]
    assert record["returncode"] == 0
    assert record["finished_at"] is not None

    listed = seeded_client.get("/api/jobs").json()
    assert listed[0]["id"] == job_id


def test_job_rejects_non_allowlisted_subcommand(seeded_client: TestClient) -> None:
    """A subcommand outside the allowlist is a 400."""
    response = seeded_client.post("/api/jobs", json={"argv": ["status"]})
    assert response.status_code == 400
    assert "detail" in response.json()


def test_job_rejects_injected_project_flag(seeded_client: TestClient) -> None:
    """The server injects the project flag, so argv carrying it is a 400."""
    response = seeded_client.post("/api/jobs", json={"argv": ["personas", "list", "-p", "/tmp"]})
    assert response.status_code == 400

    long_flag = seeded_client.post(
        "/api/jobs", json={"argv": ["personas", "list", "--project=/tmp"]}
    )
    assert long_flag.status_code == 400


def test_cors_preflight_allows_dev_origin(seeded_client: TestClient) -> None:
    """A CORS preflight from the Vite dev origin is allowed."""
    response = seeded_client.options(
        "/api/status",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_spa_fallback_serves_index(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """With a built bundle present, non-/api GETs fall back to index.html."""
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<!doctype html><title>Agora</title>", encoding="utf-8")
    monkeypatch.setattr(server, "_resolve_dist_dir", lambda: dist)

    project = tmp_path / "proj"
    project.mkdir()
    _seed(project)
    client = TestClient(create_app(project))

    root = client.get("/")
    assert root.status_code == 200
    assert "Agora" in root.text

    spa_route = client.get("/personas/per_active")
    assert spa_route.status_code == 200
    assert "Agora" in spa_route.text

    # /api paths still resolve to JSON, not the SPA shell.
    assert client.get("/api/status").json()["briefs"] == 1
    assert client.get("/api/unknown").status_code == 404
