"""Athena's storyline: the client presentation written as an argument.

Three steps, so the deck says something and every number in it is real:

1. **Plan** (one model call): diagnose the brand's situation, pick the growth
   levers worth arguing for, write the thesis, outline the slides, and list the
   facts still missing ("fact needs"), each with a web search query.
2. **Find** (code + web search): run a targeted search for each fact need,
   on customer-talk domains (Reddit, X, TikTok, Instagram) when asked, and
   store what comes back as evidence rows.
3. **Write** (one model call): the slides in a fixed shape modelled on the
   client's own decks: argument titles, big sourced numbers, short cards, a
   "the catch" callout and a picture to find.

Code then checks the slides: a stat whose source is not a real evidence row is
removed, a card or row stating a figure without a real source loses that
figure's sentence, and hedges ("unclear", "not evidenced") are dropped. The
result is stored as a ``storyline`` deliverable that the deck renders.
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Callable
from typing import Any

from agora.llm.base import LLM
from agora.pipeline.brief import format_evidence_snippets
from agora.prompting import RESPONDENT_RULES, render_prompt
from agora.store.deliverables import DeliverableStore
from agora.store.evidence import EvidenceStore
from agora.store.personas import PersonaStore
from agora.store.research import BriefStore
from agora.types import Deliverable, Evidence, new_id

MAX_NEEDS = 8
_EVIDENCE_LIMIT = 60
_FRAMEWORK_CHARS = 1800
_RULES = (
    f"{RESPONDENT_RULES} Facts and numbers must come from the evidence rows. You may "
    "use your knowledge of how the category works to reason about strategy, but never "
    "to supply a fact, figure, date or quote."
)
_ID_RE = re.compile(r"\b(?:E:\s*)?(ev[a-z]?_[A-Za-z0-9_]+)\b")
_FIGURE_RE = re.compile(
    r"[$€£¥]\s?\d|\d+(?:\.\d+)?\s?%"
    r"|\b\d[\d,]*(?:\.\d+)?\s?(?:[kKmMbB]n?|billion|million|x|times)\b"
    r"|\b\d+\s+(?:in|out of)\s+\d+\b|\b\d{2,}[\d,]*\b"
)
_YEAR_RE = re.compile(r"\b(?:19|20)\d{2}\b")
_HEDGE_RE = re.compile(
    r"\b(unclear|not evidenced|cannot be determined|no data|data is not available|"
    r"direction unclear|unknown)\b",
    re.IGNORECASE,
)
_LAYOUTS = {"stats", "cards", "table", "plan"}
_ACTS = ("The situation", "The customers", "The opportunity", "The plan", "The risks")

Search = Callable[[str, list[str] | None], list[Evidence]]


def _research(conn: sqlite3.Connection, company: str) -> str:
    """Everything the model should read: brief, frameworks, personas, evidence."""
    parts: list[str] = []
    brief = BriefStore(conn).latest()
    if brief is not None:
        parts.append("### Market brief\n\n" + brief.markdown[:9000])
    deliverables = DeliverableStore(conn)
    for kind in (
        "swot",
        "competitive_landscape",
        "perceptual_map",
        "porter",
        "ansoff",
        "brand_audit",
    ):
        found = deliverables.latest(kind)
        if found is not None:
            body = found.markdown.split("## Evidence Basis")[0][:_FRAMEWORK_CHARS]
            parts.append(f"### Draft: {kind}\n\n{body}")
    personas = [p for p in PersonaStore(conn).list() if p.status == "active"]
    if personas:
        lines = []
        for p in personas[:8]:
            profile = p.profile or {}
            quote = profile.get("quote") or ""
            lines.append(
                f"- {p.name}: {profile.get('occupation') or ''}; {profile.get('segment') or ''} "
                f"{('“' + str(quote) + '”') if quote else ''}"
            )
        parts.append("### Customer personas (synthetic)\n\n" + "\n".join(lines))
    store = EvidenceStore(conn)
    snippets, _ = format_evidence_snippets(store.recent(limit=_EVIDENCE_LIMIT), _EVIDENCE_LIMIT)
    parts.append("### Evidence rows\n\n" + snippets)
    return "\n\n".join(parts)


def plan(llm: LLM, conn: sqlite3.Connection, company: str) -> dict[str, Any]:
    """Step 1: the diagnosis, thesis, outline and the facts still missing."""
    prompt = render_prompt(
        "storyline_plan",
        company=company,
        rules=_RULES,
        max_needs=str(MAX_NEEDS),
        research=_research(conn, company),
    )
    written = llm.complete_json(prompt, role="writer", required_keys=("thesis", "outline"))
    needs = []
    for need in written.get("fact_needs") or []:
        if not isinstance(need, dict) or not str(need.get("query") or "").strip():
            continue
        domains = [
            str(d).strip().lower()
            for d in need.get("domains") or []
            if re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", str(d).strip().lower())
        ]
        needs.append(
            {
                "question": str(need.get("question") or need["query"]).strip()[:300],
                "query": str(need["query"]).strip()[:200],
                "domains": domains[:4] or None,
            }
        )
    written["fact_needs"] = needs[:MAX_NEEDS]
    return written


def find_facts(
    conn: sqlite3.Connection, needs: list[dict[str, Any]], search: Search
) -> dict[str, int]:
    """Step 2: search for each missing fact and keep what comes back.

    Returns the number of new evidence rows per question.
    """
    store = EvidenceStore(conn)
    found: dict[str, int] = {}
    for need in needs:
        try:
            items = search(need["question"], need.get("domains"))
        except RuntimeError:
            found[need["question"]] = 0
            continue
        for item in items:
            item.meta = {**(item.meta or {}), "fact_need": need["question"]}
        found[need["question"]] = store.add(items)
    return found


def _ids_in(value: Any) -> list[str]:
    return _ID_RE.findall(str(value or ""))


def _has_figure(text: str) -> bool:
    return bool(_FIGURE_RE.search(_YEAR_RE.sub("", text or "")))


def _keep_supported(text: str, sourced: bool) -> str:
    """Drop hedging sentences, and figure sentences when there is no source."""
    sentences = re.split(r"(?<=[.!?])\s+", (text or "").strip())
    kept = [
        s for s in sentences if s and not _HEDGE_RE.search(s) and (sourced or not _has_figure(s))
    ]
    return " ".join(kept).strip()


def _plain(text: str) -> str:
    """No em or en dashes as punctuation (the client's house style)."""
    text = re.sub(r"\s*[—–]\s*(?=\d)", " to ", text)
    return re.sub(r"\s*[—–]\s*", ", ", text).strip(" ,")


def check_slides(
    written: dict[str, Any], valid_ids: set[str]
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Step 3b: keep only what the evidence backs up.

    Returns the cleaned slides and counts of what was removed, so the run can
    report it.
    """
    removed = {"stats": 0, "figures": 0, "hedges": 0, "slides": 0}
    slides: list[dict[str, Any]] = []
    for index, raw in enumerate(written.get("slides") or []):
        if not isinstance(raw, dict) or not str(raw.get("title") or "").strip():
            continue
        stats = []
        for stat in raw.get("stats") or []:
            if not isinstance(stat, dict):
                continue
            source = next((i for i in _ids_in(stat.get("source")) if i in valid_ids), None)
            if source is None:
                removed["stats"] += 1
                continue
            if len(str(stat.get("value") or "").strip()) > 12:
                # "Nearly double digits" is a sentence, not a number for a tile.
                removed["stats"] += 1
                continue
            stats.append(
                {
                    "value": str(stat.get("value") or "").strip(),
                    "label": str(stat.get("label") or "").strip()[:80],
                    "source": source,
                    "trend": stat.get("trend")
                    if stat.get("trend") in ("up", "down", "flat")
                    else None,
                }
            )

        def clean_item(item: dict[str, Any], fields: tuple[str, ...]) -> dict[str, Any] | None:
            source = next((i for i in _ids_in(item.get("source")) if i in valid_ids), None)
            out: dict[str, Any] = {"source": source}
            for name in fields:
                original = str(item.get(name) or "").strip()
                kept = _keep_supported(original, source is not None)
                if kept != original:
                    removed["figures" if _has_figure(original) else "hedges"] += 1
                out[name] = kept[:240]
            return out if any(out[f] for f in fields) else None

        cards = [
            c
            for c in (
                clean_item(item, ("heading", "body"))
                for item in raw.get("cards") or []
                if isinstance(item, dict)
            )
            if c and c["body"]
        ]
        for card, item in zip(
            cards, [i for i in raw.get("cards") or [] if isinstance(i, dict)], strict=False
        ):
            tag = str(item.get("tag") or "").strip()
            card["tag"] = tag if tag and tag.lower() != "null" else None
        rows = [
            r
            for r in (
                clean_item(item, ("label", "what", "so_what"))
                for item in raw.get("rows") or []
                if isinstance(item, dict)
            )
            if r and (r["what"] or r["so_what"])
        ]
        callout = raw.get("callout") if isinstance(raw.get("callout"), dict) else {}
        callout_text = _keep_supported(
            str(callout.get("text") or ""), bool(_ids_in(callout.get("text")))
        )
        title = str(raw["title"]).strip()
        if _HEDGE_RE.search(title):
            removed["hedges"] += 1
            title = re.sub(_HEDGE_RE, "", title).strip(" :—-")
        if not (stats or cards or rows):
            removed["slides"] += 1
            continue
        act = str(raw.get("act") or "")
        layout = str(raw.get("layout") or "cards")
        slides.append(
            {
                "id": str(raw.get("id") or f"s{index + 1}"),
                "act": act if act in _ACTS else "",
                "title": title[:90],
                "lede": _keep_supported(str(raw.get("lede") or ""), False)[:220],
                "layout": layout if layout in _LAYOUTS else "cards",
                "stats": stats[:3],
                "cards": cards[:4],
                "rows": rows[:5],
                "callout": {
                    "label": str(callout.get("label") or "So what").strip()[:20],
                    "text": callout_text[:220],
                }
                if callout_text
                else None,
                "image": str(raw.get("image") or "").strip()[:80] or None,
                "sources": sorted(
                    {s["source"] for s in stats}
                    | {c["source"] for c in cards if c["source"]}
                    | {r["source"] for r in rows if r["source"]}
                ),
            }
        )
    for slide in slides:
        for key in ("title", "lede"):
            slide[key] = _plain(slide[key])
        for item in [*slide["stats"], *slide["cards"], *slide["rows"]]:
            for key, value in item.items():
                if isinstance(value, str) and key not in ("source", "value"):
                    item[key] = _plain(value)
        if slide["callout"]:
            slide["callout"]["text"] = _plain(slide["callout"]["text"])
    return slides, removed


def write(
    llm: LLM, conn: sqlite3.Connection, company: str, plan_: dict[str, Any]
) -> dict[str, Any]:
    """Step 3: the slides, from the plan and the now-fuller research."""
    plan_text = json.dumps(
        {k: plan_.get(k) for k in ("situation", "thesis", "levers", "outline")}, indent=1
    )
    prompt = render_prompt(
        "storyline_write",
        company=company,
        rules=_RULES,
        plan=plan_text,
        research=_research(conn, company),
    )
    return llm.complete_json(prompt, role="writer", required_keys=("slides",))


def build_storyline(
    llm: LLM,
    conn: sqlite3.Connection,
    company: str,
    search: Search | None = None,
    log: Callable[[str], None] = print,
) -> Deliverable:
    """Plan, find the missing facts, write and check; store the storyline."""
    log("  Planning the argument ...")
    plan_ = plan(llm, conn, company)
    log(f"  Thesis: {plan_.get('thesis', '')}")
    found: dict[str, int] = {}
    if search is not None and plan_["fact_needs"]:
        log(f"  Looking for {len(plan_['fact_needs'])} missing fact(s) ...")
        found = find_facts(conn, plan_["fact_needs"], search)
        for question, count in found.items():
            log(f"    {count} new source(s): {question}")
    log("  Writing the slides ...")
    written = write(llm, conn, company, plan_)
    valid = {e.id for e in EvidenceStore(conn).recent(limit=max(1, EvidenceStore(conn).count()))}
    slides, removed = check_slides(written, valid)
    log(
        f"  {len(slides)} slide(s) kept; removed {removed['stats']} unsourced number(s), "
        f"{removed['figures']} unsourced figure sentence(s), {removed['hedges']} hedge(s)."
    )
    markdown = "\n\n".join(
        [
            f"# {company}: the storyline",
            f"**Thesis:** {written.get('thesis') or plan_.get('thesis', '')}",
        ]
        + [
            f"## {s['title']}\n\n{s['lede']}\n\n"
            + "\n".join(f"- {c['heading']}: {c['body']}" for c in s["cards"])
            for s in slides
        ]
    )
    deliverable = Deliverable(
        id=new_id("del"),
        kind="storyline",
        markdown=markdown,
        gate={},
        meta={
            "thesis": written.get("thesis") or plan_.get("thesis"),
            "situation": plan_.get("situation"),
            "levers": plan_.get("levers") or [],
            "fact_needs": plan_["fact_needs"],
            "facts_found": found,
            "removed": removed,
            "slides": slides,
        },
    )
    DeliverableStore(conn).save(deliverable)
    return deliverable
