"""Read a company's look from its own website: accent colour, fonts, logo.

:func:`fetch_brand` downloads the home page (and a few of its stylesheets),
then picks, in code:

- an accent colour: the page's ``theme-color`` when it is a real colour, else
  the most-used saturated colour in its CSS;
- fonts: the first non-generic families in ``font-family`` declarations, and
  any Google Fonts families the page loads (those can be loaded by the UI);
- a logo/icon and the site name from ``<link rel=icon>`` / Open Graph tags.

Only public pages are fetched, over http(s), with short timeouts; hosts that
resolve to private or loopback addresses are refused. Nothing is sent to a
model. A site that blocks the request simply yields no brand.
"""

from __future__ import annotations

import colorsys
import ipaddress
import re
import socket
from collections import Counter
from typing import Any
from urllib.parse import parse_qs, urljoin, urlparse

import requests

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
)
_TIMEOUT = 8
_MAX_BYTES = 1_500_000
_MAX_STYLESHEETS = 4

_HEX_RE = re.compile(r"#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b")
_RGB_RE = re.compile(r"rgba?\(\s*(\d{1,3})[\s,]+(\d{1,3})[\s,]+(\d{1,3})")
_FONT_RE = re.compile(r"font-family\s*:\s*([^;}{]+)", re.IGNORECASE)
_FACE_RE = re.compile(r"@font-face\s*{[^}]*font-family\s*:\s*([^;}]+)", re.IGNORECASE)
_TAG_RE = re.compile(r"<(meta|link)\b[^>]*>", re.IGNORECASE)
_ATTR_RE = re.compile(r'([a-zA-Z:-]+)\s*=\s*("([^"]*)"|\'([^\']*)\')')
_STYLE_RE = re.compile(r"<style\b[^>]*>(.*?)</style>", re.IGNORECASE | re.DOTALL)
_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)

_GENERIC_FONTS = {
    "serif",
    "sans-serif",
    "monospace",
    "cursive",
    "fantasy",
    "system-ui",
    "inherit",
    "initial",
    "unset",
    "-apple-system",
    "blinkmacsystemfont",
    "segoe ui",
    "roboto",
    "helvetica",
    "helvetica neue",
    "arial",
    "ui-sans-serif",
    "ui-serif",
    "ui-monospace",
    "apple color emoji",
    "segoe ui emoji",
    "segoe ui symbol",
    "noto color emoji",
    "var",
    "times new roman",
    "georgia",
    "courier new",
    "emoji",
    "math",
    "fangsong",
    "liberation sans",
    "noto sans",
    "ubuntu",
    "cantarell",
    "oxygen",
    "fira sans",
    "droid sans",
    "verdana",
    "tahoma",
    "sf pro text",
    "sf pro display",
    "menlo",
    "monaco",
    "consolas",
    "icons",
    "fontawesome",
    "font awesome",
    "material icons",
}


class BrandFetchError(RuntimeError):
    """Raised when a website cannot be fetched or is not allowed."""


def _check_public(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise BrandFetchError(f"not a web address: {url}")
    try:
        infos = socket.getaddrinfo(parsed.hostname, None)
    except socket.gaierror as error:
        raise BrandFetchError(f"could not find {parsed.hostname}") from error
    for info in infos:
        address = ipaddress.ip_address(info[4][0])
        if address.is_private or address.is_loopback or address.is_link_local:
            raise BrandFetchError(f"{parsed.hostname} is not a public website")


def _get(url: str) -> requests.Response:
    _check_public(url)
    response = requests.get(
        url, headers={"User-Agent": USER_AGENT}, timeout=_TIMEOUT, allow_redirects=True
    )
    _check_public(response.url)
    if response.status_code >= 400:
        raise BrandFetchError(f"{url} answered {response.status_code}")
    return response


def _attrs(tag: str) -> dict[str, str]:
    return {m.group(1).lower(): (m.group(3) or m.group(4) or "") for m in _ATTR_RE.finditer(tag)}


def _hex(r: int, g: int, b: int) -> str:
    return f"#{r:02x}{g:02x}{b:02x}"


def _parse_color(value: str) -> tuple[int, int, int] | None:
    value = value.strip()
    match = _HEX_RE.fullmatch(value) or _HEX_RE.match(value)
    if match:
        digits = match.group(1)
        if len(digits) == 3:
            digits = "".join(c * 2 for c in digits)
        return tuple(int(digits[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]
    match = _RGB_RE.match(value)
    if match:
        rgb = tuple(min(255, int(part)) for part in match.groups())
        return rgb  # type: ignore[return-value]
    return None


def _is_brand_colour(rgb: tuple[int, int, int]) -> bool:
    """A colour that reads as a choice: saturated, neither near-white nor near-black."""
    h, lightness, saturation = colorsys.rgb_to_hls(*(c / 255 for c in rgb))
    return saturation >= 0.3 and 0.18 <= lightness <= 0.75


def neutral_accent(page: str) -> str | None:
    """A site's own quiet colour when its look is mostly neutral (Rhode's taupe).

    Returns None when the page really uses bright colours. A stray stock colour
    in the markup (say a theme default) is far outweighed by what the page wears.
    """
    bright: Counter[str] = Counter()
    quiet: Counter[str] = Counter()
    for match in _HEX_RE.finditer(page):
        rgb = _parse_color(match.group(0))
        if rgb is None:
            continue
        _, lightness, saturation = colorsys.rgb_to_hls(*(c / 255 for c in rgb))
        if _is_brand_colour(rgb):
            bright[_hex(*rgb)] += 1
        elif 0.15 <= lightness <= 0.6:
            quiet[_hex(*rgb)] += 1
    # Shop platforms scatter many small colours; only a dominant one is the brand's.
    if not quiet or max(bright.values(), default=0) * 4 >= max(quiet.values()):
        return None
    # Tinted greys read as a choice; a plain grey is only the fallback.
    tinted = [c for c in quiet if max(_parse_color(c) or (0,)) != min(_parse_color(c) or (0,))]
    return max(tinted or quiet, key=lambda c: quiet[c])


def _colours(css: str) -> Counter[str]:
    found: Counter[str] = Counter()
    for match in _HEX_RE.finditer(css):
        rgb = _parse_color(match.group(0))
        if rgb and _is_brand_colour(rgb):
            found[_hex(*rgb)] += 1
    for match in _RGB_RE.finditer(css):
        rgb = tuple(min(255, int(part)) for part in match.groups())
        if _is_brand_colour(rgb):  # type: ignore[arg-type]
            found[_hex(*rgb)] += 1  # type: ignore[arg-type]
    return found


def _fonts(css: str) -> list[str]:
    counts: Counter[str] = Counter()
    for match in [*_FACE_RE.finditer(css), *_FONT_RE.finditer(css)]:
        for family in match.group(1).split(","):
            name = family.replace("!important", "").strip().strip("'\"").strip()
            lowered = name.lower()
            if not name or lowered in _GENERIC_FONTS or name.startswith("var("):
                continue
            if any(word in lowered for word in ("icon", "icomoon", "awesome", "glyph", "symbol")):
                continue
            if len(name) > 40 or "{" in name:
                continue
            counts[name] += 1
    return [name for name, _ in counts.most_common(3)]


def _google_families(href: str) -> list[str]:
    parsed = urlparse(href)
    if "fonts.googleapis.com" not in parsed.netloc:
        return []
    families = parse_qs(parsed.query).get("family", [])
    names: list[str] = []
    for value in families:
        for part in value.split("|"):
            name = part.split(":")[0].replace("+", " ").strip()
            if name:
                names.append(name)
    return names


# Licensed brand typefaces cannot be loaded from someone else's site, so each is
# paired with the closest free Google font by name.
_LOOKALIKES: tuple[tuple[str, str], ...] = (
    ("futura", "Jost"),
    ("gill", "Lato"),
    ("avenir", "Nunito Sans"),
    ("gotham", "Montserrat"),
    ("proxima", "Montserrat"),
    ("circular", "DM Sans"),
    ("apercu", "DM Sans"),
    ("graphik", "Inter"),
    ("helvetica", "Inter"),
    ("neue haas", "Inter"),
    ("sf pro", "Inter"),
    ("din", "Barlow"),
    ("brandon", "Josefin Sans"),
    ("gt america", "Inter"),
    ("garamond", "EB Garamond"),
    ("caslon", "Libre Caslon Text"),
    ("didot", "Bodoni Moda"),
    ("bodoni", "Bodoni Moda"),
    ("baskerville", "Libre Baskerville"),
    ("tiempos", "Source Serif 4"),
    ("canela", "Cormorant Garamond"),
    ("freight", "Source Serif 4"),
    ("serif", "Source Serif 4"),
)


def lookalike(fonts: list[str], google: list[str]) -> str | None:
    """A free Google font to stand in for the brand's own typeface."""
    if google:
        return google[0]
    for font in fonts:
        lowered = font.lower()
        for key, match in _LOOKALIKES:
            if key in lowered:
                return match
    return "Inter" if fonts else None


def readable_on_white(hex_colour: str) -> str:
    """Darken a colour until text in it reaches 4.5:1 contrast on white."""
    rgb = _parse_color(hex_colour)
    if rgb is None:
        return hex_colour

    def luminance(c: tuple[float, float, float]) -> float:
        def channel(v: float) -> float:
            return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

        r, g, b = (channel(v) for v in c)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    h, lightness, s = colorsys.rgb_to_hls(*(v / 255 for v in rgb))
    for _ in range(40):
        r, g, b = colorsys.hls_to_rgb(h, lightness, s)
        if 1.05 / (luminance((r, g, b)) + 0.05) >= 4.5:
            return _hex(round(r * 255), round(g * 255), round(b * 255))
        lightness = max(0.0, lightness - 0.03)
    return "#1f1f1f"


def extract_brand(html: str, base_url: str, stylesheets: list[str]) -> dict[str, Any]:
    """Pick the accent colour, fonts, logo and name from a page and its CSS."""
    theme_colour = None
    icon = None
    og_image = None
    site_name = None
    google: list[str] = []
    for tag in _TAG_RE.finditer(html):
        attrs = _attrs(tag.group(0))
        name = (attrs.get("name") or attrs.get("property") or "").lower()
        rel = attrs.get("rel", "").lower()
        if name == "theme-color" and attrs.get("content"):
            rgb = _parse_color(attrs["content"])
            if rgb and _is_brand_colour(rgb):
                theme_colour = _hex(*rgb)
        elif name == "og:site_name":
            site_name = attrs.get("content") or site_name
        elif name == "og:image":
            og_image = attrs.get("content") or og_image
        elif "icon" in rel and attrs.get("href"):
            # Prefer the larger apple-touch icon over a 16px favicon.
            if icon is None or "apple-touch-icon" in rel:
                icon = attrs["href"]
        if rel == "stylesheet" and attrs.get("href"):
            google += _google_families(attrs["href"])
    css = "\n".join([*(m.group(1) for m in _STYLE_RE.finditer(html)), *stylesheets])
    for match in re.finditer(r"@import\s+url\(['\"]?([^)'\"]+)", css):
        google += _google_families(match.group(1))
    colours = _colours(css)
    accent = theme_colour or (colours.most_common(1)[0][0] if colours else None)
    title = _TITLE_RE.search(html)
    fonts = _fonts(css)
    google_fonts = list(dict.fromkeys(google))[:3]
    return {
        "website": base_url,
        "name": site_name or (title.group(1).strip()[:80] if title else None),
        "accent": accent,
        "accent_text": readable_on_white(accent) if accent else None,
        "fonts": fonts,
        "google_fonts": google_fonts,
        "font_match": lookalike(fonts, google_fonts),
        "logo": urljoin(base_url, icon) if icon else None,
        "image": urljoin(base_url, og_image) if og_image else None,
    }


def candidate_sites(company: str, evidence_urls: list[str]) -> list[str]:
    """Likely home pages: evidence domains naming the company, then guesses."""
    slug = re.sub(r"[^a-z0-9]", "", company.lower())
    seen: dict[str, None] = {}
    for url in evidence_urls:
        host = (urlparse(url).hostname or "").lower()
        labels = [label for label in host.split(".")[:-1] if label != "www"]
        if slug and any(label == slug or label.startswith(slug) for label in labels):
            seen.setdefault(f"https://{host}/", None)
    if slug:
        for guess in (
            f"https://www.{slug}.com/",
            f"https://{slug}.com/",
            f"https://www.{slug}.co.uk/",
        ):
            seen.setdefault(guess, None)
    return list(seen)


def fetch_brand(sites: list[str]) -> dict[str, Any]:
    """Fetch the first reachable site and extract its brand.

    Raises
    ------
    BrandFetchError
        When none of ``sites`` could be fetched.
    """
    errors: list[str] = []
    for site in sites:
        try:
            page = _get(site)
        except (BrandFetchError, requests.RequestException) as error:
            errors.append(str(error))
            continue
        html = page.text[:_MAX_BYTES]
        sheets: list[str] = []
        for tag in _TAG_RE.finditer(html):
            attrs = _attrs(tag.group(0))
            href = attrs.get("href")
            if (
                "stylesheet" in attrs.get("rel", "").lower()
                and href
                and "fonts.googleapis" not in href
            ):
                try:
                    sheets.append(_get(urljoin(page.url, href)).text[:_MAX_BYTES])
                except (BrandFetchError, requests.RequestException):
                    continue
                if len(sheets) >= _MAX_STYLESHEETS:
                    break
        return extract_brand(html, page.url, sheets)
    raise BrandFetchError("; ".join(errors) or "no website to read")


def ink_on(hex_colour: str) -> str:
    """Near-black or white, whichever reads better on ``hex_colour``."""
    rgb = _parse_color(hex_colour) or (0, 0, 0)
    r, g, b = (c / 255 for c in rgb)
    return "#14171f" if (0.299 * r + 0.587 * g + 0.114 * b) > 0.6 else "#ffffff"


def icon_brand(domain: str) -> dict[str, Any]:
    """The accent colour of a site's icon, for sites that block being read.

    Uses Google's public favicon service, so the company's own server is never
    contacted. Raises :class:`BrandFetchError` when no brand colour is found.
    """
    from io import BytesIO

    from PIL import Image

    host = (urlparse(domain).hostname or domain).removeprefix("www.")
    url = f"https://www.google.com/s2/favicons?domain={host}&sz=128"
    try:
        response = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=_TIMEOUT)
        response.raise_for_status()
        image = Image.open(BytesIO(response.content)).convert("RGBA")
    except (requests.RequestException, OSError) as error:
        raise BrandFetchError(f"no icon for {host}") from error
    counts: Counter[tuple[int, int, int]] = Counter()
    for r, g, b, a in image.getdata():
        if a > 200 and _is_brand_colour((r, g, b)):
            counts[(r // 8 * 8, g // 8 * 8, b // 8 * 8)] += 1
    if not counts:
        raise BrandFetchError(f"the icon for {host} has no brand colour")
    accent = _hex(*counts.most_common(1)[0][0])
    return {
        "website": f"https://{host}/",
        "name": None,
        "accent": accent,
        "accent_text": readable_on_white(accent),
        "fonts": [],
        "google_fonts": [],
        "font_match": None,
        "logo": url,
        "image": None,
        "from_icon": True,
    }


def brand_pair(colours: list[str]) -> list[str]:
    """Up to two clearly different brand colours, darker first.

    The darker one fills covers (it carries white text); the other is the
    second colour for numbers, rules and highlights. Colours closer than 30
    degrees of hue count as one.
    """
    picked: list[tuple[str, float, float]] = []
    for colour in colours:
        rgb = _parse_color(colour)
        if rgb is None:
            continue
        hue, lightness, _ = colorsys.rgb_to_hls(*(c / 255 for c in rgb))
        if all(min(abs(hue - h), 1 - abs(hue - h)) * 360 >= 30 for _, h, _ in picked):
            picked.append((_hex(*rgb), hue, lightness))
        if len(picked) == 2:
            break
    picked.sort(key=lambda p: p[2])
    return [p[0] for p in picked]
