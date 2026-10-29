"""Plain-language summaries of what a set of evidence is made of.

Used by ``agora status``, ``agora personas show`` and the persona card so they
all say the same thing: what kinds of sources ("6 web pages, 14 Reddit
comments") and what quality tiers ("official 2, news 3, review 4") sit behind
the numbers. Counting is done in code.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from typing import Any

from agora.sources.quality import format_tier_mix, tier_counts

# source_type -> (singular, plural) as a person would say it.
SOURCE_TYPE_NAMES: dict[str, tuple[str, str]] = {
    "web": ("web page", "web pages"),
    "upload": ("uploaded document", "uploaded documents"),
    "reddit": ("Reddit post", "Reddit posts"),
    "reddit_comment": ("Reddit comment", "Reddit comments"),
    "youtube": ("YouTube video", "YouTube videos"),
    "youtube_comment": ("YouTube comment", "YouTube comments"),
    "hackernews": ("Hacker News post", "Hacker News posts"),
    "bluesky": ("Bluesky post", "Bluesky posts"),
    "mastodon": ("Mastodon post", "Mastodon posts"),
    "github": ("GitHub item", "GitHub items"),
    "instagram_post": ("Instagram post", "Instagram posts"),
    "instagram_comment": ("Instagram comment", "Instagram comments"),
    "instagram_message": ("Instagram message", "Instagram messages"),
    "meta_post": ("Meta Business Suite post", "Meta Business Suite posts"),
    "amazon_review": ("Amazon review", "Amazon reviews"),
    "shopify_customer": ("Shopify customer record", "Shopify customer records"),
    "shopify_order": ("Shopify order", "Shopify orders"),
    "support_ticket": ("support ticket", "support tickets"),
    "survey_response": ("survey response", "survey responses"),
}


def type_label(source_type: str, count: int) -> str:
    """Return "1 web page" / "6 web pages", falling back to the raw type."""
    singular, plural = SOURCE_TYPE_NAMES.get(source_type, (source_type, f"{source_type} items"))
    return f"{count} {singular if count == 1 else plural}"


def describe_types(counts: Counter[str]) -> str:
    """Render type counts, largest first: "14 Reddit comments, 6 web pages"."""
    ordered = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    return ", ".join(type_label(kind, n) for kind, n in ordered) if ordered else "nothing yet"


def evidence_summary(items: Iterable[Any], *, brand: str | None = None) -> dict[str, Any]:
    """Summarise evidence by source type and by quality tier.

    Returns
    -------
    dict
        ``total``, ``by_type`` and ``tiers`` (plain dicts of counts), plus
        ``built_from`` and ``tier_mix`` one-line strings.
    """
    rows = list(items)
    by_type = Counter(getattr(item, "source_type", "") or "unknown" for item in rows)
    tiers = tier_counts(rows, brand=brand)
    return {
        "total": len(rows),
        "by_type": dict(by_type),
        "tiers": dict(tiers),
        "built_from": describe_types(by_type),
        "tier_mix": format_tier_mix(tiers),
    }


def persona_evidence_summary(
    conn: Any, persona: Any, *, brand: str | None = None
) -> dict[str, Any]:
    """Summarise the evidence rows a persona was synthesized from."""
    from agora.pipeline.interview import persona_evidence_ids
    from agora.store.evidence import EvidenceStore

    store = EvidenceStore(conn)
    rows = [row for row in map(store.get, persona_evidence_ids(persona)) if row is not None]
    return evidence_summary(rows, brand=brand)
