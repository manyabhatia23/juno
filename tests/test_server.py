"""Tests for the FastAPI REST server in :mod:`agora.server`.

Every endpoint is exercised through :class:`fastapi.testclient.TestClient`
against a project seeded under ``tmp_path``. The persona chat endpoint routes
through ``agora.server.build_llm``, which these tests monkeypatch to a scripted
:class:`~agora.llm.base.FakeLLM` so nothing touches the Claude CLI. Background
jobs run real ``python -m agora`` subprocesses against the seeded project.
"""

from __future__ import annotations

import logging
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import agora.server as server
from agora.config import Config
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
from agora.store.validations import ValidationStore
from agora.types import (
    Brief,
    Deliverable,
    Evidence,
    Persona,
    Report,
    Study,
    Theme,
    Transcript,
    Validation,
)
from conftest import make_persona, make_profile

_PERSONA_PROFILE_OVERRIDES: dict[str, object] = {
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
                profile=make_profile("Dana Reyes", **_PERSONA_PROFILE_OVERRIDES),
                segment_id="seg_1",
                status="active",
                calibration={"adherence": 0.9, "consistency": 0.85},
            )
        )
        persona_store.save(
            Persona(
                id="per_draft",
                name="Sam Cole",
                profile=make_profile("Sam Cole", **_PERSONA_PROFILE_OVERRIDES),
                status="draft",
            )
        )
        persona_store.save(
            Persona(
                id="per_rej",
                name="Lee Park",
                profile=make_profile("Lee Park", **_PERSONA_PROFILE_OVERRIDES),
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
                gate={
                    "verdict": "PASS",
                    "composite": 88,
                    "vetoes": [],
                    "decision_readiness": "HYPOTHESIS ONLY",
                    "decision_readiness_reasons": [
                        "derived from synthetic personas; not validated with real humans"
                    ],
                },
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

        ValidationStore(conn).save(
            Validation(
                id="val_1",
                project_id="proj",
                question="Rate the appeal 1-5",
                scale_min=1,
                scale_max=5,
                simulated_responses=[4.0, 5.0, 3.0],
                real_responses=[4.0, 5.0, 3.0, 4.0],
                t_stat=0.12,
                t_pvalue=0.9,
                ks_stat=0.25,
                ks_pvalue=0.98,
                same_distribution=True,
                n_simulated=3,
                n_real=4,
                meta={
                    "verdict": "insufficient_power",
                    "interpretation": "Insufficient power to validate (n=3 simulated personas).",
                    "effect_size": 0.05,
                },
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
    assert body["personas"] == {"active": 1, "draft": 1, "rejected": 1, "sample": 0}
    assert body["studies"] == 1
    assert body["transcripts"] == 1
    assert body["themes"] == 1
    assert body["reports"] == 1
    assert body["deliverables"] == 1
    assert body["pulses"] == 1
    assert body["validation_count"] == 1
    assert body["company"] == "Acme"
    assert body["project"].endswith("proj")


def test_status_empty_project_has_null_company(empty_client: TestClient) -> None:
    """An empty project reports zero counts and a null company."""
    body = empty_client.get("/api/status").json()

    assert body["briefs"] == 0
    assert body["personas"] == {"active": 0, "draft": 0, "rejected": 0, "sample": 0}
    assert body["validation_count"] == 0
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


def test_theme_readiness_uses_interviewed_not_enrolled(tmp_path: Path) -> None:
    """Decision-readiness breadth uses interviewed personas, not the enrolled roster."""
    project = tmp_path / "proj"
    conn = connect(project / "agora.db")
    try:
        StudyStore(conn).create(
            Study(
                id="stu_p",
                kind="interview",
                goal="adoption",
                guide=["What stops you?"],
                persona_ids=["p1", "p2", "p3", "p4", "p5", "p6", "p7", "p8"],
                research_questions=["What blocks adoption?", "What would unblock it?"],
                meta={"question_mapping": "complete"},
            )
        )
        for pid in ("p1", "p2", "p3"):
            TranscriptStore(conn).save(
                Transcript(
                    id=f"t_{pid}",
                    study_id="stu_p",
                    persona_id=pid,
                    turns=[{"role": "persona", "text": "cost is the blocker"}],
                    status="complete",
                )
            )
        ThemeStore(conn).save_many(
            [
                Theme(
                    id="thm_p",
                    study_id="stu_p",
                    label="Cost sensitivity",
                    description="Price is the blocker.",
                    quotes=[],
                    support=3,
                    agreement=0.7,
                    research_question_ids=[0],
                )
            ]
        )
    finally:
        conn.close()

    client = TestClient(create_app(project))
    themes = client.get("/api/studies/stu_p/themes").json()
    # 3 interviewed personas, support 3 -> full breadth over the floor -> broad.
    # Enrolled (8) would give 3/8 breadth and only 'moderate', so this pins both
    # the denominator (interviewed, not enrolled) and the absolute support floor.
    assert themes[0]["decision_readiness"] == "broad"
    assert themes[0]["decision_readiness_label"] == "Broad"
    assert themes[0]["research_question_ids"] == [0]

    detail = client.get("/api/studies/stu_p").json()["study"]
    assert detail["research_questions"] == ["What blocks adoption?", "What would unblock it?"]
    # Enrolled roster is 8, but only 3 personas were interviewed; the breadth
    # denominator the UI must show is the interviewed count, matching readiness.
    assert detail["persona_count"] == 8
    assert detail["interviewed_persona_count"] == 3
    coverage = detail["research_question_coverage"]
    assert coverage[0] == {"index": 0, "question": "What blocks adoption?", "theme_count": 1}
    assert coverage[1]["theme_count"] == 0
    # Mapping completed, so the second question genuinely drew no findings.
    assert detail["research_question_mapping"] == "complete"
    assert detail["unanswered_research_questions"] == [1]


def test_gap_list_is_null_until_mapping_completes(tmp_path: Path) -> None:
    """Gaps are only reported after a completed mapping; otherwise null or empty."""
    project = tmp_path / "proj"
    conn = connect(project / "agora.db")
    try:
        # Research questions present but the mapping never ran (no meta flag).
        StudyStore(conn).create(
            Study(
                id="stu_unmapped",
                kind="interview",
                goal="g",
                guide=["q"],
                persona_ids=["p1"],
                research_questions=["What blocks adoption?"],
            )
        )
        # A study with no research questions at all.
        StudyStore(conn).create(
            Study(id="stu_norq", kind="interview", goal="g", guide=["q"], persona_ids=["p1"])
        )
    finally:
        conn.close()

    client = TestClient(create_app(project))
    unmapped = client.get("/api/studies/stu_unmapped").json()["study"]
    # Mapping unavailable: gaps unknown, never a bogus sweep of every question.
    assert unmapped["research_question_mapping"] == "unavailable"
    assert unmapped["unanswered_research_questions"] is None

    norq = client.get("/api/studies/stu_norq").json()["study"]
    assert norq["research_question_mapping"] == "none"
    assert norq["unanswered_research_questions"] == []


def test_deliverables_list_and_detail(seeded_client: TestClient) -> None:
    """Deliverables list and detail lead with decision readiness alongside verdict/composite."""
    listed = seeded_client.get("/api/deliverables").json()
    assert listed == [
        {
            "id": "del_1",
            "kind": "exec_memo",
            "created_at": listed[0]["created_at"],
            "verdict": "PASS",
            "composite": 88,
            "decision_readiness": "HYPOTHESIS ONLY",
            "decision_readiness_reasons": [
                "derived from synthetic personas; not validated with real humans"
            ],
            "revision_of": "del_0",
        }
    ]

    detail = seeded_client.get("/api/deliverables/del_1").json()
    assert detail["markdown"].startswith("# Exec Memo")
    assert detail["gate"]["verdict"] == "PASS"
    assert detail["gate"]["decision_readiness"] == "HYPOTHESIS ONLY"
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


def test_validations_list_and_detail(seeded_client: TestClient) -> None:
    """Validations list surfaces the honest verdict and sample sizes alongside the boolean."""
    listed = seeded_client.get("/api/validations").json()
    assert listed == [
        {
            "id": "val_1",
            "question": "Rate the appeal 1-5",
            "created_at": listed[0]["created_at"],
            "verdict": "insufficient_power",
            "interpretation": "Insufficient power to validate (n=3 simulated personas).",
            "same_distribution": True,
            "n_simulated": 3,
            "n_real": 4,
            "effect_size": 0.05,
            "ks_pvalue": 0.98,
        }
    ]
    # The raw non-rejection boolean is never presented without its power-aware verdict.
    row = listed[0]
    assert row["same_distribution"] is True
    assert row["verdict"] == "insufficient_power"

    detail = seeded_client.get("/api/validations/val_1").json()
    assert detail["verdict"] == "insufficient_power"
    assert "insufficient power" in detail["interpretation"].lower()
    assert detail["simulated_responses"] == [4.0, 5.0, 3.0]
    assert detail["n_simulated"] == 3

    assert seeded_client.get("/api/validations/ghost").status_code == 404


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


def test_job_schema_validation_blocks_path_traversal(seeded_client: TestClient) -> None:
    """File ingestion is not job-allowlisted and path values cannot traverse parents."""
    response = seeded_client.post("/api/jobs", json={"argv": ["ingest", "file", "/etc/passwd"]})
    assert response.status_code == 400
    assert "not allowed" in response.json()["detail"]

    response = seeded_client.post("/api/jobs", json={"argv": ["ingest", "file", "../secrets"]})
    assert response.status_code == 400

    traversal = seeded_client.post(
        "/api/jobs",
        json={"argv": ["run", "--company", "x", "--questions", "../../etc/passwd"]},
    )
    assert traversal.status_code == 400
    assert "parent directories" in traversal.json()["detail"]


def test_job_validator_accepts_every_run_form_shape() -> None:
    """Every argv shape the Run page's buildJob() emits passes validation.

    Function-level (no job spawn): validation dry-parses the real CLI parser,
    so this is the parity contract between the web form and the server.
    """
    from agora.server import _validate_argv_schema

    shapes = [
        [
            "run",
            "--company",
            "QuickHearth: a 15-minute meal kit",
            "--questions",
            "/tmp/guide.txt",
            "-n",
            "4",
            "--deep",
            "--skip-calibration",
        ],
        ["brief", "--company", "Acme", "--goal", "pricing", "--deep"],
        ["personas", "generate", "-n", "4", "--segments", "3", "--skip-calibration"],
        ["personas", "list"],
        [
            "study",
            "run",
            "--goal",
            "price acceptance",
            "--questions",
            "/tmp/q.txt",
            "--personas",
            "active",
            "--kind",
            "interview",
        ],
        ["study", "report", "stu_abc123"],
        ["deliverable", "generate", "positioning", "--product", "X"],
        ["deliverable", "generate", "market-sizing", "--product", "X"],
        ["social", "pulse", "--query", "acme", "--days", "30", "--mastodon-hashtag", "acme"],
        ["ingest", "hn", "--query", "meal kit", "--limit", "30"],
    ]
    for argv in shapes:
        ok, message = _validate_argv_schema(argv)
        assert ok, f"{argv} rejected: {message}"


def test_job_validator_rejects_invalid_patterns() -> None:
    """Malformed, unknown, or non-job commands are rejected pre-spawn."""
    from agora.server import _validate_argv_schema

    invalid = [
        ["personas", "hack"],
        ["personas", "generate", "-n", "not-a-number"],
        ["brief", "init"],
        ["social", "hack"],
        ["ingest", "file"],
        ["run"],
        ["study", "run"],
        ["test", "copy"],
        ["unknown"],
        ["chat", "per_1"],
        ["ui"],
        ["status"],
    ]
    for argv in invalid:
        ok, _ = _validate_argv_schema(argv)
        assert not ok, f"{argv} should be rejected"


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


def test_spa_fallback_blocks_path_traversal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Crafted paths cannot escape the dist dir; real assets still serve."""
    from urllib.parse import quote

    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<!doctype html><title>Agora</title>", encoding="utf-8")
    (dist / "app.js").write_text("REAL_ASSET", encoding="utf-8")
    secret = tmp_path / "secret.txt"
    secret.write_text("TOPSECRET", encoding="utf-8")
    monkeypatch.setattr(server, "_resolve_dist_dir", lambda: dist)

    project = tmp_path / "proj"
    project.mkdir()
    _seed(project)
    client = TestClient(create_app(project))

    # A real asset inside dist is served (containment must not over-block).
    asset = client.get("/app.js")
    assert asset.status_code == 200
    assert asset.text == "REAL_ASSET"

    # Absolute-path injection (models ``//etc/passwd``): leading slash makes the
    # joined candidate absolute, escaping dist. It must fall back to index.
    absolute = client.get("/" + quote(str(secret), safe=""))
    assert "TOPSECRET" not in absolute.text
    assert "Agora" in absolute.text

    # Dot-dot traversal to a sibling of dist must also fall back to index.
    traversal = client.get("/" + quote("../secret.txt", safe=""))
    assert "TOPSECRET" not in traversal.text
    assert "Agora" in traversal.text

    # A genuine system file is never leaked either.
    passwd = client.get("/" + quote("//etc/passwd", safe=""))
    assert "root:" not in passwd.text
    assert "Agora" in passwd.text

    # /api guard still returns 404 for unknown api paths.
    assert client.get("/api/unknown").status_code == 404


def _seed_ordering(project: Path) -> None:
    """Seed several records per store with explicit ascending ``created_at``.

    Stores persist ascending; the HTTP handlers must reverse to newest-first.
    The 2023 briefs share a timestamp to exercise the ``id`` descending
    tiebreak.
    """
    from agora.types import SocialPulse, Study

    conn = connect(project / "agora.db")
    try:
        brief_store = BriefStore(conn)
        for brief_id, when in [
            ("brf_old", "2020-01-01T00:00:00Z"),
            ("brf_new", "2022-01-01T00:00:00Z"),
            ("brf_mid", "2021-01-01T00:00:00Z"),
            ("brf_a", "2023-01-01T00:00:00Z"),
            ("brf_b", "2023-01-01T00:00:00Z"),
        ]:
            brief_store.save(Brief(id=brief_id, company=brief_id, markdown="#", created_at=when))

        study_store = StudyStore(conn)
        for study_id, when in [
            ("stu_old", "2020-01-01T00:00:00Z"),
            ("stu_new", "2022-01-01T00:00:00Z"),
            ("stu_mid", "2021-01-01T00:00:00Z"),
        ]:
            study_store.create(
                Study(
                    id=study_id,
                    kind="interview",
                    goal="g",
                    guide=["q"],
                    persona_ids=[],
                    status="complete",
                    created_at=when,
                )
            )

        deliverable_store = DeliverableStore(conn)
        for del_id, when in [
            ("del_old", "2020-01-01T00:00:00Z"),
            ("del_new", "2022-01-01T00:00:00Z"),
            ("del_mid", "2021-01-01T00:00:00Z"),
        ]:
            deliverable_store.save(
                Deliverable(id=del_id, kind="exec_memo", markdown="#", created_at=when)
            )

        pulse_store = SocialPulseStore(conn)
        for pulse_id, when in [
            ("sop_old", "2020-01-01T00:00:00Z"),
            ("sop_new", "2022-01-01T00:00:00Z"),
            ("sop_mid", "2021-01-01T00:00:00Z"),
        ]:
            pulse_store.save(SocialPulse(id=pulse_id, query="q", markdown="#", created_at=when))
    finally:
        conn.close()


def test_list_endpoints_return_newest_first(tmp_path: Path) -> None:
    """Briefs, studies, deliverables, and pulses list newest first (id tiebreak)."""
    project = tmp_path / "proj"
    project.mkdir()
    _seed_ordering(project)
    client = TestClient(create_app(project))

    briefs = [row["id"] for row in client.get("/api/briefs").json()]
    assert briefs == ["brf_b", "brf_a", "brf_new", "brf_mid", "brf_old"]

    studies = [row["id"] for row in client.get("/api/studies").json()]
    assert studies == ["stu_new", "stu_mid", "stu_old"]

    deliverables = [row["id"] for row in client.get("/api/deliverables").json()]
    assert deliverables == ["del_new", "del_mid", "del_old"]

    pulses = [row["id"] for row in client.get("/api/pulses").json()]
    assert pulses == ["sop_new", "sop_mid", "sop_old"]


def test_study_themes_deduped_by_id(
    seeded_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Duplicate themes (from data or query) collapse to first occurrence."""
    from agora.types import Theme

    dup = Theme(id="thm_1", study_id="stu_1", label="First", description="d")
    later = Theme(id="thm_1", study_id="stu_1", label="Second", description="d")
    other = Theme(id="thm_2", study_id="stu_1", label="Other", description="d")
    monkeypatch.setattr(
        server.ThemeStore,
        "list_by_study",
        lambda self, study_id: [dup, later, other],
    )

    themes = seeded_client.get("/api/studies/stu_1/themes").json()
    assert [theme["id"] for theme in themes] == ["thm_1", "thm_2"]
    # First occurrence wins.
    assert themes[0]["label"] == "First"


def test_jobs_registry_caps_at_max_jobs() -> None:
    """The registry evicts oldest finished jobs down to ``MAX_JOBS``."""
    registry = server.JobRegistry()
    for index in range(server.MAX_JOBS + 50):
        job_id = f"job_{index:04d}"
        registry._jobs[job_id] = {"id": job_id, "status": "completed"}
    registry._evict_locked()

    assert len(registry._jobs) == server.MAX_JOBS
    # Oldest evicted, newest retained.
    assert "job_0000" not in registry._jobs
    assert f"job_{server.MAX_JOBS + 49:04d}" in registry._jobs
    assert list(registry._jobs)[0] == "job_0050"


def test_jobs_registry_never_evicts_running_jobs() -> None:
    """Running jobs are preserved even when that leaves the registry over cap."""
    registry = server.JobRegistry()
    for index in range(server.MAX_JOBS):
        job_id = f"done_{index:04d}"
        registry._jobs[job_id] = {"id": job_id, "status": "completed"}
    for index in range(5):
        job_id = f"run_{index}"
        registry._jobs[job_id] = {"id": job_id, "status": "running"}
    registry._evict_locked()

    assert len(registry._jobs) == server.MAX_JOBS
    # All running jobs survive; oldest completed ones were evicted first.
    assert all(f"run_{index}" in registry._jobs for index in range(5))
    assert "done_0000" not in registry._jobs

    # When only running jobs remain, the cap is intentionally exceeded rather
    # than dropping live state.
    only_running = server.JobRegistry()
    for index in range(server.MAX_JOBS + 10):
        job_id = f"run_{index:04d}"
        only_running._jobs[job_id] = {"id": job_id, "status": "running"}
    only_running._evict_locked()
    assert len(only_running._jobs) == server.MAX_JOBS + 10


# --------------------------------------------------------------------------- #
# Background persona priming
# --------------------------------------------------------------------------- #


class _FakeJobs:
    """Stand-in job registry: records ``create`` calls; list/get scriptable."""

    def __init__(self, running: list[dict] | None = None) -> None:
        self.created: list[list[str]] = []
        self._records: list[dict] = list(running or [])

    def list(self) -> list[dict]:
        return list(self._records)

    def create(self, argv: list[str], project_dir: Path) -> dict:
        self.created.append(list(argv))
        record = {"id": f"job_{len(self.created)}", "argv": list(argv), "status": "running"}
        self._records.append(record)
        return record

    def get(self, job_id: str) -> dict | None:
        return next((r for r in self._records if r["id"] == job_id), None)


def test_prime_status_needed_ready_capped() -> None:
    """State reflects active count vs target and total vs the cap."""
    target = server.PRIME_TARGET
    needed = server._prime_status([make_persona("p1", "p1", status="active")], [])
    assert needed["state"] == "needed"
    assert needed["active"] == 1
    assert needed["target"] == target
    personas = [make_persona(f"p{i}", f"p{i}", status="active") for i in range(target)]
    ready = server._prime_status(personas, [])
    assert ready["state"] == "ready"
    capped = server._prime_status(
        [make_persona(f"r{i}", f"r{i}", status="rejected") for i in range(server.PRIME_MAX_TOTAL)],
        [],
    )
    assert capped["state"] == "capped"
    assert capped["active"] == 0


def test_prime_status_detects_running_generate_job() -> None:
    """Only a running ``personas generate`` job counts as priming."""
    running = [{"id": "job_1", "status": "running", "argv": ["personas", "generate", "-n", "3"]}]
    status = server._prime_status([make_persona("p1", "p1", status="draft")], running)
    assert status["state"] == "priming"
    assert status["job_id"] == "job_1"
    ignore = [
        {"id": "j2", "status": "completed", "argv": ["personas", "generate"]},
        {"id": "j3", "status": "running", "argv": ["personas", "list"]},
    ]
    still_needed = server._prime_status([make_persona("p1", "p1", status="draft")], ignore)
    assert still_needed["state"] == "needed"
    assert server._running_prime_job(ignore) is None


def test_launch_prime_launches_shortfall(tmp_path: Path) -> None:
    """A needy seeded pool launches one generate job sized to the shortfall."""
    project = tmp_path / "proj"
    project.mkdir()
    _seed(project)  # brief + 1 active + 1 draft + 1 rejected
    fake = _FakeJobs()
    status = server._launch_prime(Config.load(project), fake)
    assert status["state"] == "priming"
    assert fake.created == [["personas", "generate", "-n", str(server.PRIME_TARGET - 1)]]
    assert status["job_id"] == "job_1"


def test_launch_prime_idempotent_while_running(tmp_path: Path) -> None:
    """No second round launches while a generate job is already running."""
    project = tmp_path / "proj"
    project.mkdir()
    _seed(project)
    running = [{"id": "j", "status": "running", "argv": ["personas", "generate", "-n", "3"]}]
    fake = _FakeJobs(running=running)
    status = server._launch_prime(Config.load(project), fake)
    assert status["state"] == "priming"
    assert fake.created == []


def test_launch_prime_no_brief(tmp_path: Path) -> None:
    """Without a brief the pool cannot be primed."""
    project = tmp_path / "empty"
    project.mkdir()
    fake = _FakeJobs()
    status = server._launch_prime(Config.load(project), fake)
    assert status["state"] == "no_brief"
    assert fake.created == []


def test_launch_prime_ready_when_target_met(tmp_path: Path) -> None:
    """A pool already at target launches nothing."""
    project = tmp_path / "proj"
    project.mkdir()
    _seed(project)
    conn = connect(project / "agora.db")
    try:
        store = PersonaStore(conn)
        for i in range(server.PRIME_TARGET):
            store.save(make_persona(f"extra_{i}", f"extra_{i}", status="active"))
    finally:
        conn.close()
    fake = _FakeJobs()
    status = server._launch_prime(Config.load(project), fake)
    assert status["state"] == "ready"
    assert fake.created == []


def test_prime_loop_tops_up_to_ready(tmp_path: Path) -> None:
    """The loop relaunches until the pool reaches target, then stops."""
    project = tmp_path / "proj"
    project.mkdir()
    _seed(project)  # 1 active

    class _CompletingJobs(_FakeJobs):
        """create() synchronously adds active personas and finishes the job."""

        def create(self, argv: list[str], project_dir: Path) -> dict:
            self.created.append(list(argv))
            n = int(argv[argv.index("-n") + 1])
            conn = connect(project / "agora.db")
            try:
                store = PersonaStore(conn)
                base = len(store.list())
                for i in range(n):
                    store.save(make_persona(f"gen_{base}_{i}", f"gen_{base}_{i}", status="active"))
            finally:
                conn.close()
            return {"id": f"job_{len(self.created)}", "argv": list(argv), "status": "completed"}

        def list(self) -> list[dict]:
            return []  # never a running job at decision time

        def get(self, job_id: str) -> dict | None:
            return {"id": job_id, "status": "completed"}

    fake = _CompletingJobs()
    server._prime_loop(Config.load(project), fake, poll_s=0.0)
    assert fake.created == [["personas", "generate", "-n", str(server.PRIME_TARGET - 1)]]
    conn = connect(project / "agora.db")
    try:
        active = [p for p in PersonaStore(conn).list() if p.status == "active"]
    finally:
        conn.close()
    assert len(active) >= server.PRIME_TARGET


def test_prime_endpoints(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """GET reports status without launching; POST launches one idempotent round."""
    project = tmp_path / "proj"
    project.mkdir()
    _seed(project)
    fake = _FakeJobs()
    monkeypatch.setattr(server, "JOBS", fake)
    client = TestClient(create_app(project))  # auto_prime defaults off

    got = client.get("/api/personas/prime")
    assert got.status_code == 200
    assert got.json()["state"] == "needed"
    assert fake.created == []

    posted = client.post("/api/personas/prime")
    assert posted.status_code == 200
    assert posted.json()["state"] == "priming"
    assert fake.created == [["personas", "generate", "-n", str(server.PRIME_TARGET - 1)]]

    assert client.get("/api/personas/prime").json()["state"] == "priming"
    client.post("/api/personas/prime")
    assert len(fake.created) == 1


def test_prime_loop_aborts_on_persistent_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A generate job that keeps failing aborts the loop after two rounds."""
    project = tmp_path / "proj"
    project.mkdir()
    _seed(project)  # seeds a brief and a below-target pool
    monkeypatch.setattr(server, "_prime_failed", False)
    monkeypatch.setattr(server, "_prime_error", None)

    class _FailingJobs(_FakeJobs):
        """create() records the round; the job finishes failed, pool unchanged."""

        def create(self, argv: list[str], project_dir: Path) -> dict:
            self.created.append(list(argv))
            return {
                "id": f"job_{len(self.created)}",
                "argv": list(argv),
                "status": "failed",
                "output_tail": "claude: command not found",
            }

        def list(self) -> list[dict]:
            return []  # never a running job at decision time

        def get(self, job_id: str) -> dict | None:
            return {
                "id": job_id,
                "status": "failed",
                "output_tail": "claude: command not found",
            }

    fake = _FailingJobs()
    with caplog.at_level(logging.ERROR, logger="agora.server"):
        server._prime_loop(Config.load(project), fake, poll_s=0.0, backoff_base_s=0.0)

    assert len(fake.created) == server.PRIME_MAX_CONSECUTIVE_FAILURES
    assert server._prime_failed is True
    assert server._prime_error is not None
    assert "claude: command not found" in server._prime_error
    assert "claude: command not found" in caplog.text
    # The UI-facing status now reports failed so the frontend stops polling.
    failed = server._prime_status([make_persona("p1", "p1", status="draft")], [])
    assert failed["state"] == "failed"
    assert failed["error"] == server._prime_error


def test_prime_loop_survives_exception(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """An exception in the round launcher is caught, not fatal, and surfaced."""
    project = tmp_path / "proj"
    project.mkdir()
    _seed(project)
    monkeypatch.setattr(server, "_prime_failed", False)
    monkeypatch.setattr(server, "_prime_error", None)

    def _boom(config: Config, jobs: object = None) -> dict:
        raise RuntimeError("prime backend exploded")

    monkeypatch.setattr(server, "_launch_prime", _boom)

    thread = threading.Thread(target=server._prime_loop, args=(Config.load(project),), daemon=True)
    thread.start()
    thread.join(timeout=5)
    assert not thread.is_alive()  # the daemon thread did not crash the app

    assert server._prime_failed is True
    assert server._prime_error == "prime backend exploded"
    status = server._prime_status([], [])
    assert status["state"] == "failed"
    assert status["error"] == "prime backend exploded"


def test_job_subprocess_runs_python_unbuffered(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Jobs spawn ``python -u -m agora`` so stage prints stream into the tail live."""
    captured: dict = {}

    class FakeProcess:
        stdout = iter(["[1/5] Generating brief ...\n"])
        returncode = 0

        def wait(self) -> int:
            return 0

    def fake_popen(command, **kwargs):
        captured["command"] = command
        return FakeProcess()

    monkeypatch.setattr(server.subprocess, "Popen", fake_popen)
    registry = server.JobRegistry()
    record = registry.create(["run", "--company", "Acme"], tmp_path)
    for _ in range(200):
        if registry.get(record["id"])["status"] != "running":
            break
        time.sleep(0.01)

    assert captured["command"][1:4] == ["-u", "-m", "agora"]
    finished = registry.get(record["id"])
    assert finished["status"] == "completed"
    assert "[1/5] Generating brief ..." in finished["output_tail"]


def test_language_and_concepts_endpoints(tmp_path: Path) -> None:
    """``GET /api/language`` and ``/api/concepts`` list Nora's saved work."""
    from agora.store.concepts import ConceptStore
    from agora.store.language import LanguageStore

    project = tmp_path / "nora"
    project.mkdir()
    _seed(project)
    conn = connect(project / "agora.db")
    try:
        LanguageStore(conn).add_many(
            [
                {
                    "evidence_id": "evi_1",
                    "text": "pricing pressure is real",
                    "sentiment": "negative",
                    "word_count": 4,
                },
                {
                    "evidence_id": "evi_1",
                    "text": "worth every penny",
                    "sentiment": "positive",
                    "word_count": 3,
                },
            ]
        )
        ConceptStore(conn).save_many(
            "per_active",
            "brf_1",
            [{"hook": "No lock-in.", "caption": "Leave any time.", "format": "reel"}],
        )
    finally:
        conn.close()
    client = TestClient(create_app(project))

    phrases = client.get("/api/language").json()
    assert [p["text"] for p in phrases] == ["pricing pressure is real", "worth every penny"]
    negative = client.get("/api/language", params={"sentiment": "negative"}).json()
    assert len(negative) == 1

    concepts = client.get("/api/concepts").json()
    assert len(concepts) == 1
    assert concepts[0]["hook"] == "No lock-in."
    assert concepts[0]["persona_name"] == "Dana Reyes"


def test_language_and_concepts_empty(empty_client: TestClient) -> None:
    """Both lists are empty on a fresh project."""
    assert empty_client.get("/api/language").json() == []
    assert empty_client.get("/api/concepts").json() == []


def test_nora_commands_are_job_allowlisted() -> None:
    """Nora's room can start a language-bank build or concept drafting as jobs."""
    ok, message = server._validate_argv_schema(["language", "build", "--limit", "40"])
    assert ok, message
    ok, message = server._validate_argv_schema(
        ["concepts", "generate", "--persona", "per_x", "-n", "3"]
    )
    assert ok, message
    ok, _ = server._validate_argv_schema(["concepts", "list"])
    assert not ok


def test_projects_start_switch_and_list(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A company name alone starts a project, makes it active, and queues foundation."""
    project = tmp_path / "proj"
    project.mkdir()
    _seed(project)
    launched: list[tuple[list[str], Path]] = []

    def fake_create(argv: list[str], project_dir: Path) -> dict[str, object]:
        launched.append((list(argv), project_dir))
        return {"id": "job_fake", "argv": argv, "status": "running"}

    monkeypatch.setattr(server.JOBS, "create", fake_create)
    monkeypatch.setattr(server.JOBS, "get", lambda job_id: {"status": "running"})
    monkeypatch.setattr(server, "_quiet_brand", lambda path, company: None)
    client = TestClient(create_app(project, workspace=tmp_path / "ws"))

    rows = client.get("/api/projects").json()
    assert [r["id"] for r in rows] == ["proj"]
    assert rows[0]["active"] and rows[0]["company"] == "Acme"

    started = client.post("/api/projects", json={"company": "  Glossier  Inc "}).json()
    assert started["id"] == "glossier-inc"
    assert started["company"] == "Glossier Inc"
    assert started["active"] and started["job_status"] == "running"
    argv, where = launched[0]
    assert argv[:3] == ["foundation", "--company", "Glossier Inc"]
    assert "--goal" in argv
    assert where == (tmp_path / "ws" / "glossier-inc").resolve()

    status = client.get("/api/status").json()
    assert status["company"] == "Glossier Inc"
    assert status["evidence"] == 0

    assert "--market" not in argv  # no market chosen: Juno decides

    # Starting the same name again switches instead of starting twice.
    again = client.post("/api/projects", json={"company": "glossier inc"}).json()
    assert again["id"] == "glossier-inc" and len(launched) == 1

    assert client.post("/api/projects/proj/activate").json()["active"]
    assert client.get("/api/status").json()["company"] == "Acme"
    assert {r["id"] for r in client.get("/api/projects").json()} == {"proj", "glossier-inc"}
    assert client.post("/api/projects/nope/activate").status_code == 404

    # A chosen market goes to the research job and the goal.
    client.post("/api/projects", json={"company": "Nykaa", "market": " India "})
    argv, _ = launched[-1]
    assert argv[argv.index("--market") + 1] == "India"
    assert argv[argv.index("--goal") + 1].endswith(", in India")


def test_projects_reject_blank_company(tmp_path: Path) -> None:
    """A name with no letters or digits is a 400."""
    project = tmp_path / "proj"
    project.mkdir()
    client = TestClient(create_app(project, workspace=tmp_path / "ws"))
    assert client.post("/api/projects", json={"company": "   "}).status_code == 400
    assert client.post("/api/projects", json={"company": "!!!"}).status_code == 400


def test_deck_and_exports(seeded_client: TestClient) -> None:
    """The deck is built from stored research and exports to PowerPoint and Word."""
    deck = seeded_client.get("/api/deck").json()
    kinds = [slide["kind"] for slide in deck["slides"]]
    assert deck["company"] == "Acme"
    assert kinds[0] == "title"
    assert "chart" in kinds and "people" in kinds and kinds[-1] == "sources"
    chart = next(s for s in deck["slides"] if s["kind"] == "chart")
    assert sum(d["value"] for d in chart["charts"][0]["data"]) == 1
    assert [s["number"] for s in deck["slides"]] == list(range(1, len(kinds) + 1))

    pptx = seeded_client.get("/api/export/deck.pptx")
    assert pptx.status_code == 200
    assert pptx.content[:2] == b"PK"
    assert "acme-research.pptx" in pptx.headers["content-disposition"]

    brief = seeded_client.get("/api/export/brief.docx")
    assert brief.status_code == 200 and brief.content[:2] == b"PK"
    memo = seeded_client.get("/api/export/deliverables/del_1.docx")
    assert memo.status_code == 200 and memo.content[:2] == b"PK"
    assert seeded_client.get("/api/export/deliverables/ghost.docx").status_code == 404


def test_deck_empty_without_brief(empty_client: TestClient) -> None:
    """No brief means no slides and no PowerPoint."""
    assert empty_client.get("/api/deck").json()["slides"] == []
    assert empty_client.get("/api/export/deck.pptx").status_code == 404


def test_brand_endpoints(seeded_client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """The brand is read on request (website optional) and served back."""
    assert seeded_client.get("/api/brand").json() == {}
    asked: list[list[str]] = []

    def fake_fetch(sites: list[str]) -> dict[str, object]:
        asked.append(sites)
        return {"website": sites[0], "accent": "#e4002b", "accent_text": "#c80026", "fonts": []}

    monkeypatch.setattr(server, "fetch_brand", fake_fetch)
    body = seeded_client.post("/api/brand", json={"website": "acme.example"}).json()
    assert body["accent"] == "#e4002b"
    assert asked[0] == ["https://acme.example"]
    assert seeded_client.get("/api/brand").json()["accent"] == "#e4002b"

    seeded_client.post("/api/brand", json={})
    assert asked[1][0].startswith("https://www.acme.")  # guessed from the company name

    def failing(sites: list[str]) -> dict[str, object]:
        raise server.BrandFetchError("acme.example answered 403")

    monkeypatch.setattr(server, "fetch_brand", failing)
    monkeypatch.setattr(server, "brand_portfolio", lambda company: {})

    def no_icon(site: str) -> dict[str, object]:
        raise server.BrandFetchError("no icon")

    monkeypatch.setattr(server, "icon_brand", no_icon)
    response = seeded_client.post("/api/brand", json={})
    assert response.status_code == 422 and "403" in response.json()["detail"]

    # A site that refuses to be read still gives its icon's colour.
    monkeypatch.setattr(
        server, "icon_brand", lambda site: {"website": site, "accent": "#ffbc0d", "from_icon": True}
    )
    body = seeded_client.post("/api/brand", json={}).json()
    assert body["accent"] == "#ffbc0d" and body["from_icon"] is True

    # The official logo's colours win: red to fill, yellow as the second colour.
    monkeypatch.setattr(server, "brand_portfolio", lambda company: {"logo_files": ["A logo.svg"]})
    monkeypatch.setattr(server, "logo_colours", lambda files: ["#fdc82f", "#d52b1e", "#ffdd00"])
    body = seeded_client.post("/api/brand", json={}).json()
    assert body["accent"] == "#d52b1e" and body["accent2"] == "#fdc82f"


def test_ask_juno_answers_with_checked_sources(
    seeded_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Juno's answer keeps only citations to real evidence rows and names a room."""
    import json as _json

    reply = {
        "answer": "Pricing is the worry [E:evi_1]. Also something invented [E:ev_fake].",
        "room": "agora",
    }
    llm = FakeLLM([_json.dumps(reply)])
    monkeypatch.setattr(server, "build_llm", lambda config, conn: llm)
    body = seeded_client.post("/api/ask", json={"question": "What worries buyers?"}).json()
    assert body["room"] == "agora"
    assert "[E:evi_1]" in body["answer"] and "ev_fake" not in body["answer"]
    assert [s["id"] for s in body["sources"]] == ["evi_1"]
    assert "What worries buyers?" in llm.calls[0]["prompt"]
    assert seeded_client.post("/api/ask", json={"question": "  "}).status_code == 400


def test_ask_room_agent_answers_and_offers_only_her_action(
    seeded_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A room's agent answers in her own voice; only her room's action survives."""
    import json as _json

    agora_reply = {
        "answer": "They skew practical [E:evi_1].",
        "room": "agora",
        "action": {"kind": "rework_personas", "angle": "students on a budget"},
    }
    wrong_action = {
        "answer": "Here is a thought.",
        "room": None,
        "action": {"kind": "rework_personas", "angle": "anything"},
    }
    llm = FakeLLM([_json.dumps(agora_reply), _json.dumps(wrong_action)])
    monkeypatch.setattr(server, "build_llm", lambda config, conn: llm)
    body = seeded_client.post(
        "/api/ask", json={"question": "Make them younger", "room": "agora"}
    ).json()
    assert body["agent"] == "agora"
    assert body["action"] == {"kind": "rework_personas", "angle": "students on a budget"}
    assert "You are the Agora" in llm.calls[0]["prompt"]
    assert "rework_personas" in llm.calls[0]["prompt"]
    # Vera cannot rework personas: the action is dropped.
    body = seeded_client.post(
        "/api/ask", json={"question": "Rework them", "room": "observatory"}
    ).json()
    assert body["agent"] == "observatory" and body["action"] is None
    assert "You are Vera" in llm.calls[1]["prompt"]
    assert "Do not include an action" in llm.calls[1]["prompt"]


def test_ask_unknown_room_falls_back_to_juno(
    seeded_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    import json as _json

    llm = FakeLLM([_json.dumps({"answer": "Hello.", "room": None})])
    monkeypatch.setattr(server, "build_llm", lambda config, conn: llm)
    body = seeded_client.post("/api/ask", json={"question": "Hi", "room": "attic"}).json()
    assert body["agent"] == "atrium" and "You are Juno" in llm.calls[0]["prompt"]


def test_ask_juno_needs_research(empty_client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(server, "build_llm", lambda config, conn: FakeLLM([]))
    response = empty_client.post("/api/ask", json={"question": "Anything?"})
    assert response.status_code == 400 and "no research" in response.json()["detail"]


def test_display_name_title_cases_lowercase_only() -> None:
    assert server.display_name("coca cola") == "Coca Cola"
    assert server.display_name("eBay") == "eBay"
    assert server.display_name("L'Oréal") == "L'Oréal"


def test_collabs_checked_and_saved(
    seeded_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Creator ideas keep only real personas, real citations and evidenced names."""
    import json as _json

    assert seeded_client.get("/api/collabs").json() == {"created_at": None, "ideas": []}
    reply = {
        "ideas": [
            {
                "archetype": "Honest pricing explainers",
                "platform": "tiktok",
                "follower_range": "10k to 50k",
                "persona_ids": ["per_active", "per_ghost"],
                "why": "Buyers feel pricing pressure [E:evi_1][E:ev_made_up].",
                "formats": ["Short video"],
                "hooks": ["What you really pay"],
                "search_terms": ["#pricing tips"],
                "named_creators": [
                    {"name": "Pricing", "evidence_id": "evi_1"},
                    {"name": "Invented Star", "evidence_id": "evi_1"},
                ],
                "creators": [
                    {"name": "Real One", "instagram": "@real.one", "why": "Explains prices."},
                    {"name": "Made Up", "instagram": "made_up_99", "why": "Invented."},
                    {"name": "Real One again", "instagram": "https://instagram.com/real.one/"},
                ],
            },
            {"archetype": ""},
        ]
    }
    import agora.pipeline.collabs as collabs_module

    def fake_verify(handle: str, project_dir: object = None) -> dict[str, object] | None:
        if handle != "real.one":
            return None
        return {
            "handle": "real.one",
            "name": "Real One",
            "followers": "40K",
            "bio": "Money.",
            "url": "https://www.instagram.com/real.one/",
            "photo": True,
            "verified_by": "instagram profile page",
        }

    monkeypatch.setattr(collabs_module, "verify_instagram", fake_verify)
    monkeypatch.setattr(server, "build_llm", lambda config, conn: FakeLLM([_json.dumps(reply)]))
    body = seeded_client.post("/api/collabs").json()
    assert len(body["ideas"]) == 1
    idea = body["ideas"][0]
    assert idea["platform"] == "TikTok"
    assert idea["persona_ids"] == ["per_active"] and idea["persona_names"] == ["Dana Reyes"]
    assert idea["evidence_ids"] == ["evi_1"] and "ev_made_up" not in idea["why"]
    assert [c["name"] for c in idea["named_creators"]] == ["Pricing"]
    # An unconfirmed name is kept, clearly marked, until it is researched.
    assert [c["handle"] for c in idea["creators"]] == ["real.one", "made_up_99"]
    assert idea["creators"][0]["why"] == "Explains prices." and idea["creators"][0]["verified"]
    assert idea["creators"][1]["verified"] is False and idea["creators"][1]["name"] == "Made Up"
    assert body["unconfirmed"] == 1
    assert any("tiktok.com/search?q=pricing+tips" in s["url"] for s in idea["search"])
    assert any(s["url"].endswith("/tags/pricingtips/") for s in idea["search"])
    assert seeded_client.get("/api/collabs").json()["ideas"][0]["archetype"] == idea["archetype"]


def test_collabs_need_personas(empty_client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(server, "build_llm", lambda config, conn: FakeLLM([]))
    assert empty_client.post("/api/collabs").status_code == 400


def test_persona_report_keeps_only_real_quotes(
    seeded_client: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Cleo's report quotes only words the persona actually said; Word export works."""
    import json as _json

    empty = seeded_client.get("/api/persona-report").json()
    assert empty["report"] is None and empty["exchanges"] == 0
    assert seeded_client.post("/api/persona-report").status_code == 400

    monkeypatch.setattr(
        server, "build_llm", lambda config, conn: FakeLLM(["Honestly, the price worries me."])
    )
    seeded_client.post(
        "/api/personas/per_active/chat", json={"turns": [], "message": "How do you feel?"}
    )
    reply = {
        "summary": "Price is the worry.",
        "personas": [
            {
                "persona_id": "per_active",
                "headline": "Price-wary",
                "cares_about": ["value"],
                "objections": ["cost"],
                "stance": "unsure",
                "quotes": ["the price worries me", "I would buy ten today"],
            },
            {"persona_id": "per_ghost", "quotes": []},
        ],
        "themes": [{"theme": "Price", "personas": ["per_active"], "detail": "Cost first."}],
        "recommendations": ["Show the price early."],
    }
    monkeypatch.setattr(server, "build_llm", lambda config, conn: FakeLLM([_json.dumps(reply)]))
    report = seeded_client.post("/api/persona-report").json()
    assert [p["name"] for p in report["personas"]] == ["Dana Reyes"]
    assert report["personas"][0]["quotes"] == ["the price worries me"]
    assert report["themes"][0]["names"] == ["Dana Reyes"]
    assert "# Persona interview report: Acme" in report["markdown"]
    assert (
        seeded_client.get("/api/persona-report").json()["report"]["summary"]
        == "Price is the worry."
    )
    docx = seeded_client.get("/api/export/persona-report.docx")
    assert docx.status_code == 200 and docx.content[:2] == b"PK"
