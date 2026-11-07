"""Find real pictures on the web: the brand's own site, licensed photos, pages' images.

Three sources, none needing an API key and none calling a model:

- :func:`official_range` reads the company's own website for its product lines
  and product pictures. Slides use only these for products and the cover.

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

import gzip
import html
import re
from datetime import UTC, datetime
from html.parser import HTMLParser
from typing import Any
from urllib.parse import quote, unquote, urljoin, urlparse

import requests

from agora.brand import USER_AGENT, BrandFetchError, _attrs, _check_public, _get

OPENVERSE = "https://api.openverse.org/v1/images/"
# Wikimedia asks every client to name itself; browser-like agents get throttled.
WIKIMEDIA_AGENT = (
    "JunoResearch/1.0 (marketing research app; https://github.com/manyabhatia23/agora)"
)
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
                "tags": [
                    str(t.get("name"))[:40]
                    for t in item.get("tags") or []
                    if isinstance(t, dict) and t.get("name")
                ][:20],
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
    import time

    for attempt in range(3):
        try:
            response = requests.get(
                WIKIDATA_API,
                params={**params, "format": "json"},
                headers={"User-Agent": WIKIMEDIA_AGENT},
                timeout=20,
            )
            if response.status_code == 429 and attempt < 2:
                # Rate limited: wait as asked (capped), then try again.
                time.sleep(min(10.0, float(response.headers.get("Retry-After") or 3)))
                continue
            response.raise_for_status()
            return response.json()
        except requests.RequestException:
            if attempt == 2:
                raise
    return {}


def _claim_values(claims: dict[str, Any], prop: str) -> list[Any]:
    values = []
    for claim in claims.get(prop) or []:
        value = (claim.get("mainsnak") or {}).get("datavalue", {}).get("value")
        if value is not None:
            values.append(value)
    return values


_PRODUCT_WORDS = re.compile(
    r"\bbrand of\b|\bsold by\b|\bproduct\b|\bmodel\b|\bgeneration of\b|\bline of\b|"
    r"\bsoft drink|\bbeverage\b|\bdrink\b|\bhamburger\b|\bsandwich\b|\bsnack\b|\bcereal\b|"
    r"\bsmartphone\b|\blaptop\b|\bcar\b|\bshoe\b|\bsneaker|\bdevice\b|\bappliance\b|"
    r"\bvacuum\b|\bconsole\b|\bcosmetic|\bfragrance\b|\bperfume\b|\bbeer\b|\bchocolate\b",
    re.IGNORECASE,
)
_FIRM_WORDS = re.compile(
    r"company|corporation|chain|conglomerate|multinational|manufacturer|retailer|firm|enterprise",
    re.IGNORECASE,
)


def _entities(ids: list[str], props: str = "labels|descriptions|claims") -> dict[str, Any]:
    if not ids:
        return {}
    return (
        _wikidata(
            {"action": "wbgetentities", "ids": "|".join(ids), "props": props, "languages": "en"}
        ).get("entities")
        or {}
    )


def _label(item: dict[str, Any]) -> str | None:
    return ((item.get("labels") or {}).get("en") or {}).get("value")


def _picture(item: dict[str, Any]) -> str | None:
    pictures = [v for v in _claim_values(item.get("claims") or {}, "P18") if isinstance(v, str)]
    return commons_file_url(pictures[0]) if pictures else None


def _ids(claims: dict[str, Any], *props: str) -> list[str]:
    out = []
    for prop in props:
        out += [v["id"] for v in _claim_values(claims, prop) if isinstance(v, dict) and v.get("id")]
    return list(dict.fromkeys(out))


_NOT_PRODUCT_RE = re.compile(
    r"restaurant|location|building|facility|character|mascot|chain|university|"
    r"company|subsidiary|commercial|campaign|advertis|store|branch|museum|song|film",
    re.IGNORECASE,
)


def product_catalog(qid: str, limit: int = 40) -> list[dict[str, Any]]:
    """Everything Wikidata lists as made, branded or owned by the company.

    One SPARQL query (manufacturer, brand or owner = the company). Places,
    mascots, subsidiaries and unnamed items are left out; items with a photo
    come first.
    """
    import time

    query = (
        "SELECT ?item ?itemLabel ?itemDescription ?image WHERE { "
        f"?item wdt:P176|wdt:P1716|wdt:P127 wd:{qid} . "
        "OPTIONAL { ?item wdt:P18 ?image } "
        'SERVICE wikibase:label { bd:serviceParam wikibase:language "en". } } LIMIT 150'
    )
    for attempt in range(2):
        try:
            response = requests.get(
                "https://query.wikidata.org/sparql",
                params={"query": query, "format": "json"},
                headers={"User-Agent": WIKIMEDIA_AGENT},
                timeout=30,
            )
            if response.status_code == 429 and not attempt:
                time.sleep(5)
                continue
            response.raise_for_status()
            rows = response.json()["results"]["bindings"]
            break
        except (requests.RequestException, ValueError, KeyError):
            if attempt:
                return []
    else:
        return []
    seen: dict[str, dict[str, Any]] = {}
    for row in rows:
        name = row.get("itemLabel", {}).get("value", "")
        description = row.get("itemDescription", {}).get("value", "")
        if not name or re.fullmatch(r"Q\d+", name) or _NOT_PRODUCT_RE.search(description):
            continue
        image = row.get("image", {}).get("value")
        key = _squash(name)
        if key in seen and (seen[key]["image"] or not image):
            continue
        seen[key] = {
            "name": name,
            "description": description or None,
            "image": commons_file_url(unquote(image.rsplit("/", 1)[-1]), 400) if image else None,
            "source_url": row["item"]["value"].replace("http://", "https://"),
        }
    items = sorted(seen.values(), key=lambda p: p["image"] is None)
    return items[:limit]


def brand_portfolio(company: str, max_products: int = 8) -> dict[str, Any]:
    """What Wikidata knows about the company or product being researched.

    The name can be a company ("McDonald's") or one of its products ("Big
    Mac", "Diet Coke"). For a product, its own photo leads and the maker's
    logo, website and other products fill in the rest.

    Returns
    -------
    dict
        ``{"wikidata", "name", "kind" ("company"|"product"), "description",
        "image", "maker", "logo", "logo_files", "website", "products": [{"name",
        "description", "image", "source_url"}]}``; empty when nothing is found.
        Images are Wikimedia Commons files, credited by ``source_url``.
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
        entity, kind = None, "company"
        for candidate in found:
            text = candidate.get("description") or ""
            if _PRODUCT_WORDS.search(text) and not _FIRM_WORDS.search(text):
                entity, kind = candidate, "product"
                break
            if _COMPANY_WORDS.search(text):
                entity, kind = candidate, "company"
                break
        if entity is None:
            return {}
        qid = entity["id"]
        subject = _entities([qid]).get(qid) or {}
        claims = subject.get("claims") or {}
        maker_name = None
        firm_claims = claims
        if kind == "product":
            makers = _ids(claims, "P176", "P127", "P1716")
            if makers:
                maker = _entities(makers[:1]).get(makers[0]) or {}
                maker_name = _label(maker)
                firm_claims = maker.get("claims") or {}
        logos = [v for v in _claim_values(claims, "P154") if isinstance(v, str)]
        logos += [v for v in _claim_values(firm_claims, "P154") if isinstance(v, str)]
        logos = list(dict.fromkeys(logos))
        named = [v for v in logos if "logo" in v.lower()] or logos
        logo = min(named, key=len) if named else None
        websites = [v for v in _claim_values(claims, "P856") if isinstance(v, str)]
        websites += [v for v in _claim_values(firm_claims, "P856") if isinstance(v, str)]
        ids = [i for i in _ids(firm_claims, "P1056", "P1830") if i != qid][:30]
        items = _entities(ids)
        products: list[dict[str, Any]] = []
        if kind == "product":
            products.append(
                {
                    "name": entity.get("label") or company,
                    "description": entity.get("description"),
                    "image": _picture(subject),
                    "source_url": f"https://www.wikidata.org/wiki/{qid}",
                }
            )
        for pid in ids:
            item = items.get(pid) or {}
            name = _label(item)
            if not name:
                continue
            products.append(
                {
                    "name": name,
                    "description": ((item.get("descriptions") or {}).get("en") or {}).get("value"),
                    "image": _picture(item),
                    "source_url": f"https://www.wikidata.org/wiki/{pid}",
                }
            )
        # The whole range Wikidata knows, beyond the few listed on the entity.
        firm_qid = qid
        if kind == "product":
            makers_ = _ids(claims, "P176", "P127", "P1716")
            firm_qid = makers_[0] if makers_ else ""
        if firm_qid and max_products > 8:
            catalog = product_catalog(firm_qid)
            if len(catalog) >= 6:
                # A real catalogue makes generic entries ("fries", "soft drink") noise.
                firm = _squash(maker_name or entity.get("label") or company)[:6]
                products = [
                    p
                    for i, p in enumerate(products)
                    if (kind == "product" and i == 0)
                    or firm in _squash(f"{p['name']} {p.get('description') or ''}")
                ]
            names = {_squash(p["name"]) for p in products}
            products += [p for p in catalog if _squash(p["name"]) not in names]
        # The subject first, then products with a photo, keeping Wikidata's order.
        head, rest = (
            products[:1] if kind == "product" else [],
            products[1:] if kind == "product" else products,
        )
        rest.sort(key=lambda p: p["image"] is None)
        products = (head + rest)[:max_products]
        # A company's flagship: the product that carries its name (the Coca-Cola drink).
        flagship = next(
            (
                p["image"]
                for p in products
                if p["image"] and _squash(p["name"]) in _squash(entity.get("label") or company)
            ),
            None,
        )
        return {
            "wikidata": f"https://www.wikidata.org/wiki/{qid}",
            "name": entity.get("label"),
            "kind": kind,
            "description": entity.get("description"),
            "image": _picture(subject) if kind == "product" else flagship,
            "maker": maker_name,
            "logo": commons_file_url(logo, 400) if logo else None,
            "logo_files": logos[:4],
            "website": websites[0] if websites else None,
            "products": products,
        }
    except (requests.RequestException, ValueError, KeyError):
        return {}


def _squash(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def on_brand(photos: list[dict[str, Any]], name: str) -> list[dict[str, Any]]:
    """Only photos whose title names the brand, best match first."""
    key = _squash(name)
    return [p for p in photos if key and key in _squash(p.get("title") or "")]


def competitor_logos(names: list[str]) -> dict[str, str]:
    """Each competitor's logo from Wikidata, for a positioning map drawn with
    logos as its points. Names without a logo are left out."""
    import time

    logos: dict[str, str] = {}
    for name in names[:8]:
        found = brand_portfolio(name, max_products=0)
        logo = found.get("logo")
        # A parent company's logo (Laneige's owner) isn't this brand's.
        if not logo or _squash(name) not in _squash(unquote(logo)):
            logo = site_logo(name) or logo
        if logo:
            logos[name] = logo
        time.sleep(0.5)  # be gentle with Wikidata
    return logos


def wordmark_in_page(page: str, name: str, base_url: str) -> str | None:
    """The brand's real logo file named on its own page ("rhode-footer-logo.png").

    Better than a favicon: it's the actual wordmark. Product shots and payment
    badges with "logo" in their names are skipped.
    """
    key = _squash(name)
    found = re.findall(r"""[^"'\s,]*logo[^"'\s,]*\.(?:png|svg|webp)(?:\?[^"'\s,]*)?""", page, re.I)
    usable = [
        url
        for url in dict.fromkeys(found)
        if key in _squash(url.rsplit("/", 1)[-1])
        and not re.search(r"product|card|afterpay|klarna|payment|favicon|\bicon\b", url, re.I)
    ]
    if not usable:
        return None
    sized = next((u for u in usable if "_320x" in u), usable[0])
    return urljoin(base_url, sized)


def site_logo(name: str) -> str | None:
    """A newer brand's icon from its own website, when Wikidata doesn't know it.

    The site is guessed from the name and kept only if its page names the brand.
    """
    key = _squash(name)
    if not key:
        return None
    site = f"https://www.{key}.com/"
    try:
        _check_public(site)
        page = _get(site)
        if key not in _squash(page.text[:60_000]):
            return None
    except (BrandFetchError, requests.RequestException):
        return None
    best: tuple[int, str] | None = None
    for tag in re.finditer(r"<link\b[^>]*>", page.text[:200_000], re.I):
        attrs = _attrs(tag.group(0))
        if "icon" not in (attrs.get("rel") or "").lower() or not attrs.get("href"):
            continue
        size = max((int(n) for n in re.findall(r"\d+", attrs.get("sizes") or "")), default=32)
        size += 500 if "apple" in (attrs.get("rel") or "") else 0
        if best is None or size > best[0]:
            best = (size, urljoin(page.url, attrs["href"]))
    return best[1] if best else f"https://www.google.com/s2/favicons?domain={key}.com&sz=128"


# ------------------------------------------------------------------ the brand's own site

# Bumped when the reader improves, so older projects read their site again.
OFFICIAL_VERSION = 4
# Sites that refuse scripts are read from the Wayback Machine's public copy.
WAYBACK = "https://web.archive.org/web/{stamp}id_/{url}"
_RANGE_LINK_RE = re.compile(
    r"menu|products?|shop|collections?|range|catalog|our-brands|brands", re.I
)
_NOT_A_PRODUCT_RE = re.compile(
    r"icon|logo|sprite|favicon|badge|flag|arrow|social|facebook|instagram|twitter|youtube|tiktok|"
    r"spotify|tumblr|payment|app_store|googleplay|pixel|placeholder|avatar|feature-?callout",
    re.I,
)
_NOT_A_LINE_RE = re.compile(
    r"welcome|featured|favou?rites|popular|best.?sell|about|services|community|contact|download|"
    r"leaving|follow|newsletter|sign up|explore|deals?\b|offers?\b|careers|help|legal|"
    r"meals?\b|value|combo|bundle|sauces?|condiment|what.?s new|new arrivals|"
    r"account|login|early access|your bag|your cart|wishlist",
    re.I,
)
# Headings that introduce categories rather than name one ("Shop products by type").
_GROUP_HEADING_RE = re.compile(r"\b(shop|browse|by type|by need|categories|products)\b", re.I)
# Pictures on a page that are links to company stories or settings, not products.
_NOT_A_NAME_RE = re.compile(
    r"privacy|cookie|choices|sign (in|up)|log ?in|careers?|investors?|sustainab|our story|about|"
    r"what makes|hello|read more|learn more|see all|shop all|view all|news|stories|press|"
    r"^(drag|home|menu|our menu)$",
    re.I,
)
_FEATURED_RE = re.compile(r"featured|favou?rites|popular|best.?sell", re.I)
_MARKS_RE = re.compile(r"[®™©℠]")
# Nutrition badges sit inside product tiles and aren't the product.
_BADGE_RE = re.compile(r"\b(protein|calories?|cals?|kcal)\b|\b\d+\s*g\b", re.I)


class _Tiles(HTMLParser):
    """Linked pictures on a page, each with its name and the heading above it."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tiles: list[dict[str, str]] = []
        self.links: list[str] = []
        self.section = ""
        self._heading: list[str] | None = None
        self._tile: dict[str, Any] | None = None
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        found = {k: v or "" for k, v in attrs}
        if tag in ("script", "style", "noscript"):
            self._skip += 1
        elif tag in ("h1", "h2", "h3"):
            self._heading = []
        elif tag == "a":
            if found.get("href"):
                self.links.append(found["href"])
            self._tile = {"href": found.get("href", ""), "text": [], "image": "", "alt": ""}
        elif (
            tag == "img"
            and self._tile is not None
            and not self._tile["image"]
            and not _BADGE_RE.search(found.get("alt", ""))
        ):
            self._tile["image"] = found.get("src") or found.get("data-src") or ""
            self._tile["alt"] = found.get("alt", "")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style", "noscript"):
            self._skip = max(0, self._skip - 1)
        elif tag in ("h1", "h2", "h3") and self._heading is not None:
            self.section = " ".join("".join(self._heading).split())
            self._heading = None
        elif tag == "a" and self._tile is not None:
            tile, self._tile = self._tile, None
            if tile["image"]:
                text = " ".join(" ".join(tile["text"]).split())
                self.tiles.append(
                    {
                        "section": self.section,
                        "name": tile["alt"].strip() or text,
                        "image": tile["image"],
                        "href": tile["href"],
                    }
                )

    def handle_data(self, data: str) -> None:
        if self._skip:
            return
        if self._heading is not None:
            self._heading.append(data)
        if self._tile is not None:
            self._tile["text"].append(data)


def _read_site_page(url: str) -> tuple[str, str] | None:
    """A page's HTML and how it was read: the live site, else its public archive copy."""
    try:
        _check_public(url)
    except BrandFetchError:
        return None
    try:
        # Decoded here: servers that omit a charset would otherwise garble ® into Â®.
        return _get(url).content.decode("utf-8", "replace"), "site"
    except (BrandFetchError, requests.RequestException):
        pass
    stamp = datetime.now(UTC).strftime("%Y%m%d")
    try:
        page = requests.get(
            WAYBACK.format(stamp=stamp, url=url),
            headers={"User-Agent": WIKIMEDIA_AGENT},
            timeout=45,
        )
        page.raise_for_status()
    except requests.RequestException:
        return None
    body = page.content
    if body[:2] == b"\x1f\x8b":
        body = gzip.decompress(body)
    return body.decode(page.encoding or "utf-8", "replace"), "archive"


def site_range(html_text: str, page_url: str) -> list[dict[str, Any]]:
    """The product lines a page shows: headings with their named product pictures."""
    parser = _Tiles()
    parser.feed(html_text)
    lines: dict[str, dict[str, dict[str, str]]] = {}
    for tile in parser.tiles:
        name = _MARKS_RE.sub("", html.unescape(tile["name"]))
        name = re.sub(r"^limited time\s+", "", name.strip(), flags=re.I)
        image = urljoin(page_url, tile["image"])
        if not 2 < len(name) <= 60 or not image.startswith("https://"):
            continue
        if _NOT_A_NAME_RE.search(name):
            continue
        if _NOT_A_PRODUCT_RE.search(image) or re.search(r"\.(svg|gif)(\?|$)", image, re.I):
            continue
        section = _MARKS_RE.sub("", html.unescape(tile["section"])).strip() or "Products"
        lines.setdefault(section, {}).setdefault(
            name, {"name": name, "image": image, "source_url": urljoin(page_url, tile["href"])}
        )
    # Tiles under no heading are navigation when real headed lines exist.
    if len(lines) > 1:
        lines.pop("Products", None)
    return [{"name": name, "items": list(items.values())} for name, items in lines.items()]


_COUNTRY_CODES = {
    "united states": "us",
    "usa": "us",
    "us": "us",
    "america": "us",
    "united kingdom": "gb",
    "uk": "gb",
    "canada": "ca",
    "india": "in",
    "australia": "au",
    "ireland": "ie",
    "singapore": "sg",
}


def _in_market(link: str, market: str | None) -> str:
    """A site's English-locale link moved to the project's market (default the US)."""
    code = _COUNTRY_CODES.get((market or "united states").strip().lower())
    if not code:
        return link
    return re.sub(r"/[a-z]{2}/en[-_][a-z]{2}\b", f"/{code}/en-{code}", link, count=1, flags=re.I)


_NOT_FOR_SALE_RE = re.compile(r"merch|gift ?card|sample|shipping|insurance|phone case", re.I)


def store_feed_range(website: str) -> dict[str, Any]:
    """Product lines from a shop's own public product feed, or ``{}``.

    Shopify stores (most direct-to-consumer brands) publish this feed: real
    categories, product names and the shop's own pictures.
    """
    feed = urljoin(website if website.endswith("/") else f"{website}/", "products.json?limit=250")
    try:
        _check_public(feed)
        products = requests.get(feed, headers={"User-Agent": WIKIMEDIA_AGENT}, timeout=15).json()
        products = products["products"]
    except (BrandFetchError, requests.RequestException, ValueError, KeyError, TypeError):
        return {}
    lines: dict[str, list[dict[str, str]]] = {}
    for product in products:
        kind = str(product.get("product_type") or "").strip()
        images = product.get("images") or []
        if not kind or not images or _NOT_FOR_SALE_RE.search(kind):
            continue
        lines.setdefault(kind, []).append(
            {
                "name": _MARKS_RE.sub("", str(product.get("title") or "")).strip(),
                "image": images[0].get("src", ""),
                "source_url": urljoin(website, f"/products/{product.get('handle', '')}"),
            }
        )
    every = [item for items in lines.values() for item in items]
    if len(every) < 4:
        return {}
    biggest = sorted(lines.items(), key=lambda line: -len(line[1]))
    return {
        "version": OFFICIAL_VERSION,
        "website": website,
        "page": website,
        "read_from": "store",
        "lines": [{"name": name, "items": items} for name, items in biggest][:8],
        "items": every[:300],
        "hero": biggest[0][1][0],
    }


def product_palette(items: list[dict[str, Any]], samples: int = 40) -> list[str]:
    """The colours of what a brand actually sells, most common first.

    For brands whose website is all neutrals: their products carry the look
    (Rhode's nudes and roses, not its grey page text).
    """
    import colorsys
    import io
    from collections import Counter, defaultdict

    from PIL import Image

    groups: dict[int, list[tuple[int, int, int]]] = defaultdict(list)
    products_with: Counter[int] = Counter()
    step = max(1, len(items) // samples)
    for item in items[::step][:samples]:
        try:
            raw = requests.get(item["image"], timeout=10).content
            pixels = Image.open(io.BytesIO(raw)).convert("RGB").resize((40, 40)).tobytes()
        except (requests.RequestException, OSError, KeyError, ValueError):
            continue
        here: Counter[int] = Counter()
        for i in range(0, len(pixels), 3):
            pixel = (pixels[i], pixels[i + 1], pixels[i + 2])
            hue, light, sat = colorsys.rgb_to_hls(*(c / 255 for c in pixel))
            if sat > 0.2 and 0.2 < light < 0.8:
                bin_ = int(hue * 18)
                here[bin_] += 1
                groups[bin_].append(pixel)
        # Counted by how many products wear it, so one odd product can't set the look.
        products_with.update(k for k, n in here.items() if n >= 48)
    return [
        "#{:02x}{:02x}{:02x}".format(
            *(sum(p[i] for p in groups[k]) // len(groups[k]) for i in range(3))
        )
        for k, _ in products_with.most_common(3)
    ]


def official_range(
    website: str | None, known: list[str] | None = None, market: str | None = None
) -> dict[str, Any]:
    """Product lines and pictures from the company's own website, or ``{}``.

    Only pictures published on the brand's own pages are used. ``known`` names
    its best-known products, which helps pick the picture for the cover;
    ``market`` picks the site's matching country pages where it has them.
    """
    if not website:
        return {}
    feed = store_feed_range(website)
    if feed:
        return feed
    home = _read_site_page(website)
    if home is None:
        return {}
    pages: list[tuple[str, str, str]] = [(website, *home)]
    parser = _Tiles()
    parser.feed(home[0])
    host = urlparse(website).netloc.removeprefix("www.")
    links = {_in_market(urljoin(website, href).split("#")[0], market) for href in parser.links}
    # Top-level range pages only: /menu or /en/full-menu, not one product's page.
    # "Full" and "all" pages come first, then the shortest paths.
    candidates = sorted(
        (
            link
            for link in links
            if host in urlparse(link).netloc
            and _RANGE_LINK_RE.search(urlparse(link).path)
            and urlparse(link).path.count("/") <= 4
        ),
        key=lambda link: (not re.search(r"full|all", urlparse(link).path), len(link), link),
    )
    for link in candidates[:2]:
        read = _read_site_page(link)
        if read:
            pages.append((link, *read))
    ranked = sorted(
        ((site_range(text, url), url, how) for url, text, how in pages),
        key=lambda found: -sum(len(line["items"]) for line in found[0]),
    )
    lines, page, how = ranked[0]
    if not lines:
        return {}
    wanted = {_squash(name) for name in known or []}
    featured = [i for line in lines if _FEATURED_RE.search(line["name"]) for i in line["items"]]
    every = [i for line in lines for i in line["items"]]
    hero = next((i for i in featured + every if _squash(i["name"]) in wanted), None)
    hero = hero or (featured or every)[0]
    # Too few tiles means this page isn't a range (an about page, or one drawn by
    # script). The cover then falls back to the logo rather than a guess.
    if len(every) < 4:
        return {}
    # "Featured" and meal bundles repeat items; the real lines are the rest.
    product_lines: list[dict[str, Any]] = []
    for line in lines:
        if _GROUP_HEADING_RE.search(line["name"]):
            product_lines += [{"name": i["name"], "items": [i]} for i in line["items"]]
        # A heading that just repeats its one tile is a product card, not a line.
        elif not _NOT_A_LINE_RE.search(line["name"]) and not (
            len(line["items"]) == 1 and _squash(line["items"][0]["name"]) == _squash(line["name"])
        ):
            product_lines.append(line)
    # One heading over many tiles: the tiles are the categories themselves.
    if len(product_lines) <= 1:
        product_lines = [{"name": i["name"], "items": [i]} for i in every]
    # The same category under two spellings shows once.
    unique = {_squash(line["name"]): line for line in reversed(product_lines)}
    product_lines = list(unique.values())[::-1]
    return {
        "version": OFFICIAL_VERSION,
        "website": website,
        "page": page,
        "read_from": how,
        "lines": (product_lines or lines)[:8],
        "items": every[:60],
        "hero": hero,
    }


def hunt_brand_images(
    company: str,
    evidence_urls: list[str] | None = None,
    competitors: list[str] | None = None,
    market: str | None = None,
    website: str | None = None,
) -> dict[str, Any]:
    """Everything visual for a company's deck: its own site's range, portfolio,
    photos, article images, and competitors' logos for the positioning map."""
    portfolio = brand_portfolio(company, max_products=30)
    official: dict[str, Any] = {}
    known = [p["name"] for p in portfolio.get("products") or []]
    for site in dict.fromkeys(s for s in (portfolio.get("website"), website) if s):
        official = official_range(site, known, market)
        if official:
            break
    photos = find_images(company, 12)
    if not photos:
        # Openverse sometimes times out; retry once with plain letters.
        photos = find_images(re.sub(r"[^A-Za-z0-9 ]+", "", company), 12)
    # Only pictures that are about the brand (no "can-shaped camera" lookalikes
    # from a loose keyword match): the title must name it.
    photos = on_brand(photos, company)[:6]
    articles = []
    for url in (evidence_urls or [])[:6]:
        image = page_image(url)
        if image:
            articles.append(image)
        if len(articles) >= 3:
            break
    others = [c for c in competitors or [] if _squash(c) != _squash(company)]
    logos = competitor_logos(others) if others else {}
    if portfolio.get("logo"):
        logos[company] = portfolio["logo"]
    return {
        "official": official,
        "portfolio": portfolio,
        "photos": photos,
        "articles": articles,
        "logos": logos,
    }


_HEX6_RE = re.compile(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b")


def logo_ink(files: list[str]) -> str | None:
    """The dark colour of a one-colour logo (Dyson, Nike), for brands with no hue."""
    for name in sorted(files, key=lambda f: ("logo" not in f.lower(), len(f)))[:2]:
        if not name.lower().endswith(".svg"):
            continue
        try:
            response = requests.get(
                commons_file_url(name).split("?")[0],
                headers={"User-Agent": WIKIMEDIA_AGENT},
                timeout=20,
            )
            response.raise_for_status()
        except requests.RequestException:
            continue
        for match in _HEX6_RE.finditer(response.text[:300_000]):
            value = match.group(0)
            if len(value) == 7 and sum(int(value[i:i + 2], 16) for i in (1, 3, 5)) < 200:
                return value.lower()
        if "<path" in response.text:
            return "#1a1a1a"
    return None


def logo_colours(files: list[str]) -> list[str]:
    """Brand colours drawn in the company's own logo files on Commons, most used first.

    Logos are SVG, so their fills are read straight from the file: McDonald's
    gives its red and its yellow, which a favicon alone (yellow arches) misses.
    """
    from collections import Counter

    from agora.brand import _hex, _is_brand_colour, _parse_color

    counts: Counter[str] = Counter()
    # The plain "<Company> logo.svg" first: variants (regional, green) come later.
    ordered = sorted(files, key=lambda f: ("logo" not in f.lower(), len(f)))
    for weight, name in zip((3, 2, 1), ordered[:3], strict=False):
        if not name.lower().endswith(".svg"):
            continue
        try:
            response = requests.get(
                commons_file_url(name).split("?")[0],
                headers={"User-Agent": WIKIMEDIA_AGENT},
                timeout=20,
            )
            response.raise_for_status()
        except requests.RequestException:
            continue
        for match in _HEX6_RE.finditer(response.text[:300_000]):
            rgb = _parse_color(match.group(0))
            if rgb and _is_brand_colour(rgb):
                counts[_hex(*rgb)] += weight
    return [colour for colour, _ in counts.most_common()]
