"""Tests for the Reddit and GitHub evidence connectors.

All network calls are monkeypatched; no real HTTP requests are made.
"""

from __future__ import annotations

from typing import Any

import pytest
import requests

from agora.connectors.github import search_github
from agora.connectors.reddit import search_reddit


class _FakeResponse:
    """Minimal stand-in for requests.Response used in these tests."""

    def __init__(
        self,
        status_code: int,
        payload: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.status_code = status_code
        self._payload = payload or {}
        self.text = "server error" if status_code != 200 else ""
        self.headers = headers or {}

    def json(self) -> dict[str, Any]:
        return self._payload


# ---------------------------------------------------------------------------
# Reddit
# ---------------------------------------------------------------------------

_REDDIT_LISTING = {
    "data": {
        "children": [
            {
                "data": {
                    "id": "abc123",
                    "title": "Best tool for &amp; async job queues?",
                    "selftext": "Check out [this thing](https://example.com/x) it rocks.",
                    "permalink": "/r/programming/comments/abc123/best_tool/",
                    "subreddit": "programming",
                    "score": 42,
                    "num_comments": 7,
                    "created_utc": 1700000000,
                }
            },
            {
                "data": {
                    "id": "def456",
                    "title": "",
                    "selftext": "",
                    "permalink": "/r/programming/comments/def456/empty/",
                    "subreddit": "programming",
                    "score": 0,
                    "num_comments": 0,
                    "created_utc": 1700000001,
                }
            },
        ]
    }
}


class TestSearchReddit:
    """Reddit connector, network calls monkeypatched."""

    def test_maps_title_and_selftext_and_skips_empty(self, monkeypatch: pytest.MonkeyPatch) -> None:
        captured: dict[str, Any] = {}

        def fake_get(
            url: str, params: dict[str, Any], headers: dict[str, str], timeout: int
        ) -> _FakeResponse:
            captured["url"] = url
            captured["params"] = params
            captured["headers"] = headers
            assert timeout == 30
            return _FakeResponse(200, _REDDIT_LISTING)

        monkeypatch.setattr("agora.connectors.reddit.requests.get", fake_get)

        items = search_reddit("async job queues", limit=10)

        assert captured["url"] == "https://www.reddit.com/search.json"
        assert captured["params"]["q"] == "async job queues"
        assert captured["params"]["limit"] == 10
        assert captured["params"]["sort"] == "relevance"
        assert "restrict_sr" not in captured["params"]
        assert "agora-research" in captured["headers"]["User-Agent"]

        assert len(items) == 1
        item = items[0]
        assert item.source_type == "reddit"
        assert item.author_kind == "community"
        assert item.license_tier == "yellow"
        assert item.url == "https://www.reddit.com/r/programming/comments/abc123/best_tool/"
        assert "Best tool for & async job queues?" in item.text
        assert "this thing" in item.text
        assert "](https://example.com/x)" not in item.text
        assert item.meta["subreddit"] == "programming"
        assert item.meta["score"] == 42
        assert item.meta["num_comments"] == 7
        assert item.meta["created_utc"] == 1700000000
        assert item.meta["id"] == "abc123"

    def test_subreddit_selects_scoped_endpoint(self, monkeypatch: pytest.MonkeyPatch) -> None:
        captured: dict[str, Any] = {}

        def fake_get(
            url: str, params: dict[str, Any], headers: dict[str, str], timeout: int
        ) -> _FakeResponse:
            captured["url"] = url
            captured["params"] = params
            return _FakeResponse(200, {"data": {"children": []}})

        monkeypatch.setattr("agora.connectors.reddit.requests.get", fake_get)

        search_reddit("caching", subreddit="devops")

        assert captured["url"] == "https://www.reddit.com/r/devops/search.json"
        assert captured["params"]["restrict_sr"] == 1

    def test_limit_capped_at_100(self, monkeypatch: pytest.MonkeyPatch) -> None:
        captured: dict[str, Any] = {}

        def fake_get(
            url: str, params: dict[str, Any], headers: dict[str, str], timeout: int
        ) -> _FakeResponse:
            captured["params"] = params
            return _FakeResponse(200, {"data": {"children": []}})

        monkeypatch.setattr("agora.connectors.reddit.requests.get", fake_get)

        search_reddit("query", limit=500)
        assert captured["params"]["limit"] == 100

    def test_rate_limited_status_raises_http_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def fake_get(
            url: str, params: dict[str, Any], headers: dict[str, str], timeout: int
        ) -> _FakeResponse:
            return _FakeResponse(429)

        monkeypatch.setattr("agora.connectors.reddit.requests.get", fake_get)

        assert issubclass(requests.HTTPError, requests.RequestException)
        with pytest.raises(requests.HTTPError, match="429"):
            search_reddit("query")


# ---------------------------------------------------------------------------
# GitHub
# ---------------------------------------------------------------------------

_GITHUB_ISSUES_PAYLOAD = {
    "items": [
        {
            "title": "Feature request: bulk export",
            "body": "It would be great to have a bulk export endpoint. " * 5,
            "html_url": "https://github.com/acme/widget/issues/42",
            "repository_url": "https://api.github.com/repos/acme/widget",
            "state": "open",
            "comments": 3,
        }
    ]
}

_GITHUB_REPOS_PAYLOAD = {
    "items": [
        {
            "full_name": "acme/widget",
            "description": "A widget for doing widget things.",
            "topics": ["widgets", "automation"],
            "html_url": "https://github.com/acme/widget",
            "stargazers_count": 1234,
        }
    ]
}


class TestSearchGithub:
    """GitHub connector, network calls monkeypatched."""

    def test_maps_issues(self, monkeypatch: pytest.MonkeyPatch) -> None:
        captured: dict[str, Any] = {}

        def fake_get(
            url: str, params: dict[str, Any], headers: dict[str, str], timeout: int
        ) -> _FakeResponse:
            captured["url"] = url
            captured["params"] = params
            captured["headers"] = headers
            assert timeout == 30
            return _FakeResponse(200, _GITHUB_ISSUES_PAYLOAD)

        monkeypatch.delenv("GH_TOKEN", raising=False)
        monkeypatch.delenv("GITHUB_TOKEN", raising=False)
        monkeypatch.setattr("agora.connectors.github.requests.get", fake_get)

        items = search_github("bulk export", kind="issues", limit=10)

        assert captured["url"] == "https://api.github.com/search/issues"
        assert captured["params"]["q"] == "bulk export"
        assert captured["params"]["per_page"] == 10
        assert captured["headers"]["Accept"] == "application/vnd.github+json"
        assert "agora-research" in captured["headers"]["User-Agent"]
        assert "Authorization" not in captured["headers"]

        assert len(items) == 1
        item = items[0]
        assert item.source_type == "github"
        assert item.author_kind == "community"
        assert item.license_tier == "green"
        assert item.url == "https://github.com/acme/widget/issues/42"
        assert item.title == "Feature request: bulk export"
        assert item.text.startswith("Feature request: bulk export")
        assert item.meta["repo"] == "acme/widget"
        assert item.meta["state"] == "open"
        assert item.meta["comments"] == 3

    def test_maps_repositories(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def fake_get(
            url: str, params: dict[str, Any], headers: dict[str, str], timeout: int
        ) -> _FakeResponse:
            assert url == "https://api.github.com/search/repositories"
            return _FakeResponse(200, _GITHUB_REPOS_PAYLOAD)

        monkeypatch.setattr("agora.connectors.github.requests.get", fake_get)

        items = search_github("widget", kind="repositories")

        assert len(items) == 1
        item = items[0]
        assert item.author_kind == "vendor"
        assert item.source_type == "github"
        assert item.license_tier == "green"
        assert item.title == "acme/widget"
        assert "acme/widget" in item.text
        assert "widget things" in item.text
        assert "widgets" in item.text
        assert item.meta["repo"] == "acme/widget"
        assert item.meta["stars"] == 1234

    def test_token_from_gh_token_env_sets_authorization_header(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        captured: dict[str, Any] = {}

        def fake_get(
            url: str, params: dict[str, Any], headers: dict[str, str], timeout: int
        ) -> _FakeResponse:
            captured["headers"] = headers
            return _FakeResponse(200, {"items": []})

        monkeypatch.setattr("agora.connectors.github.requests.get", fake_get)
        monkeypatch.setenv("GH_TOKEN", "secret-token")
        monkeypatch.delenv("GITHUB_TOKEN", raising=False)

        search_github("query")

        assert captured["headers"]["Authorization"] == "Bearer secret-token"

    def test_github_token_env_used_when_gh_token_absent(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        captured: dict[str, Any] = {}

        def fake_get(
            url: str, params: dict[str, Any], headers: dict[str, str], timeout: int
        ) -> _FakeResponse:
            captured["headers"] = headers
            return _FakeResponse(200, {"items": []})

        monkeypatch.setattr("agora.connectors.github.requests.get", fake_get)
        monkeypatch.delenv("GH_TOKEN", raising=False)
        monkeypatch.setenv("GITHUB_TOKEN", "other-token")

        search_github("query")

        assert captured["headers"]["Authorization"] == "Bearer other-token"

    def test_rate_limit_403_raises_with_reset_hint(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def fake_get(
            url: str, params: dict[str, Any], headers: dict[str, str], timeout: int
        ) -> _FakeResponse:
            return _FakeResponse(403, headers={"X-RateLimit-Reset": "1700000123"})

        monkeypatch.setattr("agora.connectors.github.requests.get", fake_get)

        with pytest.raises(requests.HTTPError, match="rate limit"):
            search_github("query")

    def test_invalid_kind_raises_value_error(self) -> None:
        with pytest.raises(ValueError, match="invalid kind"):
            search_github("query", kind="pulls")
