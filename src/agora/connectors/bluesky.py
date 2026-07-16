"""Bluesky evidence ingestion via the AppView ``searchPosts`` endpoint.

Endpoint availability shifted in H1 2026: the ``api.bsky.app`` AppView host
answers unauthenticated ``app.bsky.feed.searchPosts`` requests, while the
older ``public.api.bsky.app`` host began returning 403 for some clients (a
February 2026 report). This connector therefore tries ``api.bsky.app`` first,
falls back to ``public.api.bsky.app`` on 401/403, and only when both public
hosts reject the request and Bluesky credentials are supplied does it create
an authenticated session and retry with a bearer token.
"""

from __future__ import annotations

from typing import Any

import requests

from agora.types import Evidence

_APPVIEW_PRIMARY = "https://api.bsky.app"
_APPVIEW_FALLBACK = "https://public.api.bsky.app"
_SEARCH_PATH = "/xrpc/app.bsky.feed.searchPosts"
_SESSION_URL = "https://bsky.social/xrpc/com.atproto.server.createSession"

_USER_AGENT = "agora-research/0.1 (market research tool)"

_MAX_LIMIT = 100


def _post_to_evidence(post: dict[str, Any]) -> Evidence | None:
    """Convert one ``app.bsky.feed.defs#postView`` into an Evidence item.

    Parameters
    ----------
    post : dict
        A single post view from the ``searchPosts`` response.

    Returns
    -------
    Evidence or None
        The mapped evidence item, or ``None`` if the post has no text.
    """
    record = post.get("record") or {}
    text = (record.get("text") or "").strip()
    if not text:
        return None

    author = post.get("author") or {}
    handle = author.get("handle") or ""
    uri = post.get("uri") or ""
    rkey = uri.rsplit("/", 1)[-1] if uri else ""
    url = f"https://bsky.app/profile/{handle}/post/{rkey}" if handle and rkey else None

    meta = {
        "likeCount": post.get("likeCount"),
        "repostCount": post.get("repostCount"),
        "replyCount": post.get("replyCount"),
        "quoteCount": post.get("quoteCount"),
        "created_at": record.get("createdAt"),
        "author_handle": handle or None,
    }

    return Evidence(
        id="",
        source_type="bluesky",
        text=text,
        url=url,
        title=None,
        author_kind="community",
        license_tier="yellow",
        meta=meta,
    )


def _create_session(handle: str, app_password: str) -> str:
    """Create an authenticated ATProto session and return its access JWT.

    Parameters
    ----------
    handle : str
        Bluesky account handle (from ``BLUESKY_HANDLE``).
    app_password : str
        Bluesky app password (from ``BLUESKY_APP_PASSWORD``).

    Returns
    -------
    str
        The session ``accessJwt`` bearer token.

    Raises
    ------
    requests.HTTPError
        If the session endpoint responds with a non-200 status or omits the
        ``accessJwt`` field.
    """
    response = requests.post(
        _SESSION_URL,
        json={"identifier": handle, "password": app_password},
        headers={"User-Agent": _USER_AGENT},
        timeout=30,
    )
    if response.status_code != 200:
        raise requests.HTTPError(
            f"Bluesky createSession failed with status {response.status_code}: {response.text}"
        )
    token = response.json().get("accessJwt")
    if not token:
        raise requests.HTTPError("Bluesky createSession returned no accessJwt")
    return str(token)


def search_bluesky(
    query: str,
    *,
    limit: int = 30,
    since: str | None = None,
    until: str | None = None,
    handle: str | None = None,
    app_password: str | None = None,
) -> list[Evidence]:
    """Search Bluesky posts and map results to Evidence items.

    Requests ``api.bsky.app`` unauthenticated first (verified answering in
    mid-2026), falling back to ``public.api.bsky.app`` on 401/403, then to an
    authenticated session against ``api.bsky.app`` only when both public hosts
    reject the request and ``handle`` plus ``app_password`` are supplied.

    Parameters
    ----------
    query : str
        Free-text search query.
    limit : int, optional
        Maximum number of posts to request, by default 30. Clamped to 100
        (the ``searchPosts`` per-page maximum); requesting more does not fetch
        more.
    since : str or None, optional
        ISO-8601 lower bound on post time (passed through as ``since``).
    until : str or None, optional
        ISO-8601 upper bound on post time (passed through as ``until``).
    handle : str or None, optional
        Bluesky account handle for the authenticated fallback.
    app_password : str or None, optional
        Bluesky app password for the authenticated fallback.

    Returns
    -------
    list of Evidence
        Evidence items mapped from posts with usable text.

    Raises
    ------
    requests.HTTPError
        If both public hosts reject the request and no fallback credentials
        are given (the message names the February 2026 instability report and
        the two credentials needed), or if any request returns a non-200,
        non-fallback status. This is a ``requests.RequestException`` subclass.
    """
    params: dict[str, Any] = {"q": query, "limit": min(limit, _MAX_LIMIT)}
    if since:
        params["since"] = since
    if until:
        params["until"] = until
    headers = {"User-Agent": _USER_AGENT}

    response = requests.get(
        _APPVIEW_PRIMARY + _SEARCH_PATH, params=params, headers=headers, timeout=30
    )
    if response.status_code in (401, 403):
        response = requests.get(
            _APPVIEW_FALLBACK + _SEARCH_PATH, params=params, headers=headers, timeout=30
        )
        if response.status_code in (401, 403):
            if handle and app_password:
                token = _create_session(handle, app_password)
                auth_headers = {"Authorization": f"Bearer {token}", "User-Agent": _USER_AGENT}
                response = requests.get(
                    _APPVIEW_PRIMARY + _SEARCH_PATH,
                    params=params,
                    headers=auth_headers,
                    timeout=30,
                )
            else:
                raise requests.HTTPError(
                    "Bluesky search failed: both api.bsky.app and "
                    "public.api.bsky.app rejected the unauthenticated request "
                    "(a February 2026 report documented the public AppView host "
                    "returning 403). Set BLUESKY_HANDLE and BLUESKY_APP_PASSWORD "
                    "to retry with an authenticated session."
                )

    if response.status_code != 200:
        raise requests.HTTPError(
            f"Bluesky search failed with status {response.status_code}: {response.text}"
        )

    payload = response.json()
    posts = payload.get("posts", [])

    items: list[Evidence] = []
    for post in posts:
        evidence = _post_to_evidence(post)
        if evidence is not None:
            items.append(evidence)
    return items
