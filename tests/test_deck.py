"""Tests for the slide builder's markdown helpers in :mod:`agora.pipeline.deck`."""

from __future__ import annotations

from agora.pipeline.deck import (
    _axis_words,
    _map_reading,
    bullets,
    clean,
    sections,
    shorten,
    vary_slides,
)


def test_clean_drops_citations_and_assumptions() -> None:
    text = "Loved design [E:ev_1][E:ev_2]. [assumption: guess] Fine [3]."
    assert clean(text) == "Loved design. Fine."


def test_shorten_keeps_the_first_sentence_whole() -> None:
    assert shorten("First point here. Second point.") == "First point here."
    long_text = "word " * 50
    assert shorten(long_text.strip()) == long_text.strip()


def test_sections_and_bullets() -> None:
    md = (
        "# T\n\n## Strengths\n- Good [E:x].\n- Not evidenced: price.\n\n"
        "## Weaknesses\nSlow. Costly to fix."
    )
    found = sections(md)
    assert bullets(found["strengths"]) == ["Good."]
    assert bullets(found["weaknesses"]) == []  # sentences shorter than 20 characters are skipped


def test_framework_slides_and_missing_list(tmp_path) -> None:  # noqa: ANN001
    """Five forces, the perceptual map and Ansoff become slides; gaps are listed."""
    from agora.pipeline.deck import build_deck
    from agora.store.db import connect
    from agora.store.deliverables import DeliverableStore
    from agora.store.research import BriefStore
    from agora.types import Brief, Deliverable

    conn = connect(tmp_path / "agora.db")
    BriefStore(conn).save(Brief(id="brf_1", company="Acme", markdown="# B\n\n## Summary\nFine."))
    store = DeliverableStore(conn)
    store.save(
        Deliverable(
            id="del_p",
            kind="porter",
            markdown=(
                "## Summary\nRivals matter.\n\n## Competitive rivalry\nIntensity: high\n"
                "- Many rivals sell the same thing [E:ev_1].\n\n## Buyer power\nIntensity: low\n"
                "- Buyers rarely switch once they own one [E:ev_2]."
            ),
            gate={"verdict": "PASS"},
        )
    )
    store.save(
        Deliverable(
            id="del_m",
            kind="perceptual_map",
            markdown="## Summary\nMap.",
            gate={},
            meta={
                "chart_data": {
                    "perceptual_map": {
                        "x_axis": "Cheap to Premium",
                        "y_axis": "Classic to Trendy",
                        "points": [
                            {"label": "Acme", "x": 0.8, "y": 0.6},
                            {"label": "Bad", "x": "?"},
                        ],
                    }
                }
            },
        )
    )
    store.save(
        Deliverable(
            id="del_a",
            kind="ansoff",
            markdown="## Market penetration\n- Sell more to current fans, who already buy twice.",
            gate={"verdict": "BLOCK"},
        )
    )
    deck = build_deck(conn)
    by_kind = {s["kind"]: s for s in deck["slides"]}

    forces = {f["name"]: f for f in by_kind["forces"]["forces"]}
    assert forces["Competitive rivalry"]["intensity"] == "high"
    assert forces["Buyer power"]["items"] == ["Buyers rarely switch once they own one."]
    assert forces["Supplier power"]["intensity"] == "unclear"
    assert by_kind["scatter"]["points"] == [{"label": "Acme", "x": 0.8, "y": 0.6}]
    assert by_kind["matrix"]["note"].startswith("Draft")
    assert "swot" in deck["missing_frameworks"] and "porter" not in deck["missing_frameworks"]


def test_pptx_uses_company_colour() -> None:
    """The cover and accents take the company's colour; navy when it is unknown."""
    import io
    import zipfile

    from agora.pipeline.deck import render_pptx

    deck = {
        "company": "Acme",
        "slides": [{"kind": "title", "title": "Acme", "subtitle": "s", "facts": [], "number": 1}],
    }

    def cover_xml(data: bytes) -> str:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            return archive.read("ppt/slides/slide1.xml").decode()

    assert "C80026" in cover_xml(render_pptx(deck, accent="#c80026"))
    assert "1D3F6E" in cover_xml(render_pptx(deck))


_ANSOFF_MD = """## Summary

**Recommended primary route: market penetration in the U.S. core.** Text.

## Market penetration

Existing products, existing markets. **Quadrant risk: low to medium.**

**Option 1: Reinforce value in the U.S. to recover traffic.**
- Evidence it is plausible: The CEO said value is working [E:ev_1]. More text.
- Main risk: Nothing links the value claim to traffic [E:ev_1].
- Relative risk: Medium.

**Option 2: Fix order accuracy.**
- Evidence it is plausible: The index ranks the brand last [E:ev_2].
- Main risk: No breakdown by driver.
- Relative risk: Low.

## Diversification

**Option 1: New formats abroad.**
- Evidence it is plausible: Not evidenced. Nothing covers this.
- Main risk: Stretches everything.
- Relative risk: High.

## Recommended sequence

1. **Scale the September steps** in the markets where they worked (penetration, option 3) [E:ev_1].
2. **Defer diversification.** The core needs to recover first.
"""


def test_strategy_slides_from_ansoff_and_swot(tmp_path) -> None:  # noqa: ANN001
    """Opportunities, risks and moves are pulled out of the frameworks, unlabelled."""
    from agora.pipeline.deck import build_deck, growth_options, recommended_moves, split_sentences
    from agora.store.db import connect
    from agora.store.deliverables import DeliverableStore
    from agora.store.research import BriefStore
    from agora.types import Brief, Deliverable

    conn = connect(tmp_path / "agora.db")
    BriefStore(conn).save(
        Brief(
            id="brf_1",
            company="Acme",
            markdown="# B\n\n## Key findings\n- Sales in the U.S. fell for two quarters.\n"
            "- The evidence base is thin and truncated.",
        )
    )

    assert split_sentences("Sales in the U.S. fell. Acme Inc. grew. E.g. this.") == [
        "Sales in the U.S. fell.",
        "Acme Inc. grew.",
        "E.g. this.",
    ]
    options = growth_options(_ANSOFF_MD)
    # Unevidenced options are dropped; lowest risk first; no field labels left.
    assert [o["title"] for o in options] == [
        "Fix order accuracy",
        "Reinforce value in the U.S. to recover traffic",
    ]
    assert options[1]["why"] == "The CEO said value is working."
    assert options[1]["risk"] == "Nothing links the value claim to traffic."
    assert options[0]["level"] == "Low" and options[0]["route"] == "Market penetration"
    moves = recommended_moves(_ANSOFF_MD)
    assert moves[0]["title"] == "Scale the September steps"
    assert "option 3" not in moves[0]["detail"]

    store = DeliverableStore(conn)
    store.save(Deliverable(id="del_an", kind="ansoff", markdown=_ANSOFF_MD, gate={}))
    store.save(
        Deliverable(
            id="del_sw",
            kind="swot",
            markdown=(
                "## Threats\n- Rivals cut prices [E:ev_1].\n\n"
                "## Weaknesses\n- Last in satisfaction."
            ),
            gate={},
        )
    )
    visuals = {
        "portfolio": {
            "logo": "https://commons.example/logo.svg",
            "products": [{"name": "Big Thing", "image": "https://commons.example/a.jpg"}],
        },
        "official": {
            "page": "https://acme.example/menu",
            "hero": {"name": "Big Thing", "image": "https://acme.example/big.png"},
        },
        "photos": [{"url": "https://img.example/p.jpg", "source_url": "https://img.example"}],
    }
    deck = build_deck(conn, visuals)
    kinds = [s["kind"] for s in deck["slides"]]
    assert kinds.index("opportunities") < kinds.index("risks") < kinds.index("moves")
    by_kind = {s["kind"]: s for s in deck["slides"]}
    assert by_kind["headline"]["callout"].startswith("Recommended primary route")
    assert [r["kind"] for r in by_kind["risks"]["items"]] == ["Market threat", "Our weakness"]
    assert by_kind["portfolio"]["products"][0]["name"] == "Big Thing"
    assert by_kind["title"]["logo"] == "https://commons.example/logo.svg"
    # The cover uses the brand's own site, and borrowed photos never reach the range.
    assert by_kind["title"]["image"]["url"] == "https://acme.example/big.png"
    assert all(not p["image"] for p in by_kind["portfolio"]["products"])
    # Notes about the evidence stay off the headline.
    assert by_kind["headline"]["items"] == ["Sales in the U.S. fell for two quarters."]
    assert [k for k in kinds if k != "moments"][:3] == ["title", "headline", "portfolio"]


def test_slides_carry_acts_and_map_logos(tmp_path) -> None:  # noqa: ANN001
    """Each slide names its act; the map's brands come with their logos."""
    from agora.pipeline.deck import build_deck
    from agora.store.db import connect
    from agora.store.deliverables import DeliverableStore
    from agora.store.research import BriefStore
    from agora.types import Brief, Deliverable

    conn = connect(tmp_path / "agora.db")
    BriefStore(conn).save(Brief(id="b", company="Acme", markdown="# B\n\n## Summary\nFine."))
    DeliverableStore(conn).save(
        Deliverable(
            id="m",
            kind="perceptual_map",
            markdown="## Summary\nMap.",
            gate={},
            meta={
                "chart_data": {
                    "perceptual_map": {
                        "x_axis": "Cheap to Premium",
                        "y_axis": "Classic to Trendy",
                        "points": [
                            {"label": "Acme", "x": 0.8, "y": 0.6, "source": "[E:ev_1]"},
                            {"label": "Rival Co", "x": 0.2, "y": 0.4, "source": "[assumption: x]"},
                        ],
                    }
                }
            },
        )
    )
    deck = build_deck(conn, {"logos": {"Rival Co.": "https://commons.example/r.svg"}})
    scatter = next(s for s in deck["slides"] if s["kind"] == "scatter")
    assert scatter["act"] == "The market"
    assert scatter["logos"] == {"Rival Co": "https://commons.example/r.svg"}
    assert [p.get("assumed", False) for p in scatter["points"]] == [False, True]


def test_slides_change_shape_and_each_number_appears_big_once() -> None:
    stat = {"value": "-4.6%", "label": "Visits"}
    card = {"heading": "A", "body": "B"}
    slides = [
        {"kind": "story", "title": f"S{i}", "stats": [dict(stat)], "cards": [dict(card)]}
        for i in range(2)
    ]
    slides += [
        {
            "kind": "story",
            "title": f"T{i}",
            "stats": [{"value": f"{i}%", "label": "x"}],
            "cards": [card],
        }
        for i in range(5)
    ]
    vary_slides(slides)
    forms = [s["form"] for s in slides]
    assert all(a != b for a, b in zip(forms, forms[1:], strict=False))
    assert len(set(forms)) >= 4
    assert slides[0]["stats"] and not slides[1]["stats"]


def test_trade_shorthand_is_spelled_out() -> None:
    slide = {
        "kind": "story",
        "title": "Judge visits, not check",
        "stats": [
            {"value": "1 month", "label": "A duration is not a figure"},
            {"value": "Positive", "label": "Neither is a word"},
            {"value": "-0.2%", "label": "Q3 comps"},
        ],
    }
    vary_slides([slide])
    assert [s["label"] for s in slide["stats"]] == ["Q3 same-store sales"]
    assert slide["title"] == "Judge visits, not order size"


def test_axis_drops_the_word_image() -> None:
    axis = _axis_words("Indulgent image to Fresh and wholesome image")
    assert axis == "Indulgent to Fresh and wholesome"


def test_a_finding_keeps_its_substance_when_its_source_note_is_removed() -> None:
    body = (
        "- Sales rose 5% [E:ev_1]. The cause is not evidenced [E:ev_1].\n"
        "- The evidence has no data on supplier terms.\n"
    )
    assert bullets(body) == ["Sales rose 5%."]


def test_now_next_later_only_on_the_final_plan() -> None:
    card = {"heading": "A", "body": "B", "tag": "Now"}
    slides = [
        {"kind": "story", "title": "P1", "layout": "plan", "cards": [dict(card)]},
        {"kind": "story", "title": "S", "layout": "cards", "cards": [dict(card)]},
        {"kind": "story", "title": "P2", "layout": "plan", "cards": [dict(card)]},
    ]
    vary_slides(slides)
    assert [s["cards"][0]["tag"] for s in slides] == [None, None, "Now"]


def test_a_map_reason_survives_figures_and_says_why_a_brand_was_judged() -> None:
    markdown = (
        "## Reading the map\n"
        "- **Acme** (x 0.4, y 0.8): Price averages $28 [E:ev_1]. It sells out often [E:ev_2].\n"
        "- **Beta** (x 0.5, y 0.5): Assumption. Nothing names it.\n"
    )
    points = [{"label": "Acme"}, {"label": "Beta", "assumed": True, "why": "no price source"}]
    reasons = _map_reading(markdown, points)["reasons"]
    assert reasons["Acme"].startswith("Price averages $28")
    assert reasons["Beta"] == "No price source"
