"""Synthetic qualitative interviews driven by the Claude CLI.

A study is a goal plus a discussion guide (an ordered list of questions). For
each enrolled persona we walk the guide question by question, letting the
persona answer in character and letting a moderator decide, up to a bounded
number of times, whether to probe deeper or move on. The resulting
:class:`~agora.types.Transcript` records every turn; the list index of a turn is
its citation anchor (``turn_idx``) used later by thematic analysis and reports.

The persona system prompt is produced by
``agora.pipeline.persona_render.render_persona_system`` (built separately); this
module imports it and never reimplements persona rendering.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence

from agora.llm.base import LLM
from agora.pipeline.persona_render import render_persona_system
from agora.prompting import render_prompt
from agora.store.studies import StudyStore, TranscriptStore
from agora.types import Persona, Study, Transcript, new_id


def format_turns(turns: list[dict]) -> str:
    """Render turns as a numbered, readable transcript for use in prompts.

    Each line is ``T<i> [<role>]: <text>`` where ``i`` is the turn's index in
    ``turns``. Those indices are the citation anchors, so they always equal the
    list positions.

    Parameters
    ----------
    turns : list of dict
        Turns shaped as ``{"role": "moderator" | "persona", "text": str}``.

    Returns
    -------
    str
        One line per turn, joined by newlines. Empty when ``turns`` is empty.
    """
    return "\n".join(
        f"T{index} [{turn['role']}]: {turn['text']}" for index, turn in enumerate(turns)
    )


def _respondent_system(persona: Persona, study: Study | None = None) -> str:
    """Build the system prompt that keeps a persona answering in character.

    The prompt is the persona sheet (from ``render_persona_system``) followed by
    the shared respondent rules, and, when a study is supplied, a one line note
    about the interview context.

    Parameters
    ----------
    persona : Persona
        The respondent to render.
    study : Study or None, optional
        The study providing interview context, or ``None`` for free chat.

    Returns
    -------
    str
        The composed respondent system prompt.
    """
    system = render_persona_system(persona) + "\n\n" + render_prompt("respondent_rules")
    if study is not None:
        system += (
            "\n\nInterview context: you are being interviewed for a study about the "
            f"following. {study.goal}"
        )
    return system


def _respondent_prompt(turns: list[dict], study: Study | None = None) -> str:
    """Build the user prompt asking the persona to answer the latest turn.

    Parameters
    ----------
    turns : list of dict
        The conversation so far; the last turn is the one to answer.
    study : Study or None, optional
        The study whose goal frames the answer, or ``None`` for free chat.

    Returns
    -------
    str
        A prompt containing the study goal (if any), the conversation so far,
        and an instruction to respond to the last question in character.
    """
    lines: list[str] = []
    if study is not None:
        lines.append(f"Study goal: {study.goal}")
        lines.append("")
    lines.append("Conversation so far:")
    lines.append(format_turns(turns))
    lines.append("")
    lines.append("Respond to the last question in character.")
    return "\n".join(lines)


def run_interview(
    llm: LLM,
    persona: Persona,
    study: Study,
    *,
    max_probes: int = 2,
) -> Transcript:
    """Interview one persona across a study's discussion guide.

    For every guide question the moderator asks the question verbatim, the
    persona answers in character, and the moderator then decides up to
    ``max_probes`` times whether to probe deeper or move on. Probes are added as
    additional moderator/persona turn pairs.

    Parameters
    ----------
    llm : LLM
        Completion backend; respondent calls use role ``"respondent"`` and
        moderator probe decisions use role ``"moderator"``.
    persona : Persona
        The synthetic respondent.
    study : Study
        The study whose ``goal`` frames answers and whose ``guide`` drives the
        questions.
    max_probes : int, optional
        Maximum number of follow-up probes per guide question, by default 2.

    Returns
    -------
    Transcript
        A completed transcript whose ``turns`` list is the full conversation.
    """
    system = _respondent_system(persona, study)
    turns: list[dict] = []

    for question in study.guide:
        turns.append({"role": "moderator", "text": question})
        answer = llm.complete(
            _respondent_prompt(turns, study),
            system=system,
            role="respondent",
        )
        turns.append({"role": "persona", "text": answer})

        for _ in range(max_probes):
            decision = llm.complete_json(
                render_prompt(
                    "probe_decision",
                    goal=study.goal,
                    question=question,
                    conversation=format_turns(turns),
                ),
                system=render_prompt("moderator_system"),
                role="moderator",
                required_keys=("action",),
            )
            probe_question = decision.get("question")
            if decision.get("action") != "probe" or not probe_question:
                break
            turns.append({"role": "moderator", "text": probe_question})
            probe_answer = llm.complete(
                _respondent_prompt(turns, study),
                system=system,
                role="respondent",
            )
            turns.append({"role": "persona", "text": probe_answer})

    return Transcript(
        id=new_id("tra"),
        study_id=study.id,
        persona_id=persona.id,
        turns=turns,
        status="completed",
    )


def run_study(
    llm: LLM,
    conn: sqlite3.Connection,
    study: Study,
    personas: Sequence[Persona],
    *,
    max_probes: int = 2,
) -> list[Transcript]:
    """Run a study across every persona and persist results as it goes.

    The study is marked ``running`` before the first interview and ``completed``
    after the last. Each transcript is saved immediately after its interview
    finishes, so an interrupted run leaves the transcripts already gathered
    durably on disk.

    Parameters
    ----------
    llm : LLM
        Completion backend passed through to each interview.
    conn : sqlite3.Connection
        Open connection with the Agora schema applied.
    study : Study
        The study to run; its row must already exist.
    personas : Sequence of Persona
        The enrolled respondents, interviewed in order.
    max_probes : int, optional
        Maximum probes per guide question, by default 2.

    Returns
    -------
    list of Transcript
        One completed transcript per persona, in interview order.
    """
    studies = StudyStore(conn)
    transcripts_store = TranscriptStore(conn)

    studies.set_status(study.id, "running")
    transcripts: list[Transcript] = []
    for persona in personas:
        transcript = run_interview(llm, persona, study, max_probes=max_probes)
        transcripts_store.save(transcript)
        transcripts.append(transcript)
    studies.set_status(study.id, "completed")
    return transcripts


def chat_turn(
    llm: LLM,
    persona: Persona,
    turns: list[dict],
    user_message: str,
) -> tuple[str, list[dict]]:
    """Advance a free-form chat with a persona by one exchange.

    Appends the moderator's message and the persona's in-character reply to
    ``turns`` and returns both. Powers the interactive CLI REPL.

    Parameters
    ----------
    llm : LLM
        Completion backend; the reply uses role ``"respondent"``.
    persona : Persona
        The persona replying in character.
    turns : list of dict
        The running conversation, mutated in place with the two new turns.
    user_message : str
        The moderator's message to the persona.

    Returns
    -------
    tuple of (str, list of dict)
        The persona's reply text and the updated ``turns`` list.
    """
    system = _respondent_system(persona)
    turns.append({"role": "moderator", "text": user_message})
    reply = llm.complete(
        _respondent_prompt(turns),
        system=system,
        role="respondent",
    )
    turns.append({"role": "persona", "text": reply})
    return reply, turns
