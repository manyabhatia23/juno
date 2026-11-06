"""Tests for Nora's finished posts (:mod:`agora.pipeline.posts`, :mod:`agora.posts_api`).

The photo search is replaced with a fake so no test touches the network, and
Nora's rewrites come from a scripted :class:`~agora.llm.base.FakeLLM`.
"""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

import agora.server as server
from agora.llm.base import FakeLLM
from agora.pipeline import creative, posts
from agora.server import create_app
from agora.store.concepts import ConceptStore
from agora.store.db import connect
from agora.store.evidence import EvidenceStore
from agora.store.personas import PersonaStore
from agora.store.research import BriefStore
from agora.types import Brief, Evidence, Persona
from conftest import make_profile


def _photo(title: str, n: int = 1) -> dict[str, Any]:
    return {
        "url": f"https://img.example/{n}.jpg",
        "thumbnail": f"https://img.example/{n}-t.jpg",
        "title": title,
        "creator": "Ana Lens",
        "license": "CC BY 2.0",
        "source_url": f"https://commons.example/{n}",
        "provider": "flickr",
    }


@pytest.fixture()
def searches(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Fake Openverse: a lunch-box photo for lunch searches, nothing else."""
    seen: list[str] = []

    def fake(query: str, n: int = 6, *, commercial: bool = False) -> list[dict[str, Any]]:
        seen.append(query)
        if "lunch" in query:
            return [_photo("Dolphin in the rain", 1), _photo("Packed lunch box", 2)]
        return []

    monkeypatch.setattr(posts, "find_images", fake)
    monkeypatch.setattr(posts, "pexels_images", lambda query, n=6: [])
    monkeypatch.setattr(posts, "page_image", lambda url: None)
    monkeypatch.setattr(posts, "brand_portfolio", lambda company: {})
    posts._PORTFOLIOS.clear()
    return seen


@pytest.fixture()
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "proj"
    folder.mkdir()
    conn = connect(folder / "agora.db")
    try:
        EvidenceStore(conn).add(
            [
                Evidence(
                    id="ev_ig",
                    source_type="instagram_post",
                    url="https://www.instagram.com/p/abc/",
                    title="Lunch with the team",
                    text="Our packed lunch crew every Monday.",
                ),
                Evidence(
                    id="ev_news",
                    source_type="web",
                    url="https://news.example/earnings",
                    title="Quarterly earnings",
                    text="Lunch traffic fell.",
                ),
                Evidence(id="ev_file", source_type="file", text="Packed lunch campaign notes."),
            ]
        )
        BriefStore(conn).save(Brief(id="brf_1", company="Acme: snacks", markdown="# Brief"))
        PersonaStore(conn).save(
            Persona(
                id="per_1", name="Dana Reyes", profile=make_profile("Dana Reyes"), status="active"
            )
        )
        saved = ConceptStore(conn).save_many(
            "per_1",
            "brf_1",
            [
                {
                    "hook": "Packed lunch Monday.",
                    "caption": "Out with the team Thursday. #lunchclub",
                    "visual": "Carousel of a packed lunch box on a desk.",
                    "format": "carousel",
                }
            ],
        )
    finally:
        conn.close()
    (folder / "concept_id").write_text(saved[0]["id"])
    return folder


@pytest.fixture()
def client(project: Path) -> TestClient:
    return TestClient(create_app(project))


def _cid(project: Path) -> str:
    return (project / "concept_id").read_text()


def test_keywords_and_queries_skip_format_words() -> None:
    concept = {"visual": "Carousel of a packed lunch box on a desk, bright light."}
    assert posts.keywords(concept["visual"]) == ["packed", "lunch", "box", "desk"]
    assert posts.image_queries(concept, "Acme") == [
        "Acme packed",
        "Acme lunch",
        "packed lunch box",
        "packed lunch",
        "packed",
        "Acme",
    ]


def test_references_are_real_social_or_campaign_rows_that_share_words() -> None:
    concept = {"hook": "Packed lunch Monday", "caption": "", "visual": "team lunch"}
    rows = [
        Evidence(
            id="a",
            source_type="instagram_post",
            url="https://www.instagram.com/p/x/",
            title="Lunch crew",
            text="packed lunch",
        ),
        Evidence(
            id="b", source_type="web", url="https://news.example/x", title="Earnings", text="lunch"
        ),
        Evidence(
            id="c",
            source_type="web",
            url="https://ads.example/x",
            title="Lunch campaign launch",
            text="team lunch",
        ),
        Evidence(id="d", source_type="file", url=None, title="Lunch campaign", text="lunch"),
        Evidence(
            id="e", source_type="web", url="https://www.tiktok.com/@x", title="Dance", text="dance"
        ),
    ]
    refs = posts.references_for(concept, rows)
    assert [r["evidence_id"] for r in refs] == ["a", "c"]
    assert refs[0]["domain"] == "instagram.com"


def test_post_finds_photo_once_and_keeps_it(
    client: TestClient, project: Path, searches: list[str]
) -> None:
    cid = _cid(project)
    listed = client.get("/api/posts").json()
    assert listed[0]["searched"] is False and listed[0]["image"] is None
    assert listed[0]["hashtags"] == ["lunchclub"]

    post = client.get(f"/api/posts/{cid}").json()
    # The on-topic photo leads even though the library returned it second.
    assert post["image"]["title"] == "Packed lunch box"
    # Searched with what the post says (hook and caption), not the art direction.
    assert post["image_query"] == "packed lunch team"
    assert [r["evidence_id"] for r in post["references"]] == ["ev_ig"]
    assert post["searches"][0]["url"] == "https://www.instagram.com/explore/tags/lunchclub/"
    calls = len(searches)
    client.get(f"/api/posts/{cid}")
    assert len(searches) == calls, "a stored photo is not searched again"

    # The off-topic photo is dropped; Nora's drawing is always offered last.
    assert [c["title"] for c in post["candidates"]] == [
        "Packed lunch box",
        "Illustration of the scene",
    ]
    chosen = client.post(f"/api/posts/{cid}/photo", json={"index": 1}).json()
    assert chosen["chosen"] == 1 and chosen["image"]["provider"] == "illustration"
    drawing = client.get(chosen["image"]["url"])
    assert drawing.status_code == 200 and drawing.headers["content-type"] == "image/png"
    assert client.post(f"/api/posts/{cid}/photo", json={"index": 9}).status_code == 400
    assert client.get("/api/posts/cpt_nope").status_code == 404


def test_hint_from_nora_is_searched_first(project: Path, searches: list[str]) -> None:
    cid = _cid(project)
    posts.remember_hints(
        project, [{"id": cid}], [{"image_query": "lunch hall", "hashtags": ["#a b"]}]
    )
    conn = connect(project / "agora.db")
    try:
        post = posts.ensure_post(conn, project, cid)
    finally:
        conn.close()
    assert "lunch hall" in searches
    assert post["image_query"] == "lunch hall"
    assert post["hashtags"] == ["ab"]


def test_user_search_replaces_photos(
    client: TestClient, project: Path, searches: list[str]
) -> None:
    cid = _cid(project)
    body = client.post(f"/api/posts/{cid}/search", json={"query": "lunch on grass"}).json()
    assert body["image_query"] == "lunch on grass"
    bad = client.post(f"/api/posts/{cid}/search", json={"query": "zebra"})
    assert bad.status_code == 400 and "no photos found" in bad.json()["detail"]


def test_download_png_and_caption(
    client: TestClient, project: Path, searches: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    from PIL import Image

    cid = _cid(project)
    buffer = io.BytesIO()
    Image.new("RGB", (300, 200), "red").save(buffer, format="JPEG")
    monkeypatch.setattr(
        posts, "photo_bytes", lambda project_dir, concept_id, url: buffer.getvalue()
    )
    response = client.get(f"/api/posts/{cid}/download.png")
    assert response.status_code == 200 and response.headers["content-type"] == "image/png"
    image = Image.open(io.BytesIO(response.content))
    assert image.size == (1080, 1350)
    text = client.get(f"/api/posts/{cid}/caption.txt").text
    assert text.startswith("Packed lunch Monday.\n\nOut with the team Thursday. #lunchclub")
    assert "Photo by Ana Lens, CC BY 2.0: https://commons.example/2" in text


def test_nora_revises_only_listed_posts(
    client: TestClient, project: Path, searches: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    cid = _cid(project)
    reply = {
        "reply": "Got it — warmer and shorter.",
        "revisions": [
            {
                "id": cid,
                "hook": "Lunch, together.",
                "caption": "Thursdays are for the team.",
                "hashtags": ["#TeamLunch", "team lunch", "x"],
                "image_query": "lunch picnic",
                "note": "Shorter hook.",
            },
            {"id": "cpt_invented", "hook": "x", "caption": "y"},
            {"id": cid, "hook": "", "caption": "no hook"},
        ],
    }
    llm = FakeLLM([json.dumps(reply)])
    monkeypatch.setattr(server, "build_llm", lambda config, conn: llm)
    body = client.post("/api/posts/revise", json={"feedback": "Too salesy", "ids": [cid]}).json()
    assert body["reply"] == "Got it, warmer and shorter."
    assert body["changed"] == [cid]
    post = body["posts"][0]
    assert post["hook"] == "Lunch, together." and post["revisions"] == 1
    assert post["hashtags"] == ["TeamLunch"]
    assert post["image_query"] == "lunch picnic" and post["nora_note"] == "Shorter hook."
    assert "Too salesy" in llm.calls[0]["prompt"] and llm.calls[0]["role"] == "writer"
    # The concept itself is never overwritten.
    conn = connect(project / "agora.db")
    try:
        assert ConceptStore(conn).get(cid)["hook"] == "Packed lunch Monday."
    finally:
        conn.close()

    monkeypatch.setattr(server, "build_llm", lambda config, conn: FakeLLM([]))
    assert client.post("/api/posts/revise", json={"feedback": "  "}).status_code == 400


def test_concepts_carry_photo_words_and_hashtags() -> None:
    llm = FakeLLM(
        [
            json.dumps(
                {
                    "concepts": [
                        {
                            "hook": "H",
                            "caption": "C",
                            "visual": "V",
                            "format": "static",
                            "image_query": "friends sharing fries on a bench today ok",
                            "hashtags": ["a", " "],
                        }
                    ]
                }
            )
        ]
    )
    persona = Persona(id="p", name="P", profile=make_profile("P"))
    out = creative.generate_concepts(llm, persona, Brief(id="b", company="X", markdown="#"), n=1)
    assert out[0]["image_query"] == "friends sharing fries on a bench"
    assert out[0]["hashtags"] == ["a"]


def test_photos_must_show_the_brand_or_the_scene(monkeypatch: pytest.MonkeyPatch) -> None:
    """A warehouse never stands in for a burger queue; pages and products rank first."""

    def library(query: str, n: int = 6, *, commercial: bool = False) -> list[dict[str, Any]]:
        return [
            {**_photo("Distribution centre warehouse", 1), "tags": ["warehouse", "shelves"]},
            {**_photo("McDonald's queue at lunch", 2), "license": "CC BY-NC 2.0"},
            {**_photo("Fast food price board", 3), "tags": ["price", "queue"]},
        ]

    monkeypatch.setattr(posts, "find_images", library)
    monkeypatch.setattr(posts, "pexels_images", lambda query, n=6: [])
    monkeypatch.setattr(
        posts,
        "page_image",
        lambda url: {
            "url": "https://news.example/og.jpg",
            "source_url": url,
            "provider": "web page",
        },
    )
    monkeypatch.setattr(
        posts,
        "brand_portfolio",
        lambda company: {
            "products": [
                {
                    "name": "Big Mac",
                    "description": "hamburger sold by McDonald's",
                    "image": "https://commons.example/bigmac.jpg",
                    "source_url": "https://www.wikidata.org/wiki/Q1",
                }
            ]
        },
    )
    posts._PORTFOLIOS.clear()
    rows = [
        Evidence(
            id="ev_n",
            source_type="web",
            url="https://news.example/queues",
            title="McDonald's queues grow as prices rise",
            text="Customers check the price before joining the queue.",
        )
    ]
    concept = {
        "hook": "30 minutes. Check the price first, then the queue.",
        "visual": "",
        "caption": "",
    }
    found = posts.find_photos(concept, "McDonald's", evidence=rows)
    titles = [c["title"] for c in found["candidates"]]
    assert "Distribution centre warehouse" not in titles
    assert titles[0] == "McDonald's queues grow as prices rise"
    assert found["candidates"][0]["license"] == "© news.example, credit the source"
    assert "McDonald's queue at lunch" in titles and "Big Mac" in titles
    assert "Fast food price board" in titles  # names two scene words
    # A person called McDonald is not the brand.
    assert posts.relevance({"title": "Paul McDonald at Design Day"}, {"mcdonalds"}, set()) == (
        False,
        0,
    )
    assert posts.brand_words("McDonald's") == {"mcdonalds"}

    monkeypatch.setattr(posts, "find_images", lambda *a, **k: [_photo("Warehouse", 9)])
    monkeypatch.setattr(posts, "brand_portfolio", lambda company: {})
    posts._PORTFOLIOS.clear()
    assert posts.find_photos(concept, "McDonald's")["candidates"] == []


def test_old_picks_are_searched_again_unless_the_user_chose(
    project: Path, searches: list[str]
) -> None:
    cid = _cid(project)
    posts.update_state(project, cid, {"candidates": [_photo("Warehouse", 7)], "chosen": 0})
    conn = connect(project / "agora.db")
    try:
        post = posts.ensure_post(conn, project, cid)
        assert post["image"]["title"] == "Packed lunch box"
        posts.update_state(
            project,
            cid,
            {"candidates": [_photo("My pick", 8)], "photo_rule": 1, "picked_by_user": True},
        )
        assert posts.ensure_post(conn, project, cid)["image"]["title"] == "My pick"
    finally:
        conn.close()


def test_illustration_draws_the_scene_from_the_words() -> None:
    from PIL import Image

    from agora.illustrate import illustrate, pick_elements

    assert pick_elements("30 minutes. Check the price first, then the queue.") == [
        "queue",
        "board",
        "clock",
    ]
    assert pick_elements("Lunch with the team")[:1] == ["meal"]
    assert pick_elements("nothing here") == ["meal", "counter"]
    image = Image.open(io.BytesIO(illustrate("Order on the app", "#da291c", "#ffc72c")))
    assert image.size == (1080, 1350)


def test_your_own_image_is_kept_and_used_for_the_download(
    client: TestClient, project: Path
) -> None:
    """Upload a picture: the post shows it and the download is built on it."""
    import io

    from PIL import Image

    cid = _cid(project)
    buffer = io.BytesIO()
    Image.new("RGB", (40, 50), (200, 30, 30)).save(buffer, format="PNG")
    body = client.post(
        f"/api/posts/{cid}/own-image", files={"file": ("mine.png", buffer.getvalue(), "image/png")}
    ).json()
    assert body["own_image"]["source"] == "upload"
    assert client.get(body["own_image"]["url"]).status_code == 200
    png = client.get(f"/api/posts/{cid}/download.png")
    assert png.status_code == 200 and png.content[:4] == b"\x89PNG"
    bad = client.post(
        f"/api/posts/{cid}/own-image", files={"file": ("x.txt", b"hello", "text/plain")}
    )
    assert bad.status_code == 400
    assert (
        client.post(f"/api/posts/{cid}/own-image-url", json={"url": "ftp://x"}).status_code == 400
    )
    assert client.delete(f"/api/posts/{cid}/own-image").json()["own_image"] is None
