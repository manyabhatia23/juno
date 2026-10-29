"""Tests for ``agora abtest`` and the /api/abtest endpoints."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import agora.server as server
from agora import cli
from agora.llm.base import FakeLLM
from agora.server import create_app
from agora.store.ab_tests import ABTestStore
from agora.store.db import connect
from agora.store.personas import PersonaStore
from conftest import make_persona


def _rating(scores: dict[str, int]) -> str:
    return json.dumps(
        {
            "ratings": [
                {"variant": v, "score": s, "reason": "r", "objection": f"o{v}",
                 "would_share": s >= 4}
                for v, s in scores.items()
            ]
        }
    )


def _project(tmp_path: Path) -> Path:
    project = tmp_path / "proj"
    assert cli.main(["init", "-p", str(project)]) == 0
    conn = connect(project / "agora.db")
    PersonaStore(conn).save(make_persona("per_a", "Ana"))
    PersonaStore(conn).save(make_persona("per_b", "Ben"))
    conn.close()
    return project


def test_cli_abtest_with_variants_prints_ranking_and_writes_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    project = _project(tmp_path)
    llm = FakeLLM([_rating({"A": 2, "B": 5, "C": 3}), _rating({"A": 1, "B": 4, "C": 3})])
    monkeypatch.setattr(cli, "build_llm", lambda config, conn: llm)
    code = cli.main(
        ["abtest", "-p", str(project), "--variant", "Alpha", "--variant", "Beta",
         "--variant", "Gamma", "--label", "Taglines"]
    )
    out = capsys.readouterr().out
    assert code == 0, out
    assert out.index("#1        Variant B") < out.index("#2        Variant C")
    assert "Turns off: Ana, Ben" in out
    assert "does not predict real-world results" in out

    conn = connect(project / "agora.db")
    [saved] = ABTestStore(conn).list()
    assert saved.label == "Taglines"
    assert saved.variants == ["Alpha", "Beta", "Gamma"]
    report = (project / "reports" / f"abtest_{saved.id}.md").read_text()
    assert report.startswith("# Taglines")


def test_cli_abtest_reads_blank_line_separated_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _project(tmp_path)
    variants = tmp_path / "variants.txt"
    variants.write_text("First line one\nstill first\n\n\nSecond\n\n", encoding="utf-8")
    llm = FakeLLM([_rating({"A": 3, "B": 4})] * 2)
    monkeypatch.setattr(cli, "build_llm", lambda config, conn: llm)
    assert cli.main(["abtest", "-p", str(project), "--file", str(variants)]) == 0
    conn = connect(project / "agora.db")
    [saved] = ABTestStore(conn).list()
    assert saved.variants == ["First line one\nstill first", "Second"]


def test_cli_abtest_needs_two_to_five_variants(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = _project(tmp_path)
    assert cli.main(["abtest", "-p", str(project), "--variant", "Only one"]) == 1
    err = capsys.readouterr().err
    assert "between 2 and 5 variants" in err
    assert '--variant "First idea"' in err


def test_api_abtest_run_list_detail(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project = _project(tmp_path)
    client = TestClient(create_app(project))
    llm = FakeLLM([_rating({"A": 4, "B": 2}), _rating({"A": 5, "B": 1})])
    monkeypatch.setattr(server, "build_llm", lambda config, conn: llm)

    created = client.post("/api/abtest", json={"variants": ["Glow", "Shine"]}).json()
    assert created["result"]["results"][0]["letter"] == "A"
    assert created["markdown"].startswith("# A/B test")

    listed = client.get("/api/abtest").json()
    assert [item["id"] for item in listed] == [created["id"]]
    assert "result" not in listed[0]
    assert client.get(f"/api/abtest/{created['id']}").json()["variants"] == ["Glow", "Shine"]
    assert client.get("/api/abtest/abt_nope").status_code == 404
    assert client.post("/api/abtest", json={"variants": ["solo"]}).status_code == 400
