"""Reddit evidence ingestion via app-only OAuth (client_credentials grant).

Unverified against the live API; requires credentials. Reddit deprecated its
unauthenticated ``www.reddit.com/*.json`` search endpoints in 2026 (anonymous
requests now return 403), and OAuth application access is gated behind Reddit's
Responsible Builder Policy approval process. This connector therefore acquires
an app-only bearer token from ``www.reddit.com/api/v1/access_token`` using HTTP
Basic client credentials, then searches ``oauth.reddit.com`` with that token.
The exact live behavior cannot be verified here without approved credentials.
"""

from __future__ import annotations

import re
from html import unescape
from typing import Any

import requests

from agora.types import Evidence

_TOKEN_URL = "https://www.reddit.com/api/v1/access_token"
_OAUTH_BASE = "https://oauth.reddit.com"
_SEARCH_PATH = "/search"
_SUBREDDIT_SEARCH_PATH = "/r/{subreddit}/search"

_USER_AGENT = "agora-research/0.1 (market research tool)"

_MARKDOWN_LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)")

_DELETED_MARKERS = {"[deleted]", "[removed]"}


def _clean_text(raw: str) -> str:
    """Unescape HTML entities and lightly strip Markdown link syntax.

    Parameters
    ----------
    raw : str
        Raw Reddit title or selftext.

    Returns
    -------
    str
        Cleaned text with ``[label](url)`` reduced to ``label`` and HTML
        entities decoded.
    """
    return _MARKDOWN_LINK_RE.sub(r"\1", unescape(raw)).strip()


def _post_to_evidence(post: dict[str, Any]) -> Evidence | None:
    """Convert one Reddit search result (a ``t3`` listing child) into Evidence.

    Posts whose title and selftext are only ``[deleted]``/``[removed]`` markers
    are skipped, since they carry no usable content.

    Parameters
    ----------
    post : dict
        The ``data`` object of one child in the search listing.

    Returns
    -------
    Evidence or None
        The mapped evidence item, or ``None`` if the post has no usable text.
    """
    title_raw = _clean_text(post.get("title") or "")
    selftext_raw = _clean_text(post.get("selftext") or "")
    title = "" if title_raw in _DELETED_MARKERS else title_raw
    selftext = "" if selftext_raw in _DELETED_MARKERS else selftext_raw
    text = f"{title}\n\n{selftext}".strip()

    if not text:
        return None

    permalink = post.get("permalink") or ""
    permalink_url = f"https://www.reddit.com{permalink}"
    post_url = post.get("url")
    external_url = post_url if post_url and post_url != permalink_url else None

    meta = {
        "subreddit": post.get("subreddit"),
        "score": post.get("score"),
        "num_comments": post.get("num_comments"),
        "created_utc": post.get("created_utc"),
        "upvote_ratio": post.get("upvote_ratio"),
        "external_url": external_url,
        "id": post.get("id"),
    }

    return Evidence(
        id="",
        source_type="reddit",
        text=text,
        url=permalink_url,
        title=title or None,
        author_kind="community",
        license_tier="yellow",
        meta=meta,
    )


def _fetch_app_token(client_id: str, client_secret: str) -> str:
    """Acquire an app-only bearer token via the ``client_credentials`` grant.

    Parameters
    ----------
    client_id : str
        Reddit application client id.
    client_secret : str
        Reddit application client secret.

    Returns
    -------
    str
        A bearer access token for ``oauth.reddit.com`` requests.

    Raises
    ------
    requests.HTTPError
        If the token endpoint responds with a non-200 status or omits the
        ``access_token`` field.
    """
    response = requests.post(
        _TOKEN_URL,
        data={"grant_type": "client_credentials"},
        auth=(client_id, client_secret),
        headers={"User-Agent": _USER_AGENT},
        timeout=30,
    )
    if response.status_code != 200:
        raise requests.HTTPError(
            f"Reddit token request failed with status {response.status_code}: "
            f"{response.text} (verify the client credentials and that the app "
            "is approved under Reddit's Responsible Builder Policy)"
        )
    token = response.json().get("access_token")
    if not token:
        raise requests.HTTPError("Reddit token response omitted access_token")
    return str(token)


def search_reddit(
    query: str,
    *,
    subreddit: str | None = None,
    limit: int = 30,
    sort: str = "top",
    t: str = "month",
    client_id: str | None = None,
    client_secret: str | None = None,
) -> list[Evidence]:
    """Search Reddit via app-only OAuth and map hits to Evidence.

    Unverified against the live API; requires credentials. When ``client_id``
    or ``client_secret`` is missing this raises ``ValueError`` immediately,
    making zero network calls, because the unauthenticated ``.json`` search
    path Reddit once exposed now returns 403 and there is no zero-setup
    fallback. With credentials, one token request is issued followed by one
    search request (no pagination).

    Parameters
    ----------
    query : str
        Free-text search query.
    subreddit : str or None, optional
        When given, search is restricted to this subreddit via
        ``/r/<subreddit>/search`` with ``restrict_sr=1``.
    limit : int, optional
        Maximum number of posts to request, by default 30. Clamped to 100
        (Reddit's per-page maximum); requesting more does not fetch more.
    sort : str, optional
        Reddit result sort, by default ``"top"`` (also ``"relevance"``,
        ``"new"``, ``"hot"``, ``"comments"``).
    t : str, optional
        Time window for ``sort="top"``, by default ``"month"`` (also
        ``"hour"``, ``"day"``, ``"week"``, ``"year"``, ``"all"``).
    client_id : str or None, optional
        Reddit application client id (from ``REDDIT_CLIENT_ID``).
    client_secret : str or None, optional
        Reddit application client secret (from ``REDDIT_CLIENT_SECRET``).

    Returns
    -------
    list of Evidence
        Evidence items mapped from search results with usable text. Deleted or
        removed posts and posts with empty text are skipped.

    Raises
    ------
    ValueError
        If ``client_id`` or ``client_secret`` is missing. Raised before any
        network request, naming Reddit's Responsible Builder Policy.
    requests.HTTPError
        If the token or search endpoint responds with a non-200 status. This
        is a ``requests.RequestException`` subclass so existing connector error
        handling catches it.
    """
    if not client_id or not client_secret:
        raise ValueError(
            "Reddit search requires OAuth client credentials (client_id and "
            "client_secret). Reddit deprecated its unauthenticated .json search "
            "endpoints in 2026, and app access must be approved under Reddit's "
            "Responsible Builder Policy. Pass client_id/client_secret (from "
            "REDDIT_CLIENT_ID/REDDIT_CLIENT_SECRET) once your app is approved."
        )

    token = _fetch_app_token(client_id, client_secret)
    return _search_posts(token, query, subreddit=subreddit, limit=limit, sort=sort, t=t)


def _search_posts(
    token: str, query: str, *, subreddit: str | None, limit: int, sort: str, t: str
) -> list[Evidence]:
    """Run one authenticated search and map the posts to Evidence."""
    path = _SUBREDDIT_SEARCH_PATH.format(subreddit=subreddit) if subreddit else _SEARCH_PATH
    url = f"{_OAUTH_BASE}{path}"
    params: dict[str, Any] = {
        "q": query,
        "sort": sort,
        "t": t,
        "limit": min(limit, 100),
    }
    if subreddit:
        params["restrict_sr"] = 1

    headers = {"Authorization": f"Bearer {token}", "User-Agent": _USER_AGENT}
    response = requests.get(url, params=params, headers=headers, timeout=30)
    if response.status_code != 200:
        raise requests.HTTPError(
            f"Reddit search failed with status {response.status_code}: {response.text}"
        )

    payload = response.json()
    children = payload.get("data", {}).get("children", [])

    items: list[Evidence] = []
    for child in children:
        evidence = _post_to_evidence(child.get("data", {}))
        if evidence is not None:
            items.append(evidence)
    return items


_COMMENTS_PATH = "/comments/{post_id}"


def _comment_to_evidence(comment: dict[str, Any], post: Evidence) -> Evidence | None:
    """Convert one top-level ``t1`` comment into a ``reddit_comment`` row."""
    body = _clean_text(comment.get("body") or "")
    if not body or body in _DELETED_MARKERS:
        return None
    permalink = comment.get("permalink") or ""
    return Evidence(
        id="",
        source_type="reddit_comment",
        text=body,
        url=f"https://www.reddit.com{permalink}" if permalink else post.url,
        title=f"Comment on: {post.title}" if post.title else None,
        author_kind="community",
        license_tier="yellow",
        meta={
            "subreddit": comment.get("subreddit") or post.meta.get("subreddit"),
            "score": comment.get("score"),
            "permalink": permalink or None,
            "post_url": post.url,
            "post_title": post.title,
            "created_utc": comment.get("created_utc"),
            "id": comment.get("id"),
        },
    )


def fetch_post_comments(token: str, post: Evidence, *, limit: int = 10) -> list[Evidence]:
    """Fetch up to ``limit`` top-level comments on one post, top-scored first.

    Parameters
    ----------
    token : str
        App-only bearer token from :func:`_fetch_app_token`.
    post : Evidence
        A ``reddit`` row from the search (``meta["id"]`` is the post id).
    limit : int, optional
        Maximum top-level comments, by default 10.

    Returns
    -------
    list of Evidence
        ``reddit_comment`` rows (yellow tier) with subreddit, score and
        permalink in ``meta``. Deleted or removed comments are skipped.

    Raises
    ------
    requests.HTTPError
        If the comments endpoint answers with a non-200 status.
    """
    post_id = post.meta.get("id")
    if not post_id or limit < 1:
        return []
    response = requests.get(
        f"{_OAUTH_BASE}{_COMMENTS_PATH.format(post_id=post_id)}",
        params={"limit": limit, "depth": 1, "sort": "top"},
        headers={"Authorization": f"Bearer {token}", "User-Agent": _USER_AGENT},
        timeout=30,
    )
    if response.status_code != 200:
        raise requests.HTTPError(
            f"Reddit comments request failed with status {response.status_code}: {response.text}"
        )
    payload = response.json()
    listing = payload[1] if isinstance(payload, list) and len(payload) > 1 else {}
    items: list[Evidence] = []
    for child in listing.get("data", {}).get("children", []):
        if child.get("kind") != "t1":  # "more" stubs and anything else
            continue
        evidence = _comment_to_evidence(child.get("data", {}), post)
        if evidence is not None:
            items.append(evidence)
        if len(items) >= limit:
            break
    return items


def search_reddit_with_comments(
    query: str,
    *,
    client_id: str,
    client_secret: str,
    subreddit: str | None = None,
    limit: int = 30,
    comments: int = 10,
    sort: str = "top",
    t: str = "month",
) -> list[Evidence]:
    """Search posts, then add each post's top ``comments`` comments as rows.

    One token request, one search request, then one comments request per post.
    Raises ``ValueError`` before any request when credentials are missing.
    """
    if not client_id or not client_secret:
        raise ValueError("Reddit search requires REDDIT_CLIENT_ID and REDDIT_CLIENT_SECRET")
    token = _fetch_app_token(client_id, client_secret)
    posts = _search_posts(token, query, subreddit=subreddit, limit=limit, sort=sort, t=t)
    items: list[Evidence] = []
    for post in posts:
        items.append(post)
        items.extend(fetch_post_comments(token, post, limit=comments))
    return items
