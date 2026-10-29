"""Tests for evidence summaries by source type and quality tier (status, personas, UI API)."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import pytest

from agora import cli
from agora.sources.summary import describe_types, evidence_summary, type_label
from agora.store.db import connect
from agora.store.evidence import EvidenceStore
from agora.store.personas import PersonaStore
from agora.store.research import BriefStore
from agora.types import Brief, Evidence, Persona
from conftest import make_profile


def _rows() -> list[Evidence]:
    return [
        Evidence(id="", source_type="web", text="Official spec.", url="https://www.dyson.co.uk/a"),
        Evidence(id="", source_type="web", text="FT story.", url="https://www.ft.com/b"),
        Evidence(id="", source_type="web", text="Bad review.", url="https://uk.trustpilot.com/r"),
        Evidence(id="", source_type="reddit_comment", text="Battery died after a year."),
    ]


def _project(tmp_path: Path) -> tuple[Path, list[str]]:
    project = tmp_path / "proj"
    assert cli.main(["init", "-p", str(project)]) == 0
    conn = connect(project / "agora.db")
    store = EvidenceStore(conn)
    store.add(_rows())
    ids = [row.id for row in store.recent(10)]
    BriefStore(conn).save(Brief(id="brf_1", company="Dyson", markdown="# Market Brief"))
    PersonaStore(conn).save(
        Persona(
            id="per_1",
            name="Dana Reyes",
            profile=make_profile("Dana Reyes"),
            provenance=["brf_1", "seg_1", *ids[:3]],
            status="active",
        )
    )
    conn.close()
    return project, ids


def test_type_labels_and_summary() -> None:
    assert type_label("web", 1) == "1 web page"
    assert type_label("reddit_comment", 14) == "14 Reddit comments"
    assert type_label("mystery", 2) == "2 mystery items"
    assert describe_types(Counter({"web": 6, "reddit_comment": 14})) == (
        "14 Reddit comments, 6 web pages"
    )
    summary = evidence_summary(_rows(), brand="Dyson")
    assert summary["total"] == 4
    assert summary["tier_mix"] == "official 1, news 1, review 1, forum 1"
    assert summary["built_from"] == "3 web pages, 1 Reddit comment"


def test_status_shows_quality_mix(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    project, _ = _project(tmp_path)
    assert cli.main(["status", "-p", str(project)]) == 0
    out = capsys.readouterr().out
    assert "  sources:   3 web pages, 1 Reddit comment" in out
    assert "  quality:   official 1, news 1, review 1, forum 1" in out


def test_personas_show_reports_source_quality(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project, _ = _project(tmp_path)
    assert cli.main(["personas", "show", "-p", str(project), "per_1"]) == 0
    out = capsys.readouterr().out
    assert "Source quality:" in out
    assert "Built from: " in out
    built = next(line for line in out.splitlines() if line.startswith("Built from: "))
    assert sum(int(part.split()[0]) for part in built[12:].split(", ")) == 3
    line = next(line for line in out.splitlines() if line.startswith("Source quality:"))
    assert sum(int(part.split()[-1]) for part in line.split(":")[1].split(",")) == 3


def test_persona_api_carries_sources(tmp_path: Path) -> None:
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from agora.server import create_app

    project, _ = _project(tmp_path)
    client = TestClient(create_app(project, auto_prime=False))
    listed = client.get("/api/personas").json()[0]["sources"]
    detail = client.get("/api/personas/per_1").json()["sources"]
    assert listed == detail
    assert listed["total"] == 3
    assert sum(int(part.split()[0]) for part in listed["built_from"].split(", ")) == 3
    assert sum(listed["by_type"].values()) == 3
    assert sum(listed["tiers"].values()) == 3


def _store(tmp_path: Path, rows: list[Evidence]):  # noqa: ANN202
    project = tmp_path / "thin"
    assert cli.main(["init", "-p", str(project)]) == 0
    conn = connect(project / "agora.db")
    EvidenceStore(conn).add(rows)
    BriefStore(conn).save(Brief(id="brf_1", company="Dyson", markdown="# Market Brief"))
    return project, conn


def _web(n: int) -> list[Evidence]:
    return [
        Evidence(id="", source_type="web", text=f"page {i}", url=f"https://x{i}.com")
        for i in range(n)
    ]


def test_thin_evidence_warning_names_the_problem_and_one_fix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project, conn = _store(tmp_path, _web(5))
    warning = cli._thin_evidence_warning(conn, str(project))
    assert warning is not None
    assert "only 5 evidence item(s) (fewer than 20)" in warning
    assert "all of one kind (5 web pages)" in warning
    assert warning.endswith("(see docs/WHAT_TO_UPLOAD.md)")
    assert warning.count("agora ingest") == 1  # exactly one suggested command

    monkeypatch.setenv("REDDIT_CLIENT_ID", "rid")
    monkeypatch.setenv("REDDIT_CLIENT_SECRET", "rsecret")
    warning = cli._thin_evidence_warning(conn, str(project))
    assert f'agora ingest reddit -p {project} --query "Dyson"' in (warning or "")


def test_no_warning_with_enough_varied_evidence(tmp_path: Path) -> None:
    rows = _web(19) + [Evidence(id="", source_type="reddit_comment", text="A real comment.")]
    project, conn = _store(tmp_path, rows)
    assert cli._thin_evidence_warning(conn, str(project)) is None


def test_many_rows_of_one_kind_still_warn(tmp_path: Path) -> None:
    project, conn = _store(tmp_path, _web(25))
    warning = cli._thin_evidence_warning(conn, str(project)) or ""
    assert "fewer than 20" not in warning
    assert "all of one kind (25 web pages)" in warning


def test_personas_generate_prints_warning_before_running(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    project, _ = _store(tmp_path, _web(3))
    ran: list[bool] = []
    monkeypatch.setattr(cli, "_run_personas_stage", lambda args: ran.append(True))
    assert cli.main(["personas", "generate", "-p", str(project), "-n", "2"]) == 0
    assert "Warning: the evidence is thin" in capsys.readouterr().out
    assert ran == [True]  # a warning, not a stop
