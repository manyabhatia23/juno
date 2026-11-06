"""Check that an Instagram creator is real, and research what they do.

Two checks, in order:

- :func:`verify_instagram` fetches the public profile page with an ordinary
  browser user agent (we never pose as another service's crawler). When the
  page carries the profile's public card (``og:title`` "Name (@handle)",
  follower count, bio, photo) and it names that exact handle, the creator is
  confirmed and the photo is kept in the project folder. Instagram often
  serves logged-out visitors an empty shell instead, so this can come back
  empty for a real creator.
- :func:`research_creator` runs one web search (Anthropic's server-side
  ``web_search`` tool, the same pattern as :mod:`agora.connectors.web`) and
  builds a dossier: what they do, their usual format and audience, follower
  count, recent posts, brand campaigns and any work for the client's
  competitors. Every post, campaign and competitor item must carry a URL that
  the search actually returned, or it is dropped; a competitor item must also
  name that competitor in the cited page. The handle counts as confirmed when
  a result is the profile itself or a result's text names "@handle".

:func:`estimate_reach` turns a follower count into an estimated reach per post
with rule-of-thumb rates, and says so.
"""

from __future__ import annotations

import html
import re
from pathlib import Path
from typing import Any

import requests

from agora.brand import USER_AGENT
from agora.connectors.web import (
    WEB_SEARCH_TOOL_TYPE,
    WebSearchUnavailable,
    _collect,
    _get,
    web_search_requirements_error,
)
from agora.llm.base import extract_json
from agora.types import utcnow

_TIMEOUT = 8
_HANDLE_RE = re.compile(r"^[A-Za-z0-9._]{1,30}$")
_META_RE = re.compile(r"<meta\b[^>]*>", re.IGNORECASE)
_ATTR_RE = re.compile(r'([a-zA-Z:_-]+)\s*=\s*"([^"]*)"')
_TITLE_RE = re.compile(r"^(.*?)\s*\(@([A-Za-z0-9._]+)\)")
_FOLLOWERS_RE = re.compile(r"^([\d.,]+[KMB]?)\s+Followers", re.IGNORECASE)
_BIO_RE = re.compile(r'on Instagram:\s*"(.*)"\s*$', re.DOTALL)
PHOTO_DIR = "creators"


def clean_handle(value: str) -> str | None:
    """A bare Instagram handle from "@name", a profile URL or "name"; else None."""
    value = value.strip()
    match = re.search(r"instagram\.com/([A-Za-z0-9._]+)", value)
    handle = match.group(1) if match else value.lstrip("@").strip("/")
    return handle.lower() if _HANDLE_RE.match(handle) and handle not in {"p", "explore"} else None


def _meta(page: str) -> dict[str, str]:
    found: dict[str, str] = {}
    for tag in _META_RE.finditer(page):
        attrs = dict(_ATTR_RE.findall(tag.group(0)))
        key = (attrs.get("property") or attrs.get("name") or "").lower()
        if key and "content" in attrs:
            found.setdefault(key, html.unescape(attrs["content"]))
    return found


def parse_profile(page: str, handle: str) -> dict[str, Any] | None:
    """The public card for ``handle`` from a profile page, or None if absent."""
    meta = _meta(page)
    title = _TITLE_RE.match(meta.get("og:title", ""))
    if not title or title.group(2).lower() != handle.lower():
        return None
    followers = _FOLLOWERS_RE.match(meta.get("og:description", ""))
    bio = _BIO_RE.search(meta.get("description", ""))
    return {
        "handle": handle.lower(),
        "name": title.group(1).strip() or handle,
        "followers": followers.group(1) if followers else None,
        "bio": bio.group(1).strip()[:200] if bio else None,
        "photo_source": meta.get("og:image"),
        "url": f"https://www.instagram.com/{handle.lower()}/",
        "verified_by": "instagram profile page",
    }


def verify_instagram(handle: str, project_dir: Path | None = None) -> dict[str, Any] | None:
    """Fetch the public card for ``handle``; save its photo; None if not found.

    Returns
    -------
    dict or None
        ``{"handle", "name", "followers", "bio", "url", "photo"}`` where
        ``photo`` is True when a copy of the profile photo was saved under
        ``<project>/creators/<handle>.jpg``.
    """
    clean = clean_handle(handle)
    if clean is None:
        return None
    try:
        response = requests.get(
            f"https://www.instagram.com/{clean}/",
            headers={"User-Agent": USER_AGENT, "Accept-Language": "en"},
            timeout=_TIMEOUT,
        )
    except requests.RequestException:
        return None
    if response.status_code != 200:
        return None
    profile = parse_profile(response.text, clean)
    if profile is None:
        return None
    source = profile.pop("photo_source", None)
    profile["photo"] = False
    if project_dir is not None and source and source.startswith("https://"):
        try:
            image = requests.get(source, timeout=_TIMEOUT)
            if image.ok and image.headers.get("content-type", "").startswith("image/"):
                folder = Path(project_dir) / PHOTO_DIR
                folder.mkdir(exist_ok=True)
                (folder / f"{clean}.jpg").write_bytes(image.content[:2_000_000])
                profile["photo"] = True
        except requests.RequestException:
            pass
    return profile


def photo_path(project_dir: Path, handle: str) -> Path | None:
    """The saved photo for ``handle``, if there is one."""
    clean = clean_handle(handle)
    if clean is None:
        return None
    path = Path(project_dir) / PHOTO_DIR / f"{clean}.jpg"
    return path if path.is_file() else None


# ------------------------------------------------------------- own photos

_OWN_PAGE_RE = re.compile(
    r"youtube\.com/(?:@|channel/|c/|user/)|linktr\.ee/|beacons\.ai/|linkin\.bio/|stan\.store/",
    re.IGNORECASE,
)
_NOT_OWN = ("instagram.com", "tiktok.com", "facebook.com", "x.com", "twitter.com", "wikipedia.org")


def _squash(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (text or "").lower())


def own_pages(creator: dict[str, Any]) -> list[str]:
    """The creator's own public pages: channel, link page or website.

    Taken from the dossier's search results (a YouTube channel, a Linktree, or a
    site whose address carries their handle or name), plus their YouTube
    handle page. Never Instagram or TikTok, and never an image search.
    """
    handle = creator.get("handle") or ""
    name = _squash(creator.get("name") or "")
    found: list[str] = []
    for source in (creator.get("dossier") or {}).get("sources") or []:
        url = str(source.get("url") or "")
        host = re.sub(r"^https?://(www\.)?", "", url).split("/")[0].lower()
        if not url.startswith("https://") or any(bad in host for bad in _NOT_OWN):
            continue
        own_site = (handle and _squash(handle) in _squash(host)) or (
            len(name) >= 6 and name[:10] in _squash(host)
        )
        if _OWN_PAGE_RE.search(url) or own_site:
            found.append(url)
    if handle:
        found.append(f"https://linktr.ee/{handle}")
        found.append(f"https://www.youtube.com/@{handle}")
    return list(dict.fromkeys(found))[:6]


def _own_page_image(url: str) -> dict[str, Any] | None:
    """A page's share image and title, reading the whole page (YouTube puts
    its og:image far down a 2 MB document)."""
    from agora.brand import BrandFetchError, _get
    from agora.images import share_image

    try:
        page = _get(url)
    except (BrandFetchError, requests.RequestException):
        return None
    text = page.text[:4_000_000]
    image = share_image(text, page.url)
    title = re.search(r"<title[^>]*>(.*?)</title>", text, re.S | re.I)
    if not image:
        return None
    return {"url": image, "title": html.unescape(title.group(1)).strip() if title else ""}


def find_own_photo(
    creator: dict[str, Any], project_dir: Path, fetch_page: Any = None
) -> str | None:
    """Save the share image of the creator's own page as their photo.

    A page counts only when its title names the creator (a word of their name
    or their handle), so a same-named stranger's channel is not used. Returns
    the page the photo came from, or None.
    """
    if fetch_page is None:
        fetch_page = _own_page_image
    clean = clean_handle(creator.get("handle") or "")
    if clean is None:
        return None
    tokens = {w for w in re.findall(r"[a-z0-9]{4,}", (creator.get("name") or "").lower())}
    tokens.add(clean.lower())
    for url in own_pages(creator):
        image = fetch_page(url)
        if not image or not str(image.get("url") or "").startswith("https://"):
            continue
        title = _squash(image.get("title") or "")
        if not any(_squash(t) in title for t in tokens):
            continue
        try:
            response = requests.get(
                image["url"], headers={"User-Agent": USER_AGENT}, timeout=_TIMEOUT
            )
        except requests.RequestException:
            continue
        if not (response.ok and response.headers.get("content-type", "").startswith("image/")):
            continue
        folder = Path(project_dir) / PHOTO_DIR
        folder.mkdir(exist_ok=True)
        (folder / f"{clean}.jpg").write_bytes(response.content[:2_000_000])
        return url
    return None


# ------------------------------------------------------------------- reach

# Follower tiers and the industry-benchmark cost of one Instagram post, as used
# in the team's influencer decks: (lower bound, tier, cost band).
TIERS: tuple[tuple[int, str, str], ...] = (
    (1_000_000, "mega", "$50K+"),
    (500_000, "macro", "$20K–50K"),
    (100_000, "mid", "$5K–20K"),
    (10_000, "micro", "$500–5K"),
    (1_000, "nano", "$50–500"),
)
ORGANIC_REACH = 0.25  # share of followers a post reaches organically (deck assumption)
ER_FLOOR = 3.0  # sourcing rule: engagement rate below 3% is flagged
ER_POSTS = 12  # engagement rate is averaged over the last 12 posts


def tier_of(followers: int) -> dict[str, str] | None:
    """Tier and benchmark cost per post for a follower count; None under 1K."""
    for bound, tier, cost in TIERS:
        if followers >= bound:
            return {"tier": tier, "cost_per_post": cost}
    return None


def parse_count(value: object) -> int | None:
    """'1.2M', '120K', '45,300' or 45300 as a whole number; None if unreadable."""
    if isinstance(value, int | float) and value > 0:
        return int(value)
    match = re.fullmatch(r"\s*([\d.,]+)\s*([KMB]?)\s*(?:followers)?\s*", str(value or ""), re.I)
    if not match:
        return None
    try:
        number = float(match.group(1).replace(",", ""))
    except ValueError:
        return None
    scale = {"": 1, "K": 1_000, "M": 1_000_000, "B": 1_000_000_000}[match.group(2).upper()]
    return int(number * scale) or None


def estimate_reach(followers: int) -> dict[str, Any]:
    """Tier, benchmark cost and organic reach per post, with the working shown."""
    people = round(followers * ORGANIC_REACH)
    tier = tier_of(followers) or {"tier": "under 1K", "cost_per_post": None}
    return {
        "followers": followers,
        **tier,
        "cost_basis": "Industry benchmark for one Instagram post at this tier.",
        "reach_rate": ORGANIC_REACH,
        "estimated_reach": people,
        "formula": (
            f"{followers:,} followers × {ORGANIC_REACH:.0%} organic reach ≈ {people:,} per post"
        ),
        "basis": "25% organic reach is a planning assumption, not this creator's own data.",
    }


def engagement_rate(posts: list[dict[str, Any]], followers: int | None) -> dict[str, Any]:
    """ER = (average likes + average comments) ÷ followers × 100, over the last
    12 posts that come with both counts. Needs at least three such posts and a
    follower count; otherwise the rate is None and the reason says why."""
    counted = [
        (likes, comments)
        for post in posts[:ER_POSTS]
        if (likes := parse_count(post.get("likes"))) is not None
        and (comments := parse_count(post.get("comments"))) is not None
    ]
    if not followers or len(counted) < 3:
        return {"rate": None, "posts": len(counted), "reason": "needs post data", "formula": None}
    avg_likes = sum(c[0] for c in counted) / len(counted)
    avg_comments = sum(c[1] for c in counted) / len(counted)
    rate = round((avg_likes + avg_comments) / followers * 100, 2)
    return {
        "rate": rate,
        "posts": len(counted),
        "below_floor": rate < ER_FLOOR,
        "formula": (
            f"({avg_likes:,.0f} avg likes + {avg_comments:,.0f} avg comments over "
            f"{len(counted)} posts) ÷ {followers:,} followers × 100 = {rate}%"
        ),
    }


def posts_per_week(posts: list[dict[str, Any]]) -> float | None:
    """Posting rate from the dates of sourced posts; None with fewer than three dates."""
    from datetime import date

    days = []
    for post in posts:
        try:
            days.append(date.fromisoformat(str(post.get("date") or "")[:10]))
        except ValueError:
            continue
    if len(days) < 3:
        return None
    span = (max(days) - min(days)).days
    return round((len(days) - 1) / span * 7, 1) if span > 0 else None


# ---------------------------------------------------------------- research

_MAX_TOKENS = 6000
_MAX_SEARCHES = 6
_DOSSIER_PROMPT = """You are researching an Instagram creator for {company}'s marketing team.

Creator: {name} (@{handle}).
The client's competitors to check: {competitors}.

Search the web (their Instagram, TikTok or YouTube pages, interviews, news and
marketing press) and find:
1. What they do and what a typical video or post of theirs involves.
2. Who their audience is.
3. Their current follower count on Instagram.
4. Their most recent posts you can find (up to 12), each with its date and,
   where the page shows them, its like and comment counts.
5. Brand campaigns or sponsorships they have done recently.
6. Whether they have worked with any of the competitors above, or other
   brands in the same category.

Rules: report only what the search results say, and cite them. Every recent
post, campaign and competitor item needs the URL of the page that shows it.
If you find nothing for an item, leave its list empty. Do not guess.

When you have finished searching, reply with ONLY a JSON object:
{{"name": str, "instagram_url": str or null, "location": str or null,
  "platforms": [str], "what_they_do": str, "video_format": str, "audience": str,
  "followers": {{"count": str, "url": str}} or null,
  "recent_posts": [{{"summary": str, "date": "YYYY-MM-DD" or null,
                    "likes": number or null, "comments": number or null, "url": str}}],
  "campaigns": [{{"brand": str, "summary": str, "date": str or null, "url": str}}],
  "competitor_work": [{{"brand": str, "summary": str, "exclusivity": str or null,
                       "url": str}}],
  "category_competitors": [str]}}
"""


def _norm_url(url: str) -> str:
    return re.sub(r"[#?].*$", "", (url or "").strip()).rstrip("/").lower().replace("://www.", "://")


def make_client() -> Any:
    """An Anthropic client from ``ANTHROPIC_API_KEY`` (replaced in tests)."""
    problem = web_search_requirements_error()
    if problem:
        raise WebSearchUnavailable(problem)
    import os

    import anthropic

    return anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])


def research_creator(
    creator: dict[str, Any],
    company: str,
    competitors: list[str],
    *,
    model: str,
    client: Any | None = None,
) -> dict[str, Any]:
    """Search the web for one creator and return a checked dossier.

    Raises
    ------
    WebSearchUnavailable
        When no client is given and the API key or package is missing.
    RuntimeError
        When the search call fails or returns no usable answer.
    """
    client = client or make_client()
    handle = creator["handle"]
    prompt = _DOSSIER_PROMPT.format(
        company=company or "the brand",
        name=creator.get("name") or handle,
        handle=handle,
        competitors=", ".join(competitors) or "none named yet; list the category's main brands",
    )
    try:
        response = client.messages.create(
            model=model,
            max_tokens=_MAX_TOKENS,
            messages=[{"role": "user", "content": prompt}],
            tools=[{"type": WEB_SEARCH_TOOL_TYPE, "name": "web_search", "max_uses": _MAX_SEARCHES}],
        )
    except Exception as error:  # SDK errors share no public base we can rely on
        raise RuntimeError(f"creator research failed: {error}") from error
    blocks = list(_get(response, "content") or [])
    results, order = _collect(blocks)
    text = "".join(_get(b, "text") or "" for b in blocks if _get(b, "type") == "text")
    try:
        raw = extract_json(text)
    except ValueError as error:
        raise RuntimeError("the search did not return a readable answer") from error
    if not isinstance(raw, dict):
        raise RuntimeError("the search did not return a readable answer")
    return check_dossier(raw, results, order, handle, competitors)


_CITE_TAG_RE = re.compile(r"</?cite\b[^>]*>", re.IGNORECASE)


def _decite(value: Any) -> Any:
    """Drop the search tool's <cite index=...> markup from every string."""
    if isinstance(value, str):
        return _CITE_TAG_RE.sub("", value)
    if isinstance(value, list):
        return [_decite(v) for v in value]
    if isinstance(value, dict):
        return {k: _decite(v) for k, v in value.items()}
    return value


def _sentences_within(text: str, limit: int) -> str:
    """Whole sentences up to ``limit`` characters (never a cut-off word)."""
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
    return cut[: end + 1] if end > limit // 3 else cut.rsplit(" ", 1)[0] + "…"


def check_dossier(
    raw: dict[str, Any],
    results: dict[str, dict[str, Any]],
    order: list[str],
    handle: str,
    competitors: list[str],
) -> dict[str, Any]:
    """Keep only what the search results back up; compute what code can compute."""
    raw = _decite(raw)
    found = {_norm_url(url): url for url in order}

    def page_text(url: str) -> str:
        entry = results.get(found.get(_norm_url(url), ""), {})
        return f"{entry.get('title') or ''} {' '.join(entry.get('excerpts') or [])}".lower()

    def sourced(items: Any, keys: tuple[str, ...], limit: int) -> list[dict[str, Any]]:
        out = []
        for item in items if isinstance(items, list) else []:
            if not isinstance(item, dict):
                continue
            url = str(item.get("url") or "")
            if _norm_url(url) not in found:
                continue
            row = {k: str(item.get(k) or "").strip()[:240] or None for k in keys}
            row["url"] = found[_norm_url(url)]
            out.append(row)
            if len(out) >= limit:
                break
        return out

    rivals = list(
        dict.fromkeys(
            [c.strip() for c in competitors if c.strip()]
            + [
                str(c).strip()
                for c in raw.get("category_competitors") or []
                if isinstance(c, str) and c.strip()
            ]
        )
    )[:12]
    rival_keys = {re.sub(r"[^a-z0-9]", "", r.lower()): r for r in rivals}
    competitor_work = []
    for item in sourced(raw.get("competitor_work"), ("brand", "summary", "exclusivity"), 6):
        key = re.sub(r"[^a-z0-9]", "", (item["brand"] or "").lower())
        name = rival_keys.get(key)
        page = re.sub(r"[^a-z0-9 ]", "", page_text(item["url"]))
        if name and key and key in page.replace(" ", ""):
            competitor_work.append({**item, "brand": name})

    confirmed = any(
        re.search(rf"instagram\.com/{re.escape(handle)}/?$", _norm_url(url)) for url in order
    ) or any(f"@{handle}" in " ".join(e.get("excerpts") or []).lower() for e in results.values())

    followers = None
    raw_followers = raw.get("followers")
    if isinstance(raw_followers, dict) and _norm_url(str(raw_followers.get("url") or "")) in found:
        count = parse_count(raw_followers.get("count"))
        if count:
            followers = {"count": count, "url": found[_norm_url(str(raw_followers["url"]))]}

    posts = []
    for item in sourced(raw.get("recent_posts"), ("summary", "date"), ER_POSTS):
        original = next(
            (
                p
                for p in raw.get("recent_posts") or []
                if isinstance(p, dict) and _norm_url(str(p.get("url"))) == _norm_url(item["url"])
            ),
            {},
        )
        posts.append(
            {
                **item,
                "likes": parse_count(original.get("likes")),
                "comments": parse_count(original.get("comments")),
            }
        )

    def described(key: str) -> str | None:
        value = str(raw.get(key) or "").strip()
        return _sentences_within(value, 600) if value and order else None

    return {
        "checked_at": utcnow(),
        "sources_checked": len(order),
        "sources": [{"title": results[u].get("title") or u, "url": u} for u in order[:12]],
        "confirmed_by_search": confirmed,
        "what_they_do": described("what_they_do"),
        "video_format": described("video_format"),
        "audience": described("audience"),
        "followers": followers,
        "recent_posts": posts,
        "location": described("location"),
        "platforms": [
            str(p).split("(")[0].strip()[:24] for p in raw.get("platforms") or [] if str(p).strip()
        ][:4],
        "engagement": engagement_rate(posts, followers["count"] if followers else None),
        "posts_per_week": posts_per_week(posts),
        "campaigns": sourced(raw.get("campaigns"), ("brand", "summary", "date"), 5),
        "competitors_checked": rivals,
        "competitor_work": competitor_work,
        "competitor_status": "worked_with_competitor" if competitor_work else "none_found",
    }
