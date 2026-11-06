"""Discover market segments and synthesize grounded personas.

This stage adapts the TinyTroupe person-factory strategy (see
``prompts/persona_synthesis.md``): the market brief and target segments form the
context, and up to six evidence snippets ground the personas in real customer
patterns. All ``n`` personas are produced in a single JSON completion that sees
every segment and the shared evidence at once, with an explicit instruction that
they be mutually distinct and assigned round-robin across the segments.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any
from urllib.parse import urlparse

from agora.llm.base import LLM, LLMError, check_required_keys
from agora.pipeline.brief import format_evidence_snippets
from agora.pipeline.persona_render import CONSUMER_PROFILE_KEYS
from agora.prompting import UNTRUSTED_RULES, fence_data, render_prompt
from agora.types import Brief, Evidence, Persona, Segment, new_id

MAX_PERSONA_EVIDENCE = 12

# Words too common to count as a shared pastime ("reading the news" vs "reading").
_HOBBY_STOP = frozenset(
    "a an and the of to in on at with for my their his her weekend weekends local "
    "friends family time going watching playing doing making".split()
)

# The profile keys required from persona synthesis, following the shared Contract
# (TinyTroupe agent-spec shape) plus the six consumer-insight sections (context,
# motivation, behavior, barrier, decision_style, opportunity). Kept as the
# required_keys for the JSON call.
PROFILE_KEYS: tuple[str, ...] = (
    "name",
    "age",
    "gender",
    "nationality",
    "residence",
    "occupation",
    "personality",
    "preferences",
    "beliefs",
    "behaviors",
    "goals",
    "pains",
    "media_diet",
    "buying_behavior",
    "quote",
    *CONSUMER_PROFILE_KEYS,
)


def spread_evidence(evidence: Sequence[Evidence], limit: int) -> list[Evidence]:
    """Up to ``limit`` items, taken round-robin across websites.

    Evidence usually arrives grouped by source (five rows from one filing,
    then four from one article). Taking them in order grounds every persona in
    the same two pages; alternating between domains gives a wider base.
    """
    groups: dict[str, list[Evidence]] = {}
    for item in evidence:
        url = getattr(item, "url", None) or ""
        key = (urlparse(url).hostname or "").removeprefix("www.") or item.source_type
        groups.setdefault(key, []).append(item)
    picked: list[Evidence] = []
    queues = list(groups.values())
    while queues and len(picked) < limit:
        for queue in list(queues):
            if len(picked) >= limit:
                break
            picked.append(queue.pop(0))
            if not queue:
                queues.remove(queue)
    return picked


def _hobby_words(profile: dict[str, Any]) -> set[str]:
    """Content words of a persona's hobbies."""
    hobbies = profile.get("hobbies")
    if not isinstance(hobbies, list):
        return set()
    words: set[str] = set()
    for hobby in hobbies:
        for word in re.findall(r"[a-z][a-z'-]{2,}", str(hobby).lower()):
            if word not in _HOBBY_STOP:
                words.add(word.rstrip("s") if len(word) > 4 else word)
    return words


def _title(profile: dict[str, Any]) -> str:
    occupation = profile.get("occupation")
    title = occupation.get("title") if isinstance(occupation, dict) else occupation
    return str(title or "").strip().lower()


def near_duplicates(profiles: Sequence[Any]) -> list[str]:
    """Pairs of personas that look like variations of one person.

    Two personas overlap when they share an occupation title, or when their
    ``hobbies`` share half or more of their content words. Only profiles that
    list hobbies are compared (older outputs have none). Returns one readable
    line per overlapping pair, so a retry can name exactly what to change;
    empty when the set is varied.
    """
    found: list[str] = []
    items = [p for p in profiles if isinstance(p, dict) and isinstance(p.get("hobbies"), list)]
    for i, first in enumerate(items):
        for second in items[i + 1 :]:
            a, b = str(first.get("name") or "?"), str(second.get("name") or "?")
            if _title(first) and _title(first) == _title(second):
                found.append(f"{a} and {b} have the same job ({_title(first)})")
                continue
            ha, hb = _hobby_words(first), _hobby_words(second)
            shared = ha & hb
            if shared and len(shared) * 2 >= min(len(ha), len(hb)):
                found.append(f"{a} and {b} share pastimes ({', '.join(sorted(shared)[:4])})")
    return found


def _missing_profile_keys(profiles: list[Any]) -> str:
    """Describe which ``PROFILE_KEYS`` each profile lacks, or return "" if none."""
    gaps: list[str] = []
    for index, profile in enumerate(profiles):
        if not isinstance(profile, dict):
            continue  # shape errors are reported by the caller's own check
        missing = [key for key in PROFILE_KEYS if key not in profile]
        if missing:
            label = str(profile.get("name") or f"persona {index + 1}")
            gaps.append(f"{label} ({', '.join(missing)})")
    return "; ".join(gaps)


def discover_segments(llm: LLM, brief: Brief, n: int = 4) -> list[Segment]:
    """Discover candidate customer segments from a market brief.

    Parameters
    ----------
    llm : LLM
        Completion backend; called once with ``role="analyst"``.
    brief : Brief
        The market brief to derive segments from.
    n : int, optional
        Number of segments to request (default 4).

    Returns
    -------
    list of Segment
        The discovered segments, each with ``brief_id`` set to ``brief.id``.

    Raises
    ------
    LLMError
        If the model returns neither a JSON list nor an object with a
        ``"segments"`` key; the offending type is named in the message.
    """
    raw = llm.complete_json(
        render_prompt(
            "segments",
            brief=fence_data(brief.markdown, "BRIEF"),
            n=str(n),
            untrusted_rules=UNTRUSTED_RULES,
        ),
        role="analyst",
    )
    if isinstance(raw, list):
        items = raw
    elif isinstance(raw, dict):
        items = raw.get("segments", [])
    else:
        raise LLMError(
            f"segment discovery returned {type(raw).__name__}, expected a JSON "
            "list or an object with a 'segments' key"
        )
    segments: list[Segment] = []
    for item in items:
        segments.append(
            Segment(
                id=new_id("seg"),
                brief_id=brief.id,
                name=str(item.get("name", "")).strip(),
                description=str(item.get("description", "")).strip(),
                jtbd=str(item.get("jtbd", "")).strip(),
            )
        )
    return segments


def _coerce_age(value: Any) -> Any:
    """Coerce a persona age to an integer when possible.

    Parameters
    ----------
    value : Any
        The raw ``age`` value from the synthesis JSON.

    Returns
    -------
    Any
        The age as an ``int`` when it can be parsed, otherwise the original
        value unchanged.
    """
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    if isinstance(value, str):
        digits = "".join(ch for ch in value if ch.isdigit())
        if digits:
            return int(digits)
    return value


def _format_segment(segment: Segment) -> str:
    """Render a segment as a compact text block for the synthesis prompt.

    Parameters
    ----------
    segment : Segment
        The target segment.

    Returns
    -------
    str
        A readable description of the segment.
    """
    return (
        f"Name: {segment.name}\nDescription: {segment.description}\nJob to be done: {segment.jtbd}"
    )


def synthesize_personas(
    llm: LLM,
    brief: Brief,
    segments: Sequence[Segment],
    *,
    n: int,
    evidence: Sequence[Evidence] = (),
    angle: str | None = None,
) -> list[Persona]:
    """Synthesize ``n`` grounded personas round-robin across segments.

    A single JSON completion (``role="analyst"``) produces all ``n`` personas at
    once as a JSON array. The model sees every segment and the shared evidence in
    one prompt and is instructed to make the personas mutually distinct, which
    removes the sequential per-persona dependency (``n`` calls become one) while
    letting the model diversify against all siblings simultaneously.

    Parameters
    ----------
    llm : LLM
        Completion backend.
    brief : Brief
        The market brief giving overall context.
    segments : Sequence of Segment
        Target segments; personas are assigned round-robin across them.
    n : int
        Number of personas to synthesize.
    evidence : Sequence of Evidence, optional
        Source snippets to ground personas; up to 6 are included in the call.
    angle : str or None, optional
        A focus the user asked for ("students who skip breakfast"). It is
        passed as fenced data and shapes who the personas are; it never
        overrides the evidence rules.

    Returns
    -------
    list of Persona
        The synthesized personas, each ``status="draft"`` with provenance
        listing the brief id, assigned segment id, and included evidence ids.

    Raises
    ------
    ValueError
        If ``segments`` is empty or ``n`` is not positive.
    LLMError
        If the synthesis call does not return a JSON array of at least ``n``
        persona objects after one retry; the shortfall is named in the message.

    Examples
    --------
    >>> personas = synthesize_personas(llm, brief, segments, n=3)  # doctest: +SKIP
    >>> len(personas)  # doctest: +SKIP
    3
    """
    if n <= 0:
        raise ValueError("n must be a positive integer")
    if not segments:
        raise ValueError("at least one segment is required to synthesize personas")

    snippets, evidence_ids = format_evidence_snippets(
        spread_evidence(evidence, MAX_PERSONA_EVIDENCE), MAX_PERSONA_EVIDENCE
    )
    fenced_evidence = fence_data(snippets, "EVIDENCE")
    fenced_brief = fence_data(brief.markdown, "BRIEF")
    segment_block = "\n\n".join(
        f"[{index + 1}] {_format_segment(segment)}" for index, segment in enumerate(segments)
    )
    prompt = render_prompt(
        "persona_synthesis",
        brief=fenced_brief,
        segments=fence_data(segment_block, "SEGMENTS"),
        evidence=fenced_evidence,
        n=str(n),
        untrusted_rules=UNTRUSTED_RULES,
    )
    if angle and angle.strip():
        prompt += (
            "\n\nThe user asked for the personas to be built around this angle. Choose "
            "people and situations that fit it, staying within the segments and grounded "
            "in the evidence; where the evidence does not cover the angle, say so in the "
            "profile rather than inventing facts.\n"
            + fence_data(angle.strip()[:400], "ANGLE")
        )
    raw = llm.complete_json(prompt, role="analyst")
    if not isinstance(raw, list) or len(raw) < n:
        # The model returned a non-list or too few personas. Retry once,
        # explicitly demanding a JSON array of exactly ``n`` objects.
        raw = llm.complete_json(
            prompt + f"\n\nReturn a JSON array of exactly {n} persona objects.",
            role="analyst",
        )
    elif gaps := _missing_profile_keys(raw[:n]):
        # A full batch where some persona dropped a section: retry once, naming
        # exactly what was left out, rather than discarding the whole batch.
        raw = llm.complete_json(
            prompt
            + f"\n\nReturn a JSON array of exactly {n} persona objects. Every object must "
            f"include all of these keys: {', '.join(PROFILE_KEYS)}. Your previous answer "
            f"left out: {gaps}.",
            role="analyst",
        )
    if not isinstance(raw, list) or len(raw) < n:
        got = f"only {len(raw)}" if isinstance(raw, list) else f"a non-list {type(raw).__name__}"
        raise LLMError(f"persona synthesis returned {got} personas, expected {n}")
    if overlaps := near_duplicates(raw[:n]):
        # Variations on one person make a weak panel: ask once for a more varied
        # set, naming the overlaps. Keep the first set if the retry is unusable.
        retry = llm.complete_json(
            prompt
            + f"\n\nReturn a JSON array of exactly {n} persona objects. Your previous set "
            "was not varied enough: "
            + "; ".join(overlaps)
            + ". Give every person a different job, life stage and set of hobbies.",
            role="analyst",
        )
        if (
            isinstance(retry, list)
            and len(retry) >= n
            and all(isinstance(p, dict) for p in retry[:n])
            and not _missing_profile_keys(retry[:n])
            and len(near_duplicates(retry[:n])) < len(overlaps)
        ):
            raw = retry

    personas: list[Persona] = []
    for index in range(n):
        segment = segments[index % len(segments)]
        profile = raw[index]
        if not isinstance(profile, dict):
            raise LLMError(
                f"persona synthesis for segment {segment.name!r} returned "
                f"{type(profile).__name__}, expected a JSON object"
            )
        check_required_keys(profile, PROFILE_KEYS)
        profile["age"] = _coerce_age(profile.get("age"))
        personas.append(
            Persona(
                id=new_id("per"),
                name=str(profile.get("name", "")).strip(),
                profile=profile,
                segment_id=segment.id,
                provenance=[brief.id, segment.id, *evidence_ids],
                status="draft",
            )
        )
    return personas
