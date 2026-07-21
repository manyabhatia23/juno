"""Tests for the interview pipeline and study/transcript stores.

All LLM interaction goes through ``FakeLLM`` and the database is the in-memory
``conn`` fixture, so nothing here touches the Claude CLI or the network. The
persona rendering module is built in parallel; if it is not yet present a small
stub is injected so ``agora.pipeline.interview`` still imports.
"""

from __future__ import annotations

import json
import sqlite3
import sys
import types

import pytest

from agora.llm.base import FakeLLM
from agora.store.studies import StudyStore, TranscriptStore
from agora.types import Persona, Study, Transcript, new_id


def _ensure_persona_render() -> None:
    """Inject a minimal ``persona_render`` stub if the real module is absent."""
    try:
        import agora.pipeline.persona_render  # noqa: F401
    except ModuleNotFoundError:
        stub = types.ModuleType("agora.pipeline.persona_render")

        def render_persona_system(persona: Persona) -> str:
            return f"You are {persona.name}, age {persona.profile.get('age')}."

        stub.render_persona_system = render_persona_system  # type: ignore[attr-defined]
        sys.modules["agora.pipeline.persona_render"] = stub


def _load_interview():
    """Import the interview module lazily, after ensuring its dependency."""
    _ensure_persona_render()
    from agora.pipeline import interview

    return interview


def _stub_persona() -> Persona:
    """Build a minimal active persona for interviewing."""
    return Persona(
        id=new_id("per"),
        name="Dana Lee",
        profile={"name": "Dana Lee", "age": 34, "occupation": {"title": "Nurse"}},
        status="active",
    )


def _stub_study() -> Study:
    """Build a two-question interview study."""
    return Study(
        id=new_id("stu"),
        kind="interview",
        goal="Understand how nurses choose a meal kit subscription.",
        guide=[
            "How do you handle dinner on a work night?",
            "What would make you cancel a subscription?",
        ],
        persona_ids=[],
    )


def _interview_script() -> list[str]:
    """FakeLLM responses: answer, probe, probe-answer, next, answer, next."""
    return [
        "answer1",
        json.dumps({"action": "probe", "question": "probe-q", "reason": "too vague"}),
        "probe-answer",
        json.dumps({"action": "next", "question": None, "reason": "specific enough"}),
        "answer2",
        json.dumps({"action": "next", "question": None, "reason": "specific enough"}),
    ]


def test_format_turns_uses_indices_as_anchors() -> None:
    interview = _load_interview()
    turns = [
        {"role": "moderator", "text": "hi"},
        {"role": "persona", "text": "hello"},
    ]
    assert interview.format_turns(turns) == "T0 [moderator]: hi\nT1 [persona]: hello"
    assert interview.format_turns([]) == ""


def test_format_turns_bounds_to_last_n_with_marker() -> None:
    interview = _load_interview()
    turns = [
        {"role": "moderator" if index % 2 == 0 else "persona", "text": f"t{index}"}
        for index in range(30)
    ]

    rendered = interview.format_turns(turns, last=24)
    lines = rendered.split("\n")

    # One omission marker plus exactly 24 rendered turns.
    assert lines[0] == "[earlier turns omitted: 6]"
    assert len(lines) == 25
    # Rendered turns keep their original indices, not a re-based count.
    assert lines[1].startswith("T6 [")
    assert lines[-1].startswith("T29 [")
    # No window means every turn and no marker (backwards compatible).
    assert "omitted" not in interview.format_turns(turns)
    assert interview.format_turns(turns).startswith("T0 [")


def test_run_interview_bounds_prompt_history_but_transcript_keeps_all() -> None:
    interview = _load_interview()
    persona = _stub_persona()
    guide = [f"Q{index}?" for index in range(15)]
    study = Study(id=new_id("stu"), kind="interview", goal="g", guide=guide, persona_ids=[])
    llm = FakeLLM([f"answer{index}" for index in range(15)])

    transcript = interview.run_interview(llm, persona, study, max_probes=0)

    # Every turn is retained in the persisted transcript (persistence unchanged).
    assert len(transcript.turns) == 30
    # The final respondent prompt only shows a bounded, fenced window.
    respondent_prompts = [call["prompt"] for call in llm.calls if call["role"] == "respondent"]
    last_prompt = respondent_prompts[-1]
    assert "[earlier turns omitted:" in last_prompt
    assert "<<<CONVERSATION>>>" in last_prompt
    # The oldest turns are dropped from the prompt view.
    assert "T0 [" not in last_prompt


def test_run_interview_turn_sequence_and_probe_bound() -> None:
    interview = _load_interview()
    persona = _stub_persona()
    study = _stub_study()
    llm = FakeLLM(_interview_script())

    transcript = interview.run_interview(llm, persona, study, max_probes=2)

    assert transcript.status == "completed"
    assert transcript.study_id == study.id
    assert transcript.persona_id == persona.id
    assert transcript.turns == [
        {"role": "moderator", "text": study.guide[0]},
        {"role": "persona", "text": "answer1"},
        {"role": "moderator", "text": "probe-q"},
        {"role": "persona", "text": "probe-answer"},
        {"role": "moderator", "text": study.guide[1]},
        {"role": "persona", "text": "answer2"},
    ]
    # Turn index is the citation anchor.
    assert transcript.turns[2]["text"] == "probe-q"
    # The whole script was consumed exactly (probing stayed bounded).
    assert llm.responses == []

    roles = [call["role"] for call in llm.calls]
    assert roles == [
        "respondent",
        "moderator",
        "respondent",
        "moderator",
        "respondent",
        "moderator",
    ]


def test_run_interview_respects_max_probes_zero() -> None:
    interview = _load_interview()
    persona = _stub_persona()
    study = _stub_study()
    # With no probes allowed, only one answer per guide question is requested.
    llm = FakeLLM(["a1", "a2"])

    transcript = interview.run_interview(llm, persona, study, max_probes=0)

    assert [t["text"] for t in transcript.turns] == [
        study.guide[0],
        "a1",
        study.guide[1],
        "a2",
    ]
    assert llm.responses == []


def test_run_study_persists_each_persona_and_transitions(
    conn: sqlite3.Connection, monkeypatch
) -> None:
    monkeypatch.setenv("AGORA_MAX_WORKERS", "1")
    interview = _load_interview()
    persona = _stub_persona()
    study = _stub_study()

    store = StudyStore(conn)
    store.create(study)
    assert store.get(study.id).status == "created"

    statuses: list[str] = []
    original = StudyStore.set_status

    def spy(self: StudyStore, study_id: str, status: str) -> None:
        statuses.append(status)
        original(self, study_id, status)

    monkeypatch.setattr(StudyStore, "set_status", spy)

    llm = FakeLLM(_interview_script())
    transcripts = interview.run_study(llm, conn, study, [persona], max_probes=2)

    assert len(transcripts) == 1
    # created -> running -> completed
    assert statuses == ["running", "completed"]
    assert store.get(study.id).status == "completed"

    # Transcript was saved and is retrievable.
    tstore = TranscriptStore(conn)
    saved = tstore.get(transcripts[0].id)
    assert saved is not None
    assert saved.turns == transcripts[0].turns
    assert saved.status == "completed"
    assert [t.id for t in tstore.list_by_study(study.id)] == [transcripts[0].id]


def test_run_study_saves_before_later_personas_fail(conn: sqlite3.Connection, monkeypatch) -> None:
    monkeypatch.setenv("AGORA_MAX_WORKERS", "1")
    interview = _load_interview()
    study = _stub_study()
    StudyStore(conn).create(study)
    first = _stub_persona()
    second = _stub_persona()

    # Enough responses for the first persona, then the FakeLLM is exhausted so
    # the second interview raises. The first transcript must already be durable.
    llm = FakeLLM(_interview_script())

    try:
        interview.run_study(llm, conn, study, [first, second], max_probes=2)
    except AssertionError:
        pass

    saved = TranscriptStore(conn).list_by_study(study.id)
    assert [t.persona_id for t in saved] == [first.id]


def test_run_study_marks_failed_on_midstudy_exception(
    conn: sqlite3.Connection, monkeypatch
) -> None:
    monkeypatch.setenv("AGORA_MAX_WORKERS", "1")
    interview = _load_interview()
    study = _stub_study()
    StudyStore(conn).create(study)
    first = _stub_persona()
    second = _stub_persona()

    # Enough responses for the first persona; the FakeLLM is then exhausted so
    # the second interview raises mid-study.
    llm = FakeLLM(_interview_script())

    with pytest.raises(AssertionError):
        interview.run_study(llm, conn, study, [first, second], max_probes=2)

    # The study is finalized to 'failed', never left stuck in 'running'.
    assert StudyStore(conn).get(study.id).status == "failed"
    # The first transcript, persisted on the main thread before the failure,
    # stays durable.
    saved = TranscriptStore(conn).list_by_study(study.id)
    assert [t.persona_id for t in saved] == [first.id]


def test_run_study_runs_interviews_concurrently_by_default(conn: sqlite3.Connection) -> None:
    """Default parallel interviewing persists every persona on the main thread.

    With the default worker pool the interviews are genuinely concurrent, yet all
    transcripts are persisted (an order-independent property): every enrolled
    persona has exactly one completed transcript and the study is completed.
    """
    interview = _load_interview()
    study = _stub_study()
    StudyStore(conn).create(study)
    personas = [_stub_persona(), _stub_persona(), _stub_persona()]

    # max_probes=0 means each interview issues only plain answers (one per guide
    # question), so a shared FIFO FakeLLM stays valid under any interleaving.
    llm = FakeLLM(["a"] * (len(study.guide) * len(personas)))

    transcripts = interview.run_study(llm, conn, study, personas, max_probes=0)

    assert {t.persona_id for t in transcripts} == {p.id for p in personas}
    saved = TranscriptStore(conn).list_by_study(study.id)
    assert {t.persona_id for t in saved} == {p.id for p in personas}
    assert StudyStore(conn).get(study.id).status == "completed"


def test_chat_turn_appends_two_turns() -> None:
    interview = _load_interview()
    persona = _stub_persona()
    llm = FakeLLM(["I usually just order takeout, honestly."])
    turns: list[dict] = []

    reply, updated = interview.chat_turn(llm, persona, turns, "How do you handle dinner?")

    assert reply == "I usually just order takeout, honestly."
    assert updated is turns
    assert turns == [
        {"role": "moderator", "text": "How do you handle dinner?"},
        {"role": "persona", "text": "I usually just order takeout, honestly."},
    ]
    assert llm.calls[0]["role"] == "respondent"


def test_study_and_transcript_store_roundtrip(conn: sqlite3.Connection) -> None:
    store = StudyStore(conn)
    study = _stub_study()
    store.create(study)

    fetched = store.get(study.id)
    assert fetched is not None
    assert fetched.guide == study.guide
    assert fetched.kind == "interview"
    assert [s.id for s in store.list()] == [study.id]

    tstore = TranscriptStore(conn)
    transcript = Transcript(
        id=new_id("tra"),
        study_id=study.id,
        persona_id="per_x",
        turns=[{"role": "moderator", "text": "q"}],
        status="completed",
    )
    tstore.save(transcript)
    # insert-or-replace: saving again with new turns overwrites.
    transcript.turns.append({"role": "persona", "text": "a"})
    tstore.save(transcript)

    reloaded = tstore.get(transcript.id)
    assert reloaded is not None
    assert reloaded.turns == transcript.turns
    assert len(tstore.list_by_study(study.id)) == 1
