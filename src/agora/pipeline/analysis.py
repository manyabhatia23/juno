"""Thematic analysis of synthetic interview transcripts.

This module mirrors the reduce-then-report split used by TinyTroupe's extraction
package: :func:`code_transcripts` reduces raw transcripts into agreement-scored,
verbatim-anchored themes (the analog of ``ResultsReducer``), while report writing
lives separately in :mod:`agora.pipeline.report` (the analog of
``ResultsReporter``).

Coding runs multiple independent extractions, drops any quote that is not a
verbatim substring of the transcript it cites (the verbatim guard), then merges
equivalent themes across runs so that cross-run agreement can be measured.
"""

from __future__ import annotations

import json
from collections.abc import Sequence

from agora.llm.base import LLM
from agora.prompting import render_prompt
from agora.types import Persona, Study, Theme, Transcript, new_id


def _render_transcripts(
    transcripts: Sequence[Transcript],
    persona_names: dict[str, str],
) -> str:
    """Render transcripts with turn indices for the coding prompt.

    Parameters
    ----------
    transcripts : Sequence[Transcript]
        Transcripts to render.
    persona_names : dict[str, str]
        Mapping of persona id to display name for the transcript header.

    Returns
    -------
    str
        A text block; one header line per transcript followed by numbered turns
        formatted as ``T<idx> [role]: text``.
    """
    blocks: list[str] = []
    for transcript in transcripts:
        name = persona_names.get(transcript.persona_id, transcript.persona_id)
        lines = [f"Transcript {transcript.id} - persona: {name}"]
        for idx, turn in enumerate(transcript.turns):
            role = turn.get("role", "persona")
            text = turn.get("text", "")
            lines.append(f"T{idx} [{role}]: {text}")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def _turn_text(
    transcripts_by_id: dict[str, Transcript],
    transcript_id: object,
    turn_idx: object,
) -> str | None:
    """Return the text of a cited turn, or ``None`` if the citation is invalid.

    Parameters
    ----------
    transcripts_by_id : dict[str, Transcript]
        Lookup of transcripts by id.
    transcript_id : object
        Cited transcript id (validated here).
    turn_idx : object
        Cited turn index (coerced to ``int`` here).

    Returns
    -------
    str or None
        The turn text, or ``None`` when the transcript or turn does not exist.
    """
    transcript = transcripts_by_id.get(transcript_id)  # type: ignore[arg-type]
    if transcript is None:
        return None
    try:
        idx = int(turn_idx)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    if idx < 0 or idx >= len(transcript.turns):
        return None
    return str(transcript.turns[idx].get("text", ""))


def _guard_quotes(
    quotes: object,
    transcripts_by_id: dict[str, Transcript],
) -> list[dict[str, object]]:
    """Keep only quotes whose text is a verbatim substring of the cited turn.

    Whitespace is stripped from both the quote and the turn text before the
    substring comparison. Quotes with empty text or invalid citations are dropped.

    Parameters
    ----------
    quotes : object
        Raw quote list from an LLM response.
    transcripts_by_id : dict[str, Transcript]
        Lookup of transcripts by id.

    Returns
    -------
    list[dict]
        Surviving quotes, each normalized to ``transcript_id``, ``turn_idx``
        (int), and ``text``.
    """
    if not isinstance(quotes, list):
        return []
    kept: list[dict[str, object]] = []
    for quote in quotes:
        if not isinstance(quote, dict):
            continue
        transcript_id = quote.get("transcript_id")
        turn_idx = quote.get("turn_idx")
        text = quote.get("text")
        if not isinstance(text, str) or not text.strip():
            continue
        turn_text = _turn_text(transcripts_by_id, transcript_id, turn_idx)
        if turn_text is None:
            continue
        if text.strip() not in turn_text.strip():
            continue
        kept.append(
            {
                "transcript_id": transcript_id,
                "turn_idx": int(turn_idx),  # type: ignore[arg-type]
                "text": text,
            }
        )
    return kept


def code_transcripts(
    llm: LLM,
    study: Study,
    transcripts: Sequence[Transcript],
    personas: Sequence[Persona],
    *,
    runs: int = 3,
) -> list[Theme]:
    """Extract agreement-scored, verbatim-anchored themes from transcripts.

    Runs ``runs`` independent coding passes, applies the verbatim guard to each
    pass, merges equivalent themes across passes in a single call, and re-applies
    the guard to the merged quotes. Each returned theme records how many distinct
    runs found it (agreement) and how many distinct personas it is grounded in
    (support).

    Parameters
    ----------
    llm : LLM
        Completion backend; coding and merge calls use ``role="analyst"``.
    study : Study
        The study being analyzed; its goal drives the extraction objective.
    transcripts : Sequence[Transcript]
        Interview transcripts to code.
    personas : Sequence[Persona]
        Personas enrolled in the study, used to resolve names and support counts.
    runs : int, optional
        Number of independent coding passes, by default ``3``.

    Returns
    -------
    list[Theme]
        Merged themes with ``agreement``, ``support``, and code-verified quotes.
    """
    transcripts_by_id = {transcript.id: transcript for transcript in transcripts}
    persona_names = {persona.id: persona.name for persona in personas}
    persona_of_transcript = {transcript.id: transcript.persona_id for transcript in transcripts}

    rendered = _render_transcripts(transcripts, persona_names)

    tagged_themes: list[dict[str, object]] = []
    for run_index in range(runs):
        coding_prompt = render_prompt("thematic_coding", goal=study.goal, transcripts=rendered)
        raw = llm.complete_json(coding_prompt, role="analyst")
        if not isinstance(raw, list):
            continue
        for theme in raw:
            if not isinstance(theme, dict):
                continue
            guarded = _guard_quotes(theme.get("quotes"), transcripts_by_id)
            if not guarded:
                continue
            tagged_themes.append(
                {
                    "run": run_index,
                    "label": theme.get("label", ""),
                    "description": theme.get("description", ""),
                    "quotes": guarded,
                }
            )

    if not tagged_themes:
        return []

    merge_prompt = render_prompt(
        "theme_merge",
        goal=study.goal,
        themes=json.dumps(tagged_themes, indent=2, ensure_ascii=False),
    )
    merged = llm.complete_json(merge_prompt, role="analyst")
    if not isinstance(merged, list):
        return []

    themes: list[Theme] = []
    for entry in merged:
        if not isinstance(entry, dict):
            continue
        guarded = _guard_quotes(entry.get("quotes"), transcripts_by_id)
        if not guarded:
            continue

        source = entry.get("source")
        source_runs: set[int] = set()
        if isinstance(source, list):
            for item in source:
                if isinstance(item, dict) and "run" in item:
                    try:
                        source_runs.add(int(item["run"]))
                    except (TypeError, ValueError):
                        continue

        quote_records: list[dict[str, object]] = []
        persona_ids: set[str] = set()
        for quote in guarded:
            transcript_id = quote["transcript_id"]
            persona_id = persona_of_transcript.get(transcript_id, "")  # type: ignore[arg-type]
            if persona_id:
                persona_ids.add(persona_id)
            quote_records.append(
                {
                    "persona_id": persona_id,
                    "transcript_id": transcript_id,
                    "turn_idx": quote["turn_idx"],
                    "text": quote["text"],
                }
            )

        agreement = len(source_runs) / runs if runs else 0.0
        themes.append(
            Theme(
                id=new_id("thm"),
                study_id=study.id,
                label=str(entry.get("label", "")),
                description=str(entry.get("description", "")),
                quotes=quote_records,
                support=len(persona_ids),
                agreement=agreement,
            )
        )
    return themes


def saturation_curve(
    themes: Sequence[Theme],
    transcript_order: Sequence[str],
) -> list[int]:
    """Compute the cumulative count of distinct themes as transcripts are added.

    A theme is "first evidenced" at the earliest transcript in ``transcript_order``
    that appears among its quotes. The value at position ``i`` is the number of
    themes first evidenced by transcript ``i`` (inclusive).

    Parameters
    ----------
    themes : Sequence[Theme]
        Coded themes with transcript-anchored quotes.
    transcript_order : Sequence[str]
        Transcript ids in the order they were collected.

    Returns
    -------
    list[int]
        A non-decreasing list the same length as ``transcript_order``.
    """
    order_index = {transcript_id: i for i, transcript_id in enumerate(transcript_order)}
    first_positions: list[int] = []
    for theme in themes:
        positions = [
            order_index[quote["transcript_id"]]
            for quote in theme.quotes
            if quote.get("transcript_id") in order_index
        ]
        if positions:
            first_positions.append(min(positions))
    return [
        sum(1 for position in first_positions if position <= i)
        for i in range(len(transcript_order))
    ]
