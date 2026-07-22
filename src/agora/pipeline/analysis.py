"""Thematic analysis of synthetic interview transcripts.

This module mirrors the reduce-then-report split used by TinyTroupe's extraction
package: :func:`code_transcripts` reduces raw transcripts into
coder-reliability-scored, verbatim-anchored themes (the analog of
``ResultsReducer``), while report writing
lives separately in :mod:`agora.pipeline.report` (the analog of
``ResultsReporter``).

Coding runs multiple independent extractions, drops any quote that is not a
substantial normalized substring of the transcript it cites (the verbatim guard),
then merges equivalent themes so that coder reliability can be measured.
"""

from __future__ import annotations

import json
from collections.abc import Sequence

from agora.llm.base import LLM
from agora.parallel import parallel_map
from agora.prompting import UNTRUSTED_RULES, fence_data, render_prompt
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


def _normalize_text(text: str) -> str:
    """Collapse whitespace around a quote or turn.

    Parameters
    ----------
    text : str
        Text to normalize.

    Returns
    -------
    str
        Text stripped of edge whitespace with internal whitespace collapsed to
        single spaces.
    """
    return " ".join(text.split())


def _is_substantive_quote(text: str) -> bool:
    """Return whether a normalized quote is long enough to ground a theme.

    Parameters
    ----------
    text : str
        Normalized quote text.

    Returns
    -------
    bool
        ``True`` when the quote has at least 15 characters or at least 3 words.
    """
    return len(text) >= 15 or len(text.split()) >= 3


def _guard_quotes(
    quotes: object,
    transcripts_by_id: dict[str, Transcript],
) -> list[dict[str, object]]:
    """Keep only substantial quotes verified against the cited turn.

    Quote and turn text are whitespace-normalized before substring matching.
    The persisted quote text is the exact normalized string that passed the
    guard. Quotes with invalid citations or micro-fragment text are dropped.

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
        if not isinstance(text, str):
            continue
        normalized_text = _normalize_text(text)
        if not normalized_text or not _is_substantive_quote(normalized_text):
            continue
        turn_text = _turn_text(transcripts_by_id, transcript_id, turn_idx)
        if turn_text is None:
            continue
        if normalized_text not in _normalize_text(turn_text):
            continue
        kept.append(
            {
                "transcript_id": transcript_id,
                "turn_idx": int(turn_idx),  # type: ignore[arg-type]
                "text": normalized_text,
            }
        )
    return kept


def _quote_anchor(quote: object) -> tuple[object, int, str] | None:
    """Return the transcript, turn, and text anchor for a guarded quote.

    The whitespace-normalized quote text is part of the anchor so that two
    distinct snippets drawn from the same transcript turn are treated as
    separate evidence when deriving cross-run agreement.

    Parameters
    ----------
    quote : object
        Quote object from a guarded theme.

    Returns
    -------
    tuple or None
        ``(transcript_id, turn_idx, normalized_text)`` when the fields are
        present, the turn index is coercible to ``int``, and the text is a
        string.
    """
    if not isinstance(quote, dict):
        return None
    try:
        turn_idx = int(quote["turn_idx"])
    except (KeyError, TypeError, ValueError):
        return None
    text = quote.get("text")
    if not isinstance(text, str):
        return None
    return quote.get("transcript_id"), turn_idx, _normalize_text(text)


def _source_runs_from_anchors(
    merged_quotes: Sequence[dict[str, object]],
    tagged_themes: Sequence[dict[str, object]],
    runs: int,
) -> set[int]:
    """Derive source runs by matching merged quote anchors to run themes.

    Parameters
    ----------
    merged_quotes : Sequence[dict[str, object]]
        Guarded quotes from the merged theme.
    tagged_themes : Sequence[dict[str, object]]
        Surviving run-level themes that were sent to the merge LLM.
    runs : int
        Number of coding runs requested.

    Returns
    -------
    set[int]
        Run indices whose surviving themes share at least one quote anchor
        (transcript id, turn index, and normalized text) with the merged theme.
    """
    merged_anchors = {
        anchor for quote in merged_quotes if (anchor := _quote_anchor(quote)) is not None
    }
    if not merged_anchors:
        return set()

    source_runs: set[int] = set()
    for theme in tagged_themes:
        try:
            run_index = int(theme["run"])
        except (KeyError, TypeError, ValueError):
            continue
        if run_index < 0 or run_index >= runs:
            continue
        quotes = theme.get("quotes", [])
        if not isinstance(quotes, list):
            continue
        if any(_quote_anchor(quote) in merged_anchors for quote in quotes):
            source_runs.add(run_index)
    return source_runs


def _fallback_source_runs(source: object, runs: int) -> set[int]:
    """Read bounded run indices from a merge response fallback source field.

    Parameters
    ----------
    source : object
        Merge LLM ``source`` value.
    runs : int
        Number of coding runs requested.

    Returns
    -------
    set[int]
        In-range source run indices.
    """
    source_runs: set[int] = set()
    if not isinstance(source, list):
        return source_runs
    for item in source:
        if not isinstance(item, dict) or "run" not in item:
            continue
        try:
            run_index = int(item["run"])
        except (TypeError, ValueError):
            continue
        if 0 <= run_index < runs:
            source_runs.add(run_index)
    return source_runs


def _agreement(source_runs: set[int], runs: int) -> float:
    """Return a coder-reliability fraction clamped to the closed interval [0, 1].

    Parameters
    ----------
    source_runs : set[int]
        Distinct coding-run indices that re-identified a theme.
    runs : int
        Number of coding runs requested.

    Returns
    -------
    float
        Bounded coder-reliability fraction.
    """
    if runs <= 0:
        return 0.0
    return max(0.0, min(1.0, len(source_runs) / runs))


def code_transcripts(
    llm: LLM,
    study: Study,
    transcripts: Sequence[Transcript],
    personas: Sequence[Persona],
    *,
    runs: int = 3,
) -> list[Theme]:
    """Extract coder-reliability-scored, verbatim-anchored themes from transcripts.

    Runs ``runs`` independent coding passes, applies the verbatim guard to each
    pass, merges equivalent themes across passes in a single call, and re-applies
    the guard to the merged quotes. Each returned theme records how many distinct
    coding runs found it (internal field ``agreement``) and how many distinct
    synthetic personas it is grounded in (``support``).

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
        Merged themes with coder reliability, support, and code-verified quotes.
    """
    transcripts_by_id = {transcript.id: transcript for transcript in transcripts}
    persona_names = {persona.id: persona.name for persona in personas}
    persona_of_transcript = {transcript.id: transcript.persona_id for transcript in transcripts}

    rendered = fence_data(_render_transcripts(transcripts, persona_names), "TRANSCRIPTS")

    def _code_run(run_index: int) -> list[dict[str, object]]:
        """Run one coding pass and return its guarded, run-tagged themes.

        Parameters
        ----------
        run_index : int
            Zero-based index of this coding pass, recorded on each theme.

        Returns
        -------
        list of dict
            Guarded themes for this run; empty when the response is not a
            theme list.
        """
        coding_prompt = render_prompt(
            "thematic_coding",
            goal=study.goal,
            transcripts=rendered,
            untrusted_rules=UNTRUSTED_RULES,
        )
        raw = llm.complete_json(coding_prompt, role="analyst")
        if not isinstance(raw, list):
            return []
        run_themes: list[dict[str, object]] = []
        for theme in raw:
            if not isinstance(theme, dict):
                continue
            guarded = _guard_quotes(theme.get("quotes"), transcripts_by_id)
            if not guarded:
                continue
            run_themes.append(
                {
                    "run": run_index,
                    "label": theme.get("label", ""),
                    "description": theme.get("description", ""),
                    "quotes": guarded,
                }
            )
        return run_themes

    # The coding passes are independent; run them concurrently, then flatten in
    # run order (parallel_map preserves input order) so the merge input is
    # identical to the serial build.
    tagged_themes: list[dict[str, object]] = []
    for run_themes in parallel_map(_code_run, list(range(runs))):
        tagged_themes.extend(run_themes)

    if not tagged_themes:
        return []

    merge_prompt = render_prompt(
        "theme_merge",
        goal=study.goal,
        themes=fence_data(json.dumps(tagged_themes, indent=2, ensure_ascii=False), "THEMES"),
        untrusted_rules=UNTRUSTED_RULES,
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

        source_runs = _source_runs_from_anchors(guarded, tagged_themes, runs)
        if not source_runs:
            source_runs = _fallback_source_runs(entry.get("source"), runs)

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

        agreement = _agreement(source_runs, runs)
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
