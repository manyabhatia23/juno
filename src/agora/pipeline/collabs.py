"""Nora's influencer collaboration ideas: creator types grounded in the research.

The model proposes creator archetypes per persona. Code then checks what it
can: persona ids must exist, citations must name evidence rows that were
shown, a named creator is kept only if the name really appears in the cited
row, and search links are built here from the suggested terms. Ideas are saved
as ``collabs.json`` in the project folder.
"""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any
from urllib.parse import quote, quote_plus

from agora.llm.base import LLM
from agora.prompting import UNTRUSTED_RULES, fence_data, render_prompt
from agora.store.evidence import EvidenceStore
from agora.store.personas import PersonaStore
from agora.store.research import BriefStore
from agora.types import new_id, utcnow

COLLABS_FILE = "collabs.json"
_E_RE = re.compile(r"\[E:\s*([A-Za-z0-9_]+)\]")
_EVIDENCE_ROWS = 25
_PLATFORMS = {"instagram": "Instagram", "tiktok": "TikTok", "youtube": "YouTube"}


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


def draft_collabs(llm: LLM, conn: sqlite3.Connection, project_dir: Path) -> dict[str, Any]:
    """Ask Nora for creator ideas, check them in code, save and return them.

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
    prompt = render_prompt(
        "collab_ideas",
        company=brief.company,
        untrusted_rules=UNTRUSTED_RULES,
        brief=fence_data(brief.markdown[:6000], "BRIEF"),
        personas=fence_data(_persona_lines(personas), "PERSONAS"),
        evidence=fence_data(
            "\n\n".join(f"[E:{r.id}] {r.title or ''}\n{r.text[:700]}" for r in rows), "EVIDENCE"
        ),
    )
    written = llm.complete_json(prompt, role="writer", required_keys=("ideas",))
    names = {p.id: p.name for p in personas}
    ideas: list[dict[str, Any]] = []
    for raw in written.get("ideas") or []:
        if not isinstance(raw, dict) or not str(raw.get("archetype", "")).strip():
            continue
        why = str(raw.get("why", "")).strip()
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
        platform = _PLATFORMS.get(str(raw.get("platform", "")).strip().lower(), "Instagram")
        terms = [str(t) for t in raw.get("search_terms") or [] if str(t).strip()]
        ideas.append(
            {
                "id": new_id("col"),
                "archetype": str(raw["archetype"]).strip()[:120],
                "platform": platform,
                "follower_range": str(raw.get("follower_range", "")).strip()[:40],
                "persona_ids": persona_ids,
                "persona_names": [names[pid] for pid in persona_ids],
                "why": why,
                "evidence_ids": cited,
                "formats": [str(f) for f in raw.get("formats") or []][:4],
                "hooks": [str(h) for h in raw.get("hooks") or []][:3],
                "search": search_links(terms),
                "named_creators": named,
            }
        )
    data = {"created_at": utcnow(), "ideas": ideas}
    (Path(project_dir) / COLLABS_FILE).write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data
