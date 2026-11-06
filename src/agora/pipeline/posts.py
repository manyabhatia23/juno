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
from pathlib import Path
from typing import Any
from urllib.parse import quote

import requests

from agora.brand import BrandFetchError, _get
from agora.images import find_images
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


def find_photos(concept: dict[str, Any], company: str, query: str | None = None) -> dict[str, Any]:
    """Search for candidate photos; returns ``{"query", "candidates"}``.

    Searches are tried in order. Nora's own photo words are used whenever they
    find anything; a search built in code is used when one of its results names
    at least half of the searched words in its title, and those results lead,
    so an off-topic library match never does.
    Pexels is searched first when a key is set, since its photos are modern.
    """
    queries = list(dict.fromkeys(([query] if query else []) + image_queries(concept, company)))
    fallback: dict[str, Any] | None = None
    for q in queries:
        stock = pexels_images(q)
        if stock:
            return {"query": q, "candidates": stock[:_CANDIDATES]}
        found = find_images(q, _CANDIDATES * 2, commercial=True)
        if not found:
            continue
        words = {w.lower() for w in _WORD_RE.findall(q)}
        need = max(1, (len(words) + 1) // 2)
        if company and q.startswith(f"{company} "):
            # A brand search only counts when the photo really shows the brand.
            need = len(words)
        ranked = sorted(found, key=lambda f: -_overlap(f, words))
        if q in (query, company) or _overlap(ranked[0], words) >= need:
            return {"query": q, "candidates": ranked[:_CANDIDATES]}
        fallback = fallback or {"query": q, "candidates": ranked[:_CANDIDATES]}
    return fallback or {"query": query or "", "candidates": []}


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
        "hook": latest.get("hook") or concept["hook"],
        "caption": caption,
        "hashtags": tags,
        "visual": concept.get("visual", ""),
        "phrase_ids": concept.get("phrase_ids", []),
        "image": image,
        "candidates": candidates,
        "chosen": chosen,
        "image_query": state.get("query"),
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
    if "candidates" not in state:
        found = find_photos(concept, _company(conn), state.get("query_hint"))
        store = EvidenceStore(conn)
        refs = references_for(concept, store.recent(max(1, store.count())))
        state = update_state(project_dir, concept_id, {**found, "chosen": 0, "references": refs})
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
    found = find_photos({}, "", query)
    if not found["candidates"]:
        raise ValueError(f"no openly licensed photos found for “{query}”")
    update_state(project_dir, concept_id, {**found, "chosen": 0})
    return ensure_post(conn, project_dir, concept_id)


def choose_photo(
    conn: sqlite3.Connection, project_dir: Path, concept_id: str, index: int
) -> dict[str, Any]:
    """Use another of the candidate photos."""
    post = ensure_post(conn, project_dir, concept_id)
    if not 0 <= index < len(post["candidates"]):
        raise ValueError("there is no photo with that number")
    update_state(project_dir, concept_id, {"chosen": index})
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
    if image:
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
            found = find_photos({}, "", query)
            if found["candidates"]:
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
