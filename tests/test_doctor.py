"""Tests for ``agora doctor``: backend detection without ever printing a key."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from agora import cli


def test_doctor_cli_backend_without_key(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """With no key, doctor reports the Claude CLI backend and haiku/sonnet routing."""
    assert cli.main(["doctor", "-p", str(tmp_path / "demo")]) == 0
    out = capsys.readouterr().out
    assert "Claude Code CLI" in out
    assert "Anthropic API key:  not found" in out
    assert "not created yet" in out
    assert "respondent  haiku" in out
    assert "writer      sonnet" in out


def test_doctor_api_backend_never_prints_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """With a key and the package, doctor names the API backend and full model ids."""
    from tests.test_api_client import _make_fake_anthropic

    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-secret-value-123")
    monkeypatch.setitem(sys.modules, "anthropic", _make_fake_anthropic())
    assert cli.main(["doctor", "-p", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "Anthropic API (uses your API credits)" in out
    assert "found (from terminal environment; not shown)" in out
    assert "respondent  claude-haiku-5-5" in out
    assert "sk-secret-value-123" not in out


def test_doctor_key_without_package_suggests_install(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A key with no anthropic package falls back to the CLI and says how to fix it."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-x")
    monkeypatch.setitem(sys.modules, "anthropic", None)
    assert cli.main(["doctor", "-p", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "not installed" in out
    assert 'pip install "agora[api]"' in out


def test_unexpected_error_prints_plain_message_not_traceback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Any unexpected exception becomes a one-line message with a next step."""

    def boom(args):  # noqa: ANN001
        raise ValueError("bad value")

    monkeypatch.setattr(cli, "_cmd_doctor", boom)
    assert cli.main(["doctor", "-p", str(tmp_path)]) == 1
    err = capsys.readouterr().err
    assert "something unexpected went wrong (ValueError: bad value)" in err
    assert "AGORA_DEBUG=1" in err
    assert "Traceback" not in err
