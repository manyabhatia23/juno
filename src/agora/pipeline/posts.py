"""Nora's concepts as finished posts: caption, hashtags and a real photo.

A concept (hook, caption, visual direction) becomes a post here:

- **Photo.** Search terms are taken from the visual direction in code and run
  against Openverse (:func:`agora.images.find_images`). Up to six openly
  licensed candidates are kept with their creator, licence and source page;
  the first is used until the user picks another. Nothing is drawn or
  generated.
- **References.** Evidence rows that are social posts or campaign coverage and
  share words with the concept are listed with their real URLs. URLs come
  only from stored evidence; hashtag searches are built in code.
- **Download.** :func:`compose_png` lays the hook over the photo at 1080x1350
  with the photo credit, using Pillow.
- **Feedback.** :func:`revise_posts` sends the user's notes to Nora (one model
  call) and keeps her rewrites as revisions; the original concept stays in the
  database untouched.

Per-post state lives in ``posts.json`` in the project folder.
"""

from __future__ import annotations

import io
import json
import os
import re
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from urllib.parse import quote

import requests

from agora.brand import BrandFetchError, _get
from agora.images import brand_portfolio, find_images, page_image
from agora.llm.base import LLM
from agora.prompting import UNTRUSTED_RULES, fence_data, render_prompt
from agora.store.concepts import ConceptStore
from agora.store.evidence import EvidenceStore
from agora.store.personas import PersonaStore
from agora.store.research import BriefStore
from agora.types import utcnow

POSTS_FILE = "posts.json"
# posts.json is rewritten whole; requests for different posts run at once.
_LOCK = threading.RLock()
IMAGE_DIR = "posts"
_CANDIDATES = 6
_HASHTAG_RE = re.compile(r"#([A-Za-z0-9_]{2,40})")
_WORD_RE = re.compile(r"[A-Za-z][A-Za-z'-]{2,}")
_SOCIAL_HOSTS = (
    "instagram.com",
    "tiktok.com",
    "youtube.com",
    "youtu.be",
    "facebook.com",
    "x.com",
    "twitter.com",
    "pinterest.",
)
_CAMPAIGN_RE = re.compile(
    r"campaign|advert|\bad\b|\bads\b|commercial|collab|launch|influencer|tiktok|instagram|reel",
    re.IGNORECASE,
)
_STOP = set(
    """
    the and with for from into onto over under that this then than they them their there
    what when where which while who whom will would could should about above after again
    against all also any are because been before being below between both but can did does
    doing down during each few further have having here how its just more most not now off
    once only other our out own same she some such too very was were your you yours his her
    reel carousel post static slide slides shot shots frame frames video caption hook text
    visual mood scene close closeup show shows showing seen see open opens ends end start
    starts first second third final last overlay screen card cards single take split
    clean editorial bright warm soft natural light lit look looks looking like one two three
    small large big new real someone person people brand logo product pov per week day
    planner style uncluttered flat minimal mon tue wed thu fri sat sun monday tuesday
    wednesday thursday friday saturday sunday
    has had get got gets still just even every everyone everybody nobody anyone something
    nothing thing things really much many may might must need needs make makes made way
    """.split()
)


# ------------------------------------------------------------------ storage


def load_media(project_dir: Path) -> dict[str, Any]:
    """Every post's stored photo, references and revisions, keyed by concept id."""
    try:
        data = json.loads((Path(project_dir) / POSTS_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save_media(project_dir: Path, media: dict[str, Any]) -> None:
    """Write the per-post state back to ``posts.json``."""
    (Path(project_dir) / POSTS_FILE).write_text(json.dumps(media, indent=2), encoding="utf-8")


def update_state(project_dir: Path, concept_id: str, changes: dict[str, Any]) -> dict[str, Any]:
    """Merge ``changes`` into one post's state, safely, and return the new state."""
    with _LOCK:
        media = load_media(project_dir)
        state = media.setdefault(concept_id, {})
        state.update(changes)
        save_media(project_dir, media)
        return state


def remember_hints(
    project_dir: Path, saved: list[dict[str, Any]], drafted: list[dict[str, Any]]
) -> None:
    """Keep the photo search words and hashtags Nora wrote with each new concept."""
    for row, draft in zip(saved, drafted, strict=False):
        hint = {
            "query_hint": draft.get("image_query") or None,
            "hashtags": clean_hashtags(draft.get("hashtags") or []),
        }
        update_state(project_dir, row["id"], {k: v for k, v in hint.items() if v})


# ------------------------------------------------------------------- text


_EM_DASH_RE = re.compile(r"\s*[—―]\s*|\s+--?\s+")


def plain(text: Any, limit: int = 2000) -> str:
    """Text as Nora shows it: no em dashes, single spaces."""
    value = _EM_DASH_RE.sub(", ", str(text or ""))
    return re.sub(r"[ \t]+", " ", value).strip(" ,")[:limit]


def plain_lines(text: Any) -> str:
    """Like :func:`plain`, keeping the caption's line breaks."""
    return "\n".join(plain(line) for line in str(text or "").split("\n"))


def hashtags_of(text: str) -> list[str]:
    """Hashtags written in a caption, without the # and without repeats."""
    return list(dict.fromkeys(tag for tag in _HASHTAG_RE.findall(text or "")))


def clean_hashtags(values: list[Any]) -> list[str]:
    """Hashtags from a model answer: letters, digits and underscores only."""
    out: list[str] = []
    for value in values or []:
        tag = re.sub(r"[^A-Za-z0-9_]", "", str(value).lstrip("#"))
        if 1 < len(tag) <= 40 and tag.lower() not in {t.lower() for t in out}:
            out.append(tag)
    return out[:8]


def keywords(text: str, limit: int = 4) -> list[str]:
    """The first distinctive content words of a description, for an image search."""
    out: list[str] = []
    for word in _WORD_RE.findall(text or ""):
        low = word.lower().strip("'-")
        if low in _STOP or len(low) < 3 or low in out:
            continue
        out.append(low)
        if len(out) >= limit:
            break
    return out


def image_queries(concept: dict[str, Any], company: str) -> list[str]:
    """Searches to try in order: the brand with the scene's words, the scene's
    words alone, fewer words, then the company."""
    words = keywords(concept.get("visual") or concept.get("hook") or "", 4)
    queries = [f"{company} {word}" for word in words[:2]] if company else []
    if len(words) >= 3:
        queries.append(" ".join(words[:3]))
    if len(words) >= 2:
        queries.append(" ".join(words[:2]))
    if words:
        queries.append(words[0])
    if company:
        queries.append(company)
    return list(dict.fromkeys(q for q in queries if q))


def references_for(
    concept: dict[str, Any], evidence: list[Any], limit: int = 3
) -> list[dict[str, Any]]:
    """Social posts and campaign coverage from the evidence that share the concept's words."""
    words = set(
        keywords(
            f"{concept.get('hook', '')} {concept.get('caption', '')} {concept.get('visual', '')}",
            30,
        )
    )
    scored = []
    for row in evidence:
        url = getattr(row, "url", None)
        if not url or not url.startswith(("http://", "https://")):
            continue
        text = f"{row.title or ''} {row.text[:1500]}"
        social = any(host in url for host in _SOCIAL_HOSTS) or "instagram" in row.source_type
        campaign = bool(_CAMPAIGN_RE.search(row.title or ""))
        overlap = len(words & set(keywords(text, 200)))
        if not (social or campaign) or overlap == 0:
            continue
        scored.append((overlap + (2 if social else 0), row))
    scored.sort(key=lambda pair: -pair[0])
    out = []
    for _, row in scored[:limit]:
        host = re.sub(r"^www\.", "", re.sub(r"^https?://", "", row.url).split("/")[0])
        out.append(
            {
                "title": (row.title or host)[:120],
                "url": row.url,
                "domain": host,
                "evidence_id": row.id,
            }
        )
    return out


def hashtag_searches(tags: list[str]) -> list[dict[str, str]]:
    """Instagram hashtag pages where people can see what others already post."""
    return [
        {"label": f"#{tag}", "url": f"https://www.instagram.com/explore/tags/{quote(tag.lower())}/"}
        for tag in tags[:3]
    ]


# ------------------------------------------------------------------- posts


def _company(conn: sqlite3.Connection) -> str:
    brief = BriefStore(conn).latest()
    return brief.company.split(":")[0].strip() if brief else ""


def _overlap(image: dict[str, Any], words: set[str]) -> int:
    """How many of the searched words appear in a result's title."""
    return len(words & {w.lower() for w in _WORD_RE.findall(image.get("title") or "")})


# Licences that allow commercial use and adding words over the photo.
_COMMERCIAL_RE = re.compile(r"\bCC0\b|PDM|public domain|CC BY(?:-SA)? |CC BY(?:-SA)?$|pexels", re.I)
# Bump when the photo rule changes, so stored picks made under an older rule
# are searched again (unless the user chose or searched the photo themselves).
PHOTO_RULE = 2
_BRAND_STOP = {"the", "company", "inc", "corp", "corporation", "group", "plc", "ltd", "co"}


def _norm(text: str) -> str:
    """Lower case, possessives and punctuation removed: "McDonald's" -> "mcdonald"."""
    return re.sub(r"[^a-z0-9 ]", "", re.sub(r"['’]s\b", "", (text or "").lower()))


def brand_words(company: str) -> set[str]:
    """The distinctive words of a company name, apostrophes dropped but the
    possessive kept, so "McDonald's" must appear as "mcdonalds" and a person
    called McDonald does not count."""
    plain = re.sub(r"[^a-z0-9 ]", "", (company or "").lower().replace("’", "'").replace("'", ""))
    return {w for w in plain.split() if len(w) > 2 and w not in _BRAND_STOP}


def scene_words(concept: dict[str, Any], query: str | None = None, limit: int = 8) -> set[str]:
    """What the picture should show: the user's words, else what the post says
    (hook and caption), with the visual direction only when they say too little."""
    if query:
        return set(keywords(query, limit))
    said = keywords(f"{concept.get('hook', '')} {concept.get('caption', '')}", limit)
    if len(said) < 2:
        said += keywords(concept.get("visual", ""), limit - len(said))
    return set(said)


def relevance(image: dict[str, Any], brand: set[str], scene: set[str]) -> tuple[bool, int]:
    """Whether a picture names the brand, and how many scene words it names.

    Reads the title, tags and source page title. A scene word of four letters
    or more also counts inside a longer word ("burger" in "hamburger").
    """
    raw = " ".join(
        [
            str(image.get("title") or ""),
            " ".join(image.get("tags") or []),
            str(image.get("page_title") or ""),
        ]
    )
    text = _norm(raw)
    tokens = set(text.split())
    squeezed = re.sub(r"[^a-z0-9 ]", " ", raw.lower().replace("’", "").replace("'", ""))
    names_brand = bool(brand) and all(word in squeezed.split() for word in brand)
    hits = sum(1 for word in scene if word in tokens or (len(word) >= 4 and word in text))
    return names_brand, hits


def _score(
    image: dict[str, Any], brand: set[str], scene: set[str], min_hits: int = 2
) -> float | None:
    """Rank a candidate; None when it shows neither the brand nor the scene.

    ``min_hits`` is how many scene words a picture without the brand must
    name: two for words taken from the post, one for words someone chose.
    """
    names_brand, hits = relevance(image, brand, scene)
    if image.get("provider") == "product photo":
        names_brand = True
    if not names_brand and hits < min_hits:
        return None
    score = (3.0 if names_brand else 0.0) + hits
    if image.get("provider") == "web page":
        score += 1.0  # the brand's own context: news and campaign coverage
    if _COMMERCIAL_RE.search(str(image.get("license") or "")):
        score += 0.5
    return score


def _project_meta(project_dir: Path | None) -> dict[str, Any]:
    if project_dir is None:
        return {}
    try:
        data = json.loads((Path(project_dir) / "project.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


_PORTFOLIOS: dict[str, dict[str, Any]] = {}


def _portfolio(company: str, project_dir: Path | None) -> dict[str, Any]:
    """The company's Wikidata products: from the deck's picture hunt, else looked up once."""
    stored = (_project_meta(project_dir).get("visuals") or {}).get("portfolio")
    if stored:
        return stored
    if company not in _PORTFOLIOS:
        _PORTFOLIOS[company] = brand_portfolio(company) if company else {}
    return _PORTFOLIOS[company]


def _page_images(evidence: list[Any], brand: set[str], scene: set[str]) -> list[dict[str, Any]]:
    """Share images of the evidence pages most about this post, credited to the page."""
    ranked = []
    for row in evidence:
        url = getattr(row, "url", None)
        if not url or not str(url).startswith("https://"):
            continue
        names_brand, hits = relevance(
            {"title": f"{row.title or ''} {row.text[:400]}"}, brand, scene
        )
        if names_brand or hits:
            ranked.append((hits + (2 if names_brand else 0), row))
    ranked.sort(key=lambda pair: -pair[0])
    rows = [row for _, row in ranked[:4]]
    if not rows:
        return []
    with ThreadPoolExecutor(max_workers=4) as pool:
        found = list(pool.map(lambda r: page_image(r.url), rows))
    out = []
    for row, image in zip(rows, found, strict=True):
        if not image:
            continue
        host = re.sub(r"^www\.", "", re.sub(r"^https?://", "", row.url).split("/")[0])
        out.append(
            {
                **image,
                "title": row.title or image.get("title") or host,
                "page_title": f"{row.title or ''} {row.text[:300]}",
                "creator": host,
                "license": f"© {host}, credit the source",
            }
        )
    return out


def _official_photos(project_dir: Path | None) -> list[dict[str, Any]]:
    """Product pictures published on the company's own website."""
    official = (_project_meta(project_dir).get("visuals") or {}).get("official") or {}
    return [
        {
            "url": item["image"],
            "thumbnail": item["image"],
            "title": item["name"],
            "page_title": item["name"],
            "creator": None,
            "license": None,
            "source_url": item.get("source_url") or official.get("page") or item["image"],
            "provider": "product photo",
        }
        for item in official.get("items") or []
        if item.get("image")
    ]


def _product_photos(portfolio: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "url": p["image"],
            "thumbnail": p["image"],
            "title": p["name"],
            "page_title": p.get("description") or "",
            "creator": "Wikimedia Commons",
            "license": "See Commons page",
            "source_url": p.get("source_url") or p["image"],
            "provider": "product photo",
        }
        for p in portfolio.get("products") or []
        if p.get("image")
    ]


def illustration_for(concept_id: str) -> dict[str, Any]:
    """The drawn scene, offered as a candidate like any photo."""
    url = f"/api/posts/{quote(concept_id)}/illustration.png"
    return {
        "url": url,
        "thumbnail": url,
        "title": "Illustration of the scene",
        "creator": "Drawn by Nora",
        "license": "Yours to use",
        "source_url": url,
        "provider": "illustration",
    }


def pexels_images(query: str, n: int = _CANDIDATES) -> list[dict[str, Any]]:
    """Modern stock photos from Pexels when ``PEXELS_API_KEY`` is set; else []."""
    key = os.environ.get("PEXELS_API_KEY", "").strip()
    if not key or not query.strip():
        return []
    try:
        response = requests.get(
            "https://api.pexels.com/v1/search",
            params={"query": query, "per_page": n, "orientation": "portrait"},
            headers={"Authorization": key},
            timeout=8,
        )
        response.raise_for_status()
        photos = response.json().get("photos") or []
    except (requests.RequestException, ValueError):
        return []
    return [
        {
            "url": (p.get("src") or {}).get("large2x") or (p.get("src") or {}).get("original"),
            "thumbnail": (p.get("src") or {}).get("medium"),
            "title": str(p.get("alt") or query)[:120],
            "creator": p.get("photographer"),
            "license": "Pexels licence",
            "source_url": p.get("url"),
            "provider": "pexels",
        }
        for p in photos
        if (p.get("src") or {}).get("large2x") or (p.get("src") or {}).get("original")
    ]


def find_photos(
    concept: dict[str, Any],
    company: str,
    query: str | None = None,
    *,
    evidence: list[Any] | None = None,
    project_dir: Path | None = None,
) -> dict[str, Any]:
    """Pictures that really show the brand or the scene; returns ``{"query", "candidates"}``.

    Sources: the pictures on the company's own website. Open libraries (Openverse,
    Pexels with a key) are searched only when the user asks with ``query``. A picture is kept
    only when its title, tags or page name the brand, or name at least two of
    the scene's words; everything else is dropped, however good it looks.
    An empty list means the post gets Nora's illustration instead.
    """
    brand = brand_words(company)
    scene = scene_words(concept, query)
    # The brand's own website pictures; anything else only if the user searches.
    pool: list[dict[str, Any]] = _official_photos(project_dir)
    said = f"{concept.get('hook', '')} {concept.get('caption', '')} {concept.get('visual', '')}"
    words = keywords(query, 4) if query else [w for w in keywords(said, 12) if w in scene][:4]
    if query:
        for q in dict.fromkeys([f"{company} {w}" for w in words[:3]] + [query]):
            if q.strip():
                pool += find_images(q, _CANDIDATES * 2)
        pool += pexels_images(query)
    scored: dict[str, tuple[float, dict[str, Any]]] = {}
    for image in pool:
        url = image.get("url")
        score = _score(image, brand, scene, 1 if query else 2) if url else None
        if score is not None and (url not in scored or scored[url][0] < score):
            scored[url] = (score, image)
    ranked = [image for _, image in sorted(scored.values(), key=lambda pair: -pair[0])]
    # Strong: the lead picture shows the moment, not just the brand: it names
    # the brand and a scene word, or two scene words.
    strong = False
    if ranked:
        names_brand, hits = relevance(ranked[0], brand, scene)
        names_brand = names_brand or ranked[0].get("provider") == "product photo"
        strong = (names_brand and hits >= 1) or hits >= 2
    return {
        "query": query or " ".join(words[:3]),
        "candidates": ranked[:_CANDIDATES],
        "strong": strong,
    }


# ---------------------------------------------------------- your own image

_OWN_MAX = 15_000_000


def own_image_path(project_dir: Path, concept_id: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9_]", "", concept_id)
    return Path(project_dir) / IMAGE_DIR / f"{safe}-own.img"


def set_own_image(
    project_dir: Path, concept_id: str, data: bytes, source: str = "upload"
) -> dict[str, Any]:
    """Keep the user's own picture for a post; it is used for the download.

    Raises
    ------
    ValueError
        When the bytes are not a readable image or are too large.
    """
    from PIL import Image

    if not data or len(data) > _OWN_MAX:
        raise ValueError("that file is empty or larger than 15 MB")
    try:
        with Image.open(io.BytesIO(data)) as picture:
            picture.verify()
            kind = (picture.format or "").lower()
    except Exception as error:  # noqa: BLE001 - any unreadable file
        raise ValueError("that is not an image we can read (use JPG, PNG or WebP)") from error
    path = own_image_path(project_dir, concept_id)
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(data)
    return update_state(
        project_dir,
        concept_id,
        {"own_image": {"source": source, "format": kind, "saved_at": utcnow()}},
    )


def own_image_from_url(project_dir: Path, concept_id: str, url: str) -> dict[str, Any]:
    """Fetch a public image link the user pasted and keep it as their own image.

    Raises
    ------
    ValueError
        When the link is not a public web address or not an image.
    """
    url = url.strip()
    if not url.startswith(("http://", "https://")):
        raise ValueError("paste a link that starts with https://")
    try:
        response = _get(url)
    except (BrandFetchError, requests.RequestException) as error:
        raise ValueError(f"could not fetch that link: {error}") from error
    if not response.headers.get("content-type", "").startswith("image/"):
        raise ValueError(
            "that link is a page, not an image; right-click the picture and copy its image address"
        )
    return set_own_image(project_dir, concept_id, response.content[:_OWN_MAX], source=url)


def clear_own_image(project_dir: Path, concept_id: str) -> None:
    own_image_path(project_dir, concept_id).unlink(missing_ok=True)
    with _LOCK:
        media = load_media(project_dir)
        media.get(concept_id, {}).pop("own_image", None)
        save_media(project_dir, media)


def view(
    concept: dict[str, Any], state: dict[str, Any], persona_name: str | None = None
) -> dict[str, Any]:
    """A concept merged with its stored post state, as the UI shows it."""
    latest = (state.get("revisions") or [None])[-1] or {}
    caption = latest.get("caption") or concept["caption"]
    tags = latest.get("hashtags") or state.get("hashtags") or hashtags_of(caption)
    candidates = state.get("candidates") or []
    chosen = state.get("chosen", 0)
    image = candidates[chosen] if 0 <= chosen < len(candidates) else None
    return {
        "id": concept["id"],
        "persona_id": concept["persona_id"],
        "persona_name": persona_name,
        "format": concept["format"],
        "hook": plain(latest.get("hook") or concept["hook"], 300),
        "caption": plain_lines(caption),
        "hashtags": tags,
        "visual": concept.get("visual", ""),
        "phrase_ids": concept.get("phrase_ids", []),
        "image": image,
        "candidates": candidates,
        "chosen": chosen,
        "image_query": state.get("query"),
        "own_image": (
            {
                "url": f"/api/posts/{quote(concept['id'])}/own?v={quote(own['saved_at'])}",
                "source": own.get("source"),
            }
            if (own := state.get("own_image"))
            else None
        ),
        "searched": "candidates" in state,
        "references": state.get("references") or [],
        "searches": hashtag_searches(tags),
        "revisions": len(state.get("revisions") or []),
        "nora_note": latest.get("note"),
        "created_at": concept["created_at"],
    }


def list_posts(conn: sqlite3.Connection, project_dir: Path) -> list[dict[str, Any]]:
    """Every concept as a post, newest first, without any network calls."""
    media = load_media(project_dir)
    names = {p.id: p.name for p in PersonaStore(conn).list()}
    return [
        view(c, media.get(c["id"], {}), names.get(c["persona_id"]))
        for c in ConceptStore(conn).list()
    ]


def ensure_post(conn: sqlite3.Connection, project_dir: Path, concept_id: str) -> dict[str, Any]:
    """The post, searching for its photo and references the first time.

    Raises
    ------
    KeyError
        If there is no such concept.
    """
    concept = ConceptStore(conn).get(concept_id)
    if concept is None:
        raise KeyError(concept_id)
    state = load_media(project_dir).get(concept_id, {})
    stale = state.get("photo_rule") != PHOTO_RULE and not state.get("picked_by_user")
    if "candidates" not in state or stale:
        store = EvidenceStore(conn)
        evidence = store.recent(max(1, store.count()))
        found = find_photos(
            concept,
            _company(conn),
            state.get("query_hint"),
            evidence=evidence,
            project_dir=project_dir,
        )
        drawing = illustration_for(concept_id)
        strong = found.pop("strong", False)
        # A picture that only shows the brand, not the moment, loses to the drawing.
        found["candidates"] = (
            [*found["candidates"], drawing] if strong else [drawing, *found["candidates"]]
        )
        refs = references_for(concept, evidence)
        state = update_state(
            project_dir,
            concept_id,
            {**found, "chosen": 0, "references": refs, "photo_rule": PHOTO_RULE},
        )
    persona = PersonaStore(conn).get(concept["persona_id"])
    return view(concept, state, persona.name if persona else None)


def search_photo(
    conn: sqlite3.Connection, project_dir: Path, concept_id: str, query: str
) -> dict[str, Any]:
    """Replace the post's candidate photos with a search of the user's own words."""
    query = " ".join(query.split()[:8])
    if not query:
        raise ValueError("type a few words to search for")
    ensure_post(conn, project_dir, concept_id)
    found = find_photos({}, _company(conn), query, project_dir=project_dir)
    found.pop("strong", None)
    if not found["candidates"]:
        raise ValueError(f"no photos found that show “{query}”")
    found["candidates"] = [*found["candidates"], illustration_for(concept_id)]
    update_state(project_dir, concept_id, {**found, "chosen": 0, "picked_by_user": True})
    return ensure_post(conn, project_dir, concept_id)


def choose_photo(
    conn: sqlite3.Connection, project_dir: Path, concept_id: str, index: int
) -> dict[str, Any]:
    """Use another of the candidate photos."""
    post = ensure_post(conn, project_dir, concept_id)
    if not 0 <= index < len(post["candidates"]):
        raise ValueError("there is no photo with that number")
    update_state(project_dir, concept_id, {"chosen": index, "picked_by_user": True})
    return ensure_post(conn, project_dir, concept_id)


# ---------------------------------------------------------------- download


def _font(size: int, bold: bool = True) -> Any:
    from PIL import ImageFont

    for path in (
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf"
        if bold
        else "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def _wrap(draw: Any, text: str, font: Any, width: int) -> list[str]:
    lines: list[str] = []
    for word in text.split():
        trial = f"{lines[-1]} {word}" if lines else word
        if lines and draw.textlength(trial, font=font) <= width:
            lines[-1] = trial
        else:
            lines.append(word)
    return lines


def brand_colours(project_dir: Path) -> tuple[str | None, str | None]:
    """The company's main and second colour from its stored brand, if known."""
    brand = _project_meta(project_dir).get("brand") or {}
    return brand.get("accent"), brand.get("secondary") or brand.get("accent2")


def illustration_bytes(conn: sqlite3.Connection, project_dir: Path, concept_id: str) -> bytes:
    """Nora's drawing of the post's scene, in the brand's colours.

    Raises
    ------
    KeyError
        If there is no such concept.
    """
    from agora.illustrate import illustrate

    concept = ConceptStore(conn).get(concept_id)
    if concept is None:
        raise KeyError(concept_id)
    main, second = brand_colours(project_dir)
    text = f"{concept.get('visual', '')} {concept.get('hook', '')} {concept.get('caption', '')}"
    return illustrate(text, main, second)


def photo_bytes(project_dir: Path, concept_id: str, url: str) -> bytes | None:
    """The chosen photo, downloaded once and kept in the project folder."""
    safe = re.sub(r"[^A-Za-z0-9_]", "", concept_id)
    folder = Path(project_dir) / IMAGE_DIR
    key = re.sub(r"[^A-Za-z0-9]", "", url)[-40:]
    cached = folder / f"{safe}-{key}.img"
    if cached.is_file():
        return cached.read_bytes()
    try:
        response = _get(url)
    except (BrandFetchError, requests.RequestException):
        return None
    if not response.headers.get("content-type", "").startswith("image/"):
        return None
    folder.mkdir(exist_ok=True)
    cached.write_bytes(response.content[:15_000_000])
    return response.content


def compose_png(post: dict[str, Any], photo: bytes | None, brand_hex: str = "#1d3f6e") -> bytes:
    """The post as a 1080x1350 PNG: the photo, the hook over it, the photo credit."""
    from PIL import Image, ImageDraw, ImageOps

    width, height = 1080, 1350
    canvas = Image.new("RGB", (width, height), brand_hex)
    if photo:
        try:
            picture = Image.open(io.BytesIO(photo)).convert("RGB")
            canvas = ImageOps.fit(picture, (width, height), Image.Resampling.LANCZOS)
        except Exception:  # unreadable image: keep the plain background
            pass
    # Darken the lower part so the words read on any photo.
    shade = Image.new("L", (1, height))
    for y in range(height):
        shade.putpixel((0, y), int(min(1.0, max(0, (y - height * 0.4) / (height * 0.45))) * 225))
    veil = Image.new("RGB", (width, height), (8, 12, 20))
    canvas.paste(veil, (0, 0), shade.resize((width, height)))
    draw = ImageDraw.Draw(canvas)
    font = _font(72)
    lines = _wrap(draw, post["hook"], font, width - 160)[:5]
    y = height - 150 - len(lines) * 86
    for line in lines:
        draw.text((80, y), line, font=font, fill="white")
        y += 86
    image = post.get("image") or {}
    if image.get("provider") == "illustration":
        image = {}
    credit = " · ".join(
        part
        for part in (
            image.get("creator") and f"Photo: {image['creator']}",
            image.get("license"),
            image.get("provider"),
        )
        if part
    )
    if credit:
        draw.text((80, height - 70), credit[:110], font=_font(24, bold=False), fill=(220, 220, 220))
    out = io.BytesIO()
    canvas.save(out, format="PNG", optimize=True)
    return out.getvalue()


def caption_text(post: dict[str, Any]) -> str:
    """Hook, caption, hashtags and photo credit, ready to paste."""
    tags = " ".join(f"#{t}" for t in post["hashtags"] if f"#{t}" not in post["caption"])
    image = post.get("image") or {}
    credit = ""
    if image and image.get("provider") != "illustration":
        bits = [image.get("creator") and f"by {image['creator']}", image.get("license")]
        credit = "\n\nPhoto " + ", ".join(b for b in bits if b) + f": {image.get('source_url')}"
    return f"{post['hook']}\n\n{post['caption']}" + (f"\n\n{tags}" if tags else "") + credit + "\n"


# ---------------------------------------------------------------- feedback


def revise_posts(
    llm: LLM,
    conn: sqlite3.Connection,
    project_dir: Path,
    feedback: str,
    concept_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Send the user's notes to Nora; keep her rewrites; return her reply and posts.

    Raises
    ------
    ValueError
        If there is no feedback or no post to revise.
    """
    feedback = feedback.strip()
    if not feedback:
        raise ValueError("tell Nora what to change")
    posts = list_posts(conn, project_dir)
    if concept_ids:
        posts = [p for p in posts if p["id"] in set(concept_ids)]
    if not posts:
        raise ValueError("there are no posts to revise yet")
    posts = posts[:9]
    brief = BriefStore(conn).latest()
    company = _company(conn)
    listing = "\n\n".join(
        f"id: {p['id']}\nfor: {p['persona_name'] or 'unknown'}\nformat: {p['format']}\n"
        f"hook: {p['hook']}\ncaption: {p['caption']}\nhashtags: {' '.join(p['hashtags'])}\n"
        f"picture: {p['visual']}\nphoto search: {p['image_query'] or 'not searched yet'}"
        for p in posts
    )
    prompt = render_prompt(
        "nora_revise",
        company=company or "the brand",
        untrusted_rules=UNTRUSTED_RULES,
        brief=fence_data((brief.markdown if brief else "")[:3000], "BRIEF"),
        posts=fence_data(listing, "POSTS"),
        feedback=fence_data(feedback[:1500], "FEEDBACK"),
    )
    answer = llm.complete_json(prompt, role="writer", required_keys=("reply",))
    allowed = {p["id"]: p for p in posts}
    changed: list[str] = []
    for raw in answer.get("revisions") or []:
        if not isinstance(raw, dict) or raw.get("id") not in allowed:
            continue
        hook = _no_dash(str(raw.get("hook") or "")).strip()
        caption = _no_dash(str(raw.get("caption") or "")).strip()
        if not hook or not caption:
            continue
        state = load_media(project_dir).get(raw["id"], {})
        revisions = [
            *(state.get("revisions") or []),
            {
                "hook": hook[:200],
                "caption": caption[:2200],
                "hashtags": clean_hashtags(raw.get("hashtags") or hashtags_of(caption)),
                "note": _no_dash(str(raw.get("note") or "")).strip()[:300] or None,
                "feedback": feedback[:500],
                "at": utcnow(),
            },
        ]
        changes: dict[str, Any] = {"revisions": revisions}
        query = " ".join(str(raw.get("image_query") or "").split()[:6])
        if query and query.lower() != (state.get("query") or "").lower():
            found = find_photos({}, company, query, project_dir=project_dir)
            found.pop("strong", None)
            if found["candidates"]:
                found["candidates"] = [*found["candidates"], illustration_for(raw["id"])]
                changes.update(found, chosen=0)
        update_state(project_dir, raw["id"], changes)
        changed.append(raw["id"])
    return {
        "reply": _no_dash(str(answer.get("reply") or "")).strip(),
        "changed": changed,
        "posts": [p for p in list_posts(conn, project_dir) if p["id"] in allowed],
    }


def _no_dash(text: str) -> str:
    return text.replace(" — ", ", ").replace("—", ", ")
