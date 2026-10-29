"""Tests for source quality tiers (domain classification and the tiers command)."""

from __future__ import annotations

import json
from collections import Counter

import pytest

from agora import cli
from agora.sources import quality
from agora.sources.quality import (
    TIER_ORDER,
    classify_url,
    domain_of,
    evidence_tier,
    format_tier_mix,
    tier_counts,
)
from agora.types import Evidence


@pytest.mark.parametrize(
    ("url", "tier"),
    [
        ("https://www.sec.gov/cgi-bin/browse-edgar", "official"),
        ("https://www.cdc.gov/air", "official"),
        ("https://www.reuters.com/business/x", "news"),
        ("https://www.bbc.co.uk/news/business-1", "news"),
        ("https://www.campaignlive.co.uk/article/x", "trade"),
        ("https://uk.trustpilot.com/review/dyson.uk", "review_platform"),
        ("https://www.amazon.co.uk/product-reviews/B0", "review_platform"),
        ("https://old.reddit.com/r/Dyson/comments/abc", "forum"),
        ("https://www.youtube.com/watch?v=1", "forum"),
        ("https://en.wikipedia.org/wiki/Dyson_(company)", "reference"),
        ("https://www.marketing91.com/dyson-competitors/", "low"),
        ("https://some-new-blog.example/post", "unrated"),
        (None, "unrated"),
    ],
)
def test_classify_url(url: str | None, tier: str) -> None:
    assert classify_url(url) == tier


def test_brand_own_site_is_official() -> None:
    assert classify_url("https://www.dyson.co.uk/hair-care", brand="Dyson") == "official"
    assert classify_url("https://support.dyson.com/x", brand="Dyson") == "official"
    assert classify_url("https://www.dyson.co.uk/hair-care") == "unrated"  # no brand given
    # A review page about the brand is still a review platform.
    assert classify_url("https://uk.trustpilot.com/review/www.dyson.co.uk", brand="Dyson") == (
        "review_platform"
    )


def test_subdomain_matches_but_lookalike_does_not() -> None:
    assert domain_of("https://WWW.Reuters.com/x") == "reuters.com"
    assert classify_url("https://notreuters.com/x") == "unrated"


def test_evidence_tier_prefers_stored_then_url_then_source_type() -> None:
    stored = Evidence(
        id="e1", source_type="web", text="t", url="https://x.org", meta={"tier": "news"}
    )
    by_url = Evidence(id="e2", source_type="web", text="t", url="https://www.ft.com/a")
    by_type = Evidence(id="e3", source_type="reddit_comment", text="t")
    unknown = Evidence(id="e4", source_type="upload", text="t")
    assert evidence_tier(stored) == "news"
    assert evidence_tier(by_url) == "news"
    assert evidence_tier(by_type) == "forum"
    assert evidence_tier(unknown) == "unrated"
    assert format_tier_mix(tier_counts([stored, by_url, by_type, unknown])) == (
        "news 2, forum 1, unrated 1"
    )
    assert format_tier_mix(Counter()) == "none"


def test_tiers_file_is_valid_and_complete() -> None:
    raw = json.loads(quality.TIERS_PATH.read_text())
    for tier in TIER_ORDER:
        assert raw[tier]["domains"] or raw[tier]["suffixes"], tier


def test_sources_tiers_command_prints_every_tier(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["sources", "tiers"]) == 0
    out = capsys.readouterr().out
    for tier in TIER_ORDER:
        assert f"{tier}:" in out
    assert "trustpilot.com" in out
    assert "tiers.json" in out
