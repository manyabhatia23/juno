"""Multi-persona panel formats: a moderated round table and a reaction wall.

``round_table`` is a sequential group discussion: personas answer the
moderator's prompt one after another, each seeing every answer given before it
(earlier rounds plus earlier speakers in the current round), so a later persona
can agree or push back by name. ``reaction_wall`` is independent: each persona
reacts to one concept without seeing the others, returning a short reaction,
one objection, and whether they would share it. Every count and rate on the
wall is computed in code from the per-persona booleans; the model never
reports a total.

Both run sequentially with one ``role="respondent"`` call per persona turn and
reuse the interview engine's in-character system prompt, so panelists follow
the same anti-sycophancy respondent rules as interviews.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from agora.llm.base import LLM, LLMError
from agora.pipeline.interview import _respondent_system
from agora.prompting import RESPONDENT_RULES, fence_data, render_prompt
from agora.types import Persona

MAX_ROUNDS = 5
_TRUE_STRINGS = {"true", "yes", "y", "1"}


def _discussion_text(transcript: Sequence[dict[str, Any]]) -> str:
    """Render prior panel turns as ``Name (round k): text`` lines."""
    if not transcript:
        return "(nobody has answered yet; you are first)"
    return "\n".join(
        f"{turn['persona_name']} (round {turn['round']}): {turn['text']}" for turn in transcript
    )


def round_table(
    llm: LLM, personas: Sequence[Persona], prompt: str, rounds: int = 1
) -> list[dict[str, Any]]:
    """Run a moderated round table and return the ordered transcript.

    Parameters
    ----------
    llm : LLM
        Completion backend; each turn is one ``role="respondent"`` call.
    personas : Sequence[Persona]
        Panelists, who speak in this order every round.
    prompt : str
        The moderator's question or stimulus.
    rounds : int, optional
        Number of passes around the table (1 to :data:`MAX_ROUNDS`).

    Returns
    -------
    list of dict
        One entry per turn, in speaking order:
        ``{"round", "position", "persona_id", "persona_name", "text"}``.

    Raises
    ------
    ValueError
        If there are no personas, the prompt is blank, or ``rounds`` is out of range.
    """
    if not personas:
        raise ValueError("a round table needs at least one persona")
    if not prompt.strip():
        raise ValueError("the round-table prompt is empty")
    if not 1 <= rounds <= MAX_ROUNDS:
        raise ValueError(f"rounds must be between 1 and {MAX_ROUNDS}")

    transcript: list[dict[str, Any]] = []
    for round_number in range(1, rounds + 1):
        for position, persona in enumerate(personas, start=1):
            user_prompt = render_prompt(
                "panel_round_table",
                untrusted_rules=RESPONDENT_RULES,
                prompt=fence_data(prompt, "MODERATOR_PROMPT"),
                discussion=fence_data(_discussion_text(transcript), "DISCUSSION"),
            )
            text = llm.complete(user_prompt, system=_respondent_system(persona), role="respondent")
            transcript.append(
                {
                    "round": round_number,
                    "position": position,
                    "persona_id": persona.id,
                    "persona_name": persona.name,
                    "text": text.strip(),
                }
            )
    return transcript


def _as_bool(value: Any) -> bool | None:
    """Coerce a model-supplied boolean; return None when it is not readable."""
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.strip():
        return value.strip().lower() in _TRUE_STRINGS
    return None


def reaction_wall(llm: LLM, personas: Sequence[Persona], concept: str) -> dict[str, Any]:
    """Collect one independent reaction per persona and tally it in code.

    A persona whose answer cannot be parsed is recorded with an ``error`` and
    left out of the tallies rather than failing the whole wall.

    Parameters
    ----------
    llm : LLM
        Completion backend; one ``role="respondent"`` JSON call per persona.
    personas : Sequence[Persona]
        Panelists.
    concept : str
        The concept, caption, or ad copy under test.

    Returns
    -------
    dict
        ``{"concept", "reactions": [...], "summary": {...}}`` where each
        reaction is ``{"persona_id", "persona_name", "reaction", "objection",
        "would_share"}`` (or carries ``"error"``), and the summary holds
        ``responded``, ``failed``, ``would_share``, ``would_not_share``,
        ``share_rate`` (0 to 1, or None when nobody responded), and
        ``sharers`` (names), all computed in code.

    Raises
    ------
    ValueError
        If there are no personas or the concept is blank.
    """
    if not personas:
        raise ValueError("a reaction wall needs at least one persona")
    if not concept.strip():
        raise ValueError("the concept is empty")

    user_prompt = render_prompt(
        "panel_reaction_wall",
        untrusted_rules=RESPONDENT_RULES,
        concept=fence_data(concept, "CONCEPT"),
    )
    reactions: list[dict[str, Any]] = []
    for persona in personas:
        entry: dict[str, Any] = {"persona_id": persona.id, "persona_name": persona.name}
        try:
            raw = llm.complete_json(
                user_prompt,
                system=_respondent_system(persona),
                role="respondent",
                required_keys=("reaction", "objection", "would_share"),
            )
        except LLMError as error:
            entry["error"] = str(error)
            reactions.append(entry)
            continue
        share = _as_bool(raw.get("would_share")) if isinstance(raw, dict) else None
        if not isinstance(raw, dict) or share is None:
            entry["error"] = "unreadable answer"
            reactions.append(entry)
            continue
        entry.update(
            reaction=str(raw.get("reaction", "")).strip(),
            objection=str(raw.get("objection", "")).strip(),
            would_share=share,
        )
        reactions.append(entry)

    answered = [r for r in reactions if "error" not in r]
    sharers = [r["persona_name"] for r in answered if r["would_share"]]
    summary = {
        "responded": len(answered),
        "failed": len(reactions) - len(answered),
        "would_share": len(sharers),
        "would_not_share": len(answered) - len(sharers),
        "share_rate": round(len(sharers) / len(answered), 3) if answered else None,
        "sharers": sharers,
    }
    return {"concept": concept, "reactions": reactions, "summary": summary}
