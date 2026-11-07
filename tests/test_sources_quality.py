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


def _ev(url: str) -> Evidence:
    return Evidence(id="", source_type="web", text=f"text from {url}", url=url, title=url)


def test_policy_drops_low_and_keeps_reference_only_as_last_resort() -> None:
    from agora.sources.quality import apply_quality_policy

    few = [
        _ev("https://www.reuters.com/a"),
        _ev("https://www.marketing91.com/listicle"),
        _ev("https://en.wikipedia.org/wiki/Dyson"),
    ]
    kept, dropped = apply_quality_policy(few)
    assert [domain_of(e.url) for e in kept] == ["reuters.com", "en.wikipedia.org"]
    assert kept[1].meta == {"tier": "reference", "last_resort": True}
    assert kept[0].meta == {"tier": "news"}
    assert [(domain_of(e.url), why) for e, why in dropped] == [
        ("marketing91.com", "low-quality site")
    ]

    plenty = [
        _ev("https://www.reuters.com/a"),
        _ev("https://www.ft.com/b"),
        _ev("https://uk.trustpilot.com/review/x"),
        _ev("https://en.wikipedia.org/wiki/Dyson"),
    ]
    kept, dropped = apply_quality_policy(plenty)
    assert len(kept) == 3
    assert "reference site, not needed" in dropped[0][1]


def test_web_prompt_asks_for_reputable_sources_and_names_what_to_avoid() -> None:
    from agora.connectors.web import _PROMPT

    assert "primary and reputable sources" in _PROMPT
    for avoid in ("content farms", "SEO listicles", "gossip", "anonymous blogs"):
        assert avoid in _PROMPT


def test_ingest_web_logs_drops_and_stores_tiers(
    tmp_path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import sys

    from tests.test_api_client import _make_fake_anthropic

    from agora.store.db import connect
    from agora.store.evidence import EvidenceStore

    project = tmp_path / "proj"
    assert cli.main(["init", "-p", str(project)]) == 0
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    monkeypatch.setitem(sys.modules, "anthropic", _make_fake_anthropic())
    results = [
        _ev("https://www.dyson.co.uk/hair"),
        _ev("https://www.reuters.com/a"),
        _ev("https://www.ft.com/b"),
        _ev("https://www.marketing91.com/listicle"),
        _ev("https://en.wikipedia.org/wiki/Dyson"),
    ]
    monkeypatch.setattr(cli, "search_web", lambda query, *, limit, model: results)
    argv = ["ingest", "web", "-p", str(project), "--query", "dyson", "--company", "Dyson"]
    assert cli.main(argv) == 0
    out = capsys.readouterr().out
    assert "found 5 cited source(s); kept 3" in out
    assert "dropped marketing91.com: low-quality site" in out
    assert "dropped en.wikipedia.org: reference site, not needed" in out
    assert "source quality: official 1, news 2" in out
    stored = EvidenceStore(connect(project / "agora.db")).recent(10)
    assert sorted(e.meta["tier"] for e in stored) == ["news", "news", "official"]


def test_coupon_and_deal_pages_are_never_evidence() -> None:
    from agora.sources.quality import classify_url

    assert classify_url("https://couponfollow.com/site/rhodeskin.com") == "low"
    assert classify_url("https://rhode.tenereteam.com/coupons") == "low"
    assert classify_url("https://www.groupon.com/coupons/blog/sephora-sales-calendar") == "low"
    assert classify_url("https://www.forbes.com/sites/x/rhode-black-friday") != "low"
