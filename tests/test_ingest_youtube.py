"""Tests for YouTube comment ingestion (videos plus top comments as evidence rows)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from agora import cli
from agora.connectors import youtube
from agora.store.db import connect
from agora.store.evidence import EvidenceStore


class _Resp:
    def __init__(self, status: int, payload: dict[str, Any] | None = None, text: str = "") -> None:
        self.status_code = status
        self._payload = payload or {}
        self.text = text

    def json(self) -> dict[str, Any]:
        return self._payload


def _thread(cid: str, text: str, likes: int) -> dict[str, Any]:
    snippet = {"textOriginal": text, "likeCount": likes, "publishedAt": "2026-10-01T00:00:00Z"}
    return {"id": cid, "snippet": {"topLevelComment": {"id": cid, "snippet": snippet}}}


def _fake_api(calls: list[tuple[str, dict[str, Any]]]):  # noqa: ANN202
    def fake_get(url: str, params: dict[str, Any], timeout: int) -> _Resp:
        calls.append((url, params))
        if url.endswith("/search"):
            return _Resp(200, {"items": [{"id": {"videoId": "v1"}}, {"id": {"videoId": "v2"}}]})
        if url.endswith("/videos"):
            return _Resp(
                200,
                {
                    "items": [
                        {
                            "id": "v1",
                            "snippet": {"title": "Airwrap 1 year later"},
                            "statistics": {},
                        },
                        {"id": "v2", "snippet": {"title": "Dyson V15 review"}, "statistics": {}},
                    ]
                },
            )
        if params["videoId"] == "v2":
            return _Resp(403, text='{"error": {"errors": [{"reason": "commentsDisabled"}]}}')
        return _Resp(
            200, {"items": [_thread("c1", "Mine died at month 10.", 42), _thread("c2", "", 1)]}
        )

    return fake_get


def test_videos_and_comments_become_separate_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, dict[str, Any]]] = []
    monkeypatch.setattr(youtube.requests, "get", _fake_api(calls))
    items = youtube.search_youtube_with_comments("dyson", api_key="k", limit=2, comments=5)
    assert [item.source_type for item in items] == ["youtube", "youtube_comment", "youtube"]
    comment = items[1]
    assert comment.text == "Mine died at month 10."
    assert comment.license_tier == "yellow"
    assert comment.url == "https://www.youtube.com/watch?v=v1&lc=c1"
    assert comment.meta["video_url"] == "https://www.youtube.com/watch?v=v1"
    assert comment.meta["video_title"] == "Airwrap 1 year later"
    assert comment.meta["like_count"] == 42
    comment_call = next(params for url, params in calls if url.endswith("commentThreads"))
    assert comment_call["maxResults"] == 5 and comment_call["order"] == "relevance"


def test_other_comment_errors_raise(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        youtube.requests, "get", lambda url, params, timeout: _Resp(500, text="boom")
    )
    video = youtube.Evidence(
        id="", source_type="youtube", text="t", url="https://www.youtube.com/watch?v=v9"
    )
    with pytest.raises(youtube.requests.HTTPError, match="500"):
        youtube.fetch_video_comments(video, api_key="k")


def test_cli_ingest_youtube(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    project = tmp_path / "proj"
    assert cli.main(["init", "-p", str(project)]) == 0
    assert cli.main(["ingest", "youtube", "-p", str(project), "--query", "dyson"]) == 1
    assert "YOUTUBE_API_KEY" in capsys.readouterr().err

    monkeypatch.setenv("YOUTUBE_API_KEY", "k")
    monkeypatch.setattr(youtube.requests, "get", _fake_api([]))
    argv = ["ingest", "youtube", "-p", str(project), "--query", "dyson", "--comments", "3"]
    assert cli.main(argv) == 0
    assert "2 video(s) and 1 comment(s); 3 new" in capsys.readouterr().out
    assert EvidenceStore(connect(project / "agora.db")).count() == 3
