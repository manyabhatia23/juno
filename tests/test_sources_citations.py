"""Tests for code-rendered Sources sections, consumer-reported labels and the
uncited-figure gate veto (BRIEF_SOURCES task 5.3)."""

from __future__ import annotations

import json

from tests.test_gates import _marketing_dims

from agora.llm.base import FakeLLM
from agora.pipeline.brief import generate_brief
from agora.pipeline.deliverables import generate_deliverable
from agora.pipeline.gates import run_gate
from agora.sources.citations import (
    CONSUMER_LABEL,
    NUMBERED_TAG_RE,
    label_consumer_reported,
    numbered_tag_keys,
    render_sources,
    resolver_from,
)
from agora.types import Brief, Deliverable, Evidence

NEWS = Evidence(
    id="ev_news",
    source_type="web",
    text="Dyson revenue rose.",
    url="https://www.ft.com/x",
    title="FT on Dyson",
    captured_at="2026-10-29T12:00:00+00:00",
)
REVIEW = Evidence(
    id="ev_rev",
    source_type="web",
    text="My Airwrap died at 10 months.",
    url="https://uk.trustpilot.com/review/dyson.uk",
    title="Dyson Reviews",
    captured_at="2026-10-28T09:00:00+00:00",
)
REDDIT = Evidence(id="ev_rd", source_type="reddit_comment", text="Battery died.")
RESOLVE = resolver_from([NEWS, REVIEW, REDDIT])


def test_consumer_only_sentence_is_labelled_after_its_last_citation() -> None:
    md = "Owners report early failures [E:ev_rev]. Batteries fade [E:ev_rev][E:ev_rd]."
    out = label_consumer_reported(md, resolve=RESOLVE)
    assert out == (
        f"Owners report early failures [E:ev_rev] {CONSUMER_LABEL}. "
        f"Batteries fade [E:ev_rev][E:ev_rd] {CONSUMER_LABEL}."
    )


def test_mixed_unresolved_and_uncited_sentences_are_not_labelled() -> None:
    md = (
        "Revenue rose while reviews soured [E:ev_news][E:ev_rev]. "
        "Something odd [E:ev_missing]. Plain opinion with no tag."
    )
    assert label_consumer_reported(md, resolve=RESOLVE) == md


def test_label_skips_headings_tables_and_sources_sections_and_is_idempotent() -> None:
    md = (
        "## Strengths\n- Fans love the design [E:ev_rev].\n"
        "| Claim | Source |\n| Dies early | [E:ev_rev] |\n"
        "## Evidence Map\n[E:ev_rev]: Dyson Reviews\n"
        "## Sources\n- Dyson Reviews [E:ev_rev]"
    )
    once = label_consumer_reported(md, resolve=RESOLVE)
    assert once.count(CONSUMER_LABEL) == 1
    assert label_consumer_reported(once, resolve=RESOLVE) == once


def test_numbered_citations_are_labelled_too() -> None:
    by_index = {"1": NEWS, "2": REVIEW}
    md = "Reviewers praise the suction [2]. Revenue rose [1]."
    out = label_consumer_reported(
        md, resolve=by_index.get, tag_re=NUMBERED_TAG_RE, keys_of=numbered_tag_keys
    )
    assert out == f"Reviewers praise the suction [2] {CONSUMER_LABEL}. Revenue rose [1]."


def test_sources_entry_has_title_domain_tier_date_and_url() -> None:
    out = render_sources([("1", NEWS), (None, REVIEW), (None, REVIEW), (None, REDDIT)])
    lines = out.splitlines()
    assert lines[0] == "## Sources"
    assert lines[2] == (
        "[1] FT on Dyson (id: ev_news) | ft.com | news | accessed 2026-10-29 | https://www.ft.com/x"
    )
    assert "uk.trustpilot.com | review_platform | accessed 2026-10-28" in lines[3]
    assert "reddit_comment | forum" in lines[4] and "no link" in lines[4]
    assert len(lines) == 5  # the duplicate review is listed once
    assert "No sources were cited." in render_sources([])


def test_brief_ends_with_sources_and_labels_consumer_claims() -> None:
    llm = FakeLLM(
        ["# Market Brief\n\nRevenue rose [E:ev_news]. Owners report failures [E:ev_rev]."]
    )
    brief = generate_brief(llm, "Dyson", [NEWS, REVIEW, REDDIT])
    body, sources = brief.markdown.split("## Sources")
    assert f"Owners report failures [E:ev_rev] {CONSUMER_LABEL}." in body
    assert "Revenue rose [E:ev_news]." in body
    assert "FT on Dyson (id: ev_news) | ft.com | news" in sources
    assert "Dyson Reviews (id: ev_rev)" in sources
    assert "ev_rd" not in sources  # fed but never cited


def test_framework_ends_with_sources_after_limitations() -> None:
    brief = Brief(id="b1", company="Dyson", markdown="# Market Brief\nx [E:ev_news].")
    llm = FakeLLM([json.dumps({"markdown": "## Weaknesses\n- Early failures [E:ev_rev]."})])
    deliverable = generate_deliverable(llm, "swot", brief, [], [], evidence=[NEWS, REVIEW])
    md = deliverable.markdown
    assert f"- Early failures [E:ev_rev] {CONSUMER_LABEL}." in md
    assert md.index("## Limitations") < md.index("## Sources")
    assert md.rstrip().splitlines()[-1].startswith("- Dyson Reviews (id: ev_rev)")


def _gate(markdown: str) -> dict[str, object]:
    llm = FakeLLM([_marketing_dims()])  # the scripted reviewer raises no veto at all
    return run_gate(
        llm, Deliverable(id="d1", kind="swot", markdown=markdown), [], [], evidence=[NEWS]
    )


def test_gate_vetoes_an_uncited_sentence_of_fact() -> None:
    gate = _gate("## Strengths\n- Revenue rose 40% to £6.5bn last year.")
    assert gate["verdict"] == "BLOCK"
    reasons = [v["reason"] for v in gate["vetoes"]]  # type: ignore[union-attr]
    assert any("uncited figure(s): 40%" in reason for reason in reasons)


def test_gate_passes_the_same_fact_when_cited() -> None:
    gate = _gate("## Strengths\n- Revenue rose 40% to £6.5bn last year [E:ev_news].")
    assert gate["vetoes"] == []
    assert gate["verdict"] == "PASS"
