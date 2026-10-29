"""Tests for the web search connector and ``agora ingest web`` (mocked client)."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

from agora import cli
from agora.connectors.web import WEB_SEARCH_TOOL_TYPE, WebSearchUnavailable, search_web
from agora.store.db import connect
from agora.store.evidence import EvidenceStore


def _response() -> dict[str, Any]:
    """A Messages response shaped like a web-search turn (dict form)."""
    return {
        "content": [
            {"type": "server_tool_use", "name": "web_search", "input": {"query": "q"}},
            {
                "type": "web_search_tool_result",
                "content": [
                    {
                        "type": "web_search_result",
                        "url": "https://a.example/review",
                        "title": "Review A",
                        "page_age": "April 2, 2026",
                        "encrypted_content": "xxx",
                    },
                    {
                        "type": "web_search_result",
                        "url": "https://b.example/news",
                        "title": "News B",
                        "encrypted_content": "yyy",
                    },
                    {
                        "type": "web_search_result",
                        "url": "https://c.example/uncited",
                        "title": "Never cited",
                        "encrypted_content": "zzz",
                    },
                ],
            },
            {
                "type": "text",
                "text": "Shoppers like the shade range.",
                "citations": [
                    {
                        "type": "web_search_result_location",
                        "url": "https://a.example/review",
                        "title": "Review A",
                        "cited_text": "The shade range is the widest we tested.",
                    },
                    {
                        "type": "web_search_result_location",
                        "url": "https://b.example/news",
                        "title": "News B",
                        "cited_text": "Sales rose 12% in the quarter.",
                    },
                ],
            },
            {"type": "text", "text": "No citation here.", "citations": None},
        ]
    }


class _FakeClient:
    def __init__(self, response: Any = None, error: Exception | None = None) -> None:
        self.calls: list[dict[str, Any]] = []
        self._response = response
        self._error = error
        self.messages = self

    def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        if self._error:
            raise self._error
        return self._response


def test_search_web_maps_cited_results_to_green_web_evidence() -> None:
    client = _FakeClient(_response())
    items = search_web("lipstick", limit=10, model="claude-sonnet-5-5", client=client)

    assert [item.url for item in items] == ["https://a.example/review", "https://b.example/news"]
    first = items[0]
    assert first.source_type == "web"
    assert first.license_tier == "green"
    assert first.title == "Review A"
    assert "The shade range is the widest we tested." in first.text
    assert first.meta["published"] == "April 2, 2026"
    assert "published" not in items[1].meta

    call = client.calls[0]
    assert call["model"] == "claude-sonnet-5-5"
    assert call["tools"][0]["type"] == WEB_SEARCH_TOOL_TYPE
    assert call["tools"][0]["max_uses"] == 2


def test_search_web_respects_limit() -> None:
    items = search_web("q", limit=1, model="m", client=_FakeClient(_response()))
    assert len(items) == 1


def test_search_web_wraps_api_failure() -> None:
    with pytest.raises(RuntimeError, match="web search request failed"):
        search_web("q", model="m", client=_FakeClient(error=ValueError("boom")))


def test_search_web_without_key_raises_unavailable() -> None:
    with pytest.raises(WebSearchUnavailable, match="ANTHROPIC_API_KEY"):
        search_web("q", model="m")


def test_cli_ingest_web_without_key_exits_one_with_guidance(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = tmp_path / "proj"
    assert cli.main(["init", "-p", str(project)]) == 0
    assert cli.main(["ingest", "web", "-p", str(project), "--query", "x"]) == 1
    err = capsys.readouterr().err
    assert "ANTHROPIC_API_KEY" in err
    assert ".env" in err


def test_cli_ingest_web_stores_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from tests.test_api_client import _make_fake_anthropic

    project = tmp_path / "proj"
    assert cli.main(["init", "-p", str(project)]) == 0
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    monkeypatch.setitem(sys.modules, "anthropic", _make_fake_anthropic())
    seen: dict[str, Any] = {}

    def fake_search(query: str, *, limit: int, model: str) -> list:
        seen.update(query=query, limit=limit, model=model)
        return search_web(query, limit=limit, model=model, client=_FakeClient(_response()))

    monkeypatch.setattr(cli, "search_web", fake_search)
    assert cli.main(["ingest", "web", "-p", str(project), "--query", "lipstick"]) == 0
    assert seen == {"query": "lipstick", "limit": 10, "model": "claude-sonnet-5-5"}
    assert "2 cited source(s)" in capsys.readouterr().out
    conn = connect(project / "agora.db")
    assert EvidenceStore(conn).count() == 2
