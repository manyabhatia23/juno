"""Tests for the Reddit and GitHub evidence connectors.

All network calls are monkeypatched; no real HTTP requests are made.
"""

from __future__ import annotations

from typing import Any

import pytest
import requests

from agora.connectors.github import search_github
from agora.connectors.hackernews import search_hn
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
                    "url": "https://external.example.com/article",
                    "subreddit": "programming",
                    "score": 42,
                    "num_comments": 7,
                    "created_utc": 1700000000,
                    "upvote_ratio": 0.95,
                }
            },
            {
                "data": {
                    "id": "del789",
                    "title": "[deleted]",
                    "selftext": "[removed]",
                    "permalink": "/r/programming/comments/del789/gone/",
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
    """Reddit OAuth connector, network calls monkeypatched."""

    def test_oauth_token_then_search_and_field_mapping(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        calls: list[dict[str, Any]] = []

        def fake_post(
            url: str,
            data: dict[str, Any],
            auth: tuple[str, str],
            headers: dict[str, str],
            timeout: int,
        ) -> _FakeResponse:
            calls.append({"verb": "post", "url": url, "auth": auth, "data": data})
            return _FakeResponse(200, {"access_token": "tok123"})

        def fake_get(
            url: str, params: dict[str, Any], headers: dict[str, str], timeout: int
        ) -> _FakeResponse:
            calls.append({"verb": "get", "url": url, "headers": headers, "params": params})
            return _FakeResponse(200, _REDDIT_LISTING)

        monkeypatch.setattr("agora.connectors.reddit.requests.post", fake_post)
        monkeypatch.setattr("agora.connectors.reddit.requests.get", fake_get)

        items = search_reddit(
            "async job queues",
            limit=10,
            sort="new",
            t="week",
            client_id="cid",
            client_secret="sec",
        )

        # Token request happens first, then the authenticated search.
        assert calls[0]["verb"] == "post"
        assert calls[0]["url"] == "https://www.reddit.com/api/v1/access_token"
        assert calls[0]["auth"] == ("cid", "sec")
        assert calls[0]["data"] == {"grant_type": "client_credentials"}
        assert calls[1]["verb"] == "get"
        assert calls[1]["url"] == "https://oauth.reddit.com/search"
        assert calls[1]["headers"]["Authorization"] == "Bearer tok123"
        assert calls[1]["params"]["sort"] == "new"
        assert calls[1]["params"]["t"] == "week"
        assert calls[1]["params"]["limit"] == 10
        assert "restrict_sr" not in calls[1]["params"]

        # Deleted post is skipped; the valid post maps its fields.
        assert len(items) == 1
        item = items[0]
        assert item.source_type == "reddit"
        assert item.license_tier == "yellow"
        assert item.url == "https://www.reddit.com/r/programming/comments/abc123/best_tool/"
        assert "Best tool for & async job queues?" in item.text
        assert item.meta["score"] == 42
        assert item.meta["num_comments"] == 7
        assert item.meta["upvote_ratio"] == 0.95
        assert item.meta["external_url"] == "https://external.example.com/article"

    def test_subreddit_selects_scoped_oauth_endpoint(self, monkeypatch: pytest.MonkeyPatch) -> None:
        captured: dict[str, Any] = {}

        def fake_post(url: str, data: Any, auth: Any, headers: Any, timeout: int) -> _FakeResponse:
            return _FakeResponse(200, {"access_token": "tok"})

        def fake_get(
            url: str, params: dict[str, Any], headers: dict[str, str], timeout: int
        ) -> _FakeResponse:
            captured["url"] = url
            captured["params"] = params
            return _FakeResponse(200, {"data": {"children": []}})

        monkeypatch.setattr("agora.connectors.reddit.requests.post", fake_post)
        monkeypatch.setattr("agora.connectors.reddit.requests.get", fake_get)

        search_reddit("caching", subreddit="devops", client_id="cid", client_secret="sec")

        assert captured["url"] == "https://oauth.reddit.com/r/devops/search"
        assert captured["params"]["restrict_sr"] == 1

    def test_limit_clamped_at_100(self, monkeypatch: pytest.MonkeyPatch) -> None:
        captured: dict[str, Any] = {}

        def fake_post(url: str, data: Any, auth: Any, headers: Any, timeout: int) -> _FakeResponse:
            return _FakeResponse(200, {"access_token": "tok"})

        def fake_get(
            url: str, params: dict[str, Any], headers: dict[str, str], timeout: int
        ) -> _FakeResponse:
            captured["params"] = params
            return _FakeResponse(200, {"data": {"children": []}})

        monkeypatch.setattr("agora.connectors.reddit.requests.post", fake_post)
        monkeypatch.setattr("agora.connectors.reddit.requests.get", fake_get)

        search_reddit("query", limit=500, client_id="cid", client_secret="sec")
        assert captured["params"]["limit"] == 100

    def test_missing_credentials_raises_before_any_network(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        calls: list[str] = []

        def fake_post(*args: Any, **kwargs: Any) -> _FakeResponse:
            calls.append("post")
            return _FakeResponse(200, {"access_token": "tok"})

        def fake_get(*args: Any, **kwargs: Any) -> _FakeResponse:
            calls.append("get")
            return _FakeResponse(200, {"data": {"children": []}})

        monkeypatch.setattr("agora.connectors.reddit.requests.post", fake_post)
        monkeypatch.setattr("agora.connectors.reddit.requests.get", fake_get)

        with pytest.raises(ValueError, match="Responsible Builder Policy"):
            search_reddit("query")
        with pytest.raises(ValueError, match="client_secret"):
            search_reddit("query", client_id="cid")
        assert calls == []

    def test_token_failure_raises_http_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def fake_post(url: str, data: Any, auth: Any, headers: Any, timeout: int) -> _FakeResponse:
            return _FakeResponse(401)

        monkeypatch.setattr("agora.connectors.reddit.requests.post", fake_post)

        assert issubclass(requests.HTTPError, requests.RequestException)
        with pytest.raises(requests.HTTPError, match="token request failed"):
            search_reddit("query", client_id="cid", client_secret="bad")


# ---------------------------------------------------------------------------
# Hacker News additions (by_date / since_days routing, external_url meta)
# ---------------------------------------------------------------------------


class TestSearchHnAdditions:
    """New time-window routing and external_url meta on the HN connector."""

    def test_since_days_routes_to_search_by_date_with_numeric_filter(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        captured: dict[str, Any] = {}

        def fake_get(url: str, params: dict[str, Any], timeout: int) -> _FakeResponse:
            captured["url"] = url
            captured["params"] = params
            return _FakeResponse(
                200,
                {"hits": [{"objectID": "1", "title": "t", "url": "https://ext/x", "points": 3}]},
            )

        monkeypatch.setattr("agora.connectors.hackernews.requests.get", fake_get)

        items = search_hn("agora", since_days=30)

        assert captured["url"] == "https://hn.algolia.com/api/v1/search_by_date"
        assert captured["params"]["numericFilters"].startswith("created_at_i>")
        assert items[0].meta["external_url"] == "https://ext/x"

    def test_by_date_flag_without_since_days(self, monkeypatch: pytest.MonkeyPatch) -> None:
        captured: dict[str, Any] = {}

        def fake_get(url: str, params: dict[str, Any], timeout: int) -> _FakeResponse:
            captured["url"] = url
            captured["params"] = params
            return _FakeResponse(200, {"hits": []})

        monkeypatch.setattr("agora.connectors.hackernews.requests.get", fake_get)

        search_hn("agora", by_date=True)
        assert captured["url"] == "https://hn.algolia.com/api/v1/search_by_date"
        assert "numericFilters" not in captured["params"]

    def test_default_still_uses_relevance_search(self, monkeypatch: pytest.MonkeyPatch) -> None:
        captured: dict[str, Any] = {}

        def fake_get(url: str, params: dict[str, Any], timeout: int) -> _FakeResponse:
            captured["url"] = url
            return _FakeResponse(200, {"hits": []})

        monkeypatch.setattr("agora.connectors.hackernews.requests.get", fake_get)

        search_hn("agora")
        assert captured["url"] == "https://hn.algolia.com/api/v1/search"

    def test_multiword_by_date_query_is_phrase_quoted(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        captured: dict[str, Any] = {}

        def fake_get(url: str, params: dict[str, Any], timeout: int) -> _FakeResponse:
            captured["params"] = params
            return _FakeResponse(200, {"hits": []})

        monkeypatch.setattr("agora.connectors.hackernews.requests.get", fake_get)

        search_hn("meal kit", by_date=True)
        assert captured["params"]["query"] == '"meal kit"'
        assert captured["params"]["advancedSyntax"] == "true"

    def test_single_word_by_date_query_not_quoted(self, monkeypatch: pytest.MonkeyPatch) -> None:
        captured: dict[str, Any] = {}

        def fake_get(url: str, params: dict[str, Any], timeout: int) -> _FakeResponse:
            captured["params"] = params
            return _FakeResponse(200, {"hits": []})

        monkeypatch.setattr("agora.connectors.hackernews.requests.get", fake_get)

        search_hn("agora", by_date=True)
        assert captured["params"]["query"] == "agora"
        assert "advancedSyntax" not in captured["params"]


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
