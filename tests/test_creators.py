"""Tests for checking Instagram creators (:mod:`agora.creators`); network is faked."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from agora import creators

PAGE = """<html><head>
<meta property="og:image" content="https://cdn.example/pic.jpg?a=1&amp;b=2" />
<meta property="og:title" content="Jo Bakes (&#064;jobakes) &#x2022; Instagram profile" />
<meta property="og:description" content="120K Followers, 80 Following, 900 Posts - See photos" />
<meta content="120K Followers - Jo Bakes (&#064;jobakes) on Instagram: &quot;Bread, daily.&quot;"
 name="description" />
</head></html>"""


class _Response:
    def __init__(
        self, status: int = 200, text: str = "", content: bytes = b"", kind: str = "text/html"
    ) -> None:
        self.status_code = status
        self.ok = status < 400
        self.text = text
        self.content = content
        self.headers = {"content-type": kind}


def test_clean_handle() -> None:
    assert creators.clean_handle("@JoBakes") == "jobakes"
    assert creators.clean_handle("https://www.instagram.com/jo.bakes/") == "jo.bakes"
    assert creators.clean_handle("not a handle!") is None
    assert creators.clean_handle("https://instagram.com/p/xyz") is None


def test_parse_profile_requires_the_same_handle() -> None:
    profile = creators.parse_profile(PAGE, "jobakes")
    assert profile is not None
    assert profile["name"] == "Jo Bakes" and profile["followers"] == "120K"
    assert profile["bio"] == "Bread, daily."
    assert profile["photo_source"] == "https://cdn.example/pic.jpg?a=1&b=2"
    assert creators.parse_profile(PAGE, "someoneelse") is None
    assert creators.parse_profile("<html><title>Instagram</title></html>", "jobakes") is None


def test_verify_saves_photo_and_rejects_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_get(url: str, **kwargs: Any) -> _Response:
        if url.startswith("https://cdn.example/"):
            return _Response(content=b"\xff\xd8jpeg", kind="image/jpeg")
        if url.endswith("/jobakes/"):
            # An ordinary browser, never another service's crawler.
            assert "Twitterbot" not in kwargs["headers"]["User-Agent"]
            return _Response(text=PAGE)
        return _Response(text="<html><title>Instagram</title></html>")

    monkeypatch.setattr(creators.requests, "get", fake_get)
    found = creators.verify_instagram("@jobakes", tmp_path)
    assert found is not None and found["photo"] is True
    assert found["url"] == "https://www.instagram.com/jobakes/"
    assert creators.photo_path(tmp_path, "jobakes") == tmp_path / "creators" / "jobakes.jpg"
    assert creators.verify_instagram("ghost_account", tmp_path) is None
    assert creators.photo_path(tmp_path, "ghost_account") is None


def test_reach_is_calculated_with_the_working_shown() -> None:
    assert creators.parse_count("1.2M") == 1_200_000
    assert creators.parse_count("45,300 followers") == 45_300
    assert creators.parse_count("lots") is None
    reach = creators.estimate_reach(45_300)
    assert reach["tier"] == "micro" and reach["cost_per_post"] == "$500–5K"
    assert reach["estimated_reach"] == 11_325
    assert reach["formula"] == "45,300 followers × 25% organic reach ≈ 11,325 per post"
    assert creators.tier_of(2_000_000)["tier"] == "mega"
    assert creators.tier_of(600_000)["tier"] == "macro"
    assert creators.tier_of(120_000)["tier"] == "mid"
    assert creators.tier_of(5_000)["tier"] == "nano"
    assert creators.tier_of(500) is None


def test_engagement_rate_needs_real_post_data() -> None:
    posts = [{"likes": 2_000, "comments": 100}, {"likes": 1_000, "comments": 50}]
    assert creators.engagement_rate(posts, 50_000)["reason"] == "needs post data"
    posts.append({"likes": "1.5K", "comments": 75})
    er = creators.engagement_rate(posts, 50_000)
    # (1,500 + 75) / 50,000 * 100
    assert er["rate"] == 3.15 and er["below_floor"] is False and er["posts"] == 3
    assert "÷ 50,000 followers × 100 = 3.15%" in er["formula"]
    assert creators.engagement_rate(posts, 100_000)["below_floor"] is True
    assert creators.engagement_rate(posts, None)["rate"] is None


def test_posts_per_week_from_dates() -> None:
    posts = [{"date": "2026-10-01"}, {"date": "2026-10-08"}, {"date": "2026-10-15"}]
    assert creators.posts_per_week(posts) == 1.0
    assert creators.posts_per_week(posts[:2]) is None


class _Block(dict):
    pass


class _FakeClient:
    """Stands in for anthropic.Anthropic: one scripted web-search answer."""

    def __init__(self, content: list[dict[str, Any]]) -> None:
        self.calls: list[dict[str, Any]] = []
        self.messages = self
        self._content = content

    def create(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(kwargs)
        return {"content": self._content}


def _search_answer(answer: dict[str, Any]) -> list[dict[str, Any]]:
    import json

    return [
        {
            "type": "web_search_tool_result",
            "content": [
                {"url": "https://www.instagram.com/jobakes/", "title": "Jo Bakes (@jobakes)"},
                {"url": "https://press.example/jo-burger-king", "title": "Jo Bakes x Burger King"},
                {"url": "https://www.tiktok.com/@jobakes/video/1", "title": "Jo's video"},
            ],
        },
        {
            "type": "text",
            "text": "Found it.",
            "citations": [
                {
                    "url": "https://press.example/jo-burger-king",
                    "title": "Jo Bakes x Burger King",
                    "cited_text": (
                        "Baker @jobakes teamed up with Burger King for a Whopper bake-off."
                    ),
                }
            ],
        },
        {"type": "text", "text": json.dumps(answer)},
    ]


def test_dossier_keeps_only_what_the_search_backs_up() -> None:
    answer = {
        "name": "Jo Bakes",
        "what_they_do": "Bakes bread live and compares home bakes with shop prices.",
        "video_format": "One-take kitchen videos with a price card at the end.",
        "audience": "Home cooks on a budget, mostly 25 to 40.",
        "followers": {"count": "120K", "url": "https://www.instagram.com/jobakes/"},
        "recent_posts": [
            {
                "summary": "Sourdough for under a pound",
                "url": "https://www.tiktok.com/@jobakes/video/1",
                "likes": 900,
                "comments": 40,
                "date": "2026-10-20",
            },
            {"summary": "Invented post", "url": "https://made.up/post"},
        ],
        "campaigns": [{"brand": "Flourco", "summary": "Paid series", "url": "https://made.up/x"}],
        "competitor_work": [
            {
                "brand": "Burger King",
                "summary": "Whopper bake-off",
                "exclusivity": "30-day exclusivity",
                "url": "https://press.example/jo-burger-king",
            },
            {
                "brand": "Wendy's",
                "summary": "Claimed",
                "url": "https://press.example/jo-burger-king",
            },
        ],
        "category_competitors": ["Wendy's", "Taco Bell"],
    }
    client = _FakeClient(_search_answer(answer))
    dossier = creators.research_creator(
        {"handle": "jobakes", "name": "Jo"}, "McDonald's", ["Burger King"], model="m", client=client
    )
    assert client.calls[0]["tools"][0]["name"] == "web_search"
    assert "Burger King" in client.calls[0]["messages"][0]["content"]
    assert dossier["confirmed_by_search"] is True
    assert dossier["followers"]["count"] == 120_000
    assert [p["summary"] for p in dossier["recent_posts"]] == ["Sourdough for under a pound"]
    assert dossier["campaigns"] == []  # its only URL was never returned by the search
    # Wendy's is not named on the cited page, so only Burger King stands.
    assert [c["brand"] for c in dossier["competitor_work"]] == ["Burger King"]
    assert dossier["competitor_work"][0]["exclusivity"] == "30-day exclusivity"
    # One post with counts is not enough for an engagement rate.
    assert dossier["engagement"]["rate"] is None
    assert dossier["recent_posts"][0]["likes"] == 900
    assert dossier["competitor_status"] == "worked_with_competitor"
    assert dossier["competitors_checked"] == ["Burger King", "Wendy's", "Taco Bell"]
    assert dossier["sources_checked"] == 3


def test_dossier_with_nothing_found_says_so() -> None:
    client = _FakeClient(
        [
            {
                "type": "web_search_tool_result",
                "content": [{"url": "https://a.example/", "title": "A"}],
            },
            {"type": "text", "text": '{"name": "X", "competitor_work": [], "recent_posts": []}'},
        ]
    )
    dossier = creators.research_creator({"handle": "someone"}, "Acme", [], model="m", client=client)
    assert dossier["confirmed_by_search"] is False
    assert dossier["competitor_status"] == "none_found" and dossier["sources_checked"] == 1


def test_dossier_endpoint_saves_and_confirms(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import json

    from fastapi.testclient import TestClient

    from agora.server import create_app
    from agora.store.db import connect
    from agora.store.research import BriefStore
    from agora.types import Brief

    project = tmp_path / "proj"
    project.mkdir()
    conn = connect(project / "agora.db")
    BriefStore(conn).save(Brief(id="b1", company="McDonald's", markdown="# B"))
    conn.close()
    (project / "collabs.json").write_text(
        json.dumps(
            {
                "ideas": [
                    {
                        "id": "col_1",
                        "creators": [{"handle": "jobakes", "name": "Jo Bakes", "verified": False}],
                    }
                ]
            }
        )
    )
    answer = {
        "followers": {"count": "120K", "url": "https://www.instagram.com/jobakes/"},
        "competitor_work": [],
    }
    monkeypatch.setattr(creators, "make_client", lambda: _FakeClient(_search_answer(answer)))
    client = TestClient(create_app(project))
    body = client.post("/api/collabs/col_1/creators/jobakes/dossier").json()
    assert body["verified"] is True and body["verified_by"] == "web search"
    assert body["reach"]["estimated_reach"] == 30_000  # 120K × 25%
    assert body["reach"]["tier"] == "mid" and body["reach"]["cost_per_post"] == "$5K–20K"
    assert body["reach"]["source_url"] == "https://www.instagram.com/jobakes/"
    saved = json.loads((project / "collabs.json").read_text())
    assert saved["ideas"][0]["creators"][0]["dossier"]["competitor_status"] == "none_found"
    assert client.post("/api/collabs/col_1/creators/ghost/dossier").status_code == 404


def test_own_photo_comes_only_from_a_page_that_names_the_creator(tmp_path, monkeypatch) -> None:  # noqa: ANN001
    """A channel or link page counts only when its title names the creator."""
    from agora import creators

    creator = {
        "handle": "dadhowdoi",
        "name": "Rob Kenney",
        "dossier": {
            "sources": [
                {"url": "https://www.instagram.com/dadhowdoi/"},
                {"url": "https://www.youtube.com/@DadHowDoI"},
                {"url": "https://news.example/story"},
            ]
        },
    }
    pages = creators.own_pages(creator)
    assert pages[0] == "https://www.youtube.com/@DadHowDoI"
    assert all("instagram.com" not in p and "news.example" not in p for p in pages)

    seen: list[str] = []

    def fake_page(url: str) -> dict[str, str]:
        seen.append(url)
        title = "Some other channel" if len(seen) == 1 else "Dad, how do I? - YouTube"
        return {"url": "https://img.example/a.jpg", "title": title}

    class Image:
        ok = True
        headers = {"content-type": "image/jpeg"}
        content = b"jpg"

    monkeypatch.setattr(creators.requests, "get", lambda *a, **k: Image())
    page = creators.find_own_photo(creator, tmp_path, fetch_page=fake_page)
    assert page == pages[1] and (tmp_path / "creators" / "dadhowdoi.jpg").read_bytes() == b"jpg"
