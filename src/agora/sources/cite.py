"""Short, paper-style labels for sources: "Form 8-K, McDonald's Corp (sec.gov)".

A long page title ("MCDONALDS CORP - Form 8-K - FY2026") or a URL is hard to
scan in a list. :func:`short_citation` turns a title, URL and source type into
the kind of label a report would use: the publisher, a few words of topic and
the year, then the website in brackets. Everything is decided in code.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any
from urllib.parse import urlparse

_MAX_TOPIC_WORDS = 6

# Publishers people know by name rather than by domain.
PUBLISHERS: dict[str, str] = {
    "qz.com": "Quartz",
    "investing.com": "Investing.com",
    "customerexperiencedive.com": "CX Dive",
    "theacsi.com": "ACSI",
    "reuters.com": "Reuters",
    "bloomberg.com": "Bloomberg",
    "cnbc.com": "CNBC",
    "wsj.com": "WSJ",
    "nytimes.com": "New York Times",
    "ft.com": "Financial Times",
    "bbc.co.uk": "BBC",
    "bbc.com": "BBC",
    "theguardian.com": "The Guardian",
    "forbes.com": "Forbes",
    "businessinsider.com": "Business Insider",
    "fortune.com": "Fortune",
    "apnews.com": "AP",
    "cnn.com": "CNN",
    "nrn.com": "Nation's Restaurant News",
    "restaurantdive.com": "Restaurant Dive",
    "qsrmagazine.com": "QSR Magazine",
    "marketingweek.com": "Marketing Week",
    "adage.com": "Ad Age",
    "adweek.com": "Adweek",
    "statista.com": "Statista",
    "mintel.com": "Mintel",
    "yougov.com": "YouGov",
    "trustpilot.com": "Trustpilot",
    "reddit.com": "Reddit",
    "youtube.com": "YouTube",
    "abc6onyourside.com": "ABC6",
    "clark.com": "Clark.com",
}
_SEC_FORM_RE = re.compile(r"\b(?:form\s+)?(8-K|10-K|10-Q|20-F|6-K|S-1|DEF 14A|40-F)\b", re.I)
_YEAR_RE = re.compile(r"\b(?:FY)?(20\d\d)\b")
_LEADING_DATE_RE = re.compile(
    r"^(?:(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+\d{1,2},?\s+\d{4}|"
    r"\d{4}-\d{2}-\d{2})\s*[-:|]?\s*",
    re.I,
)
_TITLE_SPLIT_RE = re.compile(r"\s+[|–—]\s+|\s+-\s+|:\s+")
_FILLER_WORDS = frozenset("a an the by of and as to in on for with at from".split())
_CLAUSE_WORDS = frozenset("as while after amid because despite but when".split())
_CORP_SUFFIXES = frozenset("corp corporation inc co plc ltd llc company".split())


def _letters(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _publisher(domain: str) -> str:
    if domain in PUBLISHERS:
        return PUBLISHERS[domain]
    root = domain.split(".")[-2] if domain.count(".") >= 1 else domain
    return root[:1].upper() + root[1:]


def _company(name: str, brands: list[str]) -> str:
    """'MCDONALDS CORP' → "McDonald's Corp", using the brand's own spelling."""
    words = name.split()
    suffix = [w for w in words if w.lower().strip(".,") in _CORP_SUFFIXES]
    core = " ".join(w for w in words if w not in suffix)
    for brand in brands:
        if brand and _letters(brand) == _letters(core):
            core = brand
            break
    else:
        if core.isupper():
            core = core.title()
    tail = " ".join(w.title() if w.isupper() else w for w in suffix)
    return f"{core} {tail}".strip()


def _strip_brand(words: list[str], brands: list[str]) -> list[str]:
    keys = {_letters(b) for b in brands if b}
    keys |= {k.removesuffix("s") for k in keys}
    return [
        w for w in words if _letters(w) not in keys and _letters(w).removesuffix("s") not in keys
    ]


def _topic(title: str, publisher: str, brands: list[str]) -> str:
    """A few words of what the page is about, without the brand or publisher."""
    text = _LEADING_DATE_RE.sub("", title.strip())
    parts = [p for p in _TITLE_SPLIT_RE.split(text) if p.strip()]
    parts = [
        p
        for p in parts
        if _letters(p) != _letters(publisher) and "by " + publisher.lower() not in p.lower()
    ]
    # A one-word lead ("Report: #1 Restaurant…") says little; use what follows.
    if len(parts) > 1 and len(parts[0].split()) < 2:
        parts = parts[1:]
    text = parts[0] if parts else text
    text = re.sub(r"\s+by\s+[\w.]+$", "", text, flags=re.I)
    if text.isupper():
        text = text.title()
    words = _strip_brand(text.split(), brands) or text.split()
    words = [w for w in words if not _YEAR_RE.fullmatch(w)]
    picked: list[str] = []
    for word in words:
        if len(picked) >= _MAX_TOPIC_WORDS:
            break
        if len(picked) >= 3 and word.lower() in _CLAUSE_WORDS:
            break  # "earnings beat estimates | as U.S. traffic fell"
        picked.append(word)
    while picked and picked[-1].lower().strip(",.") in _FILLER_WORDS:
        picked.pop()
    topic = " ".join(picked).strip(" ,.:-")
    return topic[:1].upper() + topic[1:]


def short_citation(
    title: str | None, url: str | None, source_type: str = "web", brands: list[str] | None = None
) -> str:
    """A short label for one source, e.g. "Quartz, Q3 earnings beat estimates, 2026 (qz.com)".

    Parameters
    ----------
    title, url, source_type
        What the evidence row knows about the source.
    brands
        Spellings of the company being studied ("McDonald's"); used to write
        its name properly and to keep it out of the topic words.
    """
    brands = [b for b in (brands or []) if b]
    title = re.sub(r"\s+", " ", title or "").strip()
    domain = (urlparse(url or "").hostname or "").lower().removeprefix("www.")
    year_match = _YEAR_RE.search(title) or _YEAR_RE.search(url or "")
    year = year_match.group(1) if year_match else ""
    if not domain:
        name = title or source_type.replace("_", " ").capitalize()
        return name if len(name) <= 60 else name[:57].rstrip() + "…"

    if domain.endswith("sec.gov"):
        form = _SEC_FORM_RE.search(title)
        company = _company(title.split(" - ")[0], brands) if " - " in title else ""
        label = f"Form {form.group(1).upper()}" if form else "SEC filing"
        if company:
            label += f", {company}"
        return f"{label}{', ' + year if year else ''} ({domain})"

    publisher = _publisher(domain)
    topic = _topic(title, publisher, brands)
    label = f"{publisher}, {topic}" if topic else publisher
    if year and year not in label:
        label += f", {year}"
    return f"{label} ({domain})"


def label_sources(
    rows: list[dict[str, Any]], brands: list[str] | None = None
) -> list[dict[str, Any]]:
    """Add a ``citation`` to each source; identical labels get 2026a, 2026b…"""
    for row in rows:
        row["citation"] = short_citation(
            row.get("title"), row.get("url"), row.get("source_type") or "web", brands
        )
    counts = Counter(row["citation"] for row in rows)
    seen: Counter[str] = Counter()
    for row in rows:
        label = row["citation"]
        if counts[label] < 2:
            continue
        letter = "abcdefghijklmnopqrstuvwxyz"[seen[label] % 26]
        seen[label] += 1
        match = re.search(r"(, 20\d\d)? \(([^)]+)\)$", label)
        if match and match.group(1):
            row["citation"] = (
                label[: match.start(1)] + match.group(1) + letter + f" ({match.group(2)})"
            )
        elif match:
            row["citation"] = label[: match.start()] + f" ({letter})" + f" ({match.group(2)})"
    return rows
