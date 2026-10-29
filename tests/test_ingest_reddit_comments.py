"""Tests for Reddit comment ingestion (top-level comments as reddit_comment rows)."""

from __future__ import annotations

from typing import Any

import pytest

from agora.connectors import reddit


class _Resp:
    def __init__(self, status: int, payload: Any = None, text: str = "") -> None:
        self.status_code = status
        self._payload = payload
        self.text = text

    def json(self) -> Any:
        return self._payload


def _post(pid: str, title: str) -> dict[str, Any]:
    return {
        "kind": "t3",
        "data": {
            "id": pid,
            "title": title,
            "selftext": "",
            "subreddit": "Dyson",
            "permalink": f"/r/Dyson/comments/{pid}/x/",
        },
    }


def _comment(cid: str, body: str, score: int) -> dict[str, Any]:
    return {
        "kind": "t1",
        "data": {
            "id": cid,
            "body": body,
            "score": score,
            "subreddit": "Dyson",
            "permalink": f"/r/Dyson/comments/p1/x/{cid}/",
        },
    }


def test_posts_and_top_comments_become_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, dict[str, Any]]] = []
    monkeypatch.setattr(reddit, "_fetch_app_token", lambda cid, secret: "tok")

    def fake_get(url: str, params: dict[str, Any], headers: dict[str, str], timeout: int):
        calls.append((url, params))
        assert headers["Authorization"] == "Bearer tok"
        if url.endswith("/search"):
            return _Resp(200, {"data": {"children": [_post("p1", "Airwrap died")]}})
        listing = {
            "data": {
                "children": [
                    _comment("c1", "Mine too, at 10 months.", 57),
                    _comment("c2", "[deleted]", 3),
                    {"kind": "more", "data": {"children": ["c9"]}},
                    _comment("c3", "Support replaced it.", 12),
                ]
            }
        }
        return _Resp(200, [{"data": {"children": []}}, listing])

    monkeypatch.setattr(reddit.requests, "get", fake_get)
    items = reddit.search_reddit_with_comments(
        "airwrap", client_id="id", client_secret="secret", limit=5, comments=2
    )
    assert [item.source_type for item in items] == ["reddit", "reddit_comment", "reddit_comment"]
    first = items[1]
    assert first.text == "Mine too, at 10 months."
    assert first.license_tier == "yellow"
    assert first.url == "https://www.reddit.com/r/Dyson/comments/p1/x/c1/"
    assert first.meta["subreddit"] == "Dyson"
    assert first.meta["score"] == 57
    assert first.meta["permalink"] == "/r/Dyson/comments/p1/x/c1/"
    comments_call = calls[1]
    assert comments_call[0] == "https://oauth.reddit.com/comments/p1"
    assert comments_call[1] == {"limit": 2, "depth": 1, "sort": "top"}


def test_missing_credentials_make_no_request(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("network used")

    monkeypatch.setattr(reddit.requests, "post", fail)
    with pytest.raises(ValueError, match="REDDIT_CLIENT_ID"):
        reddit.search_reddit_with_comments("q", client_id="", client_secret="")


def test_comment_errors_raise(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(reddit.requests, "get", lambda *a, **k: _Resp(429, text="slow down"))
    post = reddit.Evidence(id="", source_type="reddit", text="t", meta={"id": "p1"})
    with pytest.raises(reddit.requests.HTTPError, match="429"):
        reddit.fetch_post_comments("tok", post)
