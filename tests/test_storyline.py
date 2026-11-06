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
        return [Evidence(id="", source_type="web", text="40M members.", url="https://n.example/a")]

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
