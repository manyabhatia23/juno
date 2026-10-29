"""Tests for the panel formats: round table, reaction wall, CLI, and API."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import agora.server as server
from agora import cli
from agora.llm.base import FakeLLM
from agora.pipeline.panel import reaction_wall, round_table
from agora.server import create_app
from agora.store.db import connect
from agora.store.panels import PanelStore
from agora.store.personas import PersonaStore
from conftest import make_persona


def _panel():
    return [make_persona("per_a", "Ana"), make_persona("per_b", "Ben")]


def test_round_table_each_persona_sees_earlier_answers() -> None:
    llm = FakeLLM(["I love it.", "Unlike Ana, I find it loud.", "Fair point Ben.", "Agreed."])
    transcript = round_table(llm, _panel(), "Thoughts on the jingle?", rounds=2)

    assert [(t["round"], t["persona_name"]) for t in transcript] == [
        (1, "Ana"), (1, "Ben"), (2, "Ana"), (2, "Ben")
    ]
    assert "nobody has answered yet" in llm.calls[0]["prompt"]
    assert "Ana (round 1): I love it." in llm.calls[1]["prompt"]
    assert "Ben (round 1): Unlike Ana" in llm.calls[2]["prompt"]
    assert all(call["role"] == "respondent" for call in llm.calls)
    assert "Ana" in llm.calls[0]["system"]


def test_round_table_validates_inputs() -> None:
    with pytest.raises(ValueError):
        round_table(FakeLLM(), [], "q")
    with pytest.raises(ValueError):
        round_table(FakeLLM(), _panel(), "  ")
    with pytest.raises(ValueError):
        round_table(FakeLLM(), _panel(), "q", rounds=0)


def test_reaction_wall_tallies_in_code_and_skips_unreadable() -> None:
    llm = FakeLLM(
        [
            json.dumps({"reaction": "Cute.", "objection": "Pricey.", "would_share": "yes"}),
            "not json",
        ]
    )
    personas = [*_panel(), make_persona("per_c", "Cy")]
    llm.push(json.dumps({"reaction": "Meh.", "objection": "Seen it.", "would_share": False}))
    wall = reaction_wall(llm, personas, "Glow all day")

    reactions = wall["reactions"]
    assert reactions[0]["would_share"] is True
    assert "error" in reactions[1]
    assert reactions[2]["would_share"] is False
    assert wall["summary"] == {
        "responded": 2,
        "failed": 1,
        "would_share": 1,
        "would_not_share": 1,
        "share_rate": 0.5,
        "sharers": ["Ana"],
    }
    assert "Glow all day" in llm.calls[0]["prompt"]


def test_panel_store_roundtrip(conn) -> None:
    store = PanelStore(conn)
    first = store.create("table", "q", ["per_a"], [{"text": "x"}], {"rounds": 1})
    second = store.create("wall", "c", ["per_a"], {"summary": {}})
    assert store.get(first.id).result == [{"text": "x"}]
    assert [p.id for p in store.list()] == [second.id, first.id]
    assert [p.id for p in store.list("table")] == [first.id]
    with pytest.raises(ValueError):
        store.create("bogus", "q", [], {})


def _project(tmp_path: Path) -> Path:
    project = tmp_path / "proj"
    assert cli.main(["init", "-p", str(project)]) == 0
    conn = connect(project / "agora.db")
    for persona in _panel():
        PersonaStore(conn).save(persona)
    conn.close()
    return project


def test_cli_panel_wall_prints_summary_and_saves(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    project = _project(tmp_path)
    llm = FakeLLM(
        [
            json.dumps({"reaction": "Love.", "objection": "None.", "would_share": True}),
            json.dumps({"reaction": "No.", "objection": "Cringe.", "would_share": False}),
        ]
    )
    monkeypatch.setattr(cli, "build_llm", lambda config, conn: llm)
    assert cli.main(["panel", "wall", "-p", str(project), "--concept", "Glow"]) == 0
    out = capsys.readouterr().out
    assert "Would share: 1 of 2 (50%)." in out
    assert "Objection: Cringe." in out
    assert "synthetic panel" in out
    conn = connect(project / "agora.db")
    [saved] = PanelStore(conn).list()
    assert saved.kind == "wall" and saved.prompt == "Glow"


def test_cli_panel_table_prints_transcript(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    project = _project(tmp_path)
    monkeypatch.setattr(cli, "build_llm", lambda config, conn: FakeLLM(["Yes.", "No."]))
    assert cli.main(["panel", "table", "-p", str(project), "--prompt", "Matte or gloss?"]) == 0
    out = capsys.readouterr().out
    assert "Moderator: Matte or gloss?" in out
    assert "Ana:" in out and "Ben:" in out
    assert "Saved as panel pnl_" in out


def test_cli_panel_without_personas_explains_next_step(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = tmp_path / "empty"
    assert cli.main(["init", "-p", str(project)]) == 0
    assert cli.main(["panel", "wall", "-p", str(project), "--concept", "x"]) == 1
    assert "agora personas generate" in capsys.readouterr().err


def test_api_panel_endpoints(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project = _project(tmp_path)
    client = TestClient(create_app(project))
    llm = FakeLLM(
        [
            "Yes.",
            "No.",
            json.dumps({"reaction": "Ok.", "objection": "Hm.", "would_share": True}),
        ]
    )
    monkeypatch.setattr(server, "build_llm", lambda config, conn: llm)

    table = client.post("/api/panel/table", json={"prompt": "Matte?"}).json()
    assert table["kind"] == "table"
    assert [t["persona_name"] for t in table["result"]] == ["Ana", "Ben"]

    wall = client.post(
        "/api/panel/wall", json={"concept": "Glow", "persona_ids": ["per_a"]}
    ).json()
    assert wall["result"]["summary"]["would_share"] == 1

    listed = client.get("/api/panel").json()
    assert [p["id"] for p in listed] == [wall["id"], table["id"]]
    assert client.get(f"/api/panel/{table['id']}").json()["prompt"] == "Matte?"
    assert client.get("/api/panel/pnl_nope").status_code == 404
    assert client.post("/api/panel/wall", json={"concept": " "}).status_code == 400
    assert (
        client.post("/api/panel/wall", json={"concept": "x", "persona_ids": ["ghost"]}).status_code
        == 404
    )
