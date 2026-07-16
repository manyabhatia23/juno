"""Hacker News evidence ingestion via the public Algolia search API.

No API key is required. See https://hn.algolia.com/api for details.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from html import unescape
from typing import Any

import requests

from agora.types import Evidence

_SEARCH_URL = "https://hn.algolia.com/api/v1/search"
_SEARCH_BY_DATE_URL = "https://hn.algolia.com/api/v1/search_by_date"

_TAG_BY_KIND = {
    "story": "story",
    "comment": "comment",
    "all": None,
}

_HTML_TAG_RE = re.compile(r"<[^>]+>")


def _strip_html(raw: str) -> str:
    """Strip HTML tags from Algolia's comment/story markup and unescape entities.

    Parameters
    ----------
    raw : str
        Raw HTML-bearing text from the Algolia API.

    Returns
    -------
    str
        Plain text with tags removed and HTML entities decoded.
    """
    return unescape(_HTML_TAG_RE.sub("", raw)).strip()


def _hit_to_evidence(hit: dict[str, Any]) -> Evidence | None:
    """Convert one Algolia search hit into an Evidence item.

    Parameters
    ----------
    hit : dict
        A single hit from the Algolia ``/search`` response.

    Returns
    -------
    Evidence or None
        The mapped evidence item, or ``None`` if the hit has no usable text.
    """
    object_id = hit.get("objectID", "")
    url = f"https://news.ycombinator.com/item?id={object_id}"

    is_comment = "comment_text" in hit and hit.get("comment_text") is not None
    if is_comment:
        comment_text = hit.get("comment_text") or ""
        text = _strip_html(comment_text)
        title = hit.get("story_title") or f"Comment on {object_id}"
    else:
        title = hit.get("title") or ""
        story_text = hit.get("story_text")
        body = _strip_html(story_text) if story_text else (hit.get("url") or "")
        text = f"{title}\n\n{body}".strip()

    if not text.strip():
        return None

    meta = {
        "points": hit.get("points"),
        "num_comments": hit.get("num_comments"),
        "author": hit.get("author"),
        "created_at": hit.get("created_at"),
        "external_url": hit.get("url"),
        "objectID": object_id,
    }

    return Evidence(
        id="",
        source_type="hackernews",
        text=text,
        url=url,
        title=title,
        author_kind="community",
        license_tier="green",
        meta=meta,
    )


def search_hn(
    query: str,
    *,
    limit: int = 30,
    kind: str = "all",
    since_days: int | None = None,
    by_date: bool = False,
) -> list[Evidence]:
    """Search Hacker News via the Algolia API and map hits to Evidence items.

    Parameters
    ----------
    query : str
        Free-text search query.
    limit : int, optional
        Maximum number of hits to request, by default 30. Clamped to 100
        (the Algolia ``hitsPerPage`` maximum); requesting more does not fetch
        more.
    kind : str, optional
        One of ``"story"``, ``"comment"``, or ``"all"`` (default), controlling
        the Algolia ``tags`` filter.
    since_days : int or None, optional
        When given, restrict results to hits created within the last
        ``since_days`` days via ``numericFilters=created_at_i>cutoff``. Passing
        this implies date-ordered results (see ``by_date``).
    by_date : bool, optional
        When ``True`` (or when ``since_days`` is given), query the
        ``/search_by_date`` endpoint, which sorts by recency rather than
        relevance. This is required for trustworthy time-bucketed mention
        counts over a window, since the relevance-ranked ``/search`` endpoint
        silently under-samples a time range. On this path a multi-word query is
        sent as an exact phrase (``advancedSyntax=true`` with the query
        double-quoted) to fight the endpoint's weak default relevance.

    Notes
    -----
    Live probes against ``hn.algolia.com`` (2026-07, keyless) for the query
    ``meal kit`` established the phrase-quoting behavior:

    - ``/search_by_date?query=meal kit&tags=story`` returned 1157 hits, the
      newest of which were almost entirely off-topic (date-sorted with OR-style
      term matching), reproducing the live noise bug.
    - ``/search_by_date?query="meal kit"&advancedSyntax=true&tags=story``
      returned 47 hits, all on-topic, while preserving recency ordering.
    - ``/search?query="meal kit"&advancedSyntax=true`` returned the same 47
      hits but relevance-sorted, which under-samples the window, so it is not
      used for the time-bucketed pulse path.

    Phrase quoting favors precision (it requires the query words to be
    adjacent), so the pipeline still applies a second-layer relevance filter as
    the safety net regardless of what the API returns.

    Returns
    -------
    list of Evidence
        Evidence items mapped from search hits with usable text. Hits with
        no usable text (e.g. deleted comments) are skipped.

    Raises
    ------
    requests.HTTPError
        If the Algolia API responds with a non-200 status code. This is a
        ``requests.RequestException`` subclass so existing connector error
        handling in the CLI catches it.
    """
    use_by_date = by_date or since_days is not None
    url = _SEARCH_BY_DATE_URL if use_by_date else _SEARCH_URL
    params: dict[str, Any] = {
        "query": query,
        "hitsPerPage": min(limit, 100),
    }
    # The date-sorted endpoint has weak default relevance for multi-word
    # queries (verified live; see the docstring), so send them as an exact
    # phrase via advancedSyntax. Single-word queries need no quoting.
    if use_by_date:
        stripped = query.strip().strip('"')
        if len(stripped.split()) > 1:
            params["query"] = f'"{stripped}"'
            params["advancedSyntax"] = "true"
    tag = _TAG_BY_KIND.get(kind)
    if tag:
        params["tags"] = tag
    if since_days is not None:
        cutoff = int((datetime.now(UTC) - timedelta(days=since_days)).timestamp())
        params["numericFilters"] = f"created_at_i>{cutoff}"

    response = requests.get(url, params=params, timeout=30)
    if response.status_code != 200:
        raise requests.HTTPError(
            f"Hacker News search failed with status {response.status_code}: {response.text}"
        )

    payload = response.json()
    hits = payload.get("hits", [])

    items: list[Evidence] = []
    for hit in hits:
        evidence = _hit_to_evidence(hit)
        if evidence is not None:
            items.append(evidence)
    return items
