"""Tests for the Claude CLI adapter, with subprocess.run monkeypatched.

No real ``claude`` binary is invoked and no network access happens: every
test replaces ``agora.llm.claude.subprocess.run`` with a stub that returns a
scripted ``CompletedProcess``.
"""

from __future__ import annotations

import json
import sqlite3
import subprocess
from typing import Any

import pytest

from agora.config import Config
from agora.llm.base import LLM, LLMError
from agora.llm.claude import ClaudeCLI


def _envelope(result: str, is_error: bool = False) -> str:
    """Build a minimal claude -p --output-format json envelope string."""
    return json.dumps(
        {"type": "result", "subtype": "success", "is_error": is_error, "result": result}
    )


def _completed(stdout: str, returncode: int = 0, stderr: str = "") -> subprocess.CompletedProcess:
    """Build a CompletedProcess like subprocess.run would return."""
    return subprocess.CompletedProcess(
        args=["claude"], returncode=returncode, stdout=stdout, stderr=stderr
    )


def _config(tmp_path, cache: bool = True) -> Config:
    """Build a minimal Config pointed at a scratch project directory."""
    return Config(project_dir=tmp_path, claude_bin="claude", timeout=5.0, cache=cache)


def test_protocol_compatible(tmp_path) -> None:
    """ClaudeCLI structurally satisfies the LLM protocol."""
    client = ClaudeCLI(_config(tmp_path))
    assert isinstance(client, LLM)


def test_complete_success_parses_envelope(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A single successful subprocess call returns the envelope's result text."""
    calls: list[list[str]] = []

    def fake_run(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess:
        calls.append(args)
        return _completed(_envelope("hello there"))

    monkeypatch.setattr(subprocess, "run", fake_run)
    client = ClaudeCLI(_config(tmp_path))

    result = client.complete("say hi", system="be brief", role="respondent")

    assert result == "hello there"
    assert len(calls) == 1
    args = calls[0]
    assert "--model" in args and "sonnet" in args
    assert "--append-system-prompt" in args and "be brief" in args
    assert "--strict-mcp-config" in args
    assert "--tools" in args
    assert args[-2:] == ["--", "say hi"]


def test_prompt_starting_with_dash_is_positional(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A prompt beginning with '-' is passed after '--' so it cannot be a flag."""
    calls: list[list[str]] = []

    def fake_run(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess:
        calls.append(args)
        return _completed(_envelope("handled"))

    monkeypatch.setattr(subprocess, "run", fake_run)
    client = ClaudeCLI(_config(tmp_path))

    result = client.complete("--not-a-flag say something")

    assert result == "handled"
    args = calls[0]
    separator_index = args.index("--")
    assert args[separator_index + 1] == "--not-a-flag say something"
    assert args[separator_index + 1 :] == ["--not-a-flag say something"]


def test_complete_retries_then_succeeds(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A transient nonzero exit is retried and a later success is returned."""
    sleeps: list[float] = []
    attempts = {"n": 0}

    def fake_run(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess:
        attempts["n"] += 1
        if attempts["n"] < 2:
            return _completed("", returncode=1, stderr="transient failure")
        return _completed(_envelope("recovered"))

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setattr("agora.llm.claude.time.sleep", lambda seconds: sleeps.append(seconds))
    client = ClaudeCLI(_config(tmp_path))

    result = client.complete("prompt")

    assert result == "recovered"
    assert attempts["n"] == 2
    assert sleeps == [1.0]


def test_complete_raises_after_exhausted_retries(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Persistent failure across all retries raises LLMError with stderr context."""

    def fake_run(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess:
        return _completed("", returncode=1, stderr="permanent failure detail")

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setattr("agora.llm.claude.time.sleep", lambda seconds: None)
    client = ClaudeCLI(_config(tmp_path))

    with pytest.raises(LLMError, match="permanent failure detail"):
        client.complete("prompt")


def test_complete_caches_across_calls(
    tmp_path, monkeypatch: pytest.MonkeyPatch, conn: sqlite3.Connection
) -> None:
    """An identical second call is served from the cache without a subprocess call."""
    calls = {"n": 0}

    def fake_run(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess:
        calls["n"] += 1
        return _completed(_envelope("cached text"))

    monkeypatch.setattr(subprocess, "run", fake_run)
    client = ClaudeCLI(_config(tmp_path), conn=conn)

    first = client.complete("same prompt", system="sys", role="analyst")
    second = client.complete("same prompt", system="sys", role="analyst")

    assert first == "cached text"
    assert second == "cached text"
    assert calls["n"] == 1

    row = conn.execute("SELECT response FROM llm_cache").fetchone()
    assert row["response"] == "cached text"


def test_complete_json_retries_once_on_invalid_json(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An invalid JSON response triggers one corrective retry, then succeeds."""
    calls = {"n": 0}

    def fake_run(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess:
        calls["n"] += 1
        if calls["n"] == 1:
            return _completed(_envelope("not json at all"))
        return _completed(_envelope('```json\n{"name": "Alex", "age": 30}\n```'))

    monkeypatch.setattr(subprocess, "run", fake_run)
    client = ClaudeCLI(_config(tmp_path))

    value = client.complete_json("describe a persona", required_keys=("name", "age"))

    assert value == {"name": "Alex", "age": 30}
    assert calls["n"] == 2


def test_complete_json_raises_when_still_invalid_after_retry(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """If the corrective retry is also invalid, complete_json raises LLMError."""
    calls = {"n": 0}

    def fake_run(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess:
        calls["n"] += 1
        return _completed(_envelope("still not json"))

    monkeypatch.setattr(subprocess, "run", fake_run)
    client = ClaudeCLI(_config(tmp_path))

    with pytest.raises(LLMError):
        client.complete_json("describe a persona", required_keys=("name",))

    assert calls["n"] == 2


def test_complete_raises_on_empty_result(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """An envelope with an empty result string raises LLMError after retries."""

    def fake_run(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess:
        return _completed(_envelope(""))

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setattr("agora.llm.claude.time.sleep", lambda seconds: None)
    client = ClaudeCLI(_config(tmp_path))

    with pytest.raises(LLMError):
        client.complete("prompt")


def test_complete_raises_on_is_error_flag(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """An envelope with is_error true raises LLMError after retries."""

    def fake_run(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess:
        return _completed(_envelope("partial", is_error=True))

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setattr("agora.llm.claude.time.sleep", lambda seconds: None)
    client = ClaudeCLI(_config(tmp_path))

    with pytest.raises(LLMError):
        client.complete("prompt")


def test_no_cache_without_conn(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Without a db connection, every call invokes the subprocess even if identical."""
    calls = {"n": 0}

    def fake_run(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess:
        calls["n"] += 1
        return _completed(_envelope("text"))

    monkeypatch.setattr(subprocess, "run", fake_run)
    client = ClaudeCLI(_config(tmp_path))

    client.complete("same prompt")
    client.complete("same prompt")

    assert calls["n"] == 2
