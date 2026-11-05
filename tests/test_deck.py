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
