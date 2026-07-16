"""Hacker News evidence ingestion via the public Algolia search API.

No API key is required. See https://hn.algolia.com/api for details.
"""

from __future__ import annotations

import re
from html import unescape
from typing import Any

import requests

from agora.types import Evidence

_SEARCH_URL = "https://hn.algolia.com/api/v1/search"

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
        "author": hit.get("author"),
        "created_at": hit.get("created_at"),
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


def search_hn(query: str, *, limit: int = 30, kind: str = "all") -> list[Evidence]:
    """Search Hacker News via the Algolia API and map hits to Evidence items.

    Parameters
    ----------
    query : str
        Free-text search query.
    limit : int, optional
        Maximum number of hits to request, by default 30. Capped at 100
        (the Algolia ``hitsPerPage`` maximum).
    kind : str, optional
        One of ``"story"``, ``"comment"``, or ``"all"`` (default), controlling
        the Algolia ``tags`` filter.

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
    params: dict[str, Any] = {
        "query": query,
        "hitsPerPage": min(limit, 100),
    }
    tag = _TAG_BY_KIND.get(kind)
    if tag:
        params["tags"] = tag

    response = requests.get(_SEARCH_URL, params=params, timeout=30)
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
