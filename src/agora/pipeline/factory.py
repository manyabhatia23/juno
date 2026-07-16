"""Discover market segments and synthesize grounded personas.

This stage adapts the TinyTroupe person-factory strategy (see
``prompts/persona_synthesis.md``): the market brief and target segment form the
context, up to six evidence snippets ground the person in real customer
patterns, and the mini-biographies of personas generated so far are fed back in
to force diversity. Each persona is produced by a single JSON completion.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from agora.llm.base import LLM
from agora.pipeline.brief import format_evidence_snippets
from agora.prompting import render_prompt
from agora.types import Brief, Evidence, Persona, Segment, new_id

MAX_PERSONA_EVIDENCE = 6

# The profile keys required from persona synthesis, following the shared Contract
# (TinyTroupe agent-spec shape). Kept as the required_keys for the JSON call.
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
)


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
    """
    raw = llm.complete_json(
        render_prompt("segments", brief=brief.markdown, n=str(n)),
        role="analyst",
    )
    items = raw if isinstance(raw, list) else raw.get("segments", [])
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


def _minibio(persona: Persona) -> str:
    """Build a one-line mini-biography used for the diversity feedback loop.

    Parameters
    ----------
    persona : Persona
        A persona already generated in this run.

    Returns
    -------
    str
        A short bio starting with the persona's name.
    """
    profile = persona.profile
    occupation = profile.get("occupation", {})
    title = occupation.get("title", "") if isinstance(occupation, dict) else str(occupation)
    age = profile.get("age", "")
    quote = str(profile.get("quote", "")).strip()
    header = ", ".join(part for part in [persona.name, str(age), title] if part)
    return f"{header}. {quote}".strip()


def synthesize_personas(
    llm: LLM,
    brief: Brief,
    segments: Sequence[Segment],
    *,
    n: int,
    evidence: Sequence[Evidence] = (),
) -> list[Persona]:
    """Synthesize ``n`` grounded personas round-robin across segments.

    One JSON completion (``role="analyst"``) produces each persona. The
    mini-biographies of already-generated personas are passed back into every
    subsequent prompt so the model avoids repeating them.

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
        Source snippets to ground personas; up to 6 are included per call.

    Returns
    -------
    list of Persona
        The synthesized personas, each ``status="draft"`` with provenance
        listing the brief id, segment id, and included evidence ids.

    Raises
    ------
    ValueError
        If ``segments`` is empty or ``n`` is not positive.
    """
    if n <= 0:
        raise ValueError("n must be a positive integer")
    if not segments:
        raise ValueError("at least one segment is required to synthesize personas")

    snippets, evidence_ids = format_evidence_snippets(evidence, MAX_PERSONA_EVIDENCE)
    personas: list[Persona] = []
    prior_bios: list[str] = []
    for index in range(n):
        segment = segments[index % len(segments)]
        prior_text = "\n".join(f"- {bio}" for bio in prior_bios) or "None yet."
        profile = llm.complete_json(
            render_prompt(
                "persona_synthesis",
                brief=brief.markdown,
                segment=_format_segment(segment),
                evidence=snippets,
                prior_bios=prior_text,
            ),
            role="analyst",
            required_keys=PROFILE_KEYS,
        )
        profile["age"] = _coerce_age(profile.get("age"))
        persona = Persona(
            id=new_id("per"),
            name=str(profile.get("name", "")).strip(),
            profile=profile,
            segment_id=segment.id,
            provenance=[brief.id, segment.id, *evidence_ids],
            status="draft",
        )
        personas.append(persona)
        prior_bios.append(_minibio(persona))
    return personas
