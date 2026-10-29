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
