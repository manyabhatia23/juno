"""Nora's influencer collaborations: real creators, grounded in the research.

The model proposes creator types per persona and, for each, a few real
Instagram creators it knows of. Code then checks what it can: persona ids must
exist, citations must name evidence rows that were shown, and every creator's
handle is looked up on Instagram (:func:`agora.creators.verify_instagram`).
A creator whose public profile card is found is marked confirmed, with the
name, follower count, bio and photo from that profile. Instagram often hides
that card from logged-out visitors, so a creator it does not confirm is kept
but marked unconfirmed until :func:`run_dossier` researches them on the web
(:func:`agora.creators.research_creator`), which confirms the handle and adds
what they do, their audience, reach, recent posts, campaigns and any work for
competitors, every item tied to a search result. A creator named in the
evidence itself is kept with that row's id. Search links are built here from
the suggested terms. Ideas are saved as ``collabs.json``.
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from urllib.parse import quote, quote_plus

from agora.creators import (
    clean_handle,
    engagement_rate,
    estimate_reach,
    find_own_photo,
    parse_count,
    research_creator,
    verify_instagram,
)
from agora.llm.base import LLM
from agora.moments import moments_line
from agora.prompting import UNTRUSTED_RULES, fence_data, render_prompt
from agora.store.deliverables import DeliverableStore
from agora.store.evidence import EvidenceStore
from agora.store.personas import PersonaStore
from agora.store.research import BriefStore
from agora.types import new_id, utcnow

COLLABS_FILE = "collabs.json"
_E_RE = re.compile(r"\[E:\s*([A-Za-z0-9_]+)\]")
_EVIDENCE_ROWS = 25
_PLATFORMS = {"instagram": "Instagram", "tiktok": "TikTok", "youtube": "YouTube"}
_CREATORS_PER_IDEA = 6


_TIERS = ("nano", "micro", "mid", "macro", "mega")
_EM_DASH_RE = re.compile(r"\s*[—―]\s*|\s+[–-]{1,2}\s+")


def plain(text: Any, limit: int = 400) -> str:
    """Text as Nora should show it: no em dashes, single spaces, trimmed."""
    value = _EM_DASH_RE.sub(", ", str(text or ""))
    value = re.sub(r"\s+", " ", value).strip(" ,")
    return value[:limit]


def short_name(text: Any, words: int = 4) -> str:
    """A niche name of at most ``words`` words ("DIY dads", "Budget home cooks")."""
    parts = plain(text, 80).split()
    return " ".join(parts[:words]).rstrip(",.;:")


def load_collabs(project_dir: Path) -> dict[str, Any]:
    """The saved ideas, or an empty set."""
    try:
        data = json.loads((Path(project_dir) / COLLABS_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"created_at": None, "ideas": []}
    return data if isinstance(data, dict) else {"created_at": None, "ideas": []}


def search_links(terms: list[str]) -> list[dict[str, str]]:
    """Search pages on Instagram, TikTok and YouTube for the suggested terms."""
    links: list[dict[str, str]] = []
    for term in terms[:3]:
        clean = term.strip().lstrip("#")
        if not clean:
            continue
        tag = re.sub(r"[^A-Za-z0-9_]", "", clean.replace(" ", "")).lower()
        if tag:
            links.append(
                {
                    "label": f"#{tag} on Instagram",
                    "url": f"https://www.instagram.com/explore/tags/{quote(tag)}/",
                }
            )
        links.append(
            {
                "label": f"“{clean}” on TikTok",
                "url": f"https://www.tiktok.com/search?q={quote_plus(clean)}",
            }
        )
        links.append(
            {
                "label": f"“{clean}” on YouTube",
                "url": f"https://www.youtube.com/results?search_query={quote_plus(clean)}",
            }
        )
    return links


def _persona_lines(personas: list[Any]) -> str:
    lines = []
    for p in personas:
        profile = p.profile or {}
        occupation = profile.get("occupation")
        title = occupation.get("title") if isinstance(occupation, dict) else occupation
        media = profile.get("media_diet") or profile.get("channels") or profile.get("media")
        lines.append(
            f"- {p.id}: {p.name}, {profile.get('age', '?')}, {title or 'unknown job'}. "
            f"Media: {json.dumps(media)[:300] if media else 'not stated'}"
        )
    return "\n".join(lines)


def _suggested(raw: dict[str, Any]) -> list[dict[str, str]]:
    """The model's creator suggestions for one idea, as clean handles."""
    out: list[dict[str, str]] = []
    for creator in raw.get("creators") or []:
        if not isinstance(creator, dict):
            continue
        handle = clean_handle(str(creator.get("instagram") or creator.get("handle") or ""))
        if handle and all(c["handle"] != handle for c in out):
            tier = str(creator.get("tier") or "").strip().lower().replace("-tier", "")
            out.append(
                {
                    "handle": handle,
                    "name": plain(creator.get("name"), 80),
                    "why": plain(creator.get("why"), 200),
                    "tier": tier if tier in _TIERS else None,
                    "region": plain(creator.get("region"), 30),
                    "platform": plain(creator.get("platform"), 20),
                }
            )
        if len(out) >= _CREATORS_PER_IDEA:
            break
    return out


def _verify_all(raw_ideas: list[dict[str, Any]], project_dir: Path) -> dict[str, dict[str, Any]]:
    """Look every suggested handle up on Instagram at once; keep the real ones."""
    handles = list(dict.fromkeys(s["handle"] for r in raw_ideas for s in _suggested(r)))
    if not handles:
        return {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        found = pool.map(lambda h: verify_instagram(h, project_dir), handles)
    return {h: p for h, p in zip(handles, found, strict=True) if p is not None}


def draft_collabs(
    llm: LLM,
    conn: sqlite3.Connection,
    project_dir: Path,
    search: Callable[[str], list[Any]] | None = None,
    market: str | None = None,
) -> dict[str, Any]:
    """Ask Nora for creator ideas, check them in code, save and return them.

    ``search`` looks up who is being talked about right now, so the names come
    from current coverage rather than the model's memory alone.

    Raises
    ------
    ValueError
        If the project has no brief or no active personas yet.
    """
    brief = BriefStore(conn).latest()
    if brief is None:
        raise ValueError("there is no research yet; start a company first")
    personas = [p for p in PersonaStore(conn).list() if p.status == "active"]
    if not personas:
        raise ValueError("there are no personas yet to plan collaborations for")
    rows = EvidenceStore(conn).recent(_EVIDENCE_ROWS)
    by_id = {row.id: row for row in rows}
    company = brief.company.split(":")[0].strip()
    talked_about: list[str] = []
    if search is not None:
        where = f" in {market}" if market else ""
        for query in (
            f"{company} influencer partnership creators campaign this year{where}",
            f"most popular creators people talk about {company} category {where}".strip(),
            f"rising micro and nano creators in the {company} category{where}",
        ):
            try:
                talked_about += [f"{r.title or ''}: {r.text[:500]}" for r in search(query)]
            except Exception:  # noqa: BLE001 - the plan stands without this
                continue
    prompt = render_prompt(
        "collab_ideas",
        company=brief.company,
        moments=moments_line(market),
        talked_about=fence_data("\n\n".join(talked_about) or "Nothing found.", "COVERAGE"),
        untrusted_rules=UNTRUSTED_RULES,
        brief=fence_data(brief.markdown[:6000], "BRIEF"),
        personas=fence_data(_persona_lines(personas), "PERSONAS"),
        evidence=fence_data(
            "\n\n".join(f"[E:{r.id}] {r.title or ''}\n{r.text[:700]}" for r in rows), "EVIDENCE"
        ),
    )
    written = llm.complete_json(prompt, role="writer", required_keys=("ideas",))
    names = {p.id: p.name for p in personas}
    raw_ideas = [r for r in written.get("ideas") or [] if isinstance(r, dict)]
    profiles = _verify_all(raw_ideas, Path(project_dir))
    ideas: list[dict[str, Any]] = []
    for raw in raw_ideas:
        niche = short_name(raw.get("niche") or raw.get("archetype"))
        if not isinstance(raw, dict) or not niche:
            continue
        why = plain(raw.get("why"), 600)
        cited = [key for key in dict.fromkeys(_E_RE.findall(why)) if key in by_id]
        why = _E_RE.sub(lambda m: m.group(0) if m.group(1) in by_id else "", why).strip()
        persona_ids = [pid for pid in raw.get("persona_ids") or [] if pid in names]
        named = []
        for creator in raw.get("named_creators") or []:
            if not isinstance(creator, dict):
                continue
            name = str(creator.get("name", "")).strip()
            row = by_id.get(str(creator.get("evidence_id", "")))
            if name and row is not None and name.lower() in (row.text or "").lower():
                named.append({"name": name, "evidence_id": row.id})
        creators = []
        for suggestion in _suggested(raw):
            profile = profiles.get(suggestion["handle"]) or {
                "handle": suggestion["handle"],
                "name": suggestion.get("name") or suggestion["handle"],
                "followers": None,
                "bio": None,
                "url": f"https://www.instagram.com/{suggestion['handle']}/",
                "photo": False,
                "verified_by": None,
            }
            if any(c["handle"] == profile["handle"] for c in creators):
                continue
            mentioned = next(
                (
                    row.id
                    for row in rows
                    if f"@{profile['handle']}" in (row.text or "").lower()
                    or profile["name"].lower() in (row.text or "").lower()
                ),
                None,
            )
            creators.append(
                {
                    **profile,
                    "why": suggestion["why"],
                    "tier": suggestion.get("tier"),
                    "region": suggestion.get("region"),
                    "platform": suggestion.get("platform"),
                    "evidence_id": mentioned,
                    "verified": bool(profile.get("verified_by")),
                }
            )
        platform = _PLATFORMS.get(str(raw.get("platform", "")).strip().lower(), "Instagram")
        terms = [str(t) for t in raw.get("search_terms") or [] if str(t).strip()]
        ideas.append(
            {
                "id": new_id("col"),
                "archetype": niche,
                "niche": niche,
                "summary": plain(raw.get("summary"), 280),
                "relevance": plain(raw.get("relevance"), 200),
                "resonance": plain(raw.get("resonance"), 200),
                "tier_job": plain(raw.get("tier_job"), 60),
                "platform": platform,
                "follower_range": str(raw.get("follower_range", "")).strip()[:40],
                "persona_ids": persona_ids,
                "persona_names": [names[pid] for pid in persona_ids],
                "why": why,
                "evidence_ids": cited,
                "formats": [str(f) for f in raw.get("formats") or []][:4],
                "hooks": [plain(h, 160) for h in raw.get("hooks") or []][:3],
                "search": search_links(terms),
                "named_creators": named,
                "creators": creators,
            }
        )
    unconfirmed = sum(1 for i in ideas for c in i["creators"] if not c["verified"])
    data = {"created_at": utcnow(), "ideas": ideas, "unconfirmed": unconfirmed}
    return fill_photos(Path(project_dir), data)


def add_small_creators(
    llm: LLM,
    conn: sqlite3.Connection,
    project_dir: Path,
    search: Callable[[str], list[Any]],
    market: str | None = None,
) -> dict[str, Any]:
    """Add micro and nano creators to the saved ideas, only those coverage names.

    Smaller creators are where a model's memory is least reliable, so names must
    come from a web search and appear in its text; code checks that.
    """
    data = load_collabs(project_dir)
    ideas = data.get("ideas") or []
    brief = BriefStore(conn).latest()
    if not ideas or brief is None:
        return data
    where = f" in {market}" if market else ""
    rows: list[Any] = []
    for idea in ideas[:3]:
        niche = idea.get("niche") or idea.get("archetype")
        for query in (
            f"best {niche} micro influencers under 100k followers{where}",
            f"rising small {niche} creators to watch{where}",
        ):
            try:
                rows += search(query)
            except Exception:  # noqa: BLE001 - one failed search shouldn't stop the rest
                continue
    if not rows:
        return data
    texts = [f"{r.title or ''} ({r.url or ''})\n{r.text[:2500]}" for r in rows]
    written = llm.complete_json(
        render_prompt(
            "collab_small",
            company=brief.company.split(":")[0].strip(),
            untrusted_rules=UNTRUSTED_RULES,
            types=fence_data(
                "\n".join(f"{i['id']}: {i.get('niche') or i.get('archetype')}" for i in ideas[:3]),
                "TYPES",
            ),
            coverage=fence_data("\n\n".join(texts), "COVERAGE"),
        ),
        role="writer",
        required_keys=("types",),
    )
    corpus = " ".join(texts).lower()
    by_id = {idea["id"]: idea for idea in ideas}
    for found in written.get("types") or []:
        idea = by_id.get(found.get("id")) if isinstance(found, dict) else None
        if idea is None:
            continue
        for creator in (found.get("creators") or [])[:3]:
            name = plain(creator.get("name"), 80) if isinstance(creator, dict) else ""
            # Checked in code: the name really is in what the search returned.
            # A lone first name ("Ale") can't be checked against anything.
            if len(name.split()) < 2 or name.lower() not in corpus:
                continue
            handle = clean_handle(str(creator.get("instagram") or "")) or re.sub(
                r"[^a-z0-9_.]", "", name.lower()
            )
            if any(c["handle"] == handle for c in idea.get("creators") or []):
                continue
            tier = str(creator.get("tier") or "").strip().lower()
            source = next((r.url for r in rows if name.lower() in (r.text or "").lower()), None)
            idea.setdefault("creators", []).append(
                {
                    "handle": handle,
                    "name": name,
                    "followers": None,
                    "bio": None,
                    "url": source or f"https://www.instagram.com/{handle}/",
                    "photo": False,
                    "verified_by": None,
                    "why": plain(creator.get("why"), 200),
                    "tier": tier if tier in ("micro", "nano") else "micro",
                    "region": plain(creator.get("region"), 30),
                    "platform": plain(creator.get("platform"), 20),
                    "evidence_id": None,
                    "verified": False,
                    "found_in": source,
                }
            )
    (Path(project_dir) / "collabs.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data


def fill_photos(project_dir: Path, data: dict[str, Any] | None = None) -> dict[str, Any]:
    """Give creators without a photo the share image of their own page (no model).

    Saves and returns the collabs data.
    """
    data = data if data is not None else load_collabs(project_dir)
    missing = [
        c
        for idea in data.get("ideas") or []
        for c in idea.get("creators") or []
        if not c.get("photo")
    ]
    if missing:
        with ThreadPoolExecutor(max_workers=4) as pool:
            found = list(pool.map(lambda c: find_own_photo(c, Path(project_dir)), missing))
        for creator, page in zip(missing, found, strict=True):
            if page:
                creator["photo"] = True
                creator["photo_from"] = page
        (Path(project_dir) / COLLABS_FILE).write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data


def project_competitors(conn: sqlite3.Connection, company: str) -> list[str]:
    """Rival brands named in the project's own maps and landscape, without the client."""
    own = re.sub(r"[^a-z0-9]", "", company.lower())
    names: list[str] = []
    store = DeliverableStore(conn)
    for kind in ("perceptual_map", "competitive_landscape", "bcg"):
        deliverable = store.latest(kind)
        charts = ((deliverable.meta or {}).get("chart_data") or {}) if deliverable else {}
        for chart in charts.values():
            if not isinstance(chart, dict):
                continue
            for point in chart.get("points") or chart.get("units") or []:
                if isinstance(point, dict):
                    label = str(point.get("label") or point.get("name") or "").strip()
                    key = re.sub(r"[^a-z0-9]", "", label.lower())
                    if label and key and key != own and own not in key:
                        names.append(label)
    return list(dict.fromkeys(names))[:10]


def run_dossier(
    conn: sqlite3.Connection,
    project_dir: Path,
    idea_id: str,
    handle: str,
    *,
    model: str,
    client: Any | None = None,
) -> dict[str, Any]:
    """Research one creator on the web, save the dossier and return the creator.

    Raises
    ------
    KeyError
        When there is no such idea or creator.
    """
    data = load_collabs(project_dir)
    clean = clean_handle(handle) or ""
    idea = next((i for i in data.get("ideas") or [] if i.get("id") == idea_id), None)
    creator = next(
        (c for c in (idea or {}).get("creators") or [] if c.get("handle") == clean), None
    )
    if idea is None or creator is None:
        raise KeyError(handle)
    brief = BriefStore(conn).latest()
    company = brief.company.split(":")[0].strip() if brief else ""
    dossier = research_creator(
        creator, company, project_competitors(conn, company), model=model, client=client
    )
    creator["dossier"] = dossier
    if dossier["confirmed_by_search"] and not creator.get("verified"):
        creator["verified"] = True
        creator["verified_by"] = "web search"
    count = parse_count(creator.get("followers"))
    source = creator.get("url") if count else None
    if count is None and dossier.get("followers"):
        count = dossier["followers"]["count"]
        source = dossier["followers"]["url"]
    creator["reach"] = {**estimate_reach(count), "source_url": source} if count else None
    # The rate is worked out against the follower count the card shows.
    dossier["engagement"] = engagement_rate(dossier["recent_posts"], count)
    if not creator.get("photo"):
        page = find_own_photo(creator, Path(project_dir))
        if page:
            creator["photo"] = True
            creator["photo_from"] = page
    (Path(project_dir) / COLLABS_FILE).write_text(json.dumps(data, indent=2), encoding="utf-8")
    return creator
