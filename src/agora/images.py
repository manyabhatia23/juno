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
from urllib.parse import quote, unquote, urljoin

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
        if found.get("logo"):
            logos[name] = found["logo"]
        time.sleep(0.5)  # be gentle with Wikidata
    return logos


def hunt_brand_images(
    company: str, evidence_urls: list[str] | None = None, competitors: list[str] | None = None
) -> dict[str, Any]:
    """Everything visual for a company's deck: portfolio, photos, article images,
    and the competitors' logos for the positioning map."""
    portfolio = brand_portfolio(company, max_products=30)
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
    return {"portfolio": portfolio, "photos": photos, "articles": articles, "logos": logos}


_HEX6_RE = re.compile(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b")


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


def slide_pictures(
    slides: list[dict[str, Any]], company: str, url_of: dict[str, str]
) -> dict[str, dict[str, Any]]:
    """A picture per storyline slide: the share image of the article behind the
    slide's own facts first, then an on-brand photo for the slide's image phrase.
    Slides with nothing fitting get no picture rather than a random one."""
    import time

    out: dict[str, dict[str, Any]] = {}
    used: set[str] = set()
    for slide in slides[:14]:
        picture = None
        for source in slide.get("sources") or []:
            url = url_of.get(source)
            if url:
                found = page_image(url)
                if found and found["url"] not in used:
                    picture = found
                    break
        phrase = str(slide.get("image") or "").strip()
        if picture is None and phrase:
            for candidate in on_brand(find_images(phrase, 12), company):
                if candidate["url"] not in used:
                    picture = candidate
                    break
            time.sleep(0.3)
        if picture:
            used.add(picture["url"])
            out[str(slide.get("id"))] = picture
    return out
