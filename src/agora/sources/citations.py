"""Code-rendered ``## Sources`` sections and the "consumer-reported" label.

Two citation styles exist: inline evidence tags (``[E:<id>]``, used by the
shallow brief and the frameworks) and numbered markers (``[1]``, used by the
deep brief, whose ledger maps each number to an evidence row). Both helpers
here take a ``resolve`` callable from a citation key to its ``Evidence`` so the
same rules apply to either style. Nothing here calls a model.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Sequence
from typing import Any

from agora.sources.quality import CONSUMER_REPORTED_TIERS, domain_of, evidence_tier

CONSUMER_LABEL = "(consumer-reported)"

E_TAG_RE = re.compile(r"\[E:[^\]]*\]")
NUMBERED_TAG_RE = re.compile(r"\[(\d+)\]")
_E_ID_RE = re.compile(r"E:\s*([A-Za-z0-9_]+)")
_SENTENCE_END_RE = re.compile(r"(?<=[.!?])\s+")
_HEADING_RE = re.compile(r"^#{1,6}\s+(.*)$")

# Sections whose lines are citation keys or boilerplate, never claims.
_SKIP_SECTIONS = {"sources", "evidence map", "evidence basis", "limitations", "evidence gaps"}

Resolve = Callable[[str], Any]


def evidence_tag_keys(tag: str) -> list[str]:
    """Return the evidence ids inside one ``[E:...]`` tag (compound forms too)."""
    return _E_ID_RE.findall(tag)


def numbered_tag_keys(tag: str) -> list[str]:
    """Return the index inside one ``[n]`` marker as a one-item list."""
    return [tag.strip("[]")]


def source_entry(evidence: Any, *, brand: str | None = None, label: str | None = None) -> str:
    """One Sources line: title | domain | tier | accessed date | URL."""
    title = (getattr(evidence, "title", None) or "").strip() or "(untitled)"
    url = getattr(evidence, "url", None)
    domain = domain_of(url) or getattr(evidence, "source_type", "") or "unknown"
    tier = evidence_tier(evidence, brand=brand)
    accessed = (getattr(evidence, "captured_at", "") or "")[:10] or "unknown"
    link = url or "(no link: uploaded file or API item)"
    prefix = f"[{label}] " if label else "- "
    ident = f" (id: {evidence.id})" if getattr(evidence, "id", "") else ""
    return f"{prefix}{title}{ident} | {domain} | {tier} | accessed {accessed} | {link}"


def render_sources(
    entries: Iterable[tuple[str | None, Any]],
    *,
    brand: str | None = None,
    heading: str = "## Sources",
) -> str:
    """Render a Sources section from ``(label, evidence)`` pairs, de-duplicated by id."""
    lines = [heading, ""]
    seen: set[str] = set()
    for label, evidence in entries:
        key = str(getattr(evidence, "id", "") or id(evidence))
        if key in seen:
            continue
        seen.add(key)
        lines.append(source_entry(evidence, brand=brand, label=label))
    if len(lines) == 2:
        lines.append("No sources were cited.")
    return "\n".join(lines)


def cited_evidence_ids(markdown: str) -> list[str]:
    """Return every evidence id cited with ``[E:...]`` tags, in first-seen order."""
    ordered: dict[str, None] = {}
    for tag in E_TAG_RE.findall(markdown):
        for key in evidence_tag_keys(tag):
            ordered.setdefault(key, None)
    return list(ordered)


def label_consumer_reported(
    markdown: str,
    *,
    resolve: Resolve,
    tag_re: re.Pattern[str] = E_TAG_RE,
    keys_of: Callable[[str], list[str]] = evidence_tag_keys,
    brand: str | None = None,
) -> str:
    """Label sentences grounded only in review or forum evidence "consumer-reported".

    A sentence qualifies when it carries at least one citation, every cited key
    resolves, and every resolved item's tier is ``review_platform`` or
    ``forum``. The label goes right after the sentence's last citation, once.
    Headings, table rows and the Sources / Evidence Map / Limitations sections
    are left untouched.
    """
    out: list[str] = []
    skipping = False
    for line in markdown.split("\n"):
        heading = _HEADING_RE.match(line.strip())
        if heading:
            skipping = heading.group(1).strip().lower() in _SKIP_SECTIONS
            out.append(line)
            continue
        if skipping or line.lstrip().startswith(("|", ">")):
            out.append(line)
            continue
        sentences = _SENTENCE_END_RE.split(line)
        separators = _SENTENCE_END_RE.findall(line)
        labelled = [
            _label_sentence(sentence, resolve, tag_re, keys_of, brand) for sentence in sentences
        ]
        rebuilt = labelled[0]
        for separator, sentence in zip(separators, labelled[1:], strict=False):
            rebuilt += separator + sentence
        out.append(rebuilt)
    return "\n".join(out)


def _label_sentence(
    sentence: str,
    resolve: Resolve,
    tag_re: re.Pattern[str],
    keys_of: Callable[[str], list[str]],
    brand: str | None,
) -> str:
    matches = list(tag_re.finditer(sentence))
    if not matches or CONSUMER_LABEL in sentence:
        return sentence
    keys = [key for match in matches for key in keys_of(match.group(0))]
    resolved = [resolve(key) for key in keys]
    if not resolved or any(item is None for item in resolved):
        return sentence
    if not all(evidence_tier(item, brand=brand) in CONSUMER_REPORTED_TIERS for item in resolved):
        return sentence
    end = matches[-1].end()
    return f"{sentence[:end]} {CONSUMER_LABEL}{sentence[end:]}"


def resolver_from(evidence: Sequence[Any]) -> Resolve:
    """Build a ``resolve`` callable over evidence ids."""
    by_id = {item.id: item for item in evidence}
    return by_id.get
