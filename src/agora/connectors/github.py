"""GitHub evidence ingestion via the public search REST API.

Uses ``https://api.github.com/search/issues`` (issues and pull requests) or
``https://api.github.com/search/repositories`` (repos). An optional
personal access token from the ``GH_TOKEN`` or ``GITHUB_TOKEN`` environment
variable is sent as a bearer credential to raise the (otherwise very low)
anonymous rate limit; no token is required for light usage.
"""

from __future__ import annotations

import os
from typing import Any

import requests

from agora.types import Evidence

_ISSUES_URL = "https://api.github.com/search/issues"
_REPOSITORIES_URL = "https://api.github.com/search/repositories"

_USER_AGENT = "agora-research/0.1 (market research tool)"
_ACCEPT = "application/vnd.github+json"

_BODY_EXCERPT_CHARS = 2000

_URL_BY_KIND = {
    "issues": _ISSUES_URL,
    "repositories": _REPOSITORIES_URL,
}


def _auth_headers() -> dict[str, str]:
    """Build request headers, including a bearer token if one is configured.

    Returns
    -------
    dict of str to str
        Headers for the GitHub search request. Includes ``Authorization``
        only when ``GH_TOKEN`` or ``GITHUB_TOKEN`` is set in the
        environment (``GH_TOKEN`` takes precedence).
    """
    headers = {"Accept": _ACCEPT, "User-Agent": _USER_AGENT}
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _repo_from_url(repository_url: str) -> str:
    """Extract ``owner/repo`` from a GitHub API repository URL.

    Parameters
    ----------
    repository_url : str
        A value like ``https://api.github.com/repos/<owner>/<repo>``.

    Returns
    -------
    str
        The ``owner/repo`` slug, or the input unchanged if it does not
        match the expected shape.
    """
    marker = "/repos/"
    idx = repository_url.find(marker)
    if idx == -1:
        return repository_url
    return repository_url[idx + len(marker) :]


def _issue_to_evidence(item: dict[str, Any]) -> Evidence | None:
    """Convert one GitHub issue/PR search result into Evidence.

    Parameters
    ----------
    item : dict
        One entry from the ``/search/issues`` response's ``items`` list.

    Returns
    -------
    Evidence or None
        The mapped evidence item, or ``None`` if the item has no usable
        title.
    """
    title = item.get("title") or ""
    if not title.strip():
        return None

    body = (item.get("body") or "")[:_BODY_EXCERPT_CHARS]
    text = f"{title}\n\n{body}".strip()

    meta = {
        "repo": _repo_from_url(item.get("repository_url") or ""),
        "state": item.get("state"),
        "comments": item.get("comments"),
    }

    return Evidence(
        id="",
        source_type="github",
        text=text,
        url=item.get("html_url"),
        title=title,
        author_kind="community",
        license_tier="green",
        meta=meta,
    )


def _repo_to_evidence(item: dict[str, Any]) -> Evidence | None:
    """Convert one GitHub repository search result into Evidence.

    Parameters
    ----------
    item : dict
        One entry from the ``/search/repositories`` response's ``items``
        list.

    Returns
    -------
    Evidence or None
        The mapped evidence item, or ``None`` if the item has no usable
        ``full_name``.
    """
    full_name = item.get("full_name") or ""
    if not full_name.strip():
        return None

    description = item.get("description") or ""
    topics = item.get("topics") or []
    topics_line = f"Topics: {', '.join(topics)}" if topics else ""
    text = "\n\n".join(part for part in (full_name, description, topics_line) if part)

    meta = {
        "repo": full_name,
        "stars": item.get("stargazers_count"),
    }

    return Evidence(
        id="",
        source_type="github",
        text=text,
        url=item.get("html_url"),
        title=full_name,
        author_kind="vendor",
        license_tier="green",
        meta=meta,
    )


def search_github(query: str, *, kind: str = "issues", limit: int = 30) -> list[Evidence]:
    """Search GitHub via the public search REST API and map hits to Evidence.

    Parameters
    ----------
    query : str
        Free-text search query, using GitHub's search qualifiers if desired.
    kind : str, optional
        Either ``"issues"`` (issues and pull requests, default) or
        ``"repositories"``.
    limit : int, optional
        Maximum number of results to request, by default 30. Capped at 100
        (GitHub's ``per_page`` maximum).

    Returns
    -------
    list of Evidence
        Evidence items mapped from search results with usable text.

    Raises
    ------
    ValueError
        If ``kind`` is not ``"issues"`` or ``"repositories"``.
    requests.HTTPError
        If the GitHub API responds with a non-200 status code. A 403 is
        reported as a rate-limit error naming the ``X-RateLimit-Reset``
        hint and suggesting ``GH_TOKEN``/``GITHUB_TOKEN``.
    """
    if kind not in _URL_BY_KIND:
        raise ValueError(f"invalid kind {kind!r}: must be 'issues' or 'repositories'")

    params: dict[str, Any] = {
        "q": query,
        "per_page": min(limit, 100),
    }

    response = requests.get(_URL_BY_KIND[kind], params=params, headers=_auth_headers(), timeout=30)
    if response.status_code == 403:
        reset = response.headers.get("X-RateLimit-Reset", "unknown")
        raise requests.HTTPError(
            "GitHub search failed with status 403 (rate limit exceeded); resets at "
            f"epoch {reset}. Set GH_TOKEN or GITHUB_TOKEN to raise the limit."
        )
    if response.status_code != 200:
        raise requests.HTTPError(
            f"GitHub search failed with status {response.status_code}: {response.text}"
        )

    payload = response.json()
    results = payload.get("items", [])

    mapper = _issue_to_evidence if kind == "issues" else _repo_to_evidence
    items: list[Evidence] = []
    for result in results:
        evidence = mapper(result)
        if evidence is not None:
            items.append(evidence)
    return items
