"""Web evidence via the Anthropic Messages API web search server tool.

Anthropic runs the search server-side: one Messages call with the
``web_search`` tool returns ``web_search_tool_result`` blocks (url, title,
``page_age``) plus text blocks whose citations carry ``cited_text``, a verbatim
excerpt of the cited page. Each distinct result URL becomes one green-tier
``Evidence`` row with ``source_type="web"``; its text is the title plus every
verbatim excerpt cited from that URL, so no model paraphrase enters the
evidence store. Results the model never cited carry no page text (the search
result body is encrypted) and are skipped.

This connector needs ``ANTHROPIC_API_KEY`` and the ``anthropic`` package. It is
not an ``LLM``-protocol call because the protocol is text-only and cannot
express a server tool; it takes an injectable ``client`` so tests never touch
the network. Not verified against the live API.
"""

from __future__ import annotations

import os
from typing import Any

from agora.types import Evidence

WEB_SEARCH_TOOL_TYPE = "web_search_20250305"
_MAX_TOKENS = 4096
_RESULTS_PER_SEARCH = 5
_MAX_SEARCHES = 5

_PROMPT = (
    "Search the web for recent, credible sources about: {query}\n\n"
    "Prefer primary and reputable sources: the brand's own pages, regulators and "
    "company filings, established news outlets and wire services, industry and trade "
    "press, analyst firms, and recognised consumer review platforms. Avoid content "
    "farms, SEO listicles ('top 10', 'best X'), gossip and celebrity sites, anonymous "
    "blogs, and AI-generated aggregator pages. Use Wikipedia only if nothing better "
    "exists. For each useful source, state one or two concrete facts it contains and "
    "cite it. Do not speculate beyond what the sources say."
)


class WebSearchUnavailable(RuntimeError):
    """Raised when the web connector's requirements (key, package) are missing."""


def web_search_requirements_error() -> str | None:
    """Return a user-facing message naming what is missing, or None if ready.

    Returns
    -------
    str or None
        ``None`` when ``ANTHROPIC_API_KEY`` is set and ``anthropic`` imports.
    """
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return (
            "web search needs an Anthropic API key. Put ANTHROPIC_API_KEY=sk-ant-... in a "
            "file named .env in the agora folder or the project folder, then try again "
            "(check with 'agora doctor')."
        )
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return 'web search needs the anthropic package: pip install "agora[api]"'
    return None


def _get(obj: Any, name: str, default: Any = None) -> Any:
    """Read ``name`` from an SDK object or a plain dict."""
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _collect(content: list[Any]) -> tuple[dict[str, dict[str, Any]], list[str]]:
    """Gather search results by URL and verbatim cited excerpts per URL.

    Parameters
    ----------
    content : list
        Response content blocks.

    Returns
    -------
    tuple of (dict, list)
        ``url -> {"title", "page_age", "excerpts"}`` and the URLs in the order
        the search returned them.
    """
    results: dict[str, dict[str, Any]] = {}
    order: list[str] = []

    def _entry(url: str, title: str | None) -> dict[str, Any]:
        if url not in results:
            results[url] = {"title": title, "page_age": None, "excerpts": []}
            order.append(url)
        elif title and not results[url]["title"]:
            results[url]["title"] = title
        return results[url]

    for block in content:
        kind = _get(block, "type")
        if kind == "web_search_tool_result":
            items = _get(block, "content") or []
            if not isinstance(items, list):  # an error result carries an error code
                continue
            for item in items:
                url = _get(item, "url")
                if not url:
                    continue
                entry = _entry(url, _get(item, "title"))
                entry["page_age"] = entry["page_age"] or _get(item, "page_age")
        elif kind == "text":
            for citation in _get(block, "citations") or []:
                url = _get(citation, "url")
                excerpt = (_get(citation, "cited_text") or "").strip()
                if not url or not excerpt:
                    continue
                entry = _entry(url, _get(citation, "title"))
                if excerpt not in entry["excerpts"]:
                    entry["excerpts"].append(excerpt)
    return results, order


_QUESTION_PROMPT = (
    "Find the answer to this question with current, credible sources: {query}\n\n"
    "Search until you find concrete facts (figures with dates, named products, named "
    "campaigns, what real customers say). Prefer company filings and releases, "
    "established news and trade press, analyst and industry data, and, for what "
    "customers think, real discussions (forums, Reddit, social posts, reviews). For "
    "each useful source, state the specific fact it contains and cite it. If the "
    "sources disagree, say so. Do not speculate beyond what the sources say."
)


def search_web(
    query: str,
    *,
    limit: int = 10,
    model: str,
    client: Any | None = None,
    allowed_domains: list[str] | None = None,
    question: bool = False,
) -> list[Evidence]:
    """Run one web-search-enabled Messages call and map results to Evidence.

    Parameters
    ----------
    query : str
        Free-text search query.
    limit : int, optional
        Maximum number of evidence rows returned, by default 10.
    model : str
        Full Anthropic API model id used for the search call.
    client : object or None, optional
        An ``anthropic.Anthropic``-compatible client. Built from
        ``ANTHROPIC_API_KEY`` when omitted.

    Returns
    -------
    list of Evidence
        Up to ``limit`` rows, one per cited URL, in search-result order.

    Raises
    ------
    WebSearchUnavailable
        If no client is given and the key or package is missing.
    RuntimeError
        If the API call itself fails.
    """
    if client is None:
        problem = web_search_requirements_error()
        if problem:
            raise WebSearchUnavailable(problem)
        import anthropic

        client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

    max_uses = max(1, min(_MAX_SEARCHES, -(-limit // _RESULTS_PER_SEARCH)))
    tool: dict[str, Any] = {
        "type": WEB_SEARCH_TOOL_TYPE,
        "name": "web_search",
        "max_uses": max_uses,
    }
    if allowed_domains:
        # e.g. ["reddit.com", "x.com"] to hear customers in their own words.
        tool["allowed_domains"] = allowed_domains
    prompt = (_QUESTION_PROMPT if question else _PROMPT).format(query=query)
    try:
        response = client.messages.create(
            model=model,
            max_tokens=_MAX_TOKENS,
            messages=[{"role": "user", "content": prompt}],
            tools=[tool],
        )
    except Exception as error:  # SDK errors share no public base we can rely on
        raise RuntimeError(f"web search request failed: {error}") from error

    results, order = _collect(list(_get(response, "content") or []))
    items: list[Evidence] = []
    for url in order:
        entry = results[url]
        if not entry["excerpts"]:
            continue
        title = entry["title"] or url
        text = title + "\n\n" + "\n\n".join(entry["excerpts"])
        meta: dict[str, Any] = {"query": query}
        if allowed_domains:
            meta["domains"] = allowed_domains
        if entry["page_age"]:
            meta["published"] = entry["page_age"]
        items.append(
            Evidence(
                id="",
                source_type="web",
                text=text,
                url=url,
                title=title,
                author_kind="unknown",
                license_tier="green",
                meta=meta,
            )
        )
        if len(items) >= limit:
            break
    return items
