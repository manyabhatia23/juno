"""Discover market segments and synthesize grounded personas.

This stage adapts the TinyTroupe person-factory strategy (see
``prompts/persona_synthesis.md``): the market brief and target segments form the
context, and up to six evidence snippets ground the personas in real customer
patterns. All ``n`` personas are produced in a single JSON completion that sees
every segment and the shared evidence at once, with an explicit instruction that
they be mutually distinct and assigned round-robin across the segments.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from agora.llm.base import LLM, LLMError, check_required_keys
from agora.pipeline.brief import format_evidence_snippets
from agora.pipeline.persona_render import CONSUMER_PROFILE_KEYS
from agora.prompting import UNTRUSTED_RULES, fence_data, render_prompt
from agora.types import Brief, Evidence, Persona, Segment, new_id

MAX_PERSONA_EVIDENCE = 6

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

    snippets, evidence_ids = format_evidence_snippets(evidence, MAX_PERSONA_EVIDENCE)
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
