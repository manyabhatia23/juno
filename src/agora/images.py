"""Find real pictures on the web: openly licensed photos and pages' own images.

Two sources, neither needing an API key and neither calling a model:

- :func:`find_images` searches Openverse (openly licensed images, mostly
  Wikimedia Commons and Flickr) and returns each picture with its creator,
  licence and the page it came from, so it can be credited.
- :func:`page_image` reads a public web page's own share image
  (``og:image``/``twitter:image``), e.g. a product page or an article.

Every result keeps a ``source_url`` so the UI can link back to where the
picture was found. Nothing here invents a picture: an empty list means
nothing was found.
"""

from __future__ import annotations

import html
import re
from typing import Any
from urllib.parse import quote, urljoin

import requests

from agora.brand import USER_AGENT, BrandFetchError, _attrs, _check_public, _get

OPENVERSE = "https://api.openverse.org/v1/images/"
_TIMEOUT = 8
_META_RE = re.compile(r"<meta\b[^>]*>", re.IGNORECASE)
_SHARE_KEYS = ("og:image", "og:image:url", "twitter:image", "twitter:image:src")


def find_images(query: str, n: int = 6, *, commercial: bool = False) -> list[dict[str, Any]]:
    """Openly licensed images matching ``query``, best first.

    ``commercial=True`` keeps only licences that allow commercial use and
    adaptation, such as adding words over the photo (CC0, public domain, CC BY,
    CC BY-SA), for brand posts.

    Returns
    -------
    list of dict
        ``{"url", "thumbnail", "title", "creator", "license", "source_url",
        "provider"}``. Empty when the search fails or finds nothing.
    """
    query = query.strip()
    if not query:
        return []
    try:
        response = requests.get(
            OPENVERSE,
            params={
                "q": query,
                "page_size": max(1, min(n * 2, 20)),
                "mature": "false",
                **({"license": "cc0,pdm,by,by-sa"} if commercial else {}),
            },
            headers={"User-Agent": USER_AGENT},
            timeout=_TIMEOUT,
        )
        response.raise_for_status()
        results = response.json().get("results") or []
    except (requests.RequestException, ValueError):
        return []
    out: list[dict[str, Any]] = []
    for item in results:
        url = item.get("url")
        if not isinstance(url, str) or not url.startswith("https://"):
            continue
        license_name = str(item.get("license") or "").upper()
        version = item.get("license_version")
        out.append(
            {
                "url": url,
                "thumbnail": item.get("thumbnail") or url,
                "title": html.unescape(str(item.get("title") or "")).strip()[:120],
                "creator": str(item.get("creator") or "").strip()[:80] or None,
                "license": f"CC {license_name} {version}".strip() if license_name else None,
                "source_url": item.get("foreign_landing_url") or url,
                "provider": item.get("provider") or item.get("source"),
            }
        )
        if len(out) >= n:
            break
    return out


def share_image(html: str, base_url: str) -> str | None:
    """The page's declared share image, made absolute, or None."""
    for tag in _META_RE.finditer(html):
        attrs = _attrs(tag.group(0))
        key = (attrs.get("property") or attrs.get("name") or "").lower()
        content = attrs.get("content")
        if key in _SHARE_KEYS and content:
            absolute = urljoin(base_url, content.strip())
            if absolute.startswith(("http://", "https://")):
                return absolute
    return None


def page_image(url: str) -> dict[str, Any] | None:
    """The share image of a public page, credited to that page, or None."""
    try:
        _check_public(url)
        page = _get(url)
    except (BrandFetchError, requests.RequestException):
        return None
    image = share_image(page.text[:400_000], page.url)
    if not image:
        return None
    title_match = re.search(r"<title[^>]*>(.*?)</title>", page.text[:200_000], re.S | re.I)
    return {
        "url": image,
        "thumbnail": image,
        "title": (
            html.unescape(re.sub(r"\s+", " ", title_match.group(1))).strip()[:120]
            if title_match
            else ""
        ),
        "creator": None,
        "license": None,
        "source_url": page.url,
        "provider": "web page",
    }


# ------------------------------------------------------------------ Wikidata

WIKIDATA_API = "https://www.wikidata.org/w/api.php"
_COMPANY_WORDS = re.compile(
    r"company|corporation|chain|brand|manufacturer|retailer|business|conglomerate|"
    r"multinational|producer|maker|firm|enterprise|restaurant|airline|bank|label",
    re.IGNORECASE,
)


def commons_file_url(name: str, width: int = 640) -> str:
    """A direct, resized URL for a Wikimedia Commons file name."""
    return (
        "https://commons.wikimedia.org/wiki/Special:FilePath/"
        f"{quote(name.replace(' ', '_'))}?width={width}"
    )


def _wikidata(params: dict[str, Any]) -> dict[str, Any]:
    """One Wikidata API call, retried once: it is slow under load."""
    for attempt in range(2):
        try:
            response = requests.get(
                WIKIDATA_API,
                params={**params, "format": "json"},
                headers={"User-Agent": USER_AGENT},
                timeout=20,
            )
            response.raise_for_status()
            return response.json()
        except requests.RequestException:
            if attempt:
                raise
    return {}


def _claim_values(claims: dict[str, Any], prop: str) -> list[Any]:
    values = []
    for claim in claims.get(prop) or []:
        value = (claim.get("mainsnak") or {}).get("datavalue", {}).get("value")
        if value is not None:
            values.append(value)
    return values


def brand_portfolio(company: str, max_products: int = 8) -> dict[str, Any]:
    """The company's logo, website and product lines from Wikidata, with photos.

    Returns
    -------
    dict
        ``{"wikidata", "description", "logo", "website", "products": [{"name",
        "description", "image", "source_url"}]}``; empty when the company is not
        found. Images are Wikimedia Commons files, credited by ``source_url``.
    """
    try:
        found = (
            _wikidata(
                {
                    "action": "wbsearchentities",
                    "search": company,
                    "language": "en",
                    "type": "item",
                    "limit": 6,
                }
            ).get("search")
            or []
        )
        entity = next((e for e in found if _COMPANY_WORDS.search(e.get("description") or "")), None)
        if entity is None:
            return {}
        qid = entity["id"]
        data = _wikidata(
            {
                "action": "wbgetentities",
                "ids": qid,
                "props": "claims|descriptions",
                "languages": "en",
            }
        )
        claims = data["entities"][qid].get("claims") or {}
        logos = [v for v in _claim_values(claims, "P154") if isinstance(v, str)]
        named = [v for v in logos if "logo" in v.lower()] or logos
        logo = min(named, key=len) if named else None
        websites = [v for v in _claim_values(claims, "P856") if isinstance(v, str)]
        product_ids = [
            v["id"]
            for v in _claim_values(claims, "P1056") + _claim_values(claims, "P1830")
            if isinstance(v, dict) and v.get("id")
        ]
        products: list[dict[str, Any]] = []
        ids = list(dict.fromkeys(product_ids))[:30]
        if ids:
            items = (
                _wikidata(
                    {
                        "action": "wbgetentities",
                        "ids": "|".join(ids),
                        "props": "labels|descriptions|claims",
                        "languages": "en",
                    }
                ).get("entities")
                or {}
            )
            for pid in ids:
                item = items.get(pid) or {}
                name = ((item.get("labels") or {}).get("en") or {}).get("value")
                if not name:
                    continue
                pictures = [
                    v for v in _claim_values(item.get("claims") or {}, "P18") if isinstance(v, str)
                ]
                products.append(
                    {
                        "name": name,
                        "description": ((item.get("descriptions") or {}).get("en") or {}).get(
                            "value"
                        ),
                        "image": commons_file_url(pictures[0]) if pictures else None,
                        "source_url": f"https://www.wikidata.org/wiki/{pid}",
                    }
                )
            # Products with a photo first, keeping Wikidata's order otherwise.
            products.sort(key=lambda p: p["image"] is None)
            products = products[:max_products]
        return {
            "wikidata": f"https://www.wikidata.org/wiki/{qid}",
            "name": entity.get("label"),
            "description": entity.get("description"),
            "logo": commons_file_url(logo, 400) if logo else None,
            "website": websites[0] if websites else None,
            "products": products,
        }
    except (requests.RequestException, ValueError, KeyError):
        return {}


def hunt_brand_images(company: str, evidence_urls: list[str] | None = None) -> dict[str, Any]:
    """Everything visual for a company's deck: portfolio, photos, article images."""
    portfolio = brand_portfolio(company)
    photos = find_images(company, 6)
    if not photos:
        # Openverse sometimes times out; retry once with plain letters.
        photos = find_images(re.sub(r"[^A-Za-z0-9 ]+", "", company), 6)
    articles = []
    for url in (evidence_urls or [])[:6]:
        image = page_image(url)
        if image:
            articles.append(image)
        if len(articles) >= 3:
            break
    return {"portfolio": portfolio, "photos": photos, "articles": articles}
