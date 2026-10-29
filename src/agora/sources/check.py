"""Opt-in live reachability checks for ``agora doctor --check-sources``.

This is the only code path in Agora that touches a social API without being
asked to ingest something. Each check is one tiny request (a Reddit token, one
YouTube search result, the connected Instagram account's name, one Bluesky
post, one Mastodon status) and none of them call the Anthropic API, so they
cost no credits. Unconfigured sources are reported as skipped and make no
request.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import requests

from agora.sources.keys import instagram_credentials, reddit_credentials, youtube_api_key

_YOUTUBE_SEARCH_URL = "https://www.googleapis.com/youtube/v3/search"


@dataclass(frozen=True)
class CheckResult:
    """Outcome of one source check: ``status`` is ok, failed, or skipped."""

    source: str
    status: str
    detail: str = ""


def _check_reddit() -> str | None:
    credentials = reddit_credentials()
    if credentials is None:
        return None
    from agora.connectors.reddit import _fetch_app_token

    _fetch_app_token(*credentials)
    return "token issued"


def _check_youtube() -> str | None:
    key = youtube_api_key()
    if key is None:
        return None
    response = requests.get(
        _YOUTUBE_SEARCH_URL,
        params={"key": key, "q": "test", "part": "snippet", "type": "video", "maxResults": 1},
        timeout=15,
    )
    if response.status_code != 200:
        raise requests.HTTPError(f"status {response.status_code}: {response.text[:200]}")
    return "search answered"


def _check_bluesky() -> str | None:
    from agora.connectors.bluesky import search_bluesky

    search_bluesky("test", limit=1)
    return "public search answered"


def _check_mastodon() -> str | None:
    from agora.connectors.mastodon import search_mastodon

    search_mastodon("news", hashtag="news", limit=1)
    return "public hashtag timeline answered"


def _check_instagram() -> str | None:
    credentials = instagram_credentials()
    if credentials is None:
        return None
    from agora.connectors.instagram import fetch_account

    account = fetch_account(*credentials)
    return f"connected to @{account.get('username') or account.get('id')}"


CHECKS: tuple[tuple[str, Callable[[], str | None]], ...] = (
    ("reddit", _check_reddit),
    ("youtube", _check_youtube),
    ("instagram", _check_instagram),
    ("bluesky", _check_bluesky),
    ("mastodon", _check_mastodon),
)


def check_sources() -> list[CheckResult]:
    """Run every source check and return one result per source, never raising."""
    results: list[CheckResult] = []
    for name, check in CHECKS:
        try:
            detail = check()
        except Exception as error:  # report any failure as text; never crash doctor
            results.append(CheckResult(name, "failed", str(error)))
            continue
        if detail is None:
            results.append(CheckResult(name, "skipped", "keys missing"))
        else:
            results.append(CheckResult(name, "ok", detail))
    return results
