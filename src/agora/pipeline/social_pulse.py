"""Social Pulse: quantified, code-computed social-signal snapshots.

A pulse fetches posts about a query from several social sources, persists them
as :class:`~agora.types.Evidence`, computes a fully deterministic statistics
dict (mention counts by source and time bucket, engagement percentiles, top
threads, cross-source dedup totals, share of voice, and a query-precision
signal), then renders a markdown digest. Exactly one LLM call is issued per
pulse, and only for categorical per-post sentiment labeling plus theme/quote
extraction; all arithmetic stays in code. Every quote the model proposes is
verbatim-guarded against its source evidence text before it is rendered, and
every sentiment count is tallied in code from the surviving labels, mirroring
the "never trust the model's arithmetic" discipline in
:mod:`agora.pipeline.gates` and :mod:`agora.pipeline.assumptions`.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit

import requests

from agora.llm.base import LLM
from agora.parallel import parallel_map
from agora.prompting import UNTRUSTED_RULES, fence_data, render_prompt
from agora.store.evidence import EvidenceStore
from agora.types import Evidence, SocialPulse, new_id, utcnow

DEFAULT_SOURCES: tuple[str, ...] = ("hackernews", "bluesky", "mastodon")

SMALL_N_THRESHOLD = 25
MIN_STATS_N = 5
DIGEST_SAMPLE_SIZE = 60
AMBIGUITY_THRESHOLD = 0.5
TOP_N_THREADS = 10
MAX_THEMES = 5
MAX_QUOTES_PER_THEME = 3

_FINGERPRINT_CHARS = 120
_VALID_SENTIMENTS = ("positive", "neutral", "negative")

# Per-source engagement field mapping. ``score`` and ``comments`` are the two
# headline metrics surfaced in the engagement table and top-thread rows;
# ``composite`` names the meta fields summed into the ranking score. Fields
# missing from a post's meta are treated as absent, never coerced to zero.
_ENGAGEMENT_FIELDS: dict[str, dict[str, Any]] = {
    "reddit": {
        "score": "score",
        "comments": "num_comments",
        "composite": ("score", "num_comments"),
    },
    "hackernews": {
        "score": "points",
        "comments": "num_comments",
        "composite": ("points", "num_comments"),
    },
    "bluesky": {
        "score": "likeCount",
        "comments": "replyCount",
        "composite": ("likeCount", "repostCount", "replyCount"),
    },
    "mastodon": {
        "score": "favourites_count",
        "comments": "replies_count",
        "composite": ("favourites_count", "reblogs_count", "replies_count"),
    },
    "youtube": {
        "score": "likeCount",
        "comments": "commentCount",
        "composite": ("likeCount", "commentCount"),
    },
}


def bucket_width_days(window_days: int) -> int:
    """Return the histogram bucket width in days for a window.

    Daily buckets for short windows, weekly for medium, monthly for long.

    Parameters
    ----------
    window_days : int
        The pulse window length in days.

    Returns
    -------
    int
        ``1`` when ``window_days <= 7``, ``7`` when ``window_days <= 90``,
        else ``30``.
    """
    if window_days <= 7:
        return 1
    if window_days <= 90:
        return 7
    return 30


def _to_number(value: Any) -> float | None:
    """Coerce a meta value into a float, or ``None`` when absent/non-numeric.

    Parameters
    ----------
    value : Any
        A raw meta field value.

    Returns
    -------
    float or None
        The numeric value, or ``None`` when missing or not a number.
    """
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    return None


def _score_and_comments(source: str, meta: dict[str, Any]) -> tuple[float | None, float | None]:
    """Return the headline ``(score, comments)`` metrics for one post.

    Parameters
    ----------
    source : str
        The source name (selects the field mapping).
    meta : dict
        The post's evidence meta.

    Returns
    -------
    tuple of (float or None, float or None)
        The score and comment counts, ``None`` where a field is absent.
    """
    fields = _ENGAGEMENT_FIELDS.get(source)
    if fields is None:
        return None, None
    return _to_number(meta.get(fields["score"])), _to_number(meta.get(fields["comments"]))


def _composite_score(source: str, meta: dict[str, Any]) -> float:
    """Return the engagement composite used to rank threads and sample posts.

    Parameters
    ----------
    source : str
        The source name (selects the composite field list).
    meta : dict
        The post's evidence meta.

    Returns
    -------
    float
        Sum of the source's composite fields; absent fields contribute 0.
    """
    fields = _ENGAGEMENT_FIELDS.get(source)
    if fields is None:
        return 0.0
    total = 0.0
    for name in fields["composite"]:
        value = _to_number(meta.get(name))
        if value is not None:
            total += value
    return total


def _parse_iso(raw: Any) -> datetime | None:
    """Parse an ISO-8601 timestamp into a timezone-aware datetime.

    Parameters
    ----------
    raw : Any
        A timestamp string (``Z`` suffix tolerated) or ``None``.

    Returns
    -------
    datetime or None
        The parsed UTC-aware datetime, or ``None`` on failure. Naive inputs
        are assumed to be UTC.
    """
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed


def _created_dt(source: str, meta: dict[str, Any]) -> datetime | None:
    """Return a post's creation time as a UTC-aware datetime.

    Parameters
    ----------
    source : str
        The source name (selects the timestamp field/encoding).
    meta : dict
        The post's evidence meta.

    Returns
    -------
    datetime or None
        The creation time, or ``None`` when absent or unparseable.
    """
    if source == "reddit":
        ts = meta.get("created_utc")
        if ts is None:
            return None
        try:
            return datetime.fromtimestamp(float(ts), tz=UTC)
        except (TypeError, ValueError, OverflowError):
            return None
    key = "published_at" if source == "youtube" else "created_at"
    return _parse_iso(meta.get(key))


def _percentile(values: Sequence[float], pct: float) -> float | None:
    """Return the linear-interpolated percentile of ``values``.

    Parameters
    ----------
    values : Sequence of float
        Sample values (need not be sorted).
    pct : float
        Percentile in ``[0, 100]``.

    Returns
    -------
    float or None
        The interpolated percentile, or ``None`` for an empty sample.
    """
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return float(ordered[0])
    rank = (pct / 100.0) * (len(ordered) - 1)
    low = int(rank)
    high = min(low + 1, len(ordered) - 1)
    frac = rank - low
    return float(ordered[low] + (ordered[high] - ordered[low]) * frac)


def _normalize_url(url: Any) -> str | None:
    """Normalize a URL for cross-source dedup (host+path, scheme/query stripped).

    Parameters
    ----------
    url : Any
        A raw URL string or ``None``.

    Returns
    -------
    str or None
        Lowercased ``host/path`` with scheme, query, fragment, leading
        ``www.``, and trailing slash removed, or ``None`` when empty.
    """
    if not url:
        return None
    raw = str(url)
    parsed = urlsplit(raw if "//" in raw else "//" + raw)
    host = parsed.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    path = parsed.path.rstrip("/")
    key = f"{host}{path}"
    return key or None


def _fingerprint(text: str) -> str:
    """Return a normalized near-duplicate fingerprint for post text.

    Parameters
    ----------
    text : str
        Post text.

    Returns
    -------
    str
        Lowercased alphanumeric prefix (punctuation and whitespace removed),
        truncated to a fixed length. A best-effort crosspost/boost heuristic,
        not an exact-match guarantee.
    """
    collapsed = re.sub(r"[^a-z0-9]+", "", text.lower())
    return collapsed[:_FINGERPRINT_CHARS]


def _literal_match(query: str, text: str) -> bool:
    """Return whether ``text`` contains ``query`` literally (case-insensitive).

    Uses a whole-word match when the query is a single alphanumeric token,
    otherwise a plain substring match.

    Parameters
    ----------
    query : str
        The pulse query.
    text : str
        Post text.

    Returns
    -------
    bool
        ``True`` when the query occurs literally in the text.
    """
    normalized = query.strip().lower()
    if not normalized:
        return False
    lowered = text.lower()
    if re.fullmatch(r"[a-z0-9]+", normalized):
        return re.search(rf"\b{re.escape(normalized)}\b", lowered) is not None
    return normalized in lowered


def _matches_query(text: str, query: str) -> bool:
    """Return whether ``text`` is relevant to ``query`` (layer-2 noise filter).

    The query is lowercased and tokenized into alphanumeric words; a post
    matches only when every query word occurs as a substring of the post text.
    Substrings are deliberate so a query word matches inside a compound or
    hyphenated token (query ``"meal kit"`` matches text ``"meal-kit"``). An
    empty or punctuation-only query matches everything, since there is nothing
    to filter on.

    Parameters
    ----------
    text : str
        Post text.
    query : str
        The pulse query.

    Returns
    -------
    bool
        ``True`` when every query word appears in the text.

    Example
    -------
    >>> _matches_query("meal-kit delivery", "meal kit")
    True
    >>> _matches_query("new phone review", "meal kit")
    False
    """
    words = re.findall(r"[a-z0-9]+", query.lower())
    if not words:
        return True
    lowered = text.lower()
    return all(word in lowered for word in words)


def _partition_source_posts(
    source: str,
    posts: Sequence[Evidence],
    query: str,
    *,
    now: datetime,
    window_days: int,
) -> tuple[list[Evidence], dict[str, int]]:
    """Split fetched posts into the in-window, on-topic subset plus exclusions.

    A post enters the stats view only when it is relevant to ``query`` and its
    parsed creation time falls within ``[now - window_days, now]``. Exclusions
    are attributed to exactly one reason, checked in order: off-topic first
    (fails the relevance filter), then undated (no parseable timestamp), then
    outside the window. Raw evidence persistence is untouched; this only shapes
    the computed statistics.

    Parameters
    ----------
    source : str
        The source name (selects the timestamp meta field).
    posts : Sequence of Evidence
        Posts fetched from this source.
    query : str
        The pulse query, applied by :func:`_matches_query`.
    now : datetime
        Window end (inclusive).
    window_days : int
        Window length in days.

    Returns
    -------
    tuple of (list of Evidence, dict)
        The kept posts and a counts dict with ``off_topic``, ``undated``, and
        ``outside_window`` integer keys.
    """
    window_start = now - timedelta(days=window_days)
    kept: list[Evidence] = []
    off_topic = 0
    undated = 0
    outside_window = 0
    for post in posts:
        if not _matches_query(post.text, query):
            off_topic += 1
            continue
        created = _created_dt(source, post.meta)
        if created is None:
            undated += 1
            continue
        if not (window_start <= created <= now):
            outside_window += 1
            continue
        kept.append(post)
    counts = {"off_topic": off_topic, "undated": undated, "outside_window": outside_window}
    return kept, counts


def _dedup_unique(
    posts_by_source: dict[str, list[Evidence]], order: Sequence[str]
) -> list[Evidence]:
    """Collapse cross-source duplicates into a unique post list.

    Two posts collapse when they share a normalized ``external_url`` or a text
    fingerprint. This only affects the stats view; the underlying evidence rows
    and per-source totals are never modified.

    Parameters
    ----------
    posts_by_source : dict
        Mapping of source name to fetched posts.
    order : Sequence of str
        Deterministic source iteration order.

    Returns
    -------
    list of Evidence
        The unique posts kept after cross-source dedup.
    """
    seen_urls: set[str] = set()
    seen_fingerprints: set[str] = set()
    unique: list[Evidence] = []
    for source in order:
        for post in posts_by_source.get(source, []):
            external = _normalize_url(post.meta.get("external_url"))
            fingerprint = _fingerprint(post.text)
            if (external and external in seen_urls) or fingerprint in seen_fingerprints:
                continue
            if external:
                seen_urls.add(external)
            seen_fingerprints.add(fingerprint)
            unique.append(post)
    return unique


def _make_buckets(now: datetime, window_days: int, width: int) -> list[tuple[datetime, datetime]]:
    """Build contiguous ``[start, end)`` buckets spanning the window.

    Parameters
    ----------
    now : datetime
        Window end (inclusive).
    window_days : int
        Window length in days.
    width : int
        Bucket width in days.

    Returns
    -------
    list of tuple of (datetime, datetime)
        Ordered buckets covering ``[now - window_days, now]``.
    """
    start = now - timedelta(days=window_days)
    buckets: list[tuple[datetime, datetime]] = []
    cursor = start
    while cursor < now:
        end = min(cursor + timedelta(days=width), now)
        buckets.append((cursor, end))
        cursor = end
    return buckets


def _source_stats(
    source: str,
    posts: list[Evidence],
    buckets: list[tuple[datetime, datetime]],
    *,
    requested: bool,
    reachable: bool,
    error: str | None,
    fetched_count: int,
    exclusions: dict[str, int],
    per_source_limit: int | None,
) -> dict[str, Any]:
    """Compute the per-source stats block.

    Parameters
    ----------
    source : str
        The source name.
    posts : list of Evidence
        The in-window, on-topic posts kept for this source after filtering
        (empty when unreachable). Buckets, engagement, and top threads are all
        computed over this filtered set.
    buckets : list of tuple
        The shared time buckets.
    requested : bool
        Whether the source was in the requested set.
    reachable : bool
        Whether the fetch succeeded.
    error : str or None
        The recorded error message when unreachable.
    fetched_count : int
        The number of posts fetched from this source before filtering.
    exclusions : dict
        Counts of posts dropped by the filter, with ``off_topic``, ``undated``,
        and ``outside_window`` integer keys.
    per_source_limit : int or None
        The per-source fetch limit; a source that returned this many posts is
        flagged ``page_cap_saturated``.

    Returns
    -------
    dict
        The per-source stats block per the pulse schema.
    """
    bucket_counts = [0 for _ in buckets]
    scores: list[float] = []
    comments_values: list[float] = []
    n_with_engagement = 0
    ranked: list[tuple[float, str, Evidence]] = []

    for post in posts:
        score, comments = _score_and_comments(source, post.meta)
        if score is not None or comments is not None:
            n_with_engagement += 1
        if score is not None:
            scores.append(score)
        if comments is not None:
            comments_values.append(comments)

        created = _created_dt(source, post.meta)
        if created is not None:
            for index, (start, end) in enumerate(buckets):
                in_last = index == len(buckets) - 1 and created == end
                if (start <= created < end) or in_last:
                    bucket_counts[index] += 1
                    break

        ranked.append((_composite_score(source, post.meta), post.id, post))

    ranked.sort(key=lambda item: (-item[0], item[1]))
    top_threads: list[dict[str, Any]] = []
    for rank, (composite, _post_id, post) in enumerate(ranked[:TOP_N_THREADS], start=1):
        score, comments = _score_and_comments(source, post.meta)
        created = _created_dt(source, post.meta)
        title = post.title
        if not title and post.text:
            snippet = " ".join(post.text.split())
            title = snippet[:70] + ("..." if len(snippet) > 70 else "")
        top_threads.append(
            {
                "rank": rank,
                "evidence_id": post.id,
                "url": post.url,
                "title": title,
                "engagement_score": composite,
                "score": int(score) if score is not None else None,
                "comments": int(comments) if comments is not None else None,
                "created_at": created.isoformat() if created is not None else None,
            }
        )

    if n_with_engagement < MIN_STATS_N:
        engagement = {
            "n_with_engagement_fields": n_with_engagement,
            "score_median": None,
            "score_p90": None,
            "comments_median": None,
            "comments_p90": None,
            "note": "insufficient_data",
        }
    else:
        engagement = {
            "n_with_engagement_fields": n_with_engagement,
            "score_median": _percentile(scores, 50),
            "score_p90": _percentile(scores, 90),
            "comments_median": _percentile(comments_values, 50),
            "comments_p90": _percentile(comments_values, 90),
            "note": None,
        }

    mentions_by_bucket = [
        {"bucket_start": start.isoformat(), "bucket_end": end.isoformat(), "count": count}
        for (start, end), count in zip(buckets, bucket_counts, strict=True)
    ]

    return {
        "requested": requested,
        "reachable": reachable,
        "error": error,
        "fetched": fetched_count,
        "total_mentions": len(posts),
        "off_topic": exclusions["off_topic"],
        "undated": exclusions["undated"],
        "outside_window": exclusions["outside_window"],
        "page_cap_saturated": bool(per_source_limit) and fetched_count >= (per_source_limit or 0),
        "mentions_by_bucket": mentions_by_bucket,
        "engagement": engagement,
        "top_threads": top_threads,
    }


def compute_pulse_stats(
    query: str,
    posts_by_source: dict[str, list[Evidence]],
    *,
    window_days: int,
    source_errors: dict[str, str] | None = None,
    requested_sources: Sequence[str] = (),
    compare_query: str | None = None,
    compare_posts_by_source: dict[str, list[Evidence]] | None = None,
    per_source_limit: int | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Compute the full, deterministic statistics dict for a pulse.

    This function performs zero network and zero LLM work; it is fully
    unit-testable with hand-built :class:`Evidence` lists.

    Parameters
    ----------
    query : str
        The pulse query.
    posts_by_source : dict
        Mapping of source name to fetched posts.
    window_days : int
        The pulse window length in days.
    source_errors : dict or None, optional
        Mapping of source name to error message for unreachable sources.
    requested_sources : Sequence of str, optional
        The sources that were requested; every one gets a stats block even
        when it returned no posts or was unreachable.
    compare_query : str or None, optional
        The comparison query, when a share-of-voice comparison was requested.
    compare_posts_by_source : dict or None, optional
        Posts fetched for the comparison query.
    per_source_limit : int or None, optional
        The per-source fetch limit; when a source returns exactly this many
        posts its stats block is flagged ``page_cap_saturated`` because the
        window may be under-sampled.
    now : datetime or None, optional
        Window end; defaults to the current UTC time.

    Returns
    -------
    dict
        The pulse statistics dict (see module docstring and the connector spec
        for the exact schema).
    """
    now = now or datetime.now(UTC)
    errors = source_errors or {}
    order = list(requested_sources) or list(posts_by_source.keys())
    width = bucket_width_days(window_days)
    buckets = _make_buckets(now, window_days, width)

    sources: dict[str, Any] = {}
    filtered_by_source: dict[str, list[Evidence]] = {}
    total_all = 0
    for source in order:
        posts = posts_by_source.get(source, [])
        kept, exclusions = _partition_source_posts(
            source, posts, query, now=now, window_days=window_days
        )
        filtered_by_source[source] = kept
        total_all += len(kept)
        sources[source] = _source_stats(
            source,
            kept,
            buckets,
            requested=source in requested_sources or not requested_sources,
            reachable=source not in errors,
            error=errors.get(source),
            fetched_count=len(posts),
            exclusions=exclusions,
            per_source_limit=per_source_limit,
        )

    unique_posts = _dedup_unique(filtered_by_source, order)
    total_deduped = len(unique_posts)
    duplicates_removed = total_all - total_deduped

    share_of_voice: dict[str, Any] | None = None
    if compare_query is not None and compare_posts_by_source is not None:
        compare_order = list(compare_posts_by_source.keys())
        compare_filtered = {
            source: _partition_source_posts(
                source,
                compare_posts_by_source.get(source, []),
                compare_query,
                now=now,
                window_days=window_days,
            )[0]
            for source in compare_order
        }
        compare_unique = _dedup_unique(compare_filtered, compare_order)
        compare_mentions = len(compare_unique)
        denominator = total_deduped + compare_mentions
        query_share = total_deduped / denominator if denominator > 0 else 0.0
        share_of_voice = {
            "query_mentions": total_deduped,
            "compare_mentions": compare_mentions,
            "query_share": query_share,
        }

    # Query precision is the noise signal for the source: it is measured over
    # the deduped *fetched* posts (before the relevance/window filter), so it
    # reports how much of what the connectors returned is literal noise.
    fetched_unique = _dedup_unique(posts_by_source, order)
    if fetched_unique:
        matches = sum(1 for post in fetched_unique if _literal_match(query, post.text))
        literal_fraction = matches / len(fetched_unique)
    else:
        literal_fraction = 0.0

    return {
        "query": query,
        "compare_query": compare_query,
        "window_days": window_days,
        "bucket_width_days": width,
        "generated_at": now.isoformat(),
        "sources": sources,
        "total_mentions_all_sources": total_all,
        "total_mentions_deduped": total_deduped,
        "cross_source_duplicates_removed": duplicates_removed,
        "share_of_voice": share_of_voice,
        "query_precision": {
            "literal_match_fraction": literal_fraction,
            "ambiguous": literal_fraction < AMBIGUITY_THRESHOLD,
        },
        "directional": total_deduped < SMALL_N_THRESHOLD,
        "small_n_threshold": SMALL_N_THRESHOLD,
    }


def select_digest_sample(
    posts_by_source: dict[str, list[Evidence]],
    query: str,
    *,
    window_days: int,
    now: datetime | None = None,
    sample_size: int = DIGEST_SAMPLE_SIZE,
) -> list[Evidence]:
    """Select the top-engagement posts across sources for the digest.

    Deterministic: posts are ranked by engagement composite descending, with
    evidence id as a stable tiebreak, bounding prompt size regardless of total
    volume. Only in-window, on-topic posts are eligible, so the sampled pool
    matches the filtered stats view and never surfaces excluded noise.

    Parameters
    ----------
    posts_by_source : dict
        Mapping of source name to fetched posts.
    query : str
        The pulse query, applied by the relevance filter.
    window_days : int
        The pulse window length in days.
    now : datetime or None, optional
        Window end; defaults to the current UTC time.
    sample_size : int, optional
        Maximum number of posts to return, by default ``DIGEST_SAMPLE_SIZE``.

    Returns
    -------
    list of Evidence
        The selected sample, at most ``sample_size`` posts.
    """
    now = now or datetime.now(UTC)
    ranked: list[tuple[float, str, Evidence]] = []
    for source, posts in posts_by_source.items():
        kept, _ = _partition_source_posts(source, posts, query, now=now, window_days=window_days)
        for post in kept:
            ranked.append((_composite_score(source, post.meta), post.id, post))
    ranked.sort(key=lambda item: (-item[0], item[1]))
    return [post for _score, _pid, post in ranked[:sample_size]]


def _render_sample(sample: Sequence[Evidence]) -> str:
    """Render the digest sample as tagged, length-bounded snippets.

    Parameters
    ----------
    sample : Sequence of Evidence
        The posts to render.

    Returns
    -------
    str
        One ``[E:<id>]`` tagged line per post, or a placeholder when empty.
    """
    if not sample:
        return "No posts were sampled."
    snippet_chars = 500
    lines: list[str] = []
    for post in sample:
        text = post.text.strip().replace("\n", " ")
        if len(text) > snippet_chars:
            text = text[:snippet_chars].rstrip() + " ..."
        lines.append(f"[E:{post.id}] ({post.source_type}) {text}")
    return "\n\n".join(lines)


def label_pulse_digest(llm: LLM, query: str, sample: Sequence[Evidence]) -> dict[str, Any]:
    """Label sentiment and extract themes with exactly one LLM call.

    Issues a single ``role="analyst"`` ``complete_json`` call. Code then does
    every count: sentiment labels citing unknown evidence ids or invalid
    categories are dropped and the survivors are tallied; theme quotes are
    verbatim-guarded against their source evidence text and dropped when they
    fail; themes and quotes are capped.

    Parameters
    ----------
    llm : LLM
        The completion backend.
    query : str
        The pulse query.
    sample : Sequence of Evidence
        The sampled posts the model may reference.

    Returns
    -------
    dict
        ``{"sentiment": {counts}, "sentiment_sample_size": int, "themes": [...]}``
        where every number and quote has passed a code-side guard.
    """
    by_id = {post.id: post for post in sample}
    prompt = render_prompt(
        "social_pulse_digest",
        query=query,
        posts=fence_data(_render_sample(sample), "POSTS"),
        untrusted_rules=UNTRUSTED_RULES,
    )
    raw = llm.complete_json(
        prompt,
        role="analyst",
        required_keys=("sentiment_labels", "themes"),
    )

    sentiment = {"positive": 0, "neutral": 0, "negative": 0}
    labels = raw.get("sentiment_labels") if isinstance(raw, dict) else None
    if isinstance(labels, list):
        for entry in labels:
            if not isinstance(entry, dict):
                continue
            evidence_id = entry.get("evidence_id")
            label = entry.get("sentiment")
            if evidence_id in by_id and label in _VALID_SENTIMENTS:
                sentiment[label] += 1
    sample_size = sum(sentiment.values())

    themes: list[dict[str, Any]] = []
    raw_themes = raw.get("themes") if isinstance(raw, dict) else None
    if isinstance(raw_themes, list):
        for theme in raw_themes:
            if not isinstance(theme, dict):
                continue
            label = str(theme.get("label") or "").strip()
            if not label:
                continue
            description = str(theme.get("description") or "").strip()
            quotes = _guard_quotes(theme.get("quotes"), by_id)
            themes.append({"label": label, "description": description, "quotes": quotes})
            if len(themes) >= MAX_THEMES:
                break

    return {
        "sentiment": sentiment,
        "sentiment_sample_size": sample_size,
        "themes": themes,
    }


def _guard_quotes(quotes: Any, by_id: dict[str, Evidence]) -> list[dict[str, str]]:
    """Keep only verbatim quotes verified against their cited evidence.

    Parameters
    ----------
    quotes : Any
        The model-proposed quote list for one theme.
    by_id : dict
        Mapping of evidence id to the sampled evidence item.

    Returns
    -------
    list of dict
        Up to ``MAX_QUOTES_PER_THEME`` ``{"evidence_id", "text"}`` entries
        whose text is a whitespace-normalized substring of the cited post.
    """
    kept: list[dict[str, str]] = []
    if not isinstance(quotes, list):
        return kept
    for quote in quotes:
        if not isinstance(quote, dict):
            continue
        evidence_id = quote.get("evidence_id")
        text = str(quote.get("text") or "")
        source = by_id.get(evidence_id) if isinstance(evidence_id, str) else None
        if source is None:
            continue
        normalized = _normalize_ws(text)
        if not normalized:
            continue
        if normalized not in _normalize_ws(source.text):
            continue
        kept.append({"evidence_id": evidence_id, "text": normalized})
        if len(kept) >= MAX_QUOTES_PER_THEME:
            break
    return kept


def _normalize_ws(text: str) -> str:
    """Collapse all runs of whitespace to single spaces and strip edges.

    Parameters
    ----------
    text : str
        Text to normalize.

    Returns
    -------
    str
        Whitespace-normalized text.
    """
    return " ".join(text.split())


def _fmt_number(value: float | None) -> str:
    """Format a numeric stat for the markdown tables.

    Parameters
    ----------
    value : float or None
        The value to format.

    Returns
    -------
    str
        An integer-looking string for whole numbers, one decimal otherwise,
        or ``"n/a"`` when ``None``.
    """
    if value is None:
        return "n/a"
    if float(value).is_integer():
        return str(int(value))
    return f"{value:.1f}"


def render_pulse_markdown(query: str, stats: dict[str, Any], digest: dict[str, Any] | None) -> str:
    """Assemble the markdown digest deterministically from stats and digest.

    The skeleton (headers, tables, limitations) is code-rendered; LLM prose
    appears only inside theme description and quote slots.

    Parameters
    ----------
    query : str
        The pulse query.
    stats : dict
        The computed statistics dict from :func:`compute_pulse_stats`.
    digest : dict or None
        The guarded digest from :func:`label_pulse_digest`, or ``None`` when
        the digest step was skipped.

    Returns
    -------
    str
        The rendered markdown digest.
    """
    sources = stats.get("sources", {})
    window_days = stats.get("window_days", 0)
    directional = bool(stats.get("directional"))
    precision = stats.get("query_precision", {})
    literal_pct = round(precision.get("literal_match_fraction", 0.0) * 100)
    ambiguous = bool(precision.get("ambiguous"))

    lines: list[str] = [f"# Social Pulse: {query}", ""]

    source_labels = []
    for name, block in sources.items():
        marker = "" if block.get("reachable") else " (unreachable)"
        source_labels.append(f"{name}{marker}")
    lines.append(f"> **Window**: last {window_days}d  |  **Sources**: {', '.join(source_labels)}")
    lines.append(
        f"> **Relevant mentions**: {stats.get('total_mentions_deduped', 0)} "
        f"({stats.get('cross_source_duplicates_removed', 0)} cross-source dupes removed; "
        "in-window, on-topic only)"
    )
    confidence = "**DIRECTIONAL (n < 25)**" if directional else "Standard"
    lines.append(f"> **Confidence**: {confidence}")
    precision_line = (
        f'> **Query precision**: {literal_pct}% of fetched posts contain "{query}" literally'
    )
    if ambiguous:
        precision_line += (
            " -- low precision; consider --subreddit/--mastodon-hashtag or quoting the query"
        )
    lines.append(precision_line)
    lines.append("")

    # Mentions by source and time.
    lines.append("## Mentions by source and time")
    lines.append("")
    bucket_headers = []
    first_block = next(iter(sources.values()), None)
    if first_block:
        for bucket in first_block.get("mentions_by_bucket", []):
            bucket_headers.append(bucket["bucket_start"][:10])
    header = "| Source | Fetched | In-window | Off-topic | Reachable |" + "".join(
        f" {h} |" for h in bucket_headers
    )
    divider = "| --- | --- | --- | --- | --- |" + "".join(" --- |" for _ in bucket_headers)
    lines.append(header)
    lines.append(divider)
    for name, block in sources.items():
        reachable = "yes" if block.get("reachable") else "no"
        counts = "".join(f" {b['count']} |" for b in block.get("mentions_by_bucket", []))
        lines.append(
            f"| {name} | {block.get('fetched', 0)} | {block.get('total_mentions', 0)} | "
            f"{block.get('off_topic', 0)} | {reachable} |{counts}"
        )
    lines.append("")

    # Engagement distribution.
    lines.append("## Engagement distribution")
    lines.append("")
    lines.append("| Source | Median score | P90 score | Median comments | P90 comments | n |")
    lines.append("| --- | --- | --- | --- | --- | --- |")
    for name, block in sources.items():
        eng = block.get("engagement", {})
        lines.append(
            f"| {name} | {_fmt_number(eng.get('score_median'))} | "
            f"{_fmt_number(eng.get('score_p90'))} | {_fmt_number(eng.get('comments_median'))} | "
            f"{_fmt_number(eng.get('comments_p90'))} | {eng.get('n_with_engagement_fields', 0)} |"
        )
    lines.append("")

    # Top threads by engagement.
    lines.append("## Top threads by engagement")
    lines.append("")
    for name, block in sources.items():
        threads = block.get("top_threads", [])
        if not threads:
            continue
        lines.append(f"### {name}")
        for thread in threads:
            title = thread.get("title") or "(untitled)"
            url = thread.get("url")
            link = f"[{title}]({url})" if url else title
            score = thread.get("score")
            comments = thread.get("comments")
            score_str = "n/a" if score is None else str(score)
            comments_str = "n/a" if comments is None else str(comments)
            lines.append(
                f"{thread['rank']}. {link} -- score {score_str}, comments "
                f"{comments_str}  [E:{thread['evidence_id']}]"
            )
        lines.append("")

    # Share of voice.
    share = stats.get("share_of_voice")
    if share is not None:
        compare_query = stats.get("compare_query")
        query_pct = round(share.get("query_share", 0.0) * 100)
        compare_pct = 100 - query_pct
        lines.append("## Share of voice")
        lines.append("")
        lines.append(
            f"{query} vs {compare_query}: {query_pct}% vs {compare_pct}% "
            f"({share.get('query_mentions', 0)} vs {share.get('compare_mentions', 0)} mentions)"
        )
        lines.append("")

    # Sentiment and themes.
    if digest is not None:
        sentiment = digest.get("sentiment", {})
        sample_size = digest.get("sentiment_sample_size", 0)
        lines.append(f"## Sentiment & themes (LLM-labeled, sample of {sample_size} posts)")
        lines.append("")
        lines.append(
            f"**Sentiment**: Positive {sentiment.get('positive', 0)} "
            f"· Neutral {sentiment.get('neutral', 0)} "
            f"· Negative {sentiment.get('negative', 0)} "
            f"(of {sample_size} sampled, not of "
            f"{stats.get('total_mentions_deduped', 0)} total mentions)"
        )
        lines.append("")
        for theme in digest.get("themes", []):
            lines.append(f"### Theme: {theme.get('label', '')}")
            description = theme.get("description")
            if description:
                lines.append(description)
            for quote in theme.get("quotes", []):
                lines.append(f'> "{quote["text"]}" [E:{quote["evidence_id"]}]')
            lines.append("")

    # Limitations.
    lines.append("## Limitations")
    lines.append("")
    limitations: list[str] = []
    if directional:
        limitations.append(
            f"- Directional only: fewer than {stats.get('small_n_threshold', SMALL_N_THRESHOLD)} "
            "deduped mentions, so counts and percentiles are indicative, not statistically robust."
        )
    recency_excluded = sum(
        block.get("outside_window", 0) + block.get("undated", 0) for block in sources.values()
    )
    off_topic_total = sum(block.get("off_topic", 0) for block in sources.values())
    if recency_excluded:
        limitations.append(
            f"- {recency_excluded} posts outside the window / undated were excluded from counts."
        )
    if off_topic_total:
        limitations.append(
            f"- {off_topic_total} off-topic posts (missing a query term) were excluded from counts."
        )
    for name, block in sources.items():
        if not block.get("reachable"):
            limitations.append(f"- Source `{name}` was unreachable: {block.get('error')}")
        elif block.get("page_cap_saturated"):
            limitations.append(
                f"- Source `{name}` hit its fetch cap; older time buckets in the window "
                "may be under-sampled and the by-time table reflects only the newest page."
            )
    limitations.append(
        "- Cross-source dedup is a URL/text-fingerprint heuristic, not a guarantee; "
        "distinct posts sharing a link or near-identical text may be collapsed."
    )
    if digest is not None:
        limitations.append(
            "- Sentiment reflects a bounded sample of the highest-engagement posts, "
            "not a census of every mention."
        )
    lines.extend(limitations)
    lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def _iso_days_ago(days: int) -> str:
    """Return the ISO-8601 UTC timestamp ``days`` in the past.

    Parameters
    ----------
    days : int
        Number of days to subtract from now.

    Returns
    -------
    str
        An ISO-8601 timestamp with a ``Z`` suffix.
    """
    return (datetime.now(UTC) - timedelta(days=days)).isoformat().replace("+00:00", "Z")


def _fetch_source(
    source: str,
    query: str,
    *,
    days: int,
    per_source_limit: int,
    subreddit: str | None,
    mastodon_hashtag: str | None,
    mastodon_instance: str,
    reddit_client_id: str | None,
    reddit_client_secret: str | None,
    youtube_api_key: str | None,
    bluesky_handle: str | None,
    bluesky_app_password: str | None,
) -> list[Evidence]:
    """Dispatch one source's connector call with pulse-appropriate arguments.

    Parameters
    ----------
    source : str
        The source name to fetch.
    query : str
        The pulse query.
    days : int
        Window length in days.
    per_source_limit : int
        Per-source fetch limit (each connector clamps to its own maximum).
    subreddit : str or None
        Optional subreddit scope for Reddit.
    mastodon_hashtag : str or None
        Optional hashtag for the zero-auth Mastodon path.
    mastodon_instance : str
        Mastodon instance host.
    reddit_client_id, reddit_client_secret : str or None
        Reddit OAuth credentials.
    youtube_api_key : str or None
        YouTube Data API key.
    bluesky_handle, bluesky_app_password : str or None
        Bluesky fallback credentials.

    Returns
    -------
    list of Evidence
        Fetched posts (ids still empty; assigned by the caller).

    Raises
    ------
    ValueError
        For an unknown source name, or from a credential-gated connector.
    requests.RequestException
        On any connector HTTP failure.
    """
    # Imported lazily so tests can monkeypatch ``agora.pipeline.social_pulse``
    # connector attributes and so a connector import error never breaks unrelated
    # sources.
    from agora.connectors.bluesky import search_bluesky
    from agora.connectors.hackernews import search_hn
    from agora.connectors.mastodon import search_mastodon
    from agora.connectors.reddit import search_reddit
    from agora.connectors.youtube import search_youtube

    if source == "hackernews":
        return search_hn(query, limit=per_source_limit, since_days=days, by_date=True)
    if source == "reddit":
        return search_reddit(
            query,
            subreddit=subreddit,
            limit=per_source_limit,
            client_id=reddit_client_id,
            client_secret=reddit_client_secret,
        )
    if source == "bluesky":
        return search_bluesky(
            query,
            limit=per_source_limit,
            since=_iso_days_ago(days),
            handle=bluesky_handle,
            app_password=bluesky_app_password,
        )
    if source == "mastodon":
        return search_mastodon(
            query,
            instance=mastodon_instance,
            hashtag=mastodon_hashtag,
            limit=per_source_limit,
        )
    if source == "youtube":
        return search_youtube(
            query, api_key=youtube_api_key or "", limit=per_source_limit, days=days
        )
    raise ValueError(f"unknown source {source!r}")


def _fetch_one_source(
    source: str,
    query: str,
    *,
    days: int,
    per_source_limit: int,
    subreddit: str | None,
    mastodon_hashtag: str | None,
    mastodon_instance: str,
    reddit_client_id: str | None,
    reddit_client_secret: str | None,
    youtube_api_key: str | None,
    bluesky_handle: str | None,
    bluesky_app_password: str | None,
) -> tuple[str, list[Evidence], str | None]:
    """Fetch one source's posts, isolating failure into an error string.

    This is the unit dispatched to worker threads by :func:`parallel_map`; it
    performs the exact fetch-and-catch that ``run_social_pulse`` used to run
    inline, and touches no shared state, so it is safe to call concurrently
    for every requested source.

    Parameters
    ----------
    source : str
        The source name to fetch.
    query : str
        The pulse query.
    days : int
        Window length in days.
    per_source_limit : int
        Per-source fetch limit.
    subreddit : str or None
        Optional subreddit scope for Reddit.
    mastodon_hashtag : str or None
        Optional hashtag for the zero-auth Mastodon path.
    mastodon_instance : str
        Mastodon instance host.
    reddit_client_id, reddit_client_secret : str or None
        Reddit OAuth credentials.
    youtube_api_key : str or None
        YouTube Data API key.
    bluesky_handle, bluesky_app_password : str or None
        Bluesky fallback credentials.

    Returns
    -------
    tuple of (str, list of Evidence, str or None)
        The source name, fetched posts (empty on failure), and the error
        message when the fetch failed, ``None`` on success.
    """
    try:
        posts = _fetch_source(
            source,
            query,
            days=days,
            per_source_limit=per_source_limit,
            subreddit=subreddit,
            mastodon_hashtag=mastodon_hashtag,
            mastodon_instance=mastodon_instance,
            reddit_client_id=reddit_client_id,
            reddit_client_secret=reddit_client_secret,
            youtube_api_key=youtube_api_key,
            bluesky_handle=bluesky_handle,
            bluesky_app_password=bluesky_app_password,
        )
    except (requests.RequestException, ValueError) as exc:
        return source, [], str(exc)
    return source, posts, None


def run_social_pulse(
    llm: LLM | None,
    evidence_store: EvidenceStore,
    query: str,
    *,
    days: int = 30,
    compare: str | None = None,
    subreddit: str | None = None,
    mastodon_hashtag: str | None = None,
    mastodon_instance: str = "mastodon.social",
    sources: Sequence[str] = DEFAULT_SOURCES,
    per_source_limit: int = 100,
    reddit_client_id: str | None = None,
    reddit_client_secret: str | None = None,
    youtube_api_key: str | None = None,
    bluesky_handle: str | None = None,
    bluesky_app_password: str | None = None,
    skip_digest: bool = False,
    now: datetime | None = None,
) -> SocialPulse:
    """Fetch, persist, aggregate, and render a social pulse for ``query``.

    Each requested source is fetched in its own try/except so one source's
    failure (missing credentials, HTTP error) never aborts the run; it is
    recorded as ``reachable=False`` with the error message. Reddit and YouTube
    are added to the effective source set only when their credentials are
    present, since neither is reachable zero-setup. Fetched posts are persisted
    via ``evidence_store.add``. Statistics are computed in pure code. Exactly
    one LLM call is issued for the digest, unless ``llm`` is ``None`` or
    ``skip_digest`` is set (an explicit zero-LLM-call dry run). The returned
    :class:`SocialPulse` is unpersisted; the caller stores it.

    Parameters
    ----------
    llm : LLM or None
        Completion backend for the digest; ``None`` skips the digest.
    evidence_store : EvidenceStore
        Store that persists fetched posts.
    query : str
        The pulse query.
    days : int, optional
        Window length in days, by default 30.
    compare : str or None, optional
        A comparison query for share-of-voice.
    subreddit : str or None, optional
        Optional subreddit scope for Reddit.
    mastodon_hashtag : str or None, optional
        Optional hashtag for the zero-auth Mastodon path.
    mastodon_instance : str, optional
        Mastodon instance host, by default ``"mastodon.social"``.
    sources : Sequence of str, optional
        Requested sources, by default ``DEFAULT_SOURCES``.
    per_source_limit : int, optional
        Per-source fetch limit, by default 100 (each connector clamps to its
        own API maximum).
    reddit_client_id, reddit_client_secret : str or None, optional
        Reddit OAuth credentials.
    youtube_api_key : str or None, optional
        YouTube Data API key.
    bluesky_handle, bluesky_app_password : str or None, optional
        Bluesky fallback credentials.
    skip_digest : bool, optional
        When ``True``, skip the LLM digest entirely, by default ``False``.
    now : datetime or None, optional
        Window end for statistics and digest sampling; defaults to the current
        UTC time. Tests pin this to keep window fixtures deterministic.

    Returns
    -------
    SocialPulse
        The unpersisted pulse with a new ``sop`` id, computed stats, rendered
        markdown, and the ids of the persisted evidence rows.
    """
    effective_sources: list[str] = list(dict.fromkeys(sources))
    if reddit_client_id and reddit_client_secret and "reddit" not in effective_sources:
        effective_sources.append("reddit")
    if youtube_api_key and "youtube" not in effective_sources:
        effective_sources.append("youtube")

    posts_by_source: dict[str, list[Evidence]] = {}
    source_errors: dict[str, str] = {}
    evidence_ids: list[str] = []

    def _dispatch_source(source: str) -> tuple[str, list[Evidence], str | None]:
        return _fetch_one_source(
            source,
            query,
            days=days,
            per_source_limit=per_source_limit,
            subreddit=subreddit,
            mastodon_hashtag=mastodon_hashtag,
            mastodon_instance=mastodon_instance,
            reddit_client_id=reddit_client_id,
            reddit_client_secret=reddit_client_secret,
            youtube_api_key=youtube_api_key,
            bluesky_handle=bluesky_handle,
            bluesky_app_password=bluesky_app_password,
        )

    fetch_results = parallel_map(_dispatch_source, effective_sources)

    for source, posts, error in fetch_results:
        if error is not None:
            source_errors[source] = error
            posts_by_source[source] = []
            continue
        for post in posts:
            if not post.id:
                post.id = new_id("ev")
            evidence_ids.append(post.id)
        posts_by_source[source] = posts

    if evidence_ids:
        all_posts = [
            post for source in effective_sources for post in posts_by_source.get(source, [])
        ]
        evidence_store.add(all_posts)

    compare_posts_by_source: dict[str, list[Evidence]] | None = None
    if compare is not None:
        compare_posts_by_source = {}

        def _dispatch_compare_source(source: str) -> tuple[str, list[Evidence], str | None]:
            return _fetch_one_source(
                source,
                compare,
                days=days,
                per_source_limit=per_source_limit,
                subreddit=subreddit,
                mastodon_hashtag=mastodon_hashtag,
                mastodon_instance=mastodon_instance,
                reddit_client_id=reddit_client_id,
                reddit_client_secret=reddit_client_secret,
                youtube_api_key=youtube_api_key,
                bluesky_handle=bluesky_handle,
                bluesky_app_password=bluesky_app_password,
            )

        compare_fetch_results = parallel_map(_dispatch_compare_source, effective_sources)

        for source, compare_posts, error in compare_fetch_results:
            if error is not None:
                compare_posts_by_source[source] = []
                continue
            compare_posts_by_source[source] = compare_posts

    stats = compute_pulse_stats(
        query,
        posts_by_source,
        window_days=days,
        source_errors=source_errors,
        requested_sources=effective_sources,
        compare_query=compare,
        compare_posts_by_source=compare_posts_by_source,
        per_source_limit=per_source_limit,
        now=now,
    )

    digest: dict[str, Any] | None = None
    if llm is not None and not skip_digest:
        sample = select_digest_sample(posts_by_source, query, window_days=days, now=now)
        if sample:
            digest = label_pulse_digest(llm, query, sample)

    markdown = render_pulse_markdown(query, stats, digest)

    return SocialPulse(
        id=new_id("sop"),
        query=query,
        markdown=markdown,
        stats=stats,
        compare_query=compare,
        window_days=days,
        evidence_ids=evidence_ids,
        created_at=utcnow(),
        meta={"sources": effective_sources},
    )
