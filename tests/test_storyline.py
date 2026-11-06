"""Athena's storyline: plan, find missing facts, write, then keep only what's sourced."""

from __future__ import annotations

import json

from agora.llm.base import FakeLLM
from agora.pipeline.storyline import build_storyline, check_slides
from agora.store.db import connect
from agora.store.deliverables import DeliverableStore
from agora.store.evidence import EvidenceStore
from agora.store.research import BriefStore
from agora.types import Brief, Evidence


def test_check_slides_keeps_only_sourced_numbers_and_drops_hedges() -> None:
    written = {
        "slides": [
            {
                "id": "s1",
                "act": "The situation",
                "title": "Reach isn't the problem. Visits are.",
                "stats": [
                    {"value": "$25.9B", "label": "US sales", "source": "ev_real"},
                    {"value": "90%", "label": "made up", "source": "ev_fake"},
                ],
                "cards": [
                    {
                        "heading": "Loyalty",
                        "body": "Members visit 3x more often. The app is loved.",
                        "source": None,
                    },
                    {"heading": "Supplier power", "body": "Direction unclear.", "source": None},
                ],
                "callout": {"label": "So what", "text": "Grow visits, not reach."},
                "image": "McDonald's app",
            },
            {"id": "s2", "title": "Nothing here", "cards": [], "stats": []},
        ]
    }
    slides, removed = check_slides(written, {"ev_real"})
    assert len(slides) == 1 and removed["slides"] == 1
    slide = slides[0]
    assert [s["value"] for s in slide["stats"]] == ["$25.9B"] and removed["stats"] == 1
    # The unsourced "3x" sentence goes; the rest of the card stays.
    assert slide["cards"] == [
        {"source": None, "heading": "Loyalty", "body": "The app is loved.", "tag": None}
    ]
    assert slide["callout"]["text"] == "Grow visits, not reach."
    assert slide["sources"] == ["ev_real"]


def test_build_storyline_searches_for_missing_facts(tmp_path) -> None:  # noqa: ANN001
    conn = connect(tmp_path / "agora.db")
    BriefStore(conn).save(Brief(id="b", company="Acme", markdown="# B\n\n## Summary\nFine."))
    EvidenceStore(conn).add([Evidence(id="ev_one", source_type="web", text="Sales $5B.")])
    plan = {
        "situation": "Strong reach.",
        "thesis": "Grow visits.",
        "levers": [{"lever": "loyalty", "why": "frequency"}],
        "fact_needs": [
            {
                "question": "How many loyalty members?",
                "query": "acme loyalty",
                "domains": ["reddit.com"],
            }
        ],
        "outline": [{"id": "s1", "act": "The situation", "title": "Visits", "purpose": "x"}],
    }
    asked: list[tuple[str, list[str] | None]] = []

    def search(question: str, domains: list[str] | None) -> list[Evidence]:
        asked.append((question, domains))
        return [
            Evidence(id="", source_type="web", text="40M members.", url="https://www.reuters.com/a")
        ]

    def write_reply() -> str:
        new_id = [e.id for e in EvidenceStore(conn).recent(10) if e.url][0]
        return json.dumps(
            {
                "thesis": "Grow visits.",
                "slides": [
                    {
                        "id": "s1",
                        "title": "Members are the growth engine",
                        "stats": [{"value": "40M", "label": "members", "source": new_id}],
                        "cards": [{"heading": "Why", "body": "They come back.", "source": None}],
                    }
                ],
            }
        )

    class Scripted(FakeLLM):
        def complete_json(self, prompt, **kwargs):  # noqa: ANN001, ANN003, ANN201
            if "fact_needs" in prompt and "Your plan" not in prompt:
                return plan
            return json.loads(write_reply())

    deliverable = build_storyline(Scripted([]), conn, "Acme", search, log=lambda _: None)
    assert asked == [("How many loyalty members?", ["reddit.com"])]
    slides = deliverable.meta["slides"]
    assert slides[0]["stats"][0]["value"] == "40M"
    assert DeliverableStore(conn).latest("storyline").id == deliverable.id


def test_charts_quotes_and_reputable_numbers() -> None:
    """Chart values need reputable sources; quotes must be in the source's words."""
    written = {
        "slides": [
            {
                "id": "s1",
                "title": "Check is doing the work",
                "layout": "chart",
                "chart": {
                    "type": "bar",
                    "unit": "%",
                    "data": [
                        {"label": "Q1", "value": 3.9, "source": "ev_news"},
                        {"label": "Q2", "value": 2.1, "source": "ev_news"},
                        {"label": "Q3", "value": -0.2, "source": "ev_blog"},
                    ],
                },
            },
            {
                "id": "s2",
                "title": "Prices hurt",
                "layout": "quote",
                "quote": {
                    "text": "a burger is a decision now",
                    "who": "Reddit user",
                    "source": "ev_reddit",
                },
            },
            {
                "id": "s3",
                "title": "Made up voice",
                "layout": "quote",
                "quote": {"text": "I adore the new menu", "who": "someone", "source": "ev_reddit"},
            },
            {
                "id": "s4",
                "title": "One number",
                "layout": "hero",
                "stats": [{"value": "45M", "label": "members", "source": "ev_blog"}],
                "lede": "Loyalty is big.",
            },
        ]
    }
    texts = {"ev_reddit": "Honestly a burger is a decision now, not a treat."}
    slides, removed = check_slides(written, {"ev_news", "ev_blog", "ev_reddit"}, {"ev_news"}, texts)
    chart = slides[0]["chart"]
    assert [p["label"] for p in chart["data"]] == ["Q1", "Q2"]  # the blog value is dropped
    assert slides[1]["quote"]["text"] == "a burger is a decision now"
    # The invented quote is removed, leaving that slide empty, so it goes.
    assert removed["quotes"] == 1 and [s["id"] for s in slides] == ["s1", "s2", "s4"]
    # A number from an unrated blog is not allowed; the slide becomes a statement.
    assert slides[2]["stats"] == [] and slides[2]["layout"] == "statement"
