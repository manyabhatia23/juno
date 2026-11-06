"""Tests for the Agora routes (:mod:`agora.persona_api`) and ``personas generate --angle``."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

import agora.cli as cli
import agora.server as server
from agora.config import Config
from agora.llm.base import FakeLLM
from agora.persona_api import rework_argv
from agora.server import create_app
from agora.store.db import connect
from agora.store.evidence import EvidenceStore
from agora.store.personas import PersonaStore
from agora.types import Evidence, Persona
from conftest import make_profile


@pytest.fixture()
def project(tmp_path: Path) -> Path:
    path = tmp_path / "proj"
    path.mkdir()
    return path


def _seed(project: Path) -> str:
    client = TestClient(create_app(project, workspace=project.parent / "ws"))
    del client  # creating the app creates the database
    conn = connect(Config.load(project).db_path)
    try:
        EvidenceStore(conn).add(
            [
                Evidence(
                    id="ev_aaa",
                    source_type="web",
                    url="https://news.example/burgers",
                    title="Why diners are trading down",
                    text="Diners say prices climbed faster than wages.",
                )
            ]
        )
        persona = Persona(
            id="per_1",
            name="Lucas",
            profile=make_profile("Lucas"),
            provenance=["brf_x", "seg_x", "ev_aaa", "ev_missing"],
            status="active",
        )
        PersonaStore(conn).save(persona)
    finally:
        conn.close()
    return "per_1"


def test_persona_sources_lists_the_pages_used(project: Path) -> None:
    persona_id = _seed(project)
    client = TestClient(create_app(project, workspace=project.parent / "ws"))
    rows = client.get(f"/api/personas/{persona_id}/sources").json()
    assert [r["id"] for r in rows] == ["ev_aaa"]
    assert rows[0]["title"] == "Why diners are trading down"
    assert rows[0]["domain"] == "news.example"
    assert rows[0]["url"] == "https://news.example/burgers"
    assert rows[0]["citation"] == "News, Why diners are trading down (news.example)"
    assert client.get("/api/personas/nope/sources").status_code == 404


def test_rework_starts_one_replacing_job(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    started: list[list[str]] = []

    class Jobs:
        def __init__(self) -> None:
            self.jobs: list[dict[str, Any]] = []

        def list(self) -> list[dict[str, Any]]:
            return self.jobs

        def create(self, argv: list[str], project_dir: Path) -> dict[str, Any]:
            started.append(argv)
            record = {"id": f"job_{len(started)}", "argv": argv, "status": "running"}
            self.jobs.append(record)
            return record

    monkeypatch.setattr(server, "JOBS", Jobs())
    client = TestClient(create_app(project, workspace=project.parent / "ws"))
    first = client.post("/api/personas/rework", json={"angle": "  students   on a budget "}).json()
    assert first == {"job_id": "job_1", "already_running": False}
    assert started[0] == [
        "personas",
        "generate",
        "-n",
        "5",
        "--replace",
        "--angle",
        "students on a budget",
    ]
    again = client.post("/api/personas/rework", json={}).json()
    assert again == {"job_id": "job_1", "already_running": True}
    assert client.post("/api/personas/rework", json={"n": 50}).status_code == 422


def test_rework_argv_passes_the_cli_validator() -> None:
    ok, error = server._validate_argv_schema(rework_argv("gen z gamers", 3))
    assert ok, error
    ok, error = server._validate_argv_schema(rework_argv(None, 3))
    assert ok, error


def test_generate_with_angle_and_replace_retires_old_personas(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = tmp_path / "proj"
    assert cli.main(["init", "-p", str(project)]) == 0
    monkeypatch.setattr(cli, "build_llm", lambda c, conn: FakeLLM(["# Market Brief\n\nText."]))
    assert cli.main(["brief", "--company", "Acme", "-p", str(project)]) == 0
    conn = connect(Config.load(project).db_path)
    try:
        PersonaStore(conn).save(
            Persona(id="per_old", name="Old", profile=make_profile("Old"), status="active")
        )
    finally:
        conn.close()

    segments = [{"name": "Solo", "description": "One-person shops.", "jtbd": "Bill clients."}]
    calibration = json.dumps(
        {"adherence": 0.9, "consistency": 0.9, "notes": "ok", "objected": True}
    )
    llm = FakeLLM([json.dumps(segments), json.dumps([make_profile("Dana")]), *[calibration] * 8])
    monkeypatch.setattr(cli, "build_llm", lambda c, conn: llm)
    argv = ["personas", "generate", "-n", "1", "--angle", "night-shift workers", "--replace"]
    assert cli.main([*argv, "-p", str(project)]) == 0

    synthesis_prompt = llm.calls[1]["prompt"] if isinstance(llm.calls[1], dict) else llm.calls[1]
    assert "night-shift workers" in str(synthesis_prompt)
    conn = connect(Config.load(project).db_path)
    try:
        by_name = {p.name: p.status for p in PersonaStore(conn).list()}
    finally:
        conn.close()
    assert by_name == {"Old": "retired", "Dana": "active"}


def test_persona_poster_route(project: Path) -> None:
    persona_id = _seed(project)
    client = TestClient(create_app(project, workspace=project.parent / "ws"))
    body = client.get(f"/api/personas/{persona_id}/poster").json()
    assert body["name"] == "Lucas"
    assert [d["label"] for d in body["demographics"]] == [
        "Age",
        "Gender",
        "Income",
        "Education",
        "City",
    ]
    assert body["quote"] == "I will not pay for something I cannot control."
    assert client.get("/api/personas/nope/poster").status_code == 404
