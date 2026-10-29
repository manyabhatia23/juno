"""Nora's language bank: verbatim consumer phrases mined from evidence.

The model proposes phrases from batches of evidence rows; code keeps only those
that survive every check, so the bank never holds a paraphrase:

1. Verbatim guard: the phrase, whitespace-normalized, must be a substring of
   the whitespace-normalized text of the evidence row it cites (the same rule
   as :func:`agora.pipeline.analysis._guard_quotes`). The stored text is the
   exact span copied from the source, so original casing and punctuation are
   preserved.
2. Length: 5 to 20 words, counted in code.
3. Sentiment must be one of :data:`SENTIMENTS`; anything else is stored as
   ``"unlabelled"`` rather than guessed.
4. Segment must name a known segment (case-insensitive); anything else is
   stored with no segment.

Duplicates (same normalized text from the same row) are dropped.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

from agora.llm.base import LLM, LLMError
from agora.pipeline.brief import format_evidence_snippets
from agora.prompting import UNTRUSTED_RULES, fence_data, render_prompt
from agora.types import Evidence, Segment

SENTIMENTS = ("positive", "negative", "neutral", "mixed")
MIN_WORDS = 5
MAX_WORDS = 20
BATCH_SIZE = 8
PHRASES_PER_ROW = 4
_WS_RE = re.compile(r"\s+")


def _normalize(text: str) -> str:
    """Collapse whitespace runs to single spaces and strip the ends."""
    return _WS_RE.sub(" ", text).strip()


def _source_span(phrase: str, source: str) -> str | None:
    """Return the exact source span matching ``phrase`` modulo whitespace.

    Parameters
    ----------
    phrase : str
        Model-proposed phrase.
    source : str
        Full evidence text.

    Returns
    -------
    str or None
        The phrase as it is written in the (whitespace-normalized) source, or
        ``None`` if it does not occur verbatim.
    """
    needle = _normalize(phrase).strip(" \"'“”‘’")
    if not needle:
        return None
    haystack = _normalize(source)
    start = haystack.find(needle)
    if start == -1:
        return None
    return haystack[start : start + len(needle)]


def _render_segments(segments: Sequence[Segment]) -> str:
    if not segments:
        return "No segments are defined yet; tag every phrase with segment \"none\"."
    return "\n".join(f"- {segment.name}: {segment.description}" for segment in segments)


def guard_phrases(
    proposals: object,
    evidence_by_id: dict[str, Evidence],
    segments: Sequence[Segment],
) -> list[dict[str, Any]]:
    """Apply the verbatim, length, sentiment, and segment checks in code.

    Parameters
    ----------
    proposals : object
        The model's ``phrases`` list (anything else yields no phrases).
    evidence_by_id : dict
        The evidence rows the batch was built from.
    segments : Sequence[Segment]
        Known segments, matched by name case-insensitively.

    Returns
    -------
    list of dict
        ``{"evidence_id", "text", "sentiment", "segment_id", "segment_name",
        "word_count"}`` for every surviving phrase, in proposal order.
    """
    if not isinstance(proposals, list):
        return []
    by_name = {segment.name.strip().lower(): segment for segment in segments}
    kept: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for item in proposals:
        if not isinstance(item, dict):
            continue
        evidence_id = str(item.get("evidence_id", "")).strip().removeprefix("E:").strip()
        source = evidence_by_id.get(evidence_id)
        if source is None:
            continue
        span = _source_span(str(item.get("text", "")), source.text)
        if span is None:
            continue
        words = len(span.split())
        if not MIN_WORDS <= words <= MAX_WORDS:
            continue
        key = (evidence_id, span.lower())
        if key in seen:
            continue
        seen.add(key)
        sentiment = str(item.get("sentiment", "")).strip().lower()
        segment = by_name.get(str(item.get("segment", "")).strip().lower())
        kept.append(
            {
                "evidence_id": evidence_id,
                "text": span,
                "sentiment": sentiment if sentiment in SENTIMENTS else "unlabelled",
                "segment_id": segment.id if segment else None,
                "segment_name": segment.name if segment else None,
                "word_count": words,
            }
        )
    return kept


def extract_language(
    llm: LLM,
    evidence: Sequence[Evidence],
    segments: Sequence[Segment] = (),
    *,
    batch_size: int = BATCH_SIZE,
) -> tuple[list[dict[str, Any]], int]:
    """Mine verbatim phrases from evidence in batches.

    One ``role="analyst"`` JSON call per batch of ``batch_size`` rows. A batch
    whose answer cannot be parsed is skipped and counted, not fatal.

    Parameters
    ----------
    llm : LLM
        Completion backend.
    evidence : Sequence[Evidence]
        Rows to mine (reviews, social posts, web excerpts, uploads).
    segments : Sequence[Segment], optional
        Segments to tag phrases with.
    batch_size : int, optional
        Evidence rows per call.

    Returns
    -------
    tuple of (list of dict, int)
        The guarded phrases (see :func:`guard_phrases`) and the number of
        batches that failed.
    """
    phrases: list[dict[str, Any]] = []
    failed = 0
    rows = [row for row in evidence if row.text and row.text.strip()]
    for start in range(0, len(rows), max(1, batch_size)):
        batch = rows[start : start + batch_size]
        block, _ = format_evidence_snippets(batch, len(batch))
        prompt = render_prompt(
            "language_bank",
            untrusted_rules=UNTRUSTED_RULES,
            segments=fence_data(_render_segments(segments), "SEGMENTS"),
            evidence=fence_data(block, "EVIDENCE"),
            per_row=str(PHRASES_PER_ROW),
        )
        try:
            raw = llm.complete_json(prompt, role="analyst", required_keys=("phrases",))
        except LLMError:
            failed += 1
            continue
        proposals = raw.get("phrases") if isinstance(raw, dict) else None
        phrases.extend(guard_phrases(proposals, {row.id: row for row in batch}, segments))
    return phrases, failed
