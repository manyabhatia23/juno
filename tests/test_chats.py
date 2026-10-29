"""Tests for persisted persona chats: ChatStore and ``agora chat`` resume."""

from __future__ import annotations

import builtins
import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from agora import cli
from agora.llm.base import FakeLLM
from agora.store.chats import ChatStore
from agora.store.db import connect
from agora.store.personas import PersonaStore
from conftest import make_persona


def test_chat_store_appends_in_order_and_finds_latest(conn: sqlite3.Connection) -> None:
    store = ChatStore(conn)
    first = store.new_chat_id()
    assert store.append(first, "per_1", "moderator", "hi") == 0
    assert store.append(first, "per_1", "persona", "hello", ["ev_1"]) == 1
    second = store.new_chat_id()
    store.append(second, "per_1", "moderator", "again")

    assert store.latest_chat_id("per_1") == second
    assert store.latest_chat_id("per_other") is None
    assert store.persona_id(first) == "per_1"
    turns = store.turns(first)
    assert [(t["role"], t["text"]) for t in turns] == [("moderator", "hi"), ("persona", "hello")]
    assert turns[1]["evidence_ids"] == ["ev_1"]


def _script_input(monkeypatch: pytest.MonkeyPatch, lines: list[str]) -> None:
    feed: Iterator[str] = iter(lines)

    def fake_input(prompt: str = "") -> str:
        try:
            return next(feed)
        except StopIteration as error:
            raise EOFError from error

    monkeypatch.setattr(builtins, "input", fake_input)


def _project_with_persona(tmp_path: Path) -> Path:
    project = tmp_path / "proj"
    assert cli.main(["init", "-p", str(project)]) == 0
    conn = connect(project / "agora.db")
    PersonaStore(conn).save(make_persona("per_1", "Dana"))
    conn.close()
    return project


def test_chat_persists_and_resumes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    project = _project_with_persona(tmp_path)
    llm = FakeLLM(["I like matte.", "Still matte."])
    monkeypatch.setattr(cli, "build_llm", lambda config, conn: llm)

    _script_input(monkeypatch, ["What finish do you like?", "exit"])
    assert cli.main(["chat", "-p", str(project), "per_1"]) == 0
    assert "Starting a new conversation with Dana." in capsys.readouterr().out

    _script_input(monkeypatch, ["And now?"])
    assert cli.main(["chat", "-p", str(project), "per_1"]) == 0
    out = capsys.readouterr().out
    assert "Resuming your last conversation with Dana (2 messages)." in out
    assert "Dana: I like matte." in out
    # The resumed history reaches the model.
    assert "What finish do you like?" in llm.calls[1]["prompt"]

    conn = connect(project / "agora.db")
    store = ChatStore(conn)
    chat_id = store.latest_chat_id("per_1")
    assert [t["text"] for t in store.turns(chat_id)] == [
        "What finish do you like?", "I like matte.", "And now?", "Still matte."
    ]


def test_chat_fresh_starts_new_conversation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    project = _project_with_persona(tmp_path)
    llm = FakeLLM(["One.", "Two."])
    monkeypatch.setattr(cli, "build_llm", lambda config, conn: llm)
    _script_input(monkeypatch, ["first"])
    assert cli.main(["chat", "-p", str(project), "per_1"]) == 0
    _script_input(monkeypatch, ["second"])
    assert cli.main(["chat", "-p", str(project), "--fresh", "per_1"]) == 0
    assert "Starting a new conversation" in capsys.readouterr().out
    assert "first" not in llm.calls[1]["prompt"]

    conn = connect(project / "agora.db")
    store = ChatStore(conn)
    assert [t["text"] for t in store.turns(store.latest_chat_id("per_1"))] == ["second", "Two."]


def test_chat_unknown_persona_says_how_to_find_ids(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = _project_with_persona(tmp_path)
    assert cli.main(["chat", "-p", str(project), "per_nope"]) == 1
    assert "agora personas list" in capsys.readouterr().err


def test_chat_prints_and_stores_based_on_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from agora.store.evidence import EvidenceStore
    from agora.types import Evidence

    project = tmp_path / "proj"
    assert cli.main(["init", "-p", str(project)]) == 0
    conn = connect(project / "agora.db")
    EvidenceStore(conn).add([Evidence(id="ev_a", source_type="upload", text="A")])
    PersonaStore(conn).save(
        make_persona("per_1", "Dana", segment_id="seg_1", provenance=["brf_1", "seg_1", "ev_a"])
    )
    conn.close()
    monkeypatch.setattr(cli, "build_llm", lambda config, conn: FakeLLM(["Sure."]))
    _script_input(monkeypatch, ["Hi"])
    assert cli.main(["chat", "-p", str(project), "per_1"]) == 0
    assert "(based on evidence: ev_a)" in capsys.readouterr().out
    conn = connect(project / "agora.db")
    store = ChatStore(conn)
    assert store.turns(store.latest_chat_id("per_1"))[1]["evidence_ids"] == ["ev_a"]
