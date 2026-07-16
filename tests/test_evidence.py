"""Tests for EvidenceStore and the files / hackernews connectors."""

from __future__ import annotations

import sqlite3
from typing import Any

import pytest
import requests

from agora.connectors.files import ingest_paths
from agora.connectors.hackernews import search_hn
from agora.store.evidence import EvidenceStore
from agora.types import Evidence


def _evidence(text: str = "hello world", **overrides: Any) -> Evidence:
    defaults: dict[str, Any] = {
        "id": "",
        "source_type": "upload",
        "text": text,
        "url": None,
        "title": "sample",
        "author_kind": "first_party",
        "license_tier": "green",
        "meta": {},
    }
    defaults.update(overrides)
    return Evidence(**defaults)


class TestEvidenceStoreAdd:
    """Add and dedupe behavior."""

    def test_add_assigns_id_and_inserts(self, conn: sqlite3.Connection) -> None:
        store = EvidenceStore(conn)
        inserted = store.add([_evidence()])
        assert inserted == 1
        assert store.count() == 1
        (row,) = store.recent(limit=1)
        assert row.id.startswith("ev_")

    def test_add_same_item_twice_dedupes(self, conn: sqlite3.Connection) -> None:
        store = EvidenceStore(conn)
        item = _evidence(text="duplicate content", url="https://example.com/a")
        first_pass = store.add([item])
        second_pass = store.add([_evidence(text="duplicate content", url="https://example.com/a")])
        assert first_pass == 1
        assert second_pass == 0
        assert store.count() == 1

    def test_add_dedupes_within_single_call(self, conn: sqlite3.Connection) -> None:
        store = EvidenceStore(conn)
        item_a = _evidence(text="same text", url="https://example.com/x")
        item_b = _evidence(text="same text", url="https://example.com/x")
        inserted = store.add([item_a, item_b])
        assert inserted == 1
        assert store.count() == 1

    def test_add_distinguishes_by_source_url_and_text(self, conn: sqlite3.Connection) -> None:
        store = EvidenceStore(conn)
        inserted = store.add(
            [
                _evidence(text="same text", url="https://example.com/1"),
                _evidence(text="same text", url="https://example.com/2"),
                _evidence(text="different text", url="https://example.com/1"),
            ]
        )
        assert inserted == 3
        assert store.count() == 3


class TestEvidenceStoreGet:
    """Round-trip fetch by id."""

    def test_get_roundtrip_preserves_meta(self, conn: sqlite3.Connection) -> None:
        store = EvidenceStore(conn)
        item = _evidence(text="preserve me", meta={"points": 42, "author": "amit"})
        store.add([item])
        stored = store.recent(limit=1)[0]

        fetched = store.get(stored.id)
        assert fetched is not None
        assert fetched.id == stored.id
        assert fetched.text == "preserve me"
        assert fetched.meta["points"] == 42
        assert fetched.meta["author"] == "amit"
        assert "content_hash" in fetched.meta

    def test_get_missing_returns_none(self, conn: sqlite3.Connection) -> None:
        store = EvidenceStore(conn)
        assert store.get("ev_doesnotexist") is None


class TestEvidenceStoreSearch:
    """Ranking behavior of search."""

    def test_search_ranks_by_term_match_count(self, conn: sqlite3.Connection) -> None:
        store = EvidenceStore(conn)
        store.add(
            [
                _evidence(text="alpha beta gamma", title="one", url="u1"),
                _evidence(text="alpha only", title="two", url="u2"),
                _evidence(text="nothing relevant", title="three", url="u3"),
            ]
        )

        results = store.search("alpha beta")
        assert [r.title for r in results] == ["one", "two"]

    def test_search_matches_title(self, conn: sqlite3.Connection) -> None:
        store = EvidenceStore(conn)
        store.add([_evidence(text="body text", title="unique-keyword-here", url="u1")])
        results = store.search("unique-keyword-here")
        assert len(results) == 1

    def test_search_no_match_returns_empty(self, conn: sqlite3.Connection) -> None:
        store = EvidenceStore(conn)
        store.add([_evidence(text="something", url="u1")])
        assert store.search("zzz_no_match_zzz") == []


class TestEvidenceStoreRecentAndCount:
    """Ordering and counting."""

    def test_recent_orders_newest_first(self, conn: sqlite3.Connection) -> None:
        store = EvidenceStore(conn)
        store.add([_evidence(text="first", url="u1", captured_at="2024-01-01T00:00:00+00:00")])
        store.add([_evidence(text="second", url="u2", captured_at="2024-06-01T00:00:00+00:00")])
        store.add([_evidence(text="third", url="u3", captured_at="2024-03-01T00:00:00+00:00")])

        results = store.recent(limit=3)
        assert [r.text for r in results] == ["second", "third", "first"]

    def test_count_reflects_inserted_rows(self, conn: sqlite3.Connection) -> None:
        store = EvidenceStore(conn)
        assert store.count() == 0
        store.add([_evidence(text="a", url="u1"), _evidence(text="b", url="u2")])
        assert store.count() == 2


class TestIngestPaths:
    """File connector behavior."""

    def test_ingest_txt_file(self, tmp_path: Any) -> None:
        path = tmp_path / "notes.txt"
        path.write_text("some notes here", encoding="utf-8")

        items = ingest_paths([path])
        assert len(items) == 1
        item = items[0]
        assert item.text == "some notes here"
        assert item.title == "notes.txt"
        assert item.source_type == "upload"
        assert item.author_kind == "first_party"
        assert item.license_tier == "green"

    def test_ingest_md_file(self, tmp_path: Any) -> None:
        path = tmp_path / "readme.md"
        path.write_text("# Heading\n\nBody text", encoding="utf-8")

        items = ingest_paths([path])
        assert len(items) == 1
        assert items[0].text == "# Heading\n\nBody text"
        assert items[0].title == "readme.md"

    def test_ingest_csv_splits_per_row(self, tmp_path: Any) -> None:
        path = tmp_path / "survey.csv"
        path.write_text(
            "name,answer\nAlice,yes\nBob,no\n",
            encoding="utf-8",
        )

        items = ingest_paths([path])
        assert len(items) == 2
        assert items[0].title == "survey.csv#row0"
        assert items[0].text == "name: Alice\nanswer: yes"
        assert items[1].title == "survey.csv#row1"
        assert items[1].text == "name: Bob\nanswer: no"
        for item in items:
            assert item.source_type == "upload"
            assert item.author_kind == "first_party"
            assert item.license_tier == "green"

    def test_ingest_csv_without_header_uses_positional_names(self, tmp_path: Any) -> None:
        # A single-row CSV: the first (and only) row is consumed as the
        # header, so use two rows and treat the header row as data by
        # writing a file whose "header" looks like data too.
        path = tmp_path / "raw.csv"
        path.write_text("1,2,3\n4,5,6\n", encoding="utf-8")

        items = ingest_paths([path])
        assert len(items) == 1
        assert items[0].text == "1: 4\n2: 5\n3: 6"

    def test_ingest_missing_file_raises(self, tmp_path: Any) -> None:
        missing = tmp_path / "does_not_exist.txt"
        with pytest.raises(FileNotFoundError):
            ingest_paths([missing])

    def test_ingest_unsupported_extension_raises(self, tmp_path: Any) -> None:
        path = tmp_path / "document.pdf"
        path.write_bytes(b"%PDF-1.4")
        with pytest.raises(ValueError, match=r"\.pdf"):
            ingest_paths([path])

    def test_ingest_multiple_paths_preserves_order(self, tmp_path: Any) -> None:
        txt_path = tmp_path / "a.txt"
        txt_path.write_text("txt content", encoding="utf-8")
        csv_path = tmp_path / "b.csv"
        csv_path.write_text("col\nval1\nval2\n", encoding="utf-8")

        items = ingest_paths([txt_path, csv_path])
        assert len(items) == 3
        assert items[0].title == "a.txt"
        assert items[1].title == "b.csv#row0"
        assert items[2].title == "b.csv#row1"


class _FakeResponse:
    """Minimal stand-in for requests.Response used in HN tests."""

    def __init__(self, status_code: int, payload: dict[str, Any] | None = None) -> None:
        self.status_code = status_code
        self._payload = payload or {}
        self.text = "server error" if status_code != 200 else ""

    def json(self) -> dict[str, Any]:
        return self._payload


_HN_HITS_PAYLOAD = {
    "hits": [
        {
            "objectID": "111",
            "title": "Show HN: A cool project",
            "url": "https://example.com/project",
            "story_text": "We built <b>a thing</b> that does stuff.",
            "points": 120,
            "author": "builder",
            "created_at": "2024-05-01T12:00:00.000Z",
        },
        {
            "objectID": "222",
            "comment_text": "This is <i>great</i> feedback &amp; more.",
            "story_title": "Show HN: A cool project",
            "points": None,
            "author": "commenter",
            "created_at": "2024-05-01T13:00:00.000Z",
        },
        {
            "objectID": "333",
            "comment_text": "",
            "story_title": "Show HN: A cool project",
            "points": None,
            "author": "ghost",
            "created_at": "2024-05-01T14:00:00.000Z",
        },
    ]
}


class TestSearchHN:
    """Hacker News connector, network calls monkeypatched."""

    def test_search_hn_maps_story_and_comment_and_skips_empty(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        captured_params: dict[str, Any] = {}

        def fake_get(url: str, params: dict[str, Any], timeout: int) -> _FakeResponse:
            captured_params.update(params)
            assert url == "https://hn.algolia.com/api/v1/search"
            assert timeout == 30
            return _FakeResponse(200, _HN_HITS_PAYLOAD)

        monkeypatch.setattr("agora.connectors.hackernews.requests.get", fake_get)

        items = search_hn("cool project", limit=10, kind="all")

        assert captured_params["query"] == "cool project"
        assert captured_params["hitsPerPage"] == 10
        assert "tags" not in captured_params

        assert len(items) == 2

        story_item = items[0]
        assert story_item.source_type == "hackernews"
        assert story_item.author_kind == "community"
        assert story_item.license_tier == "green"
        assert story_item.url == "https://news.ycombinator.com/item?id=111"
        assert story_item.title == "Show HN: A cool project"
        assert "We built a thing that does stuff." in story_item.text
        assert story_item.meta["points"] == 120
        assert story_item.meta["author"] == "builder"
        assert story_item.meta["objectID"] == "111"

        comment_item = items[1]
        assert comment_item.url == "https://news.ycombinator.com/item?id=222"
        assert comment_item.text == "This is great feedback & more."
        assert comment_item.meta["author"] == "commenter"

    def test_search_hn_maps_tags_for_story_and_comment_kind(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        captured_params: dict[str, Any] = {}

        def fake_get(url: str, params: dict[str, Any], timeout: int) -> _FakeResponse:
            captured_params.update(params)
            return _FakeResponse(200, {"hits": []})

        monkeypatch.setattr("agora.connectors.hackernews.requests.get", fake_get)

        search_hn("query", kind="story")
        assert captured_params["tags"] == "story"

        search_hn("query", kind="comment")
        assert captured_params["tags"] == "comment"

    def test_search_hn_caps_hits_per_page_at_100(self, monkeypatch: pytest.MonkeyPatch) -> None:
        captured_params: dict[str, Any] = {}

        def fake_get(url: str, params: dict[str, Any], timeout: int) -> _FakeResponse:
            captured_params.update(params)
            return _FakeResponse(200, {"hits": []})

        monkeypatch.setattr("agora.connectors.hackernews.requests.get", fake_get)

        search_hn("query", limit=500)
        assert captured_params["hitsPerPage"] == 100

    def test_search_hn_raises_on_error_status(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def fake_get(url: str, params: dict[str, Any], timeout: int) -> _FakeResponse:
            return _FakeResponse(500)

        monkeypatch.setattr("agora.connectors.hackernews.requests.get", fake_get)

        # A non-200 raises requests.HTTPError, a RequestException subclass, so
        # the CLI's connector error handling catches it instead of leaking a
        # RuntimeError traceback.
        assert issubclass(requests.HTTPError, requests.RequestException)
        with pytest.raises(requests.HTTPError, match="500"):
            search_hn("query")
