"""Tests for social-source keys in ``agora doctor`` and ``.env`` loading."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
import requests

from agora import cli, config
from agora.sources import check
from agora.sources.keys import SOURCE_KEY_VARS


def test_doctor_reports_missing_source_keys_with_how_to(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["doctor", "-p", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "Reddit    missing REDDIT_CLIENT_ID, REDDIT_CLIENT_SECRET" in out
    assert "reddit.com/prefs/apps" in out
    assert 'type "script"' in out
    assert "YouTube   missing YOUTUBE_API_KEY" in out
    assert "YouTube Data API v3" in out
    assert "Live source checks" not in out  # opt-in only


def test_doctor_reports_found_keys_without_values(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("REDDIT_CLIENT_ID", "id-value-111")
    monkeypatch.setenv("REDDIT_CLIENT_SECRET", "secret-value-222")
    monkeypatch.setenv("YOUTUBE_API_KEY", "yt-value-333")
    assert cli.main(["doctor", "-p", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "Reddit    found" in out
    assert "YouTube   found" in out
    for secret in ("id-value-111", "secret-value-222", "yt-value-333"):
        assert secret not in out


def test_partial_reddit_keys_count_as_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("REDDIT_CLIENT_ID", "only-the-id")
    cli.main(["doctor", "-p", str(tmp_path)])
    assert "Reddit    missing REDDIT_CLIENT_SECRET" in capsys.readouterr().out


def test_dotenv_loads_source_keys(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The same .env loading that serves ANTHROPIC_API_KEY covers the source keys."""
    for var in SOURCE_KEY_VARS:  # register restore-to-absent before .env sets them
        monkeypatch.setenv(var, "placeholder")
        monkeypatch.delenv(var)
    monkeypatch.delenv("AGORA_NO_DOTENV")
    monkeypatch.setattr(config, "REPO_ROOT", tmp_path / "no_repo_env")
    project = tmp_path / "proj"
    project.mkdir()
    (project / ".env").write_text(
        "REDDIT_CLIENT_ID=rid\nREDDIT_CLIENT_SECRET=rsecret\nYOUTUBE_API_KEY=ykey\n"
    )
    config.Config.load(project)
    assert os.environ["REDDIT_CLIENT_ID"] == "rid"
    assert os.environ["REDDIT_CLIENT_SECRET"] == "rsecret"
    assert os.environ["YOUTUBE_API_KEY"] == "ykey"


class _Resp:
    def __init__(self, status: int, text: str = "") -> None:
        self.status_code = status
        self.text = text


def test_check_sources_skips_unconfigured_and_reports_failures(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("agora.connectors.bluesky.search_bluesky", lambda q, limit: [])

    def mastodon_down(*args, **kwargs):  # noqa: ANN002, ANN003
        raise requests.HTTPError("status 503: down")

    monkeypatch.setattr("agora.connectors.mastodon.search_mastodon", mastodon_down)
    results = {r.source: r for r in check.check_sources()}
    assert results["reddit"].status == "skipped"
    assert results["youtube"].status == "skipped"
    assert results["bluesky"].status == "ok"
    assert results["mastodon"].status == "failed"
    assert "503" in results["mastodon"].detail


def test_check_sources_calls_configured_sources(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REDDIT_CLIENT_ID", "rid")
    monkeypatch.setenv("REDDIT_CLIENT_SECRET", "rsecret")
    monkeypatch.setenv("YOUTUBE_API_KEY", "ykey")
    calls: dict[str, object] = {}
    monkeypatch.setattr(
        "agora.connectors.reddit._fetch_app_token",
        lambda cid, secret: calls.setdefault("reddit", (cid, secret)) and "tok",
    )

    def fake_get(url, params, timeout):  # noqa: ANN001
        calls["youtube"] = params
        return _Resp(403, "quota exceeded")

    monkeypatch.setattr(check.requests, "get", fake_get)
    monkeypatch.setattr("agora.connectors.bluesky.search_bluesky", lambda q, limit: [])
    monkeypatch.setattr("agora.connectors.mastodon.search_mastodon", lambda *a, **k: [])
    results = {r.source: r for r in check.check_sources()}
    assert calls["reddit"] == ("rid", "rsecret")
    assert results["reddit"].status == "ok"
    assert calls["youtube"]["maxResults"] == 1  # type: ignore[index]
    assert results["youtube"].status == "failed"
    assert "quota exceeded" in results["youtube"].detail


def test_doctor_check_sources_prints_results(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(
        cli,
        "check_sources",
        lambda: [check.CheckResult("bluesky", "ok", "public search answered")],
    )
    assert cli.main(["doctor", "-p", str(tmp_path), "--check-sources"]) == 0
    out = capsys.readouterr().out
    assert "no Anthropic credits" in out
    assert "bluesky   ok: public search answered" in out
