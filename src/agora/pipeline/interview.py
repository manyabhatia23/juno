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

import re
import sqlite3
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed

from agora.llm.base import LLM
from agora.parallel import default_workers
from agora.pipeline.persona_render import render_persona_system
from agora.prompting import RESPONDENT_RULES, UNTRUSTED_RULES, fence_data, render_prompt
from agora.store.studies import StudyStore, TranscriptStore
from agora.types import Persona, Study, Transcript, new_id

# Maximum number of trailing conversation turns rendered into a respondent or
# probe-decision prompt. Full turns are always retained in the Transcript; only
# the prompt view is bounded, keeping per-call context roughly constant instead
# of growing with the conversation length.
MAX_HISTORY_TURNS = 24


def format_turns(turns: list[dict], last: int | None = None) -> str:
    """Render turns as a numbered, readable transcript for use in prompts.

    Each line is ``T<i> [<role>]: <text>`` where ``i`` is the turn's index in
    ``turns``. Those indices are the citation anchors, so they always equal the
    list positions, even when only a trailing window is rendered.

    Parameters
    ----------
    turns : list of dict
        Turns shaped as ``{"role": "moderator" | "persona", "text": str}``.
    last : int or None, optional
        When given, render only the last ``last`` turns. If earlier turns are
        dropped, the output starts with a literal marker line
        ``[earlier turns omitted: N]`` where ``N`` is the count dropped. The
        rendered turns keep their original indices. ``None`` (default) renders
        every turn with no marker.

    Returns
    -------
    str
        One line per rendered turn, joined by newlines, optionally preceded by
        the omission marker. Empty when ``turns`` is empty.
    """
    total = len(turns)
    start = 0 if last is None or last >= total else total - last
    lines: list[str] = []
    if start > 0:
        lines.append(f"[earlier turns omitted: {start}]")
    lines.extend(
        f"T{index} [{turns[index]['role']}]: {turns[index]['text']}"
        for index in range(start, total)
    )
    return "\n".join(lines)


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
    system = (
        render_persona_system(persona)
        + "\n\n"
        + render_prompt("respondent_rules")
        + "\n\n"
        + RESPONDENT_RULES
    )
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
    lines.append(fence_data(format_turns(turns, last=MAX_HISTORY_TURNS), "CONVERSATION"))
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
                    conversation=fence_data(
                        format_turns(turns, last=MAX_HISTORY_TURNS), "CONVERSATION"
                    ),
                    untrusted_rules=UNTRUSTED_RULES,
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
    """Run a study across every persona concurrently and persist as they finish.

    The study is marked ``running`` before any interview starts. Each persona is
    interviewed on its own worker thread (bounded by
    :func:`agora.parallel.default_workers`), but every transcript is persisted on
    the main thread as its interview completes, so store writes never happen off
    the main thread. When every interview succeeds the study is marked
    ``completed`` and transcripts are returned in persona (submission) order.

    Crash safety: if any interview raises, all other submitted interviews are
    still drained and every transcript that completed successfully is persisted
    on the main thread first; only then is the study marked ``failed`` and the
    first observed exception re-raised, so the study is never left stuck in
    ``running`` and completed work stays durable.

    Parameters
    ----------
    llm : LLM
        Completion backend passed through to each interview.
    conn : sqlite3.Connection
        Open connection with the Agora schema applied.
    study : Study
        The study to run; its row must already exist.
    personas : Sequence of Persona
        The enrolled respondents.
    max_probes : int, optional
        Maximum probes per guide question, by default 2.

    Returns
    -------
    list of Transcript
        One completed transcript per persona, in persona (submission) order.
    """
    studies = StudyStore(conn)
    transcripts_store = TranscriptStore(conn)

    studies.set_status(study.id, "running")
    results: dict[int, Transcript] = {}
    error: Exception | None = None
    with ThreadPoolExecutor(max_workers=default_workers()) as executor:
        futures = {
            executor.submit(run_interview, llm, persona, study, max_probes=max_probes): index
            for index, persona in enumerate(personas)
        }
        for future in as_completed(futures):
            index = futures[future]
            try:
                transcript = future.result()
            except Exception as exc:  # noqa: BLE001 - surfaced after draining
                if error is None:
                    error = exc
                continue
            # Persist on the main thread only; workers never touch the store.
            transcripts_store.save(transcript)
            results[index] = transcript

    if error is not None:
        studies.set_status(study.id, "failed")
        raise error
    studies.set_status(study.id, "completed")
    return [results[index] for index in sorted(results)]


def chat_turn(
    llm: LLM,
    persona: Persona,
    turns: list[dict],
    user_message: str,
    *,
    style: str | None = None,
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
    style : str or None, optional
        Extra delivery instructions appended to the persona's system prompt
        (e.g. "this is a phone call, speak naturally"); None keeps the
        written-interview behaviour.

    Returns
    -------
    tuple of (str, list of dict)
        The persona's reply text and the updated ``turns`` list.
    """
    system = _respondent_system(persona)
    if style:
        system = f"{system}\n\n{style}"
    turns.append({"role": "moderator", "text": user_message})
    reply = llm.complete(
        _respondent_prompt(turns),
        system=system,
        role="respondent",
    )
    turns.append({"role": "persona", "text": reply})
    return reply, turns


_CITED_EVIDENCE_RE = re.compile(r"\[E:\s*([A-Za-z0-9_]+)\s*\]")
_NON_EVIDENCE_PREFIXES = ("brf_", "seg_")


def persona_evidence_ids(persona: Persona) -> list[str]:
    """Return the evidence ids a persona was synthesized from.

    Persona provenance is ``[brief_id, segment_id, *evidence_ids]`` (see
    :func:`agora.pipeline.factory.synthesize_personas`); the brief and segment
    entries are dropped so only evidence ids remain.

    Parameters
    ----------
    persona : Persona
        The persona whose provenance is read.

    Returns
    -------
    list of str
        Evidence ids in provenance order, deduplicated.
    """
    ids: list[str] = []
    for item in persona.provenance or []:
        if not isinstance(item, str) or item == persona.segment_id:
            continue
        if item.startswith(_NON_EVIDENCE_PREFIXES) or item in ids:
            continue
        ids.append(item)
    return ids


def cited_evidence_ids(text: str) -> list[str]:
    """Return the ``[E:<id>]`` ids cited in ``text``, in order, deduplicated."""
    return list(dict.fromkeys(_CITED_EVIDENCE_RE.findall(text)))


def chat_reply(
    llm: LLM,
    persona: Persona,
    turns: list[dict],
    user_message: str,
    *,
    style: str | None = None,
) -> tuple[str, list[dict], dict[str, list[str]]]:
    """Advance a chat by one exchange and report what the reply is based on.

    Wraps :func:`chat_turn` (same single ``role="respondent"`` call) and adds
    the reply's grounding: the evidence ids the persona was built from, and any
    ``[E:<id>]`` ids the reply itself cites. Cited ids are returned as the
    model wrote them; callers holding the evidence store should drop ids that
    do not resolve before showing them.

    Parameters
    ----------
    llm : LLM
        Completion backend.
    persona : Persona
        The persona replying in character.
    turns : list of dict
        The running conversation, mutated in place.
    user_message : str
        The message to the persona.
    style : str or None, optional
        Delivery instructions passed to :func:`chat_turn`.

    Returns
    -------
    tuple of (str, list of dict, dict)
        The reply, the updated turns, and ``{"grounding": [...], "cited": [...]}``.
    """
    reply, turns = chat_turn(llm, persona, turns, user_message, style=style)
    return reply, turns, {
        "grounding": persona_evidence_ids(persona),
        "cited": cited_evidence_ids(reply),
    }
