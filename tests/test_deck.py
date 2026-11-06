"""Tests for the slide builder's markdown helpers in :mod:`agora.pipeline.deck`."""

from __future__ import annotations

from agora.pipeline.deck import bullets, clean, sections, shorten


def test_clean_drops_citations_and_assumptions() -> None:
    text = "Loved design [E:ev_1][E:ev_2]. [assumption: guess] Fine [3]."
    assert clean(text) == "Loved design. Fine."


def test_shorten_keeps_first_sentence_and_cuts_long_text() -> None:
    assert shorten("First point. Second point.") == "First point."
    long = "word " * 80
    out = shorten(long, 40)
    assert len(out) <= 41 and out.endswith("…")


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
