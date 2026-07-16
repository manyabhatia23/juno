"""Reddit evidence ingestion via the public, unauthenticated search JSON API.

No API key is required. Reddit's public search endpoints
(``https://www.reddit.com/search.json`` and
``https://www.reddit.com/r/<subreddit>/search.json``) return the same JSON
shape as the authenticated API but are rate-limited more aggressively for
anonymous clients, so a descriptive ``User-Agent`` header is sent on every
request per Reddit's API rules.
"""

from __future__ import annotations

import re
from html import unescape
from typing import Any

import requests

from agora.types import Evidence

_SEARCH_URL = "https://www.reddit.com/search.json"
_SUBREDDIT_SEARCH_URL = "https://www.reddit.com/r/{subreddit}/search.json"

_USER_AGENT = "agora-research/0.1 (market research tool)"

_MARKDOWN_LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)")


def _clean_text(raw: str) -> str:
    """Unescape HTML entities and lightly strip Markdown link syntax.

    Parameters
    ----------
    raw : str
        Raw title or selftext from the Reddit search API.

    Returns
    -------
    str
        Text with HTML entities decoded and ``[label](url)`` Markdown links
        reduced to their visible ``label``.
    """
    return _MARKDOWN_LINK_RE.sub(r"\1", unescape(raw)).strip()


def _post_to_evidence(post: dict[str, Any]) -> Evidence | None:
    """Convert one Reddit search result (a ``t3`` listing child) into Evidence.

    Parameters
    ----------
    post : dict
        The ``data`` object of one child in the search listing.

    Returns
    -------
    Evidence or None
        The mapped evidence item, or ``None`` if the post has no usable text.
    """
    title = _clean_text(post.get("title") or "")
    selftext = _clean_text(post.get("selftext") or "")
    text = f"{title}\n\n{selftext}".strip()

    if not text:
        return None

    permalink = post.get("permalink") or ""
    url = f"https://www.reddit.com{permalink}"

    meta = {
        "subreddit": post.get("subreddit"),
        "score": post.get("score"),
        "num_comments": post.get("num_comments"),
        "created_utc": post.get("created_utc"),
        "id": post.get("id"),
    }

    return Evidence(
        id="",
        source_type="reddit",
        text=text,
        url=url,
        title=title or None,
        author_kind="community",
        license_tier="yellow",
        meta=meta,
    )


def search_reddit(
    query: str,
    *,
    subreddit: str | None = None,
    limit: int = 30,
) -> list[Evidence]:
    """Search Reddit via the public search JSON API and map hits to Evidence.

    Issues a single request (no pagination), since ``limit`` is capped at
    100, the maximum Reddit will return per page.

    Parameters
    ----------
    query : str
        Free-text search query.
    subreddit : str or None, optional
        When given, search is restricted to this subreddit via
        ``/r/<subreddit>/search.json?restrict_sr=1``. When ``None``
        (default), the site-wide search endpoint is used.
    limit : int, optional
        Maximum number of posts to request, by default 30. Capped at 100
        (Reddit's per-page maximum).

    Returns
    -------
    list of Evidence
        Evidence items mapped from search results with usable text. Posts
        with empty title and selftext are skipped.

    Raises
    ------
    requests.HTTPError
        If the Reddit API responds with a non-200 status code. This is a
        ``requests.RequestException`` subclass so existing connector error
        handling catches it. The message notes that Reddit aggressively
        rate-limits anonymous clients.
    """
    url = _SUBREDDIT_SEARCH_URL.format(subreddit=subreddit) if subreddit else _SEARCH_URL
    params: dict[str, Any] = {
        "q": query,
        "limit": min(limit, 100),
        "sort": "relevance",
    }
    if subreddit:
        params["restrict_sr"] = 1

    response = requests.get(url, params=params, headers={"User-Agent": _USER_AGENT}, timeout=30)
    if response.status_code != 200:
        raise requests.HTTPError(
            f"Reddit search failed with status {response.status_code}: {response.text} "
            "(anonymous clients are rate-limited aggressively; retry with backoff)"
        )

    payload = response.json()
    children = payload.get("data", {}).get("children", [])

    items: list[Evidence] = []
    for child in children:
        evidence = _post_to_evidence(child.get("data", {}))
        if evidence is not None:
            items.append(evidence)
    return items
