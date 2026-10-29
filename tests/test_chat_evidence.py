"""Tests for chat reply grounding: evidence ids on CLI turns and the server API."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import agora.server as server
from agora.llm.base import FakeLLM
from agora.pipeline.interview import chat_reply, cited_evidence_ids, persona_evidence_ids
from agora.server import create_app
from agora.store.chats import ChatStore
from agora.store.db import connect
from agora.store.evidence import EvidenceStore
from agora.store.personas import PersonaStore
from agora.types import Evidence
from conftest import make_persona


def _grounded_persona():
    return make_persona(
        "per_g", "Dana", segment_id="seg_1", provenance=["brf_1", "seg_1", "ev_a", "ev_b"]
    )


def test_persona_evidence_ids_drop_brief_and_segment() -> None:
    assert persona_evidence_ids(_grounded_persona()) == ["ev_a", "ev_b"]
    assert cited_evidence_ids("I saw it [E:ev_c] and [E: ev_c] again") == ["ev_c"]


def test_chat_reply_reports_grounding_and_citations() -> None:
    llm = FakeLLM(["Reviews said so [E:ev_z]."])
    reply, turns, basis = chat_reply(llm, _grounded_persona(), [], "Why?")
    assert reply == "Reviews said so [E:ev_z]."
    assert len(turns) == 2
    assert basis == {"grounding": ["ev_a", "ev_b"], "cited": ["ev_z"]}


@pytest.fixture()
def client(tmp_path: Path) -> TestClient:
    project = tmp_path / "proj"
    project.mkdir()
    conn = connect(project / "agora.db")
    EvidenceStore(conn).add(
        [
            Evidence(id="ev_a", source_type="upload", text="A"),
            Evidence(id="ev_b", source_type="upload", text="B"),
        ]
    )
    PersonaStore(conn).save(_grounded_persona())
    conn.close()
    return TestClient(create_app(project))


def test_server_chat_returns_evidence_and_persists(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    llm = FakeLLM(["Matte, per reviews [E:ev_b] [E:ev_fake].", "Still matte."])
    monkeypatch.setattr(server, "build_llm", lambda config, conn: llm)

    first = client.post("/api/personas/per_g/chat", json={"message": "Finish?"}).json()
    assert first["evidence_ids"] == ["ev_a", "ev_b"]  # ev_fake does not exist: dropped
    chat_id = first["chat_id"]
    assert chat_id.startswith("cht_")

    second = client.post(
        "/api/personas/per_g/chat", json={"message": "And now?", "chat_id": chat_id}
    ).json()
    assert second["chat_id"] == chat_id
    assert len(second["turns"]) == 4
    assert "Finish?" in llm.calls[1]["prompt"]

    latest = client.get("/api/personas/per_g/chat").json()
    assert latest["chat_id"] == chat_id
    assert [t["text"] for t in latest["turns"]] == [
        "Finish?", "Matte, per reviews [E:ev_b] [E:ev_fake].", "And now?", "Still matte."
    ]
    assert latest["turns"][1]["evidence_ids"] == ["ev_a", "ev_b"]
    assert latest["turns"][0]["evidence_ids"] == []


def test_server_chat_rejects_other_personas_chat(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    conn = connect(tmp_path / "proj" / "agora.db")
    PersonaStore(conn).save(make_persona("per_other", "Omar"))
    ChatStore(conn).append("cht_x", "per_other", "moderator", "hi")
    conn.close()
    monkeypatch.setattr(server, "build_llm", lambda config, conn: FakeLLM(["unused"]))
    response = client.post(
        "/api/personas/per_g/chat", json={"message": "hi", "chat_id": "cht_x"}
    )
    assert response.status_code == 400


def test_server_chat_latest_empty_and_404(client: TestClient) -> None:
    assert client.get("/api/personas/per_g/chat").json() == {"chat_id": None, "turns": []}
    assert client.get("/api/personas/ghost/chat").status_code == 404
