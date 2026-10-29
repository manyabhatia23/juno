"""Tests for own-account Instagram ingestion via a mocked Graph API (no live calls)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from agora import cli
from agora.connectors import instagram
from agora.sources import check

TOKEN = "IGQ-secret-token-123"


class _Resp:
    def __init__(self, status: int, payload: dict[str, Any]) -> None:
        self.status_code = status
        self._payload = payload
        self.text = str(payload)

    def json(self) -> dict[str, Any]:
        return self._payload


def _fake_graph(calls: list[tuple[str, dict[str, Any]]]):  # noqa: ANN202
    def fake_get(url: str, params: dict[str, Any], headers: dict[str, str], timeout: int):
        assert headers == {"Authorization": f"Bearer {TOKEN}"}
        assert TOKEN not in url and TOKEN not in str(params)  # never in the URL
        calls.append((url, params))
        path = url.removeprefix(instagram.GRAPH_BASE + "/")
        if path == "17841/media":
            return _Resp(
                200,
                {
                    "data": [
                        {
                            "id": "m1",
                            "caption": "Meet the new Airwrap",
                            "comments_count": 2,
                            "like_count": 900,
                            "media_type": "VIDEO",
                            "timestamp": "2026-10-01T10:00:00+0000",
                            "permalink": "https://www.instagram.com/p/m1/",
                        },
                        {"id": "m2", "caption": "", "comments_count": 0, "permalink": "p2"},
                    ]
                },
            )
        if path == "m1/comments":
            return _Resp(200, {"data": [{"id": "c1", "text": "Need this!", "like_count": 4}]})
        if path == "m1/insights":
            return _Resp(
                200,
                {
                    "data": [
                        {"name": "reach", "values": [{"value": 52000}]},
                        {"name": "saved", "values": [{"value": 310}]},
                        {"name": "shares", "values": [{"value": 88}]},
                    ]
                },
            )
        if path == "17841":
            return _Resp(200, {"id": "17841", "username": "glossy"})
        return _Resp(400, {"error": {"message": f"Unsupported get request: {path}"}})

    return fake_get


def test_own_posts_comments_and_insights(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, dict[str, Any]]] = []
    monkeypatch.setattr(instagram.requests, "get", _fake_graph(calls))
    items = instagram.fetch_own_media(TOKEN, "17841", limit=5, comments=3, insights=True)
    assert [i.source_type for i in items] == ["instagram_post", "instagram_comment"]
    post, comment = items
    assert post.text == "Meet the new Airwrap"
    assert post.url == "https://www.instagram.com/p/m1/"
    assert post.meta["like_count"] == 900 and post.meta["comments_count"] == 2
    assert post.meta["reach"] == 52000 and post.meta["saved"] == 310 and post.meta["shares"] == 88
    assert comment.text == "Need this!"
    assert comment.meta["post_url"] == post.url
    assert "username" not in instagram._COMMENT_FIELDS  # commenters are never identified
    paths = [url.removeprefix(instagram.GRAPH_BASE + "/") for url, _ in calls]
    assert paths == ["17841/media", "m1/insights", "m1/comments"]  # m2 had no comments
    assert all("hashtag" not in path and "ig_hashtag" not in path for path in paths)


def test_insights_unavailable_is_not_fatal_but_media_errors_are(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_get(url: str, params: dict[str, Any], headers: dict[str, str], timeout: int):
        if url.endswith("/insights"):
            return _Resp(400, {"error": {"message": "metric not supported"}})
        if url.endswith("/media"):
            return _Resp(200, {"data": [{"id": "m1", "caption": "Hi", "comments_count": 0}]})
        return _Resp(190, {})

    monkeypatch.setattr(instagram.requests, "get", fake_get)
    (post,) = instagram.fetch_own_media(TOKEN, "17841", insights=True)
    assert "reach" not in post.meta

    monkeypatch.setattr(
        instagram.requests,
        "get",
        lambda *a, **k: _Resp(400, {"error": {"message": "Invalid OAuth access token."}}),
    )
    with pytest.raises(instagram.requests.HTTPError, match="Invalid OAuth access token"):
        instagram.fetch_own_media(TOKEN, "17841")


def test_cli_requires_mine_and_keys_then_ingests(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    project = tmp_path / "proj"
    assert cli.main(["init", "-p", str(project)]) == 0
    assert cli.main(["ingest", "instagram", "-p", str(project)]) == 1
    assert "only your own Instagram account" in capsys.readouterr().err
    assert cli.main(["ingest", "instagram", "-p", str(project), "--mine"]) == 1
    assert "INSTAGRAM_ACCESS_TOKEN and INSTAGRAM_USER_ID" in capsys.readouterr().err

    monkeypatch.setenv("INSTAGRAM_ACCESS_TOKEN", TOKEN)
    monkeypatch.setenv("INSTAGRAM_USER_ID", "17841")
    monkeypatch.setattr(instagram.requests, "get", _fake_graph([]))
    argv = ["ingest", "instagram", "-p", str(project), "--mine", "--insights"]
    assert cli.main(argv) == 0
    out = capsys.readouterr().out
    assert "1 post(s) and 1 comment(s) with insights; 2 new" in out
    assert TOKEN not in out


def test_doctor_reports_and_checks_instagram(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["doctor", "-p", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "Instagram missing INSTAGRAM_ACCESS_TOKEN, INSTAGRAM_USER_ID" in out
    assert "instagram_manage_insights" in out and "long-lived token" in out

    monkeypatch.setenv("INSTAGRAM_ACCESS_TOKEN", TOKEN)
    monkeypatch.setenv("INSTAGRAM_USER_ID", "17841")
    monkeypatch.setattr(instagram.requests, "get", _fake_graph([]))
    monkeypatch.setattr("agora.connectors.bluesky.search_bluesky", lambda q, limit: [])
    monkeypatch.setattr("agora.connectors.mastodon.search_mastodon", lambda *a, **k: [])
    results = {r.source: r for r in check.check_sources()}
    assert results["instagram"].status == "ok"
    assert results["instagram"].detail == "connected to @glossy"
