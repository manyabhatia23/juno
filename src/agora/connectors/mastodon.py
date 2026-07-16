"""Mastodon evidence ingestion, federated per-instance.

Mastodon has a split access posture. The hashtag timeline
(``GET /api/v1/timelines/tag/:hashtag``) is public and needs no token, which
is the zero-friction default this connector prefers. Full-text status search
(``GET /api/v2/search?type=statuses``) requires both an ElasticSearch backend
and an authenticated request, so keyword search is only attempted when an
access token is supplied. Search is per-instance: there is no cross-instance
search, so the caller picks one instance (``mastodon.social`` by default). Note
that some instances (including ``mastodon.social`` as of 2025-07-01) forbid
scraping and LLM-training use in their ToS even though the API keeps working.
"""

from __future__ import annotations

import re
from html import unescape
from typing import Any

import requests

from agora.types import Evidence

_HTML_TAG_RE = re.compile(r"<[^>]+>")

_MAX_LIMIT = 40


def _strip_html(raw: str) -> str:
    """Strip HTML tags from a status body and unescape entities.

    Parameters
    ----------
    raw : str
        Raw status ``content`` markup.

    Returns
    -------
    str
        Plain text with tags removed and entities decoded.
    """
    return unescape(_HTML_TAG_RE.sub("", raw)).strip()


def _status_to_evidence(status: dict[str, Any], instance: str) -> Evidence | None:
    """Convert one Mastodon ``Status`` into an Evidence item.

    Parameters
    ----------
    status : dict
        A single status object from a timeline or search response.
    instance : str
        The instance host the status was fetched from.

    Returns
    -------
    Evidence or None
        The mapped evidence item, or ``None`` if the status has no text.
    """
    content = status.get("content") or ""
    text = _strip_html(content)
    if not text:
        return None

    meta = {
        "reblogs_count": status.get("reblogs_count"),
        "favourites_count": status.get("favourites_count"),
        "replies_count": status.get("replies_count"),
        "created_at": status.get("created_at"),
        "instance": instance,
    }

    return Evidence(
        id="",
        source_type="mastodon",
        text=text,
        url=status.get("url"),
        title=None,
        author_kind="community",
        license_tier="yellow",
        meta=meta,
    )


def search_mastodon(
    query: str,
    *,
    instance: str = "mastodon.social",
    hashtag: str | None = None,
    limit: int = 40,
    access_token: str | None = None,
) -> list[Evidence]:
    """Search Mastodon for statuses and map results to Evidence items.

    Prefers the zero-auth hashtag timeline. When ``hashtag`` is given, the
    public ``/api/v1/timelines/tag/<hashtag>`` endpoint is used. When no
    hashtag is given but ``access_token`` is supplied, the authenticated
    ``/api/v2/search?type=statuses`` full-text endpoint is used. When neither
    is available, this raises ``ValueError`` before any network request.

    Parameters
    ----------
    query : str
        Free-text search query (only used for the authenticated search path).
    instance : str, optional
        Instance host to query, by default ``"mastodon.social"``.
    hashtag : str or None, optional
        When given, fetch this hashtag's public timeline (no token required).
    limit : int, optional
        Maximum number of statuses to request, by default 40. Clamped to 40
        (Mastodon's hard per-page maximum); requesting more does not fetch
        more.
    access_token : str or None, optional
        Personal access token enabling authenticated full-text status search.

    Returns
    -------
    list of Evidence
        Evidence items mapped from statuses with usable text.

    Raises
    ------
    ValueError
        If neither ``hashtag`` nor ``access_token`` is provided (full-text
        keyword search is not available unauthenticated). Raised before any
        network request.
    requests.HTTPError
        If the instance responds with a non-200 status code. This is a
        ``requests.RequestException`` subclass so existing connector error
        handling catches it.
    """
    capped = min(limit, _MAX_LIMIT)

    if hashtag:
        url = f"https://{instance}/api/v1/timelines/tag/{hashtag}"
        params: dict[str, Any] = {"limit": capped}
        headers: dict[str, str] = {}
    elif access_token:
        url = f"https://{instance}/api/v2/search"
        params = {"q": query, "type": "statuses", "limit": capped}
        headers = {"Authorization": f"Bearer {access_token}"}
    else:
        raise ValueError(
            "Mastodon keyword search requires an access_token (full-text status "
            "search is not available to unauthenticated users). Pass a hashtag "
            "to use the zero-auth hashtag timeline instead."
        )

    response = requests.get(url, params=params, headers=headers, timeout=30)
    if response.status_code != 200:
        raise requests.HTTPError(
            f"Mastodon search failed with status {response.status_code}: {response.text}"
        )

    payload = response.json()
    statuses = payload if isinstance(payload, list) else payload.get("statuses", [])

    items: list[Evidence] = []
    for status in statuses:
        evidence = _status_to_evidence(status, instance)
        if evidence is not None:
            items.append(evidence)
    return items
