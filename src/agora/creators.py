"""Check that an Instagram creator is real, and keep their public profile photo.

Instagram shows a logged-out browser the same empty shell for every address,
real or not, but it gives link-preview crawlers the profile's public card:
``og:title`` reads "Name (@handle)", ``og:description`` carries the follower
count and bio, and ``og:image`` is the profile photo. :func:`verify_instagram`
asks for that card the way a link preview does and accepts the handle only
when the card names that exact handle. The photo is saved in the project
folder so the UI never hotlinks Instagram's expiring image addresses.
"""

from __future__ import annotations

import html
import re
from pathlib import Path
from typing import Any

import requests

PREVIEW_AGENT = "Twitterbot/1.0"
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
            headers={"User-Agent": PREVIEW_AGENT},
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
