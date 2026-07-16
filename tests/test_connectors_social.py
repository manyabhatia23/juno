"""Tests for the Bluesky, Mastodon, and YouTube evidence connectors.

All network calls are monkeypatched; no real HTTP requests are made.
"""

from __future__ import annotations

from typing import Any

import pytest
import requests

from agora.connectors.bluesky import search_bluesky
from agora.connectors.mastodon import search_mastodon
from agora.connectors.youtube import search_youtube


class _FakeResponse:
    """Minimal stand-in for requests.Response used in these tests."""

    def __init__(self, status_code: int, payload: Any = None, text: str = "") -> None:
        self.status_code = status_code
        self._payload = payload if payload is not None else {}
        self.text = text

    def json(self) -> Any:
        return self._payload


# ---------------------------------------------------------------------------
# Bluesky
# ---------------------------------------------------------------------------

_BLUESKY_POSTS = {
    "posts": [
        {
            "uri": "at://did:plc:abc/app.bsky.feed.post/rkey123",
            "author": {"handle": "alice.bsky.social"},
            "record": {"text": "Loving the new tool", "createdAt": "2026-07-01T00:00:00Z"},
            "likeCount": 12,
            "repostCount": 3,
            "replyCount": 4,
            "quoteCount": 1,
        },
        {
            "uri": "at://did:plc:def/app.bsky.feed.post/rkey456",
            "author": {"handle": "bob.bsky.social"},
            "record": {"text": "   ", "createdAt": "2026-07-02T00:00:00Z"},
            "likeCount": 0,
        },
    ]
}


class TestSearchBluesky:
    """Bluesky connector, network calls monkeypatched."""

    def test_primary_host_maps_fields_and_skips_empty(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        captured: dict[str, Any] = {}

        def fake_get(
            url: str, params: dict[str, Any], headers: dict[str, str], timeout: int
        ) -> _FakeResponse:
            captured["url"] = url
            captured["params"] = params
            return _FakeResponse(200, _BLUESKY_POSTS)

        monkeypatch.setattr("agora.connectors.bluesky.requests.get", fake_get)

        items = search_bluesky("new tool", limit=10)

        assert captured["url"].startswith("https://api.bsky.app")
        assert captured["params"]["q"] == "new tool"
        assert captured["params"]["limit"] == 10
        assert len(items) == 1
        item = items[0]
        assert item.source_type == "bluesky"
        assert item.license_tier == "yellow"
        assert item.text == "Loving the new tool"
        assert item.url == "https://bsky.app/profile/alice.bsky.social/post/rkey123"
        assert item.meta["likeCount"] == 12
        assert item.meta["repostCount"] == 3
        assert item.meta["replyCount"] == 4
        assert item.meta["quoteCount"] == 1
        assert item.meta["author_handle"] == "alice.bsky.social"
        assert item.meta["created_at"] == "2026-07-01T00:00:00Z"

    def test_falls_back_to_public_host_on_403(self, monkeypatch: pytest.MonkeyPatch) -> None:
        hosts: list[str] = []

        def fake_get(
            url: str, params: dict[str, Any], headers: dict[str, str], timeout: int
        ) -> _FakeResponse:
            hosts.append(url)
            if url.startswith("https://api.bsky.app"):
                return _FakeResponse(403)
            return _FakeResponse(200, _BLUESKY_POSTS)

        monkeypatch.setattr("agora.connectors.bluesky.requests.get", fake_get)

        items = search_bluesky("q")

        assert hosts[0].startswith("https://api.bsky.app")
        assert hosts[1].startswith("https://public.api.bsky.app")
        assert len(items) == 1

    def test_authenticated_retry_when_both_hosts_403(self, monkeypatch: pytest.MonkeyPatch) -> None:
        get_calls: list[dict[str, Any]] = []

        def fake_get(
            url: str, params: dict[str, Any], headers: dict[str, str], timeout: int
        ) -> _FakeResponse:
            get_calls.append({"url": url, "headers": headers})
            if "Authorization" in headers:
                return _FakeResponse(200, _BLUESKY_POSTS)
            return _FakeResponse(403)

        def fake_post(
            url: str, json: dict[str, Any], headers: dict[str, str], timeout: int
        ) -> _FakeResponse:
            assert json == {"identifier": "me.bsky.social", "password": "app-pw"}
            return _FakeResponse(200, {"accessJwt": "jwt-token"})

        monkeypatch.setattr("agora.connectors.bluesky.requests.get", fake_get)
        monkeypatch.setattr("agora.connectors.bluesky.requests.post", fake_post)

        items = search_bluesky("q", handle="me.bsky.social", app_password="app-pw")

        assert len(items) == 1
        auth_call = get_calls[-1]
        assert auth_call["url"].startswith("https://api.bsky.app")
        assert auth_call["headers"]["Authorization"] == "Bearer jwt-token"

    def test_both_hosts_403_no_creds_raises_http_error(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def fake_get(
            url: str, params: dict[str, Any], headers: dict[str, str], timeout: int
        ) -> _FakeResponse:
            return _FakeResponse(403)

        monkeypatch.setattr("agora.connectors.bluesky.requests.get", fake_get)

        with pytest.raises(requests.HTTPError, match="BLUESKY_HANDLE"):
            search_bluesky("q")

    def test_non_fallback_error_raises(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def fake_get(
            url: str, params: dict[str, Any], headers: dict[str, str], timeout: int
        ) -> _FakeResponse:
            return _FakeResponse(500, text="boom")

        monkeypatch.setattr("agora.connectors.bluesky.requests.get", fake_get)

        with pytest.raises(requests.HTTPError, match="500"):
            search_bluesky("q")

    def test_limit_clamped_to_100(self, monkeypatch: pytest.MonkeyPatch) -> None:
        captured: dict[str, Any] = {}

        def fake_get(
            url: str, params: dict[str, Any], headers: dict[str, str], timeout: int
        ) -> _FakeResponse:
            captured["params"] = params
            return _FakeResponse(200, {"posts": []})

        monkeypatch.setattr("agora.connectors.bluesky.requests.get", fake_get)

        search_bluesky("q", limit=500)
        assert captured["params"]["limit"] == 100


# ---------------------------------------------------------------------------
# Mastodon
# ---------------------------------------------------------------------------

_MASTODON_TIMELINE = [
    {
        "content": "<p>Great <b>launch</b> today</p>",
        "url": "https://mastodon.social/@carol/1",
        "reblogs_count": 5,
        "favourites_count": 9,
        "replies_count": 2,
        "created_at": "2026-07-01T12:00:00.000Z",
    },
    {
        "content": "   ",
        "url": "https://mastodon.social/@dave/2",
        "reblogs_count": 0,
        "favourites_count": 0,
        "replies_count": 0,
        "created_at": "2026-07-02T12:00:00.000Z",
    },
]


class TestSearchMastodon:
    """Mastodon connector, network calls monkeypatched."""

    def test_hashtag_timeline_no_auth(self, monkeypatch: pytest.MonkeyPatch) -> None:
        captured: dict[str, Any] = {}

        def fake_get(
            url: str, params: dict[str, Any], headers: dict[str, str], timeout: int
        ) -> _FakeResponse:
            captured["url"] = url
            captured["params"] = params
            captured["headers"] = headers
            return _FakeResponse(200, _MASTODON_TIMELINE)

        monkeypatch.setattr("agora.connectors.mastodon.requests.get", fake_get)

        items = search_mastodon("ignored", hashtag="launch", limit=10)

        assert captured["url"] == "https://mastodon.social/api/v1/timelines/tag/launch"
        assert captured["headers"] == {}
        assert len(items) == 1
        item = items[0]
        assert item.source_type == "mastodon"
        assert item.license_tier == "yellow"
        assert item.text == "Great launch today"
        assert item.url == "https://mastodon.social/@carol/1"
        assert item.meta["favourites_count"] == 9
        assert item.meta["reblogs_count"] == 5
        assert item.meta["replies_count"] == 2
        assert item.meta["instance"] == "mastodon.social"

    def test_keyword_search_with_token(self, monkeypatch: pytest.MonkeyPatch) -> None:
        captured: dict[str, Any] = {}

        def fake_get(
            url: str, params: dict[str, Any], headers: dict[str, str], timeout: int
        ) -> _FakeResponse:
            captured["url"] = url
            captured["params"] = params
            captured["headers"] = headers
            return _FakeResponse(200, {"statuses": _MASTODON_TIMELINE})

        monkeypatch.setattr("agora.connectors.mastodon.requests.get", fake_get)

        items = search_mastodon("robotics", access_token="tok", instance="fosstodon.org")

        assert captured["url"] == "https://fosstodon.org/api/v2/search"
        assert captured["params"]["q"] == "robotics"
        assert captured["params"]["type"] == "statuses"
        assert captured["headers"]["Authorization"] == "Bearer tok"
        assert len(items) == 1

    def test_no_hashtag_no_token_raises_before_network(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        calls: list[str] = []

        def fake_get(*args: Any, **kwargs: Any) -> _FakeResponse:
            calls.append("get")
            return _FakeResponse(200, [])

        monkeypatch.setattr("agora.connectors.mastodon.requests.get", fake_get)

        with pytest.raises(ValueError, match="access_token"):
            search_mastodon("keyword")
        assert calls == []

    def test_non_200_raises(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def fake_get(
            url: str, params: dict[str, Any], headers: dict[str, str], timeout: int
        ) -> _FakeResponse:
            return _FakeResponse(429, text="slow down")

        monkeypatch.setattr("agora.connectors.mastodon.requests.get", fake_get)

        with pytest.raises(requests.HTTPError, match="429"):
            search_mastodon("q", hashtag="tag")

    def test_limit_clamped_to_40(self, monkeypatch: pytest.MonkeyPatch) -> None:
        captured: dict[str, Any] = {}

        def fake_get(
            url: str, params: dict[str, Any], headers: dict[str, str], timeout: int
        ) -> _FakeResponse:
            captured["params"] = params
            return _FakeResponse(200, [])

        monkeypatch.setattr("agora.connectors.mastodon.requests.get", fake_get)

        search_mastodon("q", hashtag="tag", limit=200)
        assert captured["params"]["limit"] == 40


# ---------------------------------------------------------------------------
# YouTube
# ---------------------------------------------------------------------------

_YT_SEARCH = {
    "items": [
        {"id": {"videoId": "vid1"}},
        {"id": {"videoId": "vid2"}},
        {"id": {"kind": "channel"}},
    ]
}

_YT_VIDEOS = {
    "items": [
        {
            "id": "vid1",
            "snippet": {
                "title": "Deep dive",
                "description": "A thorough review",
                "channelTitle": "TechChannel",
                "publishedAt": "2026-07-01T00:00:00Z",
            },
            "statistics": {"viewCount": "1000", "likeCount": "50", "commentCount": "8"},
        },
        {
            "id": "vid2",
            "snippet": {
                "title": "",
                "description": "",
                "channelTitle": "X",
                "publishedAt": "2026-07-02T00:00:00Z",
            },
            "statistics": {"viewCount": "5"},
        },
    ]
}


class TestSearchYoutube:
    """YouTube connector, network calls monkeypatched."""

    def test_missing_api_key_raises_before_network(self, monkeypatch: pytest.MonkeyPatch) -> None:
        calls: list[str] = []

        def fake_get(*args: Any, **kwargs: Any) -> _FakeResponse:
            calls.append("get")
            return _FakeResponse(200, {})

        monkeypatch.setattr("agora.connectors.youtube.requests.get", fake_get)

        with pytest.raises(ValueError, match="API key"):
            search_youtube("q", api_key="")
        assert calls == []

    def test_search_then_batched_videos(self, monkeypatch: pytest.MonkeyPatch) -> None:
        captured: list[dict[str, Any]] = []

        def fake_get(url: str, params: dict[str, Any], timeout: int) -> _FakeResponse:
            captured.append({"url": url, "params": params})
            if url.endswith("/search"):
                return _FakeResponse(200, _YT_SEARCH)
            return _FakeResponse(200, _YT_VIDEOS)

        monkeypatch.setattr("agora.connectors.youtube.requests.get", fake_get)

        items = search_youtube("robots", api_key="key", limit=10, days=7)

        assert captured[0]["url"].endswith("/search")
        assert captured[0]["params"]["maxResults"] == 10
        assert "publishedAfter" in captured[0]["params"]
        assert captured[1]["url"].endswith("/videos")
        assert captured[1]["params"]["id"] == "vid1,vid2"
        assert captured[1]["params"]["part"] == "snippet,statistics"

        assert len(items) == 1
        item = items[0]
        assert item.source_type == "youtube"
        assert item.license_tier == "green"
        assert item.url == "https://www.youtube.com/watch?v=vid1"
        assert item.meta["viewCount"] == 1000
        assert item.meta["likeCount"] == 50
        assert item.meta["commentCount"] == 8
        assert item.meta["channel_title"] == "TechChannel"

    def test_no_video_ids_skips_second_call(self, monkeypatch: pytest.MonkeyPatch) -> None:
        calls: list[str] = []

        def fake_get(url: str, params: dict[str, Any], timeout: int) -> _FakeResponse:
            calls.append(url)
            return _FakeResponse(200, {"items": []})

        monkeypatch.setattr("agora.connectors.youtube.requests.get", fake_get)

        items = search_youtube("q", api_key="key")
        assert items == []
        assert len(calls) == 1

    def test_search_error_raises(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def fake_get(url: str, params: dict[str, Any], timeout: int) -> _FakeResponse:
            return _FakeResponse(403, text="quota")

        monkeypatch.setattr("agora.connectors.youtube.requests.get", fake_get)

        with pytest.raises(requests.HTTPError, match="403"):
            search_youtube("q", api_key="key")

    def test_limit_clamped_to_50(self, monkeypatch: pytest.MonkeyPatch) -> None:
        captured: dict[str, Any] = {}

        def fake_get(url: str, params: dict[str, Any], timeout: int) -> _FakeResponse:
            captured["params"] = params
            return _FakeResponse(200, {"items": []})

        monkeypatch.setattr("agora.connectors.youtube.requests.get", fake_get)

        search_youtube("q", api_key="key", limit=500)
        assert captured["params"]["maxResults"] == 50
