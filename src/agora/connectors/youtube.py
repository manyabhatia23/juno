"""YouTube evidence ingestion via the Data API v3.

Unverified against the live API; requires credentials. A free Google Cloud
Console API key is required (no OAuth, no billing); this connector never
silently degrades when the key is missing, it raises immediately. A pulse run
costs two quota units: one ``search.list`` call to find video ids, then one
batched ``videos.list`` call (up to 50 ids) for view/like/comment statistics.
The exact live behavior cannot be verified here without a key.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import requests

from agora.types import Evidence

_SEARCH_URL = "https://www.googleapis.com/youtube/v3/search"
_VIDEOS_URL = "https://www.googleapis.com/youtube/v3/videos"

_MAX_LIMIT = 50


def _to_int(value: Any) -> int | None:
    """Coerce a YouTube statistics string into an int, or ``None``.

    Parameters
    ----------
    value : Any
        A statistics value (YouTube returns counts as strings).

    Returns
    -------
    int or None
        The parsed integer, or ``None`` when absent or non-numeric.
    """
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _video_to_evidence(video: dict[str, Any]) -> Evidence | None:
    """Convert one ``videos.list`` item into an Evidence item.

    Parameters
    ----------
    video : dict
        A single item from the ``videos.list`` response, carrying ``snippet``
        and ``statistics`` parts.

    Returns
    -------
    Evidence or None
        The mapped evidence item, or ``None`` if the video has no text.
    """
    snippet = video.get("snippet") or {}
    stats = video.get("statistics") or {}
    title = (snippet.get("title") or "").strip()
    description = (snippet.get("description") or "").strip()
    text = f"{title}\n\n{description}".strip()
    if not text:
        return None

    video_id = video.get("id") or ""
    url = f"https://www.youtube.com/watch?v={video_id}" if video_id else None

    meta = {
        "viewCount": _to_int(stats.get("viewCount")),
        "likeCount": _to_int(stats.get("likeCount")),
        "commentCount": _to_int(stats.get("commentCount")),
        "published_at": snippet.get("publishedAt"),
        "channel_title": snippet.get("channelTitle"),
    }

    return Evidence(
        id="",
        source_type="youtube",
        text=text,
        url=url,
        title=title or None,
        author_kind="community",
        license_tier="green",
        meta=meta,
    )


def search_youtube(
    query: str,
    *,
    api_key: str,
    limit: int = 25,
    days: int | None = None,
) -> list[Evidence]:
    """Search YouTube videos and map results to Evidence items.

    Unverified against the live API; requires credentials. Raises immediately
    when ``api_key`` is falsy (the pipeline handles a missing key one layer up
    by simply not calling this connector). Issues one ``search.list`` request
    to collect video ids, then one batched ``videos.list`` request for their
    statistics.

    Parameters
    ----------
    query : str
        Free-text search query.
    api_key : str
        Google Cloud Console API key (from ``YOUTUBE_API_KEY``).
    limit : int, optional
        Maximum number of videos to request, by default 25. Clamped to 50
        (the ``search.list`` ``maxResults`` maximum); requesting more does not
        fetch more.
    days : int or None, optional
        When given, restrict results to videos published within the last
        ``days`` days via ``publishedAfter``.

    Returns
    -------
    list of Evidence
        Evidence items mapped from videos with usable text.

    Raises
    ------
    ValueError
        If ``api_key`` is falsy. Raised before any network request.
    requests.HTTPError
        If either API call responds with a non-200 status code. This is a
        ``requests.RequestException`` subclass so existing connector error
        handling catches it.
    """
    if not api_key:
        raise ValueError(
            "YouTube search requires an API key. Pass api_key (from "
            "YOUTUBE_API_KEY); the pipeline skips YouTube entirely when no key "
            "is configured rather than degrading silently."
        )

    search_params: dict[str, Any] = {
        "key": api_key,
        "q": query,
        "part": "snippet",
        "type": "video",
        "order": "relevance",
        "maxResults": min(limit, _MAX_LIMIT),
    }
    if days is not None:
        published_after = (datetime.now(UTC) - timedelta(days=days)).isoformat()
        search_params["publishedAfter"] = published_after.replace("+00:00", "Z")

    search_resp = requests.get(_SEARCH_URL, params=search_params, timeout=30)
    if search_resp.status_code != 200:
        raise requests.HTTPError(
            f"YouTube search.list failed with status {search_resp.status_code}: {search_resp.text}"
        )

    search_payload = search_resp.json()
    video_ids = [
        item.get("id", {}).get("videoId")
        for item in search_payload.get("items", [])
        if item.get("id", {}).get("videoId")
    ]
    if not video_ids:
        return []

    videos_params = {
        "key": api_key,
        "part": "snippet,statistics",
        "id": ",".join(video_ids[:_MAX_LIMIT]),
    }
    videos_resp = requests.get(_VIDEOS_URL, params=videos_params, timeout=30)
    if videos_resp.status_code != 200:
        raise requests.HTTPError(
            f"YouTube videos.list failed with status {videos_resp.status_code}: {videos_resp.text}"
        )

    videos_payload = videos_resp.json()

    items: list[Evidence] = []
    for video in videos_payload.get("items", []):
        evidence = _video_to_evidence(video)
        if evidence is not None:
            items.append(evidence)
    return items


_COMMENT_THREADS_URL = "https://www.googleapis.com/youtube/v3/commentThreads"
_MAX_COMMENTS = 100


def _comment_to_evidence(thread: dict[str, Any], video: Evidence) -> Evidence | None:
    """Convert one ``commentThreads.list`` item into a ``youtube_comment`` row."""
    top = (thread.get("snippet") or {}).get("topLevelComment") or {}
    snippet = top.get("snippet") or {}
    text = (snippet.get("textOriginal") or snippet.get("textDisplay") or "").strip()
    if not text:
        return None
    comment_id = top.get("id") or thread.get("id") or ""
    url = f"{video.url}&lc={comment_id}" if video.url and comment_id else video.url
    return Evidence(
        id="",
        source_type="youtube_comment",
        text=text,
        url=url,
        title=f"Comment on: {video.title}" if video.title else None,
        author_kind="community",
        license_tier="yellow",
        meta={
            "video_url": video.url,
            "video_title": video.title,
            "like_count": _to_int(snippet.get("likeCount")),
            "published_at": snippet.get("publishedAt"),
            "comment_id": comment_id or None,
        },
    )


def fetch_video_comments(video: Evidence, *, api_key: str, limit: int = 20) -> list[Evidence]:
    """Fetch the top-level comments on one video, most relevant first.

    One ``commentThreads.list`` call (one quota unit). A video with comments
    turned off answers 403 ``commentsDisabled``; that returns ``[]`` rather
    than failing the whole ingest.

    Parameters
    ----------
    video : Evidence
        A ``youtube`` row from :func:`search_youtube` (its url carries the id).
    api_key : str
        Google Cloud Console API key.
    limit : int, optional
        Maximum comments, by default 20; clamped to 100.

    Returns
    -------
    list of Evidence
        ``youtube_comment`` rows (yellow tier) with video url, video title and
        like count in ``meta``.

    Raises
    ------
    requests.HTTPError
        For any non-200 answer other than comments being disabled.
    """
    video_id = (video.url or "").rsplit("v=", 1)[-1] if video.url else ""
    if not video_id or limit < 1:
        return []
    response = requests.get(
        _COMMENT_THREADS_URL,
        params={
            "key": api_key,
            "part": "snippet",
            "videoId": video_id,
            "order": "relevance",
            "textFormat": "plainText",
            "maxResults": min(limit, _MAX_COMMENTS),
        },
        timeout=30,
    )
    if response.status_code == 403 and "commentsDisabled" in response.text:
        return []
    if response.status_code != 200:
        raise requests.HTTPError(
            f"YouTube commentThreads.list failed with status {response.status_code}: "
            f"{response.text}"
        )
    items: list[Evidence] = []
    for thread in response.json().get("items", []):
        evidence = _comment_to_evidence(thread, video)
        if evidence is not None:
            items.append(evidence)
    return items[:limit]


def search_youtube_with_comments(
    query: str, *, api_key: str, limit: int = 10, comments: int = 20
) -> list[Evidence]:
    """Search videos, then add the top ``comments`` comments of each as rows.

    Quota: two units for the search plus one per video for its comments.
    """
    videos = search_youtube(query, api_key=api_key, limit=limit)
    items: list[Evidence] = []
    for video in videos:
        items.append(video)
        items.extend(fetch_video_comments(video, api_key=api_key, limit=comments))
    return items
