"""The connected Instagram Professional account's own posts, comments and insights.

Uses the Instagram Graph API (Facebook Login flavour) with a long-lived user
access token and the account's Instagram user id, both from ``.env``
(``INSTAGRAM_ACCESS_TOKEN``, ``INSTAGRAM_USER_ID``). It reads **only the owner's
own account**: its media, the comments on that media, and per-post insights.
It never searches hashtags, never reads other users, and never posts.

Calls go to the unversioned ``graph.facebook.com`` base so the app's default
API version applies (a pinned version would expire). The token travels in the
``Authorization`` header, never the URL, so it cannot leak into error messages
or logs. Comment author usernames are not requested. Unverified against the
live API; tests use a mocked HTTP client.
"""

from __future__ import annotations

from typing import Any

import requests

from agora.types import Evidence

GRAPH_BASE = "https://graph.facebook.com"
_MAX_PAGE = 100
_MEDIA_FIELDS = "id,caption,timestamp,like_count,comments_count,media_type,permalink"
_COMMENT_FIELDS = "id,text,timestamp,like_count"
_INSIGHT_METRICS = "reach,saved,shares"


def _get(path: str, token: str, params: dict[str, Any]) -> dict[str, Any]:
    """GET one Graph API path, raising ``requests.HTTPError`` with Graph's own message."""
    response = requests.get(
        f"{GRAPH_BASE}/{path}",
        params=params,
        headers={"Authorization": f"Bearer {token}"},
        timeout=30,
    )
    if response.status_code != 200:
        try:
            message = response.json().get("error", {}).get("message") or response.text
        except ValueError:
            message = response.text
        raise requests.HTTPError(
            f"Instagram Graph API {path.split('/')[-1] or path} failed with status "
            f"{response.status_code}: {message}"
        )
    return response.json()


def fetch_account(token: str, user_id: str) -> dict[str, Any]:
    """Return ``{"id", "username"}`` for the connected account (used by doctor)."""
    return _get(user_id, token, {"fields": "id,username"})


def _insights(token: str, media_id: str) -> dict[str, int]:
    """Reach, saves and shares for one post; ``{}`` when the post type has none."""
    try:
        payload = _get(f"{media_id}/insights", token, {"metric": _INSIGHT_METRICS})
    except requests.HTTPError:
        return {}  # e.g. stories past 24h or media types without these metrics
    values: dict[str, int] = {}
    for metric in payload.get("data", []):
        points = metric.get("values") or [{}]
        value = points[0].get("value") if points else None
        if metric.get("name") and isinstance(value, int):
            values[metric["name"]] = value
    return values


def _post_evidence(media: dict[str, Any], insights: dict[str, int]) -> Evidence | None:
    caption = (media.get("caption") or "").strip()
    if not caption:
        return None
    meta: dict[str, Any] = {
        "timestamp": media.get("timestamp"),
        "like_count": media.get("like_count"),
        "comments_count": media.get("comments_count"),
        "media_type": media.get("media_type"),
        "media_id": media.get("id"),
        **insights,
    }
    return Evidence(
        id="",
        source_type="instagram_post",
        text=caption,
        url=media.get("permalink"),
        title=f"Instagram post {media.get('timestamp', '')[:10]}".strip(),
        author_kind="first_party",
        license_tier="green",
        meta=meta,
    )


def _comment_evidence(comment: dict[str, Any], media: dict[str, Any]) -> Evidence | None:
    text = (comment.get("text") or "").strip()
    if not text:
        return None
    return Evidence(
        id="",
        source_type="instagram_comment",
        text=text,
        url=media.get("permalink"),
        title=f"Comment on Instagram post {media.get('timestamp', '')[:10]}".strip(),
        author_kind="community",
        license_tier="green",
        meta={
            "post_url": media.get("permalink"),
            "like_count": comment.get("like_count"),
            "timestamp": comment.get("timestamp"),
            "comment_id": comment.get("id"),
        },
    )


def fetch_own_media(
    token: str,
    user_id: str,
    *,
    limit: int = 25,
    comments: int = 20,
    insights: bool = False,
) -> list[Evidence]:
    """Read the account's latest posts and the top comments on each.

    Parameters
    ----------
    token : str
        Long-lived user access token (``INSTAGRAM_ACCESS_TOKEN``).
    user_id : str
        The Instagram Professional account's user id (``INSTAGRAM_USER_ID``).
    limit : int, optional
        Latest posts to read, by default 25; clamped to 100.
    comments : int, optional
        Comments per post, by default 20; clamped to 100; 0 skips comments.
    insights : bool, optional
        When true, add reach, saved and shares per post to ``meta``.

    Returns
    -------
    list of Evidence
        Each post (``instagram_post``, caption as text) followed by its
        comments (``instagram_comment``). Posts without a caption are skipped
        but their comments are kept.

    Raises
    ------
    requests.HTTPError
        If the media or comments request fails (Graph's message is included).
    """
    media_page = _get(
        f"{user_id}/media", token, {"fields": _MEDIA_FIELDS, "limit": min(limit, _MAX_PAGE)}
    )
    items: list[Evidence] = []
    for media in media_page.get("data", [])[:limit]:
        media_id = str(media.get("id") or "")
        has_caption = bool((media.get("caption") or "").strip())
        extra = _insights(token, media_id) if insights and media_id and has_caption else {}
        post = _post_evidence(media, extra)
        if post is not None:
            items.append(post)
        if comments < 1 or not media_id or not media.get("comments_count"):
            continue
        page = _get(
            f"{media_id}/comments",
            token,
            {"fields": _COMMENT_FIELDS, "limit": min(comments, _MAX_PAGE)},
        )
        for comment in page.get("data", [])[:comments]:
            evidence = _comment_evidence(comment, media)
            if evidence is not None:
                items.append(evidence)
    return items
