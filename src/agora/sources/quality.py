"""Source quality tiers: classify an evidence URL by its domain.

Tiers, best first: ``official`` (the brand's own site, regulators, filings),
``news`` (established outlets and wire services), ``trade`` (industry press and
analyst firms), ``review_platform`` (Trustpilot, BBB, app stores, retailer
review pages), ``forum`` (Reddit, HN, YouTube, Bluesky, Mastodon),
``reference`` (Wikipedia and similar), and ``low`` (content farms, gossip,
SEO listicles, anonymous blogs). A domain on none of the lists is ``unrated``.

The domain lists live in ``tiers.json`` next to this module so they are easy to
edit; nothing here calls a model, so a tier is always decided by code.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

TIERS_PATH = Path(__file__).with_name("tiers.json")

TIER_ORDER: tuple[str, ...] = (
    "official",
    "news",
    "trade",
    "review_platform",
    "forum",
    "reference",
    "low",
)
UNRATED = "unrated"

# Short labels for one-line tier mixes ("official 2, news 3, review 4").
TIER_LABELS: dict[str, str] = {
    "official": "official",
    "news": "news",
    "trade": "trade",
    "review_platform": "review",
    "forum": "forum",
    "reference": "reference",
    "low": "low",
    UNRATED: "unrated",
}

# Tiers whose evidence is what consumers themselves report, not verified fact.
CONSUMER_REPORTED_TIERS: frozenset[str] = frozenset({"review_platform", "forum"})

# Evidence without a URL is classified by where it came from.
_SOURCE_TYPE_TIERS: dict[str, str] = {
    "reddit": "forum",
    "reddit_comment": "forum",
    "hn": "forum",
    "hackernews": "forum",
    "youtube": "forum",
    "youtube_comment": "forum",
    "bluesky": "forum",
    "mastodon": "forum",
    "instagram_comment": "forum",
    "instagram_post": "official",
    "amazon_review": "review_platform",
}

_SLUG_RE = re.compile(r"[^a-z0-9]")


@lru_cache(maxsize=1)
def load_tiers() -> dict[str, dict[str, list[str]]]:
    """Load ``tiers.json`` as ``{tier: {"domains": [...], "suffixes": [...]}}``."""
    raw: dict[str, Any] = json.loads(TIERS_PATH.read_text(encoding="utf-8"))
    return {
        tier: {
            "domains": [d.lower().strip() for d in raw.get(tier, {}).get("domains", [])],
            "suffixes": [s.lower().strip() for s in raw.get(tier, {}).get("suffixes", [])],
        }
        for tier in TIER_ORDER
    }


def domain_of(url: str | None) -> str:
    """Return the lower-cased host of ``url`` without ``www.``, or "" if none."""
    if not url:
        return ""
    host = (urlparse(url if "//" in url else f"//{url}").hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def _brand_slug(brand: str | None) -> str:
    return _SLUG_RE.sub("", (brand or "").lower())


def _is_brand_domain(domain: str, brand: str | None) -> bool:
    """True when the registrable part of ``domain`` is the brand name (dyson.co.uk)."""
    slug = _brand_slug(brand)
    if len(slug) < 3 or not domain:
        return False
    labels = domain.split(".")
    return any(_SLUG_RE.sub("", label) == slug for label in labels[:-1])


def _matches(domain: str, listed: str) -> bool:
    return domain == listed or domain.endswith("." + listed)


def classify_domain(domain: str, *, brand: str | None = None) -> str:
    """Return the tier for a bare domain; the brand's own site is ``official``."""
    if not domain:
        return UNRATED
    if _is_brand_domain(domain, brand):
        return "official"
    tiers = load_tiers()
    for tier in TIER_ORDER:
        if any(_matches(domain, listed) for listed in tiers[tier]["domains"]):
            return tier
    for tier in TIER_ORDER:
        if any(domain.endswith(suffix) for suffix in tiers[tier]["suffixes"]):
            return tier
    return UNRATED


# Coupon and deal listings exist to sell clicks: never evidence, whatever the site.
_COUPON_URL_RE = re.compile(r"/coupons?(?:/|$|-)|promo-codes?|discount-codes?|coupon", re.I)


def classify_url(url: str | None, *, brand: str | None = None) -> str:
    """Return the tier for ``url`` (see module docstring for the tier names)."""
    if url and _COUPON_URL_RE.search(url):
        return "low"
    return classify_domain(domain_of(url), brand=brand)


def evidence_tier(evidence: Any, *, brand: str | None = None) -> str:
    """Return the tier of one evidence item: stored, else by URL, else by source type."""
    meta = getattr(evidence, "meta", None) or {}
    stored = meta.get("tier") if isinstance(meta, dict) else None
    url = getattr(evidence, "url", None)
    if stored in TIER_ORDER:
        return str(stored)
    if stored == UNRATED and not url:
        return UNRATED
    # An "unrated" row is checked again, so sites added to the tier list since
    # it was stored (e.g. trade press) are rated now.
    if url:
        return classify_url(url, brand=brand)
    return _SOURCE_TYPE_TIERS.get(getattr(evidence, "source_type", ""), UNRATED)


def tier_counts(evidence: Iterable[Any], *, brand: str | None = None) -> Counter[str]:
    """Count evidence items per tier."""
    return Counter(evidence_tier(item, brand=brand) for item in evidence)


def format_tier_mix(counts: Counter[str]) -> str:
    """Render counts as "official 2, news 3, review 4, forum 1" in tier order."""
    order = [*TIER_ORDER, UNRATED]
    parts = [f"{TIER_LABELS[tier]} {counts[tier]}" for tier in order if counts.get(tier)]
    return ", ".join(parts) if parts else "none"


def render_tiers() -> str:
    """Return the tier lists as plain text for ``agora sources tiers``."""
    tiers = load_tiers()
    lines = [f"Source quality tiers (edit {TIERS_PATH}):", ""]
    for tier in TIER_ORDER:
        lines.append(f"{tier}:")
        entries = tiers[tier]["domains"] + [f"*{suffix}" for suffix in tiers[tier]["suffixes"]]
        lines.append("  " + ", ".join(entries) if entries else "  (none)")
        lines.append("")
    lines.append(f"Any other domain is '{UNRATED}' and is kept. The brand's own site is official.")
    return "\n".join(lines)


# Fewer than this many non-reference sources lets Wikipedia-style pages through.
MIN_SOURCES_BEFORE_REFERENCE = 3


def apply_quality_policy(
    items: Iterable[Any], *, brand: str | None = None
) -> tuple[list[Any], list[tuple[Any, str]]]:
    """Tag each item's tier, drop ``low``, and keep ``reference`` only as a last resort.

    Every kept item gets ``meta["tier"]``. ``reference`` items survive only
    when fewer than ``MIN_SOURCES_BEFORE_REFERENCE`` other sources remain, and
    are then marked ``meta["last_resort"] = True``.

    Parameters
    ----------
    items : iterable
        Evidence items (anything with ``url``, ``source_type`` and ``meta``).
    brand : str or None, optional
        Company name, so the brand's own site is graded ``official``.

    Returns
    -------
    tuple of (list, list)
        The kept items, and ``(item, reason)`` pairs for every dropped item.
    """
    kept: list[Any] = []
    references: list[Any] = []
    dropped: list[tuple[Any, str]] = []
    for item in items:
        tier = evidence_tier(item, brand=brand)
        item.meta = {**(item.meta or {}), "tier": tier}
        if tier == "low":
            dropped.append((item, "low-quality site"))
        elif tier == "reference":
            references.append(item)
        else:
            kept.append(item)
    if len(kept) < MIN_SOURCES_BEFORE_REFERENCE:
        for item in references:
            item.meta["last_resort"] = True
            kept.append(item)
    else:
        dropped.extend(
            (item, f"reference site, not needed ({len(kept)} other sources found)")
            for item in references
        )
    return kept, dropped
