"""The research as a short presentation: slide data built in code, no model calls.

:func:`build_deck` reads what a project already holds (the latest brief, the
SWOT and PESTLE drafts, the evidence and its quality tiers, segments and
personas, the language bank, the latest A/B test) and returns a list of
slides. The web UI renders those slides with charts; :func:`render_pptx`
writes the same slides to a PowerPoint file with native, editable charts.
Every number on a slide is counted here, never written by a model.
"""

from __future__ import annotations

import io
import re
import sqlite3
from collections import Counter
from datetime import date
from functools import partial
from typing import Any

from agora.moments import upcoming_moments
from agora.sources.cite import short_citation
from agora.sources.quality import TIER_LABELS, TIER_ORDER, UNRATED, domain_of, evidence_tier
from agora.store.ab_tests import ABTestStore
from agora.store.deliverables import DeliverableStore
from agora.store.evidence import EvidenceStore
from agora.store.language import LanguageStore
from agora.store.personas import PersonaStore
from agora.store.research import BriefStore, SegmentStore

_CITE_RE = re.compile(r"\s*\[(?:E:[^\]]*|\d+)\]")
_ASSUMPTION_RE = re.compile(r"\s*\[assumption:[^\]]*\]", re.IGNORECASE)
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
_MAX_BULLET = 170
_ISO_DATE_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}/\d{1,2}/\d{2,4}\b")
_PESTLE = ("political", "economic", "social", "technological", "legal", "environmental")
_FORCES = (
    "competitive rivalry",
    "threat of new entrants",
    "threat of substitutes",
    "buyer power",
    "supplier power",
)
_ANSOFF = (
    ("market penetration", "Existing products, existing markets"),
    ("product development", "New products, existing markets"),
    ("market development", "Existing products, new markets"),
    ("diversification", "New products, new markets"),
)
# Frameworks Athena can draft from desk research alone, in deck order.
DESK_FRAMEWORKS: tuple[str, ...] = (
    "swot",
    "pestle",
    "porter",
    "perceptual_map",
    "ansoff",
    "bcg",
    "brand_audit",
)
_INTENSITY_RE = re.compile(r"intensity:\s*(low|medium|high|unclear)", re.IGNORECASE)


def clean(text: str) -> str:
    """Drop citation tags and inline assumption notes; collapse whitespace."""
    text = _ASSUMPTION_RE.sub("", _CITE_RE.sub("", text))
    return re.sub(r"\s+", " ", text.replace("**", "")).strip()


# Words that end in a full stop without ending the sentence.
_ABBREVIATIONS = frozenset(
    "inc ltd co corp plc llc vs etc eg ie mr mrs ms dr st no approx dept est jr sr".split()
)
_BOUNDARY_RE = re.compile(r"[.!?][\"'”’)]?\s+")
# Lines that only say what is missing; they are kept for the gaps slide.
_FILLER_RE = re.compile(
    r"^(not evidenced|no evidence|direction cannot be determined|cannot be determined|"
    r"direction (?:is )?unclear|direction unknown|unclear|unknown|none found|n/a|"
    r"data (?:is )?not (?:available|there))\b",
    re.IGNORECASE,
)
_META_RE = re.compile(
    r"evidence (base|is|was|here)|\bexcerpts?\b|\btruncated\b|not evidenced|"
    r"\bthe sources? (do|does|did|lack)|\blacks\b|synthetic panel",
    re.IGNORECASE,
)


# Encyclopedia openers that tell a client nothing new.
_GENERIC_RE = re.compile(
    r"\b(operates in|is an? (american|global|multinational|leading)|was founded|"
    r"the topic matters|this (brief|report|analysis) (covers|looks)|headquartered)\b",
    re.IGNORECASE,
)


def split_sentences(text: str) -> list[str]:
    """Sentences of ``text``, keeping "U.S.", "Inc." and "e.g." intact."""
    out: list[str] = []
    start = 0
    for match in _BOUNDARY_RE.finditer(text):
        end = match.start() + 1
        before = text[start:end].rsplit(" ", 1)[-1].lower().strip("(\"'“")
        after = text[match.end() : match.end() + 1]
        if re.fullmatch(r"(?:[a-z]\.){1,3}", before) or before.rstrip(".") in _ABBREVIATIONS:
            continue
        if after and not (after.isupper() or after.isdigit() or after in "\"'“‘("):
            continue
        out.append(text[start : match.end()].strip())
        start = match.end()
    tail = text[start:].strip()
    if tail:
        out.append(tail)
    return out


_HEDGE_PHRASE_RE = re.compile(
    r"[;,.]?\s*\(?(?:the )?direction (?:is )?(?:unclear|unknown|cannot be determined)\)?",
    re.IGNORECASE,
)


# Notes the writer left about its own material, never a finding.
_NOTE_ABOUT_SOURCES_RE = re.compile(
    r"\b(?:the )?evidence (?:has|contains|shows|gives|offers) no\b|"
    r"\bno data on\b|\bnot evidenced\b|\bexcerpt\b.*\bcut off\b|"
    r"\bdoes not (?:explain|cover|show|say)\b|\bcannot be (?:linked|reconciled|interpreted)\b|"
    r"\bnot reconciled\b|\bno evidence rows?\b|\bnone of the evidence\b|"
    r"\bevidence rows? contains? no\b|\bevidence supplied does not\b|"
    r"\bcannot be (?:assessed|determined|stated)\b|\babsence of evidence\b|"
    r"\bshould not be read as\b|\bnot tied to any evidence\b|\bexcluded here\b|"
    r"\banonymous, unquantified\b|^risk level\b",
    re.IGNORECASE,
)


def without_notes(text: str) -> str:
    """A finding with the writer's asides about its sources taken out."""
    text = re.sub(r"\s*\([^)]*\bcut off\b[^)]*\)", "", text)
    text = re.sub(r"^\W*evidence it is plausible\W+", "", text, flags=re.I)
    kept = [s for s in split_sentences(text) if not _NOTE_ABOUT_SOURCES_RE.search(clean(s))]
    joined = " ".join(kept)
    return joined[:1].upper() + joined[1:]


def is_filler(text: str) -> bool:
    """True for a line that only says something is missing."""
    if not without_notes(text).strip():
        return True
    stripped = _HEDGE_PHRASE_RE.sub("", clean(text)).strip(" .;")
    label, colon, rest = stripped.partition(":")
    hedged = stripped != clean(text).strip(" .;")
    if hedged and (len(stripped) < 12 or (colon and not rest.strip(" .;"))):
        return True
    body = clean(text)
    label, _, rest = body.partition(":")
    return bool(
        _FILLER_RE.match(body) or (rest and len(label) < 60 and _FILLER_RE.match(rest.strip()))
    )


def shorten(text: str, limit: int = _MAX_BULLET) -> str:  # noqa: ARG001
    """The first sentence, whole, for a slide line."""
    text = _HEDGE_PHRASE_RE.sub("", clean(text)).strip()
    first = (split_sentences(text) or [""])[0]
    # Slides fit their text, so a line is never cut off with dots.
    return first


def sections(markdown: str) -> dict[str, str]:
    """Map each heading (lower-cased, any level) to the text under it.

    A repeated heading keeps its first non-empty body.
    """
    found: dict[str, list[str]] = {}
    current: str | None = None
    for line in markdown.splitlines():
        match = _HEADING_RE.match(line.strip())
        if match:
            current = match.group(2).strip().lower()
            if current in found and "".join(found[current]).strip():
                current = f"{current} (again)"
            found.setdefault(current, [])
            continue
        if current is not None:
            found[current].append(line)
    return {key: "\n".join(lines).strip() for key, lines in found.items()}


# A figure worth checking: money, a percentage, or a number that isn't a year.
_FIGURE_RE = re.compile(
    r"[$€£¥]\s?\d|\d+(?:\.\d+)?\s?%|(?<![A-Za-z\d./:-])(?!(?:19|20)\d\d\b)\d[\d,]*(?:\.\d+)?(?![\d/:-])"
)
_TAG_RE = re.compile(r"\[(?:E:[^\]]+|\d+)\]")


def flagged(raw: str, limit: int = _MAX_BULLET) -> str:
    """The first sentence of ``raw`` for a slide, or "" when it states a figure
    with no citation tag in that sentence.

    The model writes ``[E:id]`` beside every sourced fact; the slides drop the
    tags, so this is the last chance to keep unsourced figures off them.
    """
    first = (split_sentences(_ASSUMPTION_RE.sub("", raw).strip()) or [""])[0]
    short = shorten(first, limit)
    body = _ISO_DATE_RE.sub("", clean(first))
    if short and _FIGURE_RE.search(body) and not _TAG_RE.search(first):
        # A figure with no source doesn't go in front of a client at all.
        return ""
    return short


def bullets(body: str, limit: int = 5) -> list[str]:
    """The list items in a section (or its sentences when it has none), shortened."""
    items = [
        line.strip()[2:] for line in body.splitlines() if line.strip().startswith(("- ", "* "))
    ]
    if not items:
        items = [s for s in split_sentences(_ASSUMPTION_RE.sub("", body)) if len(clean(s)) > 20]
    out: list[str] = []
    for item in items:
        if is_filler(item):
            continue
        short = flagged(without_notes(item))
        if short and short not in out:
            out.append(short)
        if len(out) >= limit:
            break
    return out


def _first_section(found: dict[str, str], *names: str) -> str:
    for name in names:
        for key, body in found.items():
            if key.startswith(name) and body.strip():
                return body
    return ""


def _gate_note(deliverable: Any) -> str | None:
    verdict = (deliverable.gate or {}).get("verdict")
    if verdict == "BLOCK":
        return "Draft: did not pass the quality check, so treat as a starting point."
    return None


_OPTION_RE = re.compile(r"^\*\*Option\s+\d+:\s*(.+?)\*\*\s*$", re.IGNORECASE)
_FIELD_RE = re.compile(r"^[-*]\s+(evidence it is plausible|main risk|relative risk):\s*(.*)$", re.I)
_LEVELS = {"low": 1, "low to medium": 2, "medium": 3, "medium to high": 4, "high": 5}


def _level(text: str) -> str:
    """'Low', 'Medium', 'High' (or a range) from a 'Relative risk' value."""
    words = clean(text).lower().rstrip(".")
    for name in sorted(_LEVELS, key=len, reverse=True):
        if words.startswith(name):
            return name.capitalize()
    return "Unrated"


def growth_options(markdown: str) -> list[dict[str, Any]]:
    """Each Ansoff option with its route, why it could work, its risk and level.

    Options whose only support is "Not evidenced" are dropped; they belong on
    the gaps slide, not in front of a client.
    """
    options: list[dict[str, Any]] = []
    for route, _detail in _ANSOFF:
        body = sections(markdown).get(route, "")
        current: dict[str, Any] | None = None
        for raw in body.splitlines():
            line = raw.strip()
            option = _OPTION_RE.match(line)
            if option:
                current = {"route": route.capitalize(), "title": clean(option.group(1)).rstrip(".")}
                options.append(current)
                continue
            field = _FIELD_RE.match(line)
            if field and current is not None:
                key = field.group(1).lower()
                if key.startswith("evidence"):
                    current["why"] = "" if is_filler(field.group(2)) else flagged(field.group(2))
                elif key == "main risk":
                    current["risk"] = flagged(field.group(2))
                else:
                    current["level"] = _level(field.group(2))
    kept = [o for o in options if o.get("why")]
    for option in kept:
        option.setdefault("risk", "")
        option.setdefault("level", "Unrated")
    return sorted(kept, key=lambda o: _LEVELS.get(o["level"].lower(), 9))


def recommended_moves(markdown: str, limit: int = 6) -> list[dict[str, str]]:
    """The numbered 'Recommended sequence' as {title, detail} moves."""
    body = _first_section(sections(markdown), "recommended sequence", "recommendation")
    moves: list[dict[str, str]] = []
    for raw in body.splitlines():
        match = re.match(r"^\d+\.\s+\*\*(.+?)\*\*\s*(.*)$", raw.strip())
        if match:
            detail = re.sub(r"\((?:[a-z ]+, )?option \d+\)|\([a-z ]+\)$", "", clean(match.group(2)))
            detail = shorten(re.sub(r"\s+([.,;:])", r"\1", detail).strip(), 150)
            moves.append(
                {
                    "title": clean(match.group(1)).rstrip("."),
                    "detail": detail[:1].upper() + detail[1:],
                }
            )
        if len(moves) >= limit:
            break
    return moves


def _headline(found: dict[str, str], ansoff: Any) -> dict[str, Any] | None:
    """The executive summary: what matters, without notes about the evidence."""
    body = _first_section(found, "key findings", "executive summary", "summary")
    items = [
        b for b in bullets(body, limit=10) if not (_META_RE.search(b) or _GENERIC_RE.search(b))
    ][:4]
    route = None
    if ansoff is not None:
        summary = _first_section(sections(ansoff.markdown), "summary")
        match = re.search(r"\*\*(Recommended[^*]+)\*\*", summary)
        if match:
            route = clean(match.group(1)).rstrip(".")
    if not items and not route:
        return None
    return {"kind": "headline", "title": "The headline", "items": items, "callout": route}


def build_deck(
    conn: sqlite3.Connection,
    visuals: dict[str, Any] | None = None,
    market: str | None = None,
    today: date | None = None,
) -> dict[str, Any]:
    """Assemble the presentation for a project's latest research.

    The story runs headline → portfolio → opportunities → risks → what to do,
    then the customers and frameworks that back it, with how it was built and
    the sources at the back.

    Parameters
    ----------
    visuals
        Pictures found on the web for this company (see
        :func:`agora.images.hunt_brand_images`); adds a portfolio slide and a
        cover picture when given.

    Returns
    -------
    dict
        ``{"company", "created_at", "slides": [...], "missing_frameworks"}``.
        ``slides`` is empty when the project has no brief yet.
    """
    brief = BriefStore(conn).latest()
    if brief is None:
        return {"company": None, "created_at": None, "slides": [], "missing_frameworks": []}
    company = brief.company.split(":")[0].strip()
    if company == company.lower():
        company = company.title()
    found = sections(brief.markdown)
    store = EvidenceStore(conn)
    evidence = store.recent(limit=max(1, store.count()))
    visuals = visuals or {}
    portfolio = visuals.get("portfolio") or {}
    # Prefer the company's own spelling ("McDonald's") when it is the same name.
    official = str(portfolio.get("name") or "")
    if re.sub(r"[^a-z0-9]", "", official.lower()) == re.sub(r"[^a-z0-9]", "", company.lower()):
        company = official
    official_site = visuals.get("official") or {}
    deliverables = DeliverableStore(conn)
    swot = deliverables.latest("swot")
    swot_parts = sections(swot.markdown) if swot is not None else {}
    ansoff = deliverables.latest("ansoff")
    porter = deliverables.latest("porter")

    tiers = Counter(evidence_tier(item, brand=company) for item in evidence)
    domains = Counter(
        domain_of(getattr(item, "url", None)) or item.source_type for item in evidence
    )
    slides: list[dict[str, Any]] = [
        {
            "kind": "title",
            "title": company,
            "subtitle": (
                f"Product research · made by {portfolio['maker']}"
                if portfolio.get("kind") == "product" and portfolio.get("maker")
                else "Growth opportunities, risks and customers"
            ),
            "logo": portfolio.get("logo"),
            "image": _cover_image(official_site),
            "facts": [
                {"label": "sources read", "value": len(evidence)},
                {"label": "websites", "value": len(domains)},
                {
                    "label": "personas",
                    "value": sum(1 for p in PersonaStore(conn).list() if p.status == "active"),
                },
            ],
        }
    ]

    storyline = deliverables.latest("storyline")
    story = list((storyline.meta or {}).get("slides") or []) if storyline is not None else []
    if story:
        # Athena's argued storyline leads; the frameworks become the appendix.
        for item in story:
            cited = [e for i in item.get("sources") or [] if (e := store.get(i)) is not None]
            slides.append(
                {
                    **item,
                    "kind": "story",
                    "source_list": [
                        {
                            "id": e.id,
                            "label": re.sub(
                                r" \([^)]*\)$",
                                "",
                                short_citation(e.title, e.url, e.source_type, [company]),
                            ),
                            "url": e.url,
                            "domain": domain_of(e.url) or e.source_type,
                        }
                        for e in cited
                    ],
                    "products": _product_shots(item.get("products") or [], official_site),
                    # Named products with no picture on the site still get a tile.
                    "unpictured": [
                        name
                        for name in item.get("products") or []
                        if not _product_shots([name], official_site)
                    ],
                }
            )
    else:
        headline = _headline(found, ansoff)
        if headline:
            slides.append(headline)

    moments = upcoming_moments(market, today)
    if moments:
        slides.append(
            {
                "kind": "moments",
                "act": "The opportunity",
                "title": "Dates to plan around",
                "items": moments,
                "market": market,
            }
        )

    catalog = [p for p in portfolio.get("products") or [] if p.get("name")][:30]
    range_title = (
        f"{company} and the {portfolio['maker']} range"
        if portfolio.get("kind") == "product" and portfolio.get("maker")
        else "The range"
    )
    if official_site.get("lines"):
        site = domain_of(official_site.get("page")) or "the company's website"
        slides.append(
            {
                "kind": "portfolio",
                "categories": [
                    {
                        "name": line["name"],
                        "items": [i["name"] for i in line["items"][:4]],
                        "image": line["items"][0]["image"],
                        "source_url": line["items"][0].get("source_url"),
                    }
                    for line in official_site["lines"]
                ],
                "title": range_title,
                "caption": f"Product lines and pictures from {site}.",
                "products": [],
                "source_url": official_site.get("page"),
            }
        )
    elif catalog:
        # No readable site: the lines by name, without borrowed photos.
        slides.append(
            {
                "kind": "portfolio",
                "categories": [{**line, "image": None} for line in product_lines(catalog)],
                "title": range_title,
                "caption": "Product lines listed on Wikidata.",
                "products": [{**p, "image": None} for p in catalog],
                "source_url": portfolio.get("wikidata"),
            }
        )

    if not story:
        # Opportunities: the evidenced Ansoff options first, else the SWOT's.
        options = growth_options(ansoff.markdown) if ansoff is not None else []
        if options:
            slides.append(
                {
                    "kind": "opportunities",
                    "title": "Where growth can come from",
                    "items": options[:6],
                    "note": _gate_note(ansoff),
                }
            )
        elif swot_parts.get("opportunities"):
            slides.append(
                {
                    "kind": "bullets",
                    "title": "Where growth can come from",
                    "items": bullets(swot_parts["opportunities"], limit=5),
                }
            )
        risks = _risks(swot_parts, porter)
        if risks:
            slides.append({"kind": "risks", "title": "Risks to watch", "items": risks})
        moves = recommended_moves(ansoff.markdown) if ansoff is not None else []
        if moves:
            slides.append({"kind": "moves", "title": "What we recommend", "items": moves})
        else:
            so_what = bullets(swot_parts.get("so what", ""), limit=5)
            if so_what:
                slides.append({"kind": "bullets", "title": "What we recommend", "items": so_what})

    people = [p for p in PersonaStore(conn).list() if p.status == "active"]
    segment_names = {s.id: s.name for s in SegmentStore(conn).list_by_brief(brief.id)}
    if people:
        slides.append(
            {
                "kind": "people",
                "title": "Who we're talking to",
                "items": [
                    {
                        "id": p.id,
                        "name": p.name,
                        "age": (p.profile or {}).get("age"),
                        "occupation": _text_of((p.profile or {}).get("occupation")),
                        "segment": segment_names.get(p.segment_id or "", ""),
                        "quote": _text_of((p.profile or {}).get("quote"))[:160],
                        "profile": {
                            k: (p.profile or {}).get(k)
                            for k in ("gender", "appearance", "age", "hobbies", "occupation")
                        },
                    }
                    for p in people[:6]
                ],
                "caption": (
                    "Synthetic customers built from the research; talk to them in the Agora."
                ),
            }
        )

    if swot is not None:
        quadrants = {
            name: bullets(swot_parts.get(name, ""), limit=4)
            for name in ("strengths", "weaknesses", "opportunities", "threats")
        }
        if any(quadrants.values()):
            slides.append(
                {"kind": "swot", "title": "SWOT", "quadrants": quadrants, "note": _gate_note(swot)}
            )

    pestle = deliverables.latest("pestle")
    if pestle is not None:
        parts = sections(pestle.markdown)
        factors = [
            {
                "name": name.capitalize(),
                "items": bullets(_first_section(parts, name), limit=2),
            }
            for name in _PESTLE
        ]
        if any(f["items"] for f in factors):
            slides.append(
                {
                    "kind": "pestle",
                    "title": "PESTLE",
                    "factors": factors,
                    "note": _gate_note(pestle),
                }
            )

    slides.extend(_framework_slides(deliverables, company))

    phrases = LanguageStore(conn).list()
    if phrases:
        sentiment = Counter(p["sentiment"] for p in phrases)
        quotes = sorted(phrases, key=lambda p: -p["word_count"])
        slides.append(
            {
                "kind": "voices",
                "title": "In their own words",
                "chart": {
                    "type": "donut",
                    "title": "Tone of what customers say",
                    "data": [
                        {"label": name.capitalize(), "value": count}
                        for name, count in sentiment.most_common()
                    ],
                },
                "quotes": [p["text"] for p in quotes if p["word_count"] <= 22][:3],
            }
        )

    # The storyline is a snapshot of the company; tests live in Vera's room.
    tests = ABTestStore(conn).list()
    if tests and not story:
        test = tests[0]
        results = test.result.get("results") or []
        texts = {chr(65 + i): text for i, text in enumerate(test.variants)}
        readiness = (test.result.get("readiness") or {}).get("label")
        slides.append(
            {
                "kind": "abtest",
                "title": "What the panel preferred",
                "caption": (
                    f"Average score out of 5 from {len(test.persona_ids)} personas"
                    + (f". Readiness: {readiness}." if readiness else ".")
                ),
                "chart": {
                    "type": "bar",
                    "title": test.label,
                    "data": [
                        {
                            "label": f"{r.get('letter')}: "
                            + shorten(texts.get(r.get("letter"), ""), 60),
                            "value": round(float(r.get("mean") or 0), 2),
                        }
                        for r in sorted(results, key=lambda r: r.get("rank") or 99)
                    ],
                },
            }
        )

    gaps = [shorten(g, 150) for g in (brief.meta or {}).get("evidence_gaps") or []][:4]
    # A finished storyline has argued its way past these; they're notes to the writer.
    if gaps and not story:
        slides.append({"kind": "bullets", "title": "What we still don't know", "items": gaps})

    if evidence:
        ordered = [t for t in (*TIER_ORDER, UNRATED) if tiers.get(t)]
        rank = {t: i for i, t in enumerate((*TIER_ORDER, UNRATED))}
        # Best sources first: official, then news and trade press, then the rest.
        ranked = _varied_sources(sorted(
            [e for e in evidence if e.url],
            key=lambda e: rank.get(evidence_tier(e, brand=company), 99),
        ))
        slides.append(
            {
                "kind": "chart",
                "title": "How this was built",
                "caption": (
                    f"{len(evidence)} sources from {len(domains)} websites; all are on the next "
                    "slide. Forums and review sites are what customers report, not verified fact."
                ),
                "charts": [
                    {
                        "type": "bar",
                        "title": "Source quality",
                        "data": [
                            {"label": TIER_LABELS.get(t, t).capitalize(), "value": tiers[t]}
                            for t in ordered
                        ],
                    },
                ],
                "top_sources": [
                    {
                        "label": short_citation(e.title, e.url, e.source_type, [company]),
                        "url": e.url,
                    }
                    for e in ranked[:8]
                ],
            }
        )
        slides.append(
            {
                "kind": "sources",
                "title": "Sources",
                "items": [
                    {
                        "title": short_citation(item.title, item.url, item.source_type, [company]),
                        "headline": (item.title or "")[:110],
                        "domain": domain_of(item.url) or item.source_type,
                        "tier": TIER_LABELS.get(evidence_tier(item, brand=company), "unrated"),
                        "url": item.url,
                    }
                    for item in ranked[:18]
                ],
            }
        )

    vary_slides(slides)
    logos = visuals.get("logos") or {}
    squash = {re.sub(r"[^a-z0-9]", "", k.lower()): v for k, v in logos.items()}
    # The company on its own map, whichever spelling the map uses.
    if portfolio.get("logo"):
        squash[re.sub(r"[^a-z0-9]", "", company.lower())] = portfolio["logo"]
    for number, slide in enumerate(slides, start=1):
        slide["number"] = number
        slide["act"] = slide.get("act") or _ACTS.get(slide["kind"], "")
        if story and slide["kind"] in ("swot", "pestle", "forces", "matrix", "bullets"):
            slide["act"] = "Appendix: the analysis"
        if slide["title"] in _APPENDIX:
            slide["act"] = "Appendix"
        elif slide["title"] in ("What we recommend", "Where growth can come from"):
            slide["act"] = "The strategy"
        if slide["kind"] == "scatter" and slide["title"] == "Where the brands sit":
            # Brands drawn as their logos, the way positioning maps are presented.
            slide["logos"] = {
                p["label"]: squash[key]
                for p in slide["points"]
                if (key := re.sub(r"[^a-z0-9]", "", p["label"].lower())) in squash
            }
    have = {d.kind for d in deliverables.list()}
    return {
        "logo": portfolio.get("logo"),
        "company": company,
        # Researched before the storyline existed: the app offers an update.
        "outdated": not story or bool({"porter", "perceptual_map", "ansoff"} - have),
        "created_at": brief.created_at,
        "slides": slides,
        "missing_frameworks": [kind for kind in DESK_FRAMEWORKS if kind not in have],
    }


# The act each slide belongs to, shown as a small eyebrow above its title.
_ACTS = {
    "headline": "The situation",
    "portfolio": "The situation",
    "opportunities": "The strategy",
    "risks": "The strategy",
    "moves": "The strategy",
    "segments": "The customers",
    "people": "The customers",
    "voices": "The customers",
    "abtest": "The customers",
    "swot": "The market",
    "pestle": "The market",
    "forces": "The market",
    "scatter": "The market",
    "matrix": "The market",
    "bullets": "The market",
    "chart": "Appendix",
    "sources": "Appendix",
}
_APPENDIX = ("What we still don't know", "How this was built")


_REGIONAL_RE = re.compile(
    r"\b(?:sold |served |available )?in (?:france|japan|india|germany|israel|iceland|hong kong|"
    r"china|taiwan|singapore|canada|australia|the philippines|philippines|korea|south korea|"
    r"the middle east|middle east|arab|malaysia|indonesia|thailand|mexico|brazil|italy|spain|"
    r"the netherlands|austria|switzerland|sweden|norway|finland|new zealand|south africa)\b",
    re.IGNORECASE,
)
_LINES = (
    ("Burgers", r"burger|\bmac\b|big mac|quarter pounder|cheeseburger|hamburger|mcdouble|big arch"),
    ("Chicken and fish", r"chicken|nugget|tender|wing|fish|filet"),
    ("Breakfast", r"breakfast|mcmuffin|griddle|hash brown|hotcake|pancake|egg"),
    ("Desserts and shakes", r"dessert|mcflurry|sundae|shake|pie|cone|ice cream|turnover|cookie"),
    ("Drinks and coffee", r"drink|coffee|mccaf|latte|soda|beverage|frapp|smoothie|tea\b|cola"),
    ("Sides and wraps", r"fries|wrap|salad|side\b|snack|veggie|vegan|plant"),
)


def product_lines(products: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The range as product lines ("Burgers: Big Mac, Quarter Pounder…").

    Regional one-offs (sold only in Japan, France, India…) are left out, and
    items that fit no line are shown as their own tiles, which suits brands
    whose catalogue is already a list of categories (vacuums, hair dryers).
    """
    core = [p for p in products if not _REGIONAL_RE.search(p.get("description") or "")]
    lines: dict[str, list[dict[str, Any]]] = {}
    loose: list[dict[str, Any]] = []
    for product in core:
        text = f"{product['name']} {product.get('description') or ''}".lower()
        line = next((name for name, pattern in _LINES if re.search(pattern, text)), None)
        if line:
            lines.setdefault(line, []).append(product)
        else:
            loose.append(product)
    out = []
    for name, _ in _LINES:
        items = lines.get(name) or []
        if not items:
            continue
        pictured = next((p for p in items if p.get("image")), items[0])
        out.append(
            {
                "name": name,
                "items": [p["name"] for p in items[:4]],
                "image": pictured.get("image"),
                "source_url": pictured.get("source_url"),
            }
        )
    if len(out) >= 2:
        # Real product lines exist; one-offs that fit none of them are noise.
        return out
    out = []
    for product in core[:8]:
        out.append(
            {
                "name": product["name"][:1].upper() + product["name"][1:],
                "items": [],
                "image": product.get("image"),
                "source_url": product.get("source_url"),
            }
        )
    return out


# Words that say what kind of pack something is, not which product it is.
_PACK_WORDS = {"the", "a", "kit", "set", "trio", "duo", "pair", "mini", "pack", "bundle", "edit"}


def _product_shots(names: list[str], official: dict[str, Any]) -> list[dict[str, Any]]:
    """Pictures from the company's own site for the products a slide names.

    The site's wording often differs ("Peptide Lip Tint Set" against "the lip
    tint set"). Limited sets may not be listed at all: those show the site's
    closest product, and ``photo_of`` says which one it really is.
    """
    words = lambda text: set(re.findall(r"[a-z0-9]+", text.lower())) - _PACK_WORDS  # noqa: E731
    items = [p for p in official.get("items") or [] if p.get("name") and p.get("image")]
    shots = []
    for name in names:
        wanted = words(name)
        # Exact names first: "Peptide Lip Tint Set" is "the peptide lip tint set".
        full = lambda text: set(re.findall(r"[a-z0-9]+", text.lower())) - {"the", "a"}  # noqa: E731
        scored = sorted(
            items,
            key=lambda p: (not full(name) <= full(p["name"]), -len(wanted & words(p["name"]))),
        )
        found = scored[0] if scored and wanted & words(scored[0]["name"]) else None
        if found:
            # A "trio" isn't the single product it's named after: say what's pictured.
            shots.append(
                {
                    "name": name,
                    "image": found["image"],
                    "source_url": found.get("source_url"),
                    "photo_of": None if full(name) <= full(found["name"]) else found["name"],
                }
            )
    return shots


def _varied_sources(rows: list[Any], per_site: int = 2) -> list[Any]:
    """The best sources, at most a couple from any one site, so a list isn't all
    one company's filings. Anything held back follows the varied ones."""
    seen: Counter[str] = Counter()
    first, rest = [], []
    for row in rows:
        site = domain_of(getattr(row, "url", None)) or getattr(row, "source_type", "")
        seen[site] += 1
        (first if seen[site] <= per_site else rest).append(row)
    return first + rest


def _axis_words(axis: Any) -> str:
    """An axis as its two ends: "Indulgent image to Fresh image" is "Indulgent to Fresh"."""
    return re.sub(r"\s+(image|perception|positioning|appeal)\b", "", str(axis or ""), flags=re.I)


# Trade shorthand the audience shouldn't have to decode.
_PLAIN_WORDS = (
    (re.compile(r"\bcomps\b", re.I), "same-store sales"),
    (re.compile(r"\bhigher check is\b", re.I), "bigger orders are"),
    (re.compile(r"\bhigher check\b", re.I), "bigger orders"),
    (re.compile(r"\bnot check\b", re.I), "not order size"),
    (re.compile(r"\bon check\b", re.I), "on order size"),
    (re.compile(r"\bcheck growth\b", re.I), "order-size growth"),
    (re.compile(r"\b(average|per-person) check\b", re.I), "average order"),
)


def _plain_words(text: Any) -> Any:
    """Slide text with trade shorthand spelled out."""
    if not isinstance(text, str):
        return text
    def swap(match: re.Match[str], words: str) -> str:
        return words.capitalize() if match.group(0)[0].isupper() else words

    for pattern, plain in _PLAIN_WORDS:
        text = pattern.sub(partial(swap, words=plain), text)
    return text


_DURATION_RE = re.compile(r"~?\d+\s*(day|week|month|quarter|year)s?", re.I)


def _story_plain(slide: dict[str, Any]) -> None:
    """Spell out shorthand everywhere a story slide has words."""
    for field in ("title", "lede"):
        slide[field] = _plain_words(slide.get(field))
    for field, keys in (
        ("stats", ("label",)),
        ("cards", ("heading", "body")),
        ("rows", ("label", "what", "so_what")),
    ):
        for item in slide.get(field) or []:
            for name in keys:
                item[name] = _plain_words(item.get(name))
    if slide.get("callout"):
        slide["callout"]["text"] = _plain_words(slide["callout"].get("text"))


_TIME_TAGS = {"now", "next", "later"}

# The ways a slide can be composed, best first, by what it has to show.
_FORMS = {
    "statement": ["statement"],
    "quote": ["quote"],
    "chart": ["chart"],
    "product": ["product"],
    "plan": ["timeline", "steps", "columns", "spotlight"],
    "rows": ["ledger", "panel_rows", "dark_rows"],
    "stats_cards": ["panel", "band", "hero", "dark", "side_numbers"],
    "stats": ["wall", "hero", "band"],
    "cards": ["columns", "spotlight", "panel_cards"],
}


def _shape(slide: dict[str, Any]) -> str:
    """Which family of forms suits what this slide has to show."""
    layout = slide.get("layout")
    if layout == "statement" and not slide.get("rows"):
        return "statement"
    if layout == "quote" and slide.get("quote"):
        return "quote"
    if layout == "chart" and slide.get("chart"):
        return "chart"
    if layout == "product" and (slide.get("products") or slide.get("unpictured")):
        return "product"
    if layout == "plan" and slide.get("cards"):
        return "plan"
    if slide.get("rows"):
        return "rows"
    if slide.get("stats") and slide.get("cards"):
        return "stats_cards"
    if slide.get("stats"):
        return "stats"
    return "cards"


def vary_slides(slides: list[dict[str, Any]]) -> None:
    """Give the storyline's slides different compositions, and each number one home.

    A figure appears big once, the first time it matters. Neighbouring slides
    never share a composition, and the least-used form that fits is picked, so
    the deck keeps changing shape the way a good presenter's does.
    """
    told: set[str] = set()
    used: Counter[str] = Counter()
    recent: list[str] = []
    # "Now, next, later" belongs to one slide: the final plan. Elsewhere it repeats.
    timed = [s for s in slides if s.get("kind") == "story" and s.get("layout") == "plan"]
    for slide in slides:
        if slide.get("kind") == "story" and (not timed or slide is not timed[-1]):
            for card in slide.get("cards") or []:
                if str(card.get("tag") or "").strip().lower() in _TIME_TAGS:
                    card["tag"] = None
        if slide.get("kind") == "swot":
            for items in (slide.get("quadrants") or {}).values():
                items[:] = [_plain_words(item) for item in items]
        if slide.get("kind") != "story":
            continue
        _story_plain(slide)
        fresh = []
        for stat in slide.get("stats") or []:
            value = str(stat.get("value") or "").strip()
            # A word ("Positive") or a bare duration ("1 month") isn't a figure.
            if not re.search(r"\d", value) or _DURATION_RE.fullmatch(value):
                continue
            if value not in told:
                told.add(value)
                fresh.append(stat)
        slide["stats"] = fresh
        forms = _FORMS[_shape(slide)]
        choice = min(forms, key=lambda f: (f in recent[-2:], used[f], forms.index(f)))
        slide["form"] = choice
        used[choice] += 1
        recent.append(choice)


def _text_of(value: Any) -> str:
    """A profile field as plain text: occupation can be {"title", "description"}."""
    if isinstance(value, dict):
        return str(value.get("title") or value.get("name") or value.get("description") or "")
    if isinstance(value, list):
        return ", ".join(_text_of(v) for v in value[:3])
    return str(value or "")


def _cover_image(official: dict[str, Any]) -> dict[str, Any] | None:
    """A product picture from the company's own website. Without one, the cover
    shows the logo: never a stranger's photo."""
    hero = official.get("hero")
    if not hero or not hero.get("image"):
        return None
    return {
        "url": hero["image"],
        "title": hero.get("name") or "",
        "creator": None,
        "license": None,
        "source_url": official.get("page") or official.get("website") or hero["image"],
    }


def _risks(swot_parts: dict[str, str], porter: Any) -> list[dict[str, str]]:
    """Threats, weaknesses and the strongest market forces, each tagged."""
    risks: list[dict[str, str]] = []
    for text in bullets(swot_parts.get("threats", ""), limit=3):
        risks.append({"kind": "Market threat", "text": text})
    for text in bullets(swot_parts.get("weaknesses", ""), limit=2):
        risks.append({"kind": "Our weakness", "text": text})
    if porter is not None:
        parts = sections(porter.markdown)
        for name in _FORCES:
            body = _first_section(parts, name)
            match = _INTENSITY_RE.search(body)
            if match and match.group(1).lower() == "high":
                first = bullets(_INTENSITY_RE.sub("", body), limit=1)
                if first:
                    risks.append({"kind": name.capitalize(), "text": first[0]})
    return risks[:6]


def _map_reading(markdown: str, points: list[dict[str, Any]]) -> dict[str, Any]:
    """What the map says: one reason per brand, and the open space to own."""
    parts = sections(markdown)
    reading = _first_section(parts, "reading the map", "positions", "brand positions")
    lines = [
        line.strip()[2:] for line in reading.splitlines() if line.strip().startswith(("- ", "* "))
    ]
    reasons: dict[str, str] = {}
    for point in points:
        key = re.sub(r"[^a-z0-9]", "", point["label"].lower())
        for line in lines:
            if key and key in re.sub(r"[^a-z0-9]", "", clean(line).lower())[:60]:
                # "**Brand** (x 0.4, y 0.8): why", tags kept so figures can be checked.
                text = re.sub(r"[*_]", "", line)
                text = re.sub(rf"^\W*{re.escape(point['label'])}\s*", "", text, flags=re.I)
                text = re.sub(r"^\([^)]*\)\s*", "", text).lstrip(":-– ")
                text = re.sub(r"^assumption\W+", "", text, flags=re.I)
                sentences = [flagged(part) for part in split_sentences(text)[:2]]
                reason = " ".join(part for part in sentences if part).strip()
                if point.get("assumed") and point.get("why"):
                    reason = point["why"]
                if reason:
                    reasons[point["label"]] = reason[:1].upper() + reason[1:]
                break
    white = _first_section(parts, "white space", "summary")
    lines_ = [
        re.sub(r"\s*\((?:low|high|x|y)[^)]*\)", "", re.sub(r"^(?:[-*]|\d+\.)\s+", "", ln.strip()))
        for ln in white.splitlines()
        if len(ln.strip()) > 12
    ]
    # "Affordable and wholesome. The upper-left is empty… McDonald's could own it."
    takeaway = ""
    for sentence in split_sentences(clean(lines_[0])) if lines_ else []:
        if len(takeaway) + len(sentence) > 260:
            break
        takeaway = f"{takeaway} {sentence}".strip()
    # A map is only as firm as what's behind it, so it says so.
    survey = "No customer survey sits behind this map" if re.search(
        r"no customer survey", markdown, re.I
    ) else None
    return {"reasons": reasons, "takeaway": takeaway, "survey_note": survey}


def _scatter(data: dict[str, Any], x_key: str, y_key: str) -> list[dict[str, Any]]:
    points = []
    for point in data.get("points") or data.get("units") or []:
        if not isinstance(point, dict):
            continue
        try:
            x, y = float(point.get(x_key)), float(point.get(y_key))
        except (TypeError, ValueError):
            continue
        label = str(point.get("label") or point.get("name") or "").strip()
        if label:
            entry: dict[str, Any] = {"label": label[:40], "x": x, "y": y}
            cited = str(point.get("source") or "")
            if "source" in point and (
                "assumption" in cited.lower() or not re.search(r"\b(?:E:\s*\w+|evi?_\w+)", cited)
            ):
                # Placed by judgement, not by a cited source: drawn hollow.
                entry["assumed"] = True
                note = re.search(r"assumption:\s*([^\]]+)", str(point.get("source") or ""), re.I)
                if note:
                    # Row ids mean nothing to a reader: "price from E:ev_1; ..." -> "...".
                    why = re.sub(r"[^;,]*\bE:\s*\w+[;,]?\s*", "", note.group(1)).strip(" ;,")
                    entry["why"] = why or note.group(1).strip()
            points.append(entry)
    return points


def _framework_slides(deliverables: DeliverableStore, company: str = "") -> list[dict[str, Any]]:
    """Slides for the frameworks beyond SWOT and PESTLE, when they exist."""
    slides: list[dict[str, Any]] = []

    porter = deliverables.latest("porter")
    if porter is not None:
        parts = sections(porter.markdown)
        forces = []
        for name in _FORCES:
            body = _first_section(parts, name)
            match = _INTENSITY_RE.search(body)
            forces.append(
                {
                    "name": name.capitalize(),
                    "intensity": match.group(1).lower() if match else "unclear",
                    "items": bullets(_INTENSITY_RE.sub("", body), limit=2),
                }
            )
        if any(f["items"] for f in forces):
            slides.append(
                {
                    "kind": "forces",
                    "title": "Five forces",
                    "forces": forces,
                    "note": _gate_note(porter),
                }
            )

    landscape = deliverables.latest("perceptual_map") or deliverables.latest(
        "competitive_landscape"
    )
    if landscape is not None:
        charts = (landscape.meta or {}).get("chart_data") or {}
        data = charts.get("perceptual_map") or charts.get("positioning_map") or {}
        points = _scatter(data, "x", "y")
        if points:
            slides.append(
                {
                    "kind": "scatter",
                    "title": "Where the brands sit",
                    "x_axis": _axis_words(data.get("x_axis")),
                    "y_axis": _axis_words(data.get("y_axis")),
                    "points": points,
                    **_map_reading(landscape.markdown, points),
                    "highlight": company,
                    "note": _gate_note(landscape),
                }
            )

    ansoff = deliverables.latest("ansoff")
    if ansoff is not None:
        parts = sections(ansoff.markdown)
        options = growth_options(ansoff.markdown)
        cells = []
        for name, detail in _ANSOFF:
            titles = [o["title"] for o in options if o["route"].lower() == name][:3]
            titles = titles or bullets(parts.get(name, ""), 2)
            risk = re.search(r"quadrant risk:\s*([a-z ]+)", parts.get(name, ""), re.IGNORECASE)
            if risk:
                detail = f"{detail} · risk {risk.group(1).strip().lower()}"
            cells.append({"name": name.capitalize(), "detail": detail, "items": titles})
        if any(c["items"] for c in cells):
            slides.append(
                {
                    "kind": "matrix",
                    "title": "Growth routes (Ansoff)",
                    "cells": cells,
                    "note": _gate_note(ansoff),
                }
            )

    bcg = deliverables.latest("bcg")
    if bcg is not None:
        data = ((bcg.meta or {}).get("chart_data") or {}).get("bcg") or {}
        points = _scatter(data, "relative_share", "market_growth_pct")
        if len(points) < 3:
            # One or two units make an empty-looking chart that says nothing.
            points = []
        units = [u for u in data.get("units") or data.get("points") or [] if isinstance(u, dict)]
        # Share and growth are model estimates unless the unit cites evidence.
        sourced = all(
            re.search(r"\b(?:E:\s*\w+|evi?_\w+)", str(u.get("source") or "")) for u in units
        )
        if points:
            slides.append(
                {
                    "kind": "scatter",
                    "title": "BCG matrix",
                    "x_axis": "Relative market share",
                    "y_axis": "Market growth (%)",
                    "points": points,
                    "note": _gate_note(bcg)
                    or (
                        None
                        if sourced
                        else "Share and growth are AI estimates, not figures from the sources."
                    ),
                }
            )

    audit = deliverables.latest("brand_audit")
    if audit is not None:
        items = bullets(_first_section(sections(audit.markdown), "summary"), limit=5)
        if items:
            slides.append(
                {
                    "kind": "bullets",
                    "title": "Brand audit",
                    "items": items,
                    "note": _gate_note(audit),
                }
            )
    return slides


# --------------------------------------------------------------------- pptx

_INK = (0x0F, 0x1D, 0x33)
_ACCENT = (0x1D, 0x3F, 0x6E)  # navy, when the company's colour is unknown
_PAPER = (0xFF, 0xFF, 0xFF)
_MUTED = (0x5E, 0x68, 0x78)


def _hex_rgb(value: str | None) -> tuple[int, int, int] | None:
    match = re.fullmatch(r"#?([0-9a-fA-F]{6})", (value or "").strip())
    if not match:
        return None
    digits = match.group(1)
    return (int(digits[0:2], 16), int(digits[2:4], 16), int(digits[4:6], 16))


def _download(url: str | None) -> io.BytesIO | None:
    """A picture for the PowerPoint, or None when it cannot be fetched quickly."""
    if not url or not url.startswith("https://"):
        return None
    try:
        import requests

        response = requests.get(url, timeout=5, headers={"User-Agent": "Juno research app"})
        response.raise_for_status()
    except Exception:  # noqa: BLE001 - a missing picture is not an error
        return None
    if not response.headers.get("content-type", "").startswith(("image/jpeg", "image/png")):
        return None
    return io.BytesIO(response.content)


def render_pptx(deck: dict[str, Any], accent: str | None = None, fill: str | None = None) -> bytes:
    """Write the deck to a 16:9 PowerPoint file and return its bytes.

    Charts are native PowerPoint charts, so numbers stay editable. ``accent``
    is the company's colour darkened for text on white (headings, chart bars);
    ``fill`` is its own colour, used for the cover. Navy is used when missing.
    """
    brand = _hex_rgb(accent) or _ACCENT
    cover = _hex_rgb(fill) or brand
    cover_ink = (
        _INK if (0.299 * cover[0] + 0.587 * cover[1] + 0.114 * cover[2]) / 255 > 0.6 else _PAPER
    )
    from pptx import Presentation
    from pptx.chart.data import CategoryChartData, XyChartData
    from pptx.dml.color import RGBColor
    from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
    from pptx.util import Inches, Pt

    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    blank = prs.slide_layouts[6]

    def rgb(color: tuple[int, int, int]) -> RGBColor:
        return RGBColor(*color)

    def text(slide, x, y, w, h, value, size=18, color=_INK, bold=False, font="Georgia"):  # noqa: ANN001, ANN202
        box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        frame = box.text_frame
        frame.word_wrap = True
        lines = value if isinstance(value, list) else [value]
        for index, line in enumerate(lines):
            para = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
            para.text = line
            para.space_after = Pt(8)
            for run in para.runs:
                run.font.size = Pt(size)
                run.font.bold = bold
                run.font.name = font
                run.font.color.rgb = rgb(color)
        return box

    def page(slide_data: dict[str, Any]):  # noqa: ANN202
        slide = prs.slides.add_slide(blank)
        slide.background.fill.solid()
        slide.background.fill.fore_color.rgb = rgb(_PAPER)
        text(slide, 0.7, 0.45, 10, 0.4, (deck.get("company") or "").upper(), 11, brand, True)
        text(slide, 0.7, 0.8, 12, 0.9, slide_data.get("title", ""), 32, _INK)
        text(slide, 12.2, 6.9, 0.8, 0.4, str(slide_data.get("number", "")), 10, _MUTED)
        if slide_data.get("note"):
            text(slide, 0.7, 6.85, 10, 0.4, slide_data["note"], 11, _MUTED)
        return slide

    def chart(slide, spec, x, y, w, h):  # noqa: ANN001, ANN202
        data = CategoryChartData()
        data.categories = [d["label"] for d in spec["data"]]
        data.add_series(spec.get("title", ""), [d["value"] for d in spec["data"]])
        kind = XL_CHART_TYPE.DOUGHNUT if spec["type"] == "donut" else XL_CHART_TYPE.BAR_CLUSTERED
        graphic = slide.shapes.add_chart(
            kind, Inches(x), Inches(y), Inches(w), Inches(h), data
        ).chart
        graphic.has_title = True
        graphic.chart_title.text_frame.text = spec.get("title", "")
        graphic.font.size = Pt(12)
        if spec["type"] == "donut":
            graphic.has_legend = True
            graphic.legend.position = XL_LEGEND_POSITION.RIGHT
            graphic.legend.include_in_layout = False
        else:
            graphic.has_legend = False
            graphic.plots[0].series[0].format.fill.solid()
            graphic.plots[0].series[0].format.fill.fore_color.rgb = rgb(brand)
            graphic.category_axis.reverse_order = True
        return graphic

    for data in deck.get("slides", []):
        kind = data["kind"]
        if kind == "title":
            slide = prs.slides.add_slide(blank)
            slide.background.fill.solid()
            slide.background.fill.fore_color.rgb = rgb(cover)
            text(slide, 0.9, 2.2, 11, 1.4, data["title"], 60, cover_ink)
            text(slide, 0.9, 3.6, 11, 0.6, data["subtitle"], 22, cover_ink)
            facts = "    ".join(f"{f['value']} {f['label']}" for f in data["facts"])
            text(slide, 0.9, 5.6, 11, 0.5, facts, 16, cover_ink)
        elif kind == "bullets":
            slide = page(data)
            text(slide, 0.7, 1.9, 11.8, 4.9, [f"•  {item}" for item in data["items"]], 20)
        elif kind == "moments":
            slide = page(data)
            lines = [
                f"•  {m['name']}: {m['date']}, {m['days_away']} days away" for m in data["items"]
            ]
            text(slide, 0.7, 1.9, 11.8, 4.9, lines, 20)
        elif kind == "story":
            slide = page(data)
            y = 1.8
            if data.get("lede"):
                text(slide, 0.7, y, 11.8, 0.6, data["lede"], 16, _MUTED)
                y += 0.7
            stats = data.get("stats") or []
            for index, stat in enumerate(stats[:3]):
                x = 0.7 + index * 4.05
                box = slide.shapes.add_shape(1, Inches(x), Inches(y), Inches(3.85), Inches(1.5))
                box.fill.solid()
                box.fill.fore_color.rgb = rgb(cover)
                box.line.fill.background()
                text(slide, x + 0.2, y + 0.1, 3.5, 0.8, stat["value"], 32, cover_ink, True)
                text(slide, x + 0.2, y + 0.9, 3.5, 0.5, stat["label"], 12, cover_ink)
            if stats:
                y += 1.75
            items = [f"{c['heading']}: {c['body']}" for c in data.get("cards") or []]
            items += [
                f"{r['label']}: {r['what']} So what: {r['so_what']}" for r in data.get("rows") or []
            ]
            if items:
                text(slide, 0.7, y, 11.8, 6.4 - y, [f"•  {i}" for i in items], 14)
            if data.get("callout"):
                call = data["callout"]
                text(
                    slide, 0.7, 6.35, 11.8, 0.5, f"{call['label']}: {call['text']}", 14, brand, True
                )
        elif kind == "people":
            slide = page(data)
            lines = [
                f"{p['name']}, {p.get('age') or ''} · {p.get('occupation') or ''}"
                + (f" — “{p['quote']}”" if p.get("quote") else "")
                for p in data["items"]
            ]
            text(slide, 0.7, 1.9, 11.8, 4.9, lines, 15)
        elif kind == "headline":
            slide = page(data)
            text(slide, 0.7, 1.9, 11.8, 3.6, [f"•  {item}" for item in data["items"]], 20)
            if data.get("callout"):
                text(slide, 0.7, 5.6, 11.8, 0.9, data["callout"], 20, brand, True)
        elif kind == "opportunities":
            slide = page(data)
            for index, item in enumerate(data["items"][:6]):
                x, y = 0.7 + (index % 3) * 4.05, 1.9 + (index // 3) * 2.45
                text(
                    slide,
                    x,
                    y,
                    3.85,
                    2.3,
                    [
                        item["title"],
                        f"{item['route']} · risk {item['level'].lower()}",
                        item["why"],
                        f"Watch: {item['risk']}" if item["risk"] else "",
                    ],
                    12,
                )
        elif kind == "risks":
            slide = page(data)
            lines = [f"{r['kind'].upper()}  {r['text']}" for r in data["items"]]
            text(slide, 0.7, 1.9, 11.8, 4.9, lines, 17)
        elif kind == "moves":
            slide = page(data)
            lines = [
                f"{i + 1}.  {m['title']}. {m['detail']}".strip()
                for i, m in enumerate(data["items"])
            ]
            text(slide, 0.7, 1.9, 11.8, 4.9, lines, 17)
        elif kind == "portfolio":
            slide = page(data)
            for index, product in enumerate(data["products"][:6]):
                x = 0.7 + (index % 3) * 4.05
                y = 1.8 + (index // 3) * 2.5
                picture = _download(product.get("image"))
                if picture is not None:
                    slide.shapes.add_picture(picture, Inches(x), Inches(y), height=Inches(1.7))
                text(slide, x, y + 1.75, 3.85, 0.5, product["name"], 13, _INK, True)
            text(slide, 0.7, 6.85, 11, 0.4, data.get("caption", ""), 10, _MUTED)
        elif kind == "chart":
            slide = page(data)
            for index, spec in enumerate(data["charts"]):
                chart(slide, spec, 0.7 + index * 6.1, 1.9, 5.8, 4.4)
            text(slide, 0.7, 6.4, 12, 0.4, data.get("caption", ""), 12, _MUTED)
        elif kind == "segments":
            slide = page(data)
            width = 11.9 / max(1, len(data["items"]))
            for index, item in enumerate(data["items"]):
                x = 0.7 + index * width
                text(slide, x, 1.9, width - 0.3, 0.9, item["name"], 18, brand, True)
                text(slide, x, 2.9, width - 0.3, 2.4, item["description"], 14)
                text(slide, x, 5.2, width - 0.3, 1.0, f"Wants to: {item['need']}", 13, _MUTED)
                text(slide, x, 6.2, width - 0.3, 0.4, f"{item['personas']} personas", 12, brand)
        elif kind == "swot":
            slide = page(data)
            for index, name in enumerate(("strengths", "weaknesses", "opportunities", "threats")):
                x = 0.7 + (index % 2) * 6.1
                y = 1.85 + (index // 2) * 2.5
                text(slide, x, y, 5.8, 0.4, name.capitalize(), 16, brand, True)
                items = [f"•  {item}" for item in data["quadrants"].get(name, [])[:3]]
                text(slide, x, y + 0.45, 5.8, 2.0, items, 12)
        elif kind == "pestle":
            slide = page(data)
            for index, factor in enumerate(data["factors"]):
                x = 0.7 + (index % 3) * 4.05
                y = 1.85 + (index // 3) * 2.5
                text(slide, x, y, 3.8, 0.4, factor["name"], 16, brand, True)
                text(slide, x, y + 0.45, 3.8, 2.0, [f"•  {i}" for i in factor["items"]], 12)
        elif kind == "forces":
            slide = page(data)
            for index, force in enumerate(data["forces"]):
                x = 0.7 + (index % 3) * 4.05
                y = 1.85 + (index // 3) * 2.5
                text(
                    slide,
                    x,
                    y,
                    3.8,
                    0.4,
                    f"{force['name']} · {force['intensity']}",
                    15,
                    brand,
                    True,
                )
                text(slide, x, y + 0.45, 3.8, 2.0, [f"•  {i}" for i in force["items"]], 12)
        elif kind == "matrix":
            slide = page(data)
            for index, cell in enumerate(data["cells"]):
                x = 0.7 + (index % 2) * 6.1
                y = 1.85 + (index // 2) * 2.5
                text(slide, x, y, 5.8, 0.4, cell["name"], 16, brand, True)
                text(slide, x, y + 0.4, 5.8, 0.3, cell["detail"], 11, _MUTED)
                text(slide, x, y + 0.75, 5.8, 1.7, [f"•  {i}" for i in cell["items"]], 12)
        elif kind == "scatter":
            slide = page(data)
            xy = XyChartData()
            for point in data["points"]:
                series = xy.add_series(point["label"])
                series.add_data_point(point["x"], point["y"])
            graphic = slide.shapes.add_chart(
                XL_CHART_TYPE.XY_SCATTER, Inches(0.7), Inches(1.9), Inches(11.9), Inches(4.6), xy
            ).chart
            graphic.has_legend = True
            graphic.legend.position = XL_LEGEND_POSITION.RIGHT
            graphic.legend.include_in_layout = False
            text(slide, 0.7, 6.55, 12, 0.4, f"{data['x_axis']}  ×  {data['y_axis']}", 12, _MUTED)
        elif kind == "voices":
            slide = page(data)
            chart(slide, data["chart"], 0.7, 1.9, 5.0, 4.4)
            quotes = [f"“{quote}”" for quote in data["quotes"]]
            text(slide, 6.2, 2.1, 6.4, 4.4, quotes, 20, _INK, False)
        elif kind == "abtest":
            slide = page(data)
            chart(slide, data["chart"], 0.7, 1.9, 11.9, 4.3)
            text(slide, 0.7, 6.35, 12, 0.4, data.get("caption", ""), 12, _MUTED)
        elif kind == "sources":
            slide = page(data)
            lines = [f"{s['title']}  ·  {s['domain']}  ·  {s['tier']}" for s in data["items"]]
            text(slide, 0.7, 1.9, 11.9, 5.0, lines, 11)

    buffer = io.BytesIO()
    prs.save(buffer)
    return buffer.getvalue()


# --------------------------------------------------------------------- docx


def render_docx(title: str, markdown: str) -> bytes:
    """Write a markdown document (headings, bullets, paragraphs) to Word.

    Citation tags are removed so the document reads cleanly; the document's
    own Sources or Evidence Map section keeps the references.
    """
    from docx import Document
    from docx.shared import Pt

    doc = Document()
    doc.styles["Normal"].font.name = "Georgia"
    doc.styles["Normal"].font.size = Pt(11)
    doc.add_heading(title, level=0)
    for raw in markdown.splitlines():
        line = raw.rstrip()
        heading = _HEADING_RE.match(line.strip())
        if heading:
            level = min(len(heading.group(1)), 4)
            if level == 1 and clean(heading.group(2)) == title:
                continue
            doc.add_heading(clean(heading.group(2)), level=level)
        elif line.strip().startswith(("- ", "* ")):
            doc.add_paragraph(clean(line.strip()[2:]), style="List Bullet")
        elif line.strip() and not line.strip().startswith("|"):
            doc.add_paragraph(clean(line))
    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()
