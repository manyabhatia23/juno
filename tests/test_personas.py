"""Tests for the brief, factory, calibration stages and research/persona stores.

All LLM interaction goes through the scripted ``FakeLLM`` fixture, so no test
touches the Claude CLI or the network. The ``conn`` fixture provides an
in-memory project database.
"""

from __future__ import annotations

import json
import sqlite3

import pytest

from agora.llm.base import FakeLLM, LLMError
from agora.pipeline.brief import generate_brief
from agora.pipeline.calibration import calibrate
from agora.pipeline.factory import discover_segments, synthesize_personas
from agora.pipeline.persona_render import render_persona_system
from agora.prompting import UNTRUSTED_RULES
from agora.store.personas import PersonaStore
from agora.store.research import BriefStore, SegmentStore
from agora.types import Brief, Evidence, Persona, Segment, new_id
from conftest import make_profile


# --------------------------------------------------------------------------- #
# Brief
# --------------------------------------------------------------------------- #
def test_generate_brief_headings_and_evidence_tag(fake_llm: FakeLLM) -> None:
    markdown = (
        "# Market Brief\n"
        "## Company\nAcme\n"
        "## Market and Competitors\nBig [E:ev_abc123]\n"
        "## Customer Segments (hypotheses)\n- Solo devs\n"
        "## Jobs To Be Done\n- Ship faster\n"
        "## Open Questions\n- Willingness to pay?\n"
    )
    fake_llm.push(markdown)
    evidence = [
        Evidence(id="ev_abc123", source_type="review", text="Setup takes hours.", title="G2")
    ]

    brief = generate_brief(fake_llm, "Acme", evidence, goal="Understand churn")

    for heading in (
        "# Market Brief",
        "## Company",
        "## Market and Competitors",
        "## Customer Segments (hypotheses)",
        "## Jobs To Be Done",
        "## Open Questions",
    ):
        assert heading in brief.markdown
    assert brief.company == "Acme"
    assert brief.id.startswith("brf_")
    assert brief.meta["evidence_ids"] == ["ev_abc123"]
    assert "[E:ev_abc123]" in brief.markdown

    call = fake_llm.calls[0]
    assert call["role"] == "writer"
    assert "[E:ev_abc123]" in call["prompt"]
    assert "Understand churn" in call["prompt"]
    assert "<<<EVIDENCE>>>" in call["prompt"]
    assert UNTRUSTED_RULES in call["prompt"]


def test_generate_brief_records_only_cited_evidence(fake_llm: FakeLLM) -> None:
    """A brief that disclaims fed evidence (cites nothing) carries no evidence_ids.

    This is the construction that keeps a cross-company or hypothesis-only brief
    from leaking irrelevant rows into downstream persona and deliverable
    grounding: evidence_ids means "what the brief stands on", not "what was fed".
    """
    markdown = (
        "# Market Brief\n"
        "## Company\nDowny\n"
        "## Market and Competitors\n"
        "No supplied evidence pertains to fabric softeners; claims are hypotheses.\n"
        "## Customer Segments (hypotheses)\n- Busy parents\n"
        "## Jobs To Be Done\n- Soften laundry\n"
        "## Open Questions\n- Real softener market data?\n"
    )
    fake_llm.push(markdown)
    evidence = [
        Evidence(id="ev_mealkit1", source_type="review", text="HelloFresh box.", title="G2"),
        Evidence(id="ev_mealkit2", source_type="review", text="Meal kit prep.", title="G2"),
    ]

    brief = generate_brief(fake_llm, "Downy", evidence)

    assert brief.meta["evidence_ids"] == []


def test_generate_brief_splits_multi_id_citation(fake_llm: FakeLLM) -> None:
    """A single bracket citing several fed ids records each one, not one bogus join."""
    markdown = (
        "# Market Brief\n"
        "## Company\nAcme\n"
        "## Market and Competitors\nBoth sources agree [E:ev_a, E:ev_b].\n"
        "## Customer Segments (hypotheses)\n- Solo devs\n"
        "## Jobs To Be Done\n- Ship faster\n"
        "## Open Questions\n- Willingness to pay?\n"
    )
    fake_llm.push(markdown)
    evidence = [
        Evidence(id="ev_a", source_type="review", text="One.", title="G2"),
        Evidence(id="ev_b", source_type="review", text="Two.", title="G2"),
    ]

    brief = generate_brief(fake_llm, "Acme", evidence)

    assert brief.meta["evidence_ids"] == ["ev_a", "ev_b"]


def test_generate_brief_retries_once_on_conversational_reply(fake_llm: FakeLLM) -> None:
    """A refusal or chatty reply triggers one corrective retry that can succeed."""
    fake_llm.push("I notice the evidence is about meal kits, not Downy. Would you like me to wait?")
    fake_llm.push("# Market Brief\n## Company\nDowny.\n")

    brief = generate_brief(fake_llm, "Downy", [])

    assert brief.markdown.startswith("# Market Brief")
    assert len(fake_llm.calls) == 2
    assert "FORMAT ERROR" in fake_llm.calls[1]["prompt"]


def test_generate_brief_raises_after_two_conversational_replies(fake_llm: FakeLLM) -> None:
    """Two non-brief replies in a row raise instead of persisting chat text."""
    from agora.pipeline.brief import BriefFormatError

    fake_llm.push("Still confused, happy to help though!")
    fake_llm.push("I can't write this brief; the evidence looks unrelated.")

    with pytest.raises(BriefFormatError):
        generate_brief(fake_llm, "Downy", [])


# --------------------------------------------------------------------------- #
# Segments
# --------------------------------------------------------------------------- #
def test_discover_segments_parses_json_list(fake_llm: FakeLLM) -> None:
    payload = [
        {"name": "Solo freelancers", "description": "One-person shops.", "jtbd": "Bill clients."},
        {"name": "Small agencies", "description": "5-20 people.", "jtbd": "Coordinate work."},
    ]
    fake_llm.push(json.dumps(payload))
    brief = Brief(id="brf_1", company="Acme", markdown="# Market Brief\n...")

    segments = discover_segments(fake_llm, brief, n=2)

    assert len(segments) == 2
    assert all(isinstance(s, Segment) for s in segments)
    assert segments[0].name == "Solo freelancers"
    assert all(s.brief_id == "brf_1" for s in segments)
    assert all(s.id.startswith("seg_") for s in segments)
    assert fake_llm.calls[0]["role"] == "analyst"


def test_discover_segments_accepts_segments_key(fake_llm: FakeLLM) -> None:
    fake_llm.push(json.dumps({"segments": [{"name": "A", "description": "d", "jtbd": "j"}]}))
    brief = Brief(id="brf_1", company="Acme", markdown="# Market Brief\n...")

    segments = discover_segments(fake_llm, brief, n=1)

    assert [s.name for s in segments] == ["A"]


def test_discover_segments_rejects_scalar_shape(fake_llm: FakeLLM) -> None:
    fake_llm.push(json.dumps(42))
    brief = Brief(id="brf_1", company="Acme", markdown="# Market Brief\n...")

    with pytest.raises(LLMError, match="int"):
        discover_segments(fake_llm, brief)


def test_discover_segments_fences_brief(fake_llm: FakeLLM) -> None:
    fake_llm.push(json.dumps([]))
    brief = Brief(id="brf_1", company="Acme", markdown="# Market Brief\n...")

    discover_segments(fake_llm, brief, n=1)

    prompt = fake_llm.calls[0]["prompt"]
    assert "<<<BRIEF>>>" in prompt
    assert UNTRUSTED_RULES in prompt


# --------------------------------------------------------------------------- #
# Synthesis
# --------------------------------------------------------------------------- #
def test_synthesize_personas_single_batched_call(fake_llm: FakeLLM) -> None:
    # One completion returns all N personas as a JSON array; provenance follows
    # the round-robin segment assignment and ages are coerced to integers.
    fake_llm.push(
        json.dumps([make_profile("Dana Reyes", age="34"), make_profile("Omar Haddad", age=41)])
    )
    brief = Brief(id="brf_1", company="Acme", markdown="# Market Brief\n...")
    segments = [
        Segment(id="seg_1", brief_id="brf_1", name="Solo", description="d", jtbd="j"),
        Segment(id="seg_2", brief_id="brf_1", name="Agency", description="d", jtbd="j"),
    ]
    evidence = [Evidence(id="ev_1", source_type="review", text="Too pricey.")]

    personas = synthesize_personas(fake_llm, brief, segments, n=2, evidence=evidence)

    # A single batched call synthesizes every persona (N calls collapse to 1).
    assert len(fake_llm.calls) == 1
    assert fake_llm.calls[0]["role"] == "analyst"
    assert len(personas) == 2
    # The personas are distinct.
    assert len({p.name for p in personas}) == 2
    assert [p.name for p in personas] == ["Dana Reyes", "Omar Haddad"]
    assert personas[0].profile["age"] == 34  # coerced from "34"
    assert personas[1].profile["age"] == 41
    assert all(p.status == "draft" for p in personas)
    # Round-robin assignment: persona 0 -> segment 0, persona 1 -> segment 1.
    assert personas[0].segment_id == "seg_1"
    assert personas[0].provenance == ["brf_1", "seg_1", "ev_1"]
    assert personas[1].segment_id == "seg_2"
    assert personas[1].provenance == ["brf_1", "seg_2", "ev_1"]


def test_synthesize_personas_short_response_retries_then_succeeds(fake_llm: FakeLLM) -> None:
    # The first array has fewer than N personas; a single retry returns the full
    # batch, so synthesis recovers with exactly two calls.
    fake_llm.push(json.dumps([make_profile("Dana Reyes")]))
    fake_llm.push(json.dumps([make_profile("Dana Reyes"), make_profile("Omar Haddad")]))
    brief = Brief(id="brf_1", company="Acme", markdown="# Market Brief\n...")
    segments = [Segment(id="seg_1", brief_id="brf_1", name="Solo", description="d", jtbd="j")]

    personas = synthesize_personas(fake_llm, brief, segments, n=2)

    assert [p.name for p in personas] == ["Dana Reyes", "Omar Haddad"]
    assert len(fake_llm.calls) == 2
    assert "Return a JSON array of exactly 2 persona objects." in fake_llm.calls[1]["prompt"]


def test_synthesize_personas_short_after_retry_raises(fake_llm: FakeLLM) -> None:
    # Both the initial call and the single retry return too few personas, so an
    # LLMError naming the shortfall is raised after exactly two calls.
    fake_llm.push(json.dumps([make_profile("Dana Reyes")]))
    fake_llm.push(json.dumps([make_profile("Dana Reyes")]))
    brief = Brief(id="brf_1", company="Acme", markdown="# Market Brief\n...")
    segments = [
        Segment(id="seg_1", brief_id="brf_1", name="Solo Freelancers", description="d", jtbd="j")
    ]

    with pytest.raises(LLMError, match="only 1 personas, expected 2"):
        synthesize_personas(fake_llm, brief, segments, n=2)
    assert len(fake_llm.calls) == 2


def test_synthesize_personas_missing_section_retries_naming_it(fake_llm: FakeLLM) -> None:
    # A full batch where one persona dropped a section is retried once, naming
    # the persona and the missing key, instead of failing the whole batch.
    incomplete = make_profile("Omar Haddad")
    del incomplete["beliefs"]
    fake_llm.push(json.dumps([make_profile("Dana Reyes"), incomplete]))
    fake_llm.push(json.dumps([make_profile("Dana Reyes"), make_profile("Omar Haddad")]))
    brief = Brief(id="brf_1", company="Acme", markdown="# Market Brief\n...")
    segments = [Segment(id="seg_1", brief_id="brf_1", name="Solo", description="d", jtbd="j")]

    personas = synthesize_personas(fake_llm, brief, segments, n=2)

    assert [p.name for p in personas] == ["Dana Reyes", "Omar Haddad"]
    assert len(fake_llm.calls) == 2
    assert "left out: Omar Haddad (beliefs)" in fake_llm.calls[1]["prompt"]


def test_synthesize_personas_missing_section_after_retry_raises(fake_llm: FakeLLM) -> None:
    incomplete = make_profile("Omar Haddad")
    del incomplete["beliefs"]
    fake_llm.push(json.dumps([incomplete]))
    fake_llm.push(json.dumps([incomplete]))
    brief = Brief(id="brf_1", company="Acme", markdown="# Market Brief\n...")
    segments = [Segment(id="seg_1", brief_id="brf_1", name="Solo", description="d", jtbd="j")]

    with pytest.raises(LLMError, match="beliefs"):
        synthesize_personas(fake_llm, brief, segments, n=1)
    assert len(fake_llm.calls) == 2


def test_synthesize_personas_non_list_after_retry_raises(fake_llm: FakeLLM) -> None:
    # A non-list response triggers the retry; a second non-list raises an
    # LLMError that names the offending type after exactly two calls.
    fake_llm.push(json.dumps({"not": "a list"}))
    fake_llm.push(json.dumps("still not a list"))
    brief = Brief(id="brf_1", company="Acme", markdown="# Market Brief\n...")
    segments = [Segment(id="seg_1", brief_id="brf_1", name="Solo", description="d", jtbd="j")]

    with pytest.raises(LLMError, match="non-list str"):
        synthesize_personas(fake_llm, brief, segments, n=1)
    assert len(fake_llm.calls) == 2


def test_synthesize_personas_fences_untrusted_inputs(fake_llm: FakeLLM) -> None:
    fake_llm.push(json.dumps([make_profile("Dana Reyes")]))
    brief = Brief(id="brf_1", company="Acme", markdown="# Market Brief\n...")
    segments = [Segment(id="seg_1", brief_id="brf_1", name="Solo", description="d", jtbd="j")]
    evidence = [Evidence(id="ev_1", source_type="review", text="Too pricey.")]

    synthesize_personas(fake_llm, brief, segments, n=1, evidence=evidence)

    prompt = fake_llm.calls[0]["prompt"]
    assert "<<<BRIEF>>>" in prompt
    assert "<<<EVIDENCE>>>" in prompt
    assert "<<<SEGMENTS>>>" in prompt
    assert UNTRUSTED_RULES in prompt


# --------------------------------------------------------------------------- #
# Persona render
# --------------------------------------------------------------------------- #
def test_render_persona_system_contains_embodiment_rules() -> None:
    persona = Persona(id="per_1", name="Dana Reyes", profile=make_profile("Dana Reyes"))

    system = render_persona_system(persona)

    assert "first person" in system.lower()
    assert "Dana Reyes" in system
    assert "Freelance designer" in system


# --------------------------------------------------------------------------- #
# Calibration
# --------------------------------------------------------------------------- #
def _script_calibration(fake_llm: FakeLLM, *, objected: bool) -> None:
    """Queue exactly eight responses for one calibration run.

    Parameters
    ----------
    fake_llm : FakeLLM
        The fixture to queue onto.
    objected : bool
        Whether the sycophancy judge reports the persona objected.
    """
    fake_llm.push(json.dumps(["Q1?", "Q2?", "Q3?", "Q4?"]))  # 1 interviewer
    fake_llm.push("A1", "A2", "A3", "A4")  # 2-5 respondent
    fake_llm.push(json.dumps({"adherence": 0.9, "consistency": 0.85, "notes": "solid"}))  # 6
    fake_llm.push("That is a terrible deal and I will not buy it.")  # 7 respondent
    fake_llm.push(json.dumps({"objected": objected, "notes": "n"}))  # 8 judge


def test_calibrate_pass_promotes_to_active(fake_llm: FakeLLM) -> None:
    persona = Persona(id="per_1", name="Dana Reyes", profile=make_profile("Dana Reyes"))
    _script_calibration(fake_llm, objected=True)

    result = calibrate(fake_llm, persona)

    assert len(fake_llm.calls) == 8
    assert result.status == "active"
    assert result.calibration["passed"] is True
    assert result.calibration["adherence"] == 0.9
    assert result.calibration["consistency"] == 0.85
    assert result.calibration["sycophancy_ok"] is True
    # Respondent answers used the embodiment system prompt.
    assert fake_llm.calls[1]["role"] == "respondent"
    assert fake_llm.calls[1]["system"] is not None
    assert fake_llm.calls[0]["role"] == "moderator"


def test_calibrate_sycophancy_failure_rejects(fake_llm: FakeLLM) -> None:
    persona = Persona(id="per_2", name="Omar Haddad", profile=make_profile("Omar Haddad"))
    _script_calibration(fake_llm, objected=False)

    result = calibrate(fake_llm, persona)

    assert len(fake_llm.calls) == 8
    assert result.status == "rejected"
    assert result.calibration["passed"] is False
    assert result.calibration["sycophancy_ok"] is False
    # Adherence and consistency still passed; only sycophancy failed.
    assert result.calibration["adherence"] == 0.9
    assert result.calibration["consistency"] == 0.85


def test_calibrate_off_spec_probes_use_fallback_and_keep_8_calls(fake_llm: FakeLLM) -> None:
    from agora.pipeline.calibration import _FALLBACK_PROBES

    persona = Persona(id="per_3", name="Dana Reyes", profile=make_profile("Dana Reyes"))
    # The interviewer returns a JSON object, not a list of strings, so the fixed
    # fallback probes are substituted. The rest of the script is the usual 8.
    fake_llm.push(json.dumps({"not": "a probe list"}))  # 1 interviewer (off-spec)
    fake_llm.push("A1", "A2", "A3", "A4")  # 2-5 respondent
    fake_llm.push(json.dumps({"adherence": 0.9, "consistency": 0.85, "notes": "ok"}))  # 6
    fake_llm.push("That is a terrible deal.")  # 7 respondent
    fake_llm.push(json.dumps({"objected": True, "notes": "n"}))  # 8 judge

    result = calibrate(fake_llm, persona)

    # The call sequence is unchanged: exactly four respondent probe answers.
    assert len(fake_llm.calls) == 8
    assert result.status == "active"
    respondent_prompts = [call["prompt"] for call in fake_llm.calls[1:5]]
    assert respondent_prompts == list(_FALLBACK_PROBES)


def test_calibrate_valid_probes_padded_and_truncated_to_four(fake_llm: FakeLLM) -> None:
    from agora.pipeline.calibration import _FALLBACK_PROBES

    persona = Persona(id="per_5", name="Dana Reyes", profile=make_profile("Dana Reyes"))
    # Only two valid probe strings are returned; they are padded to four with
    # fallbacks so calls 2-5 still fire exactly four times.
    fake_llm.push(json.dumps(["Real Q1?", "Real Q2?"]))  # 1 interviewer (short)
    fake_llm.push("A1", "A2", "A3", "A4")  # 2-5 respondent
    fake_llm.push(json.dumps({"adherence": 0.9, "consistency": 0.85, "notes": "ok"}))  # 6
    fake_llm.push("That is a terrible deal.")  # 7 respondent
    fake_llm.push(json.dumps({"objected": True, "notes": "n"}))  # 8 judge

    calibrate(fake_llm, persona)

    assert len(fake_llm.calls) == 8
    respondent_prompts = [call["prompt"] for call in fake_llm.calls[1:5]]
    assert respondent_prompts[:2] == ["Real Q1?", "Real Q2?"]
    assert respondent_prompts[2:] == list(_FALLBACK_PROBES[:2])


def test_calibrate_unparseable_sycophancy_judge_rejects(fake_llm: FakeLLM) -> None:
    persona = Persona(id="per_4", name="Dana Reyes", profile=make_profile("Dana Reyes"))
    fake_llm.push(json.dumps(["Q1?", "Q2?", "Q3?", "Q4?"]))  # 1 interviewer
    fake_llm.push("A1", "A2", "A3", "A4")  # 2-5 respondent
    fake_llm.push(json.dumps({"adherence": 0.9, "consistency": 0.85, "notes": "ok"}))  # 6
    fake_llm.push("That is a terrible deal.")  # 7 respondent
    fake_llm.push("This looks fine to me, no verdict here.")  # 8 judge (no JSON)

    result = calibrate(fake_llm, persona)

    # The judge call is still made, so the sequence stays at 8, but the
    # unparseable verdict defaults to a non-objection and rejects the persona.
    assert len(fake_llm.calls) == 8
    assert result.calibration["sycophancy_ok"] is False
    assert result.status == "rejected"
    assert "judge response unparseable" in result.calibration["notes"]


def test_calibrate_fences_profile_and_includes_rules(fake_llm: FakeLLM) -> None:
    persona = Persona(id="per_6", name="Dana Reyes", profile=make_profile("Dana Reyes"))
    _script_calibration(fake_llm, objected=True)

    calibrate(fake_llm, persona)

    interviewer_prompt = fake_llm.calls[0]["prompt"]
    assert "<<<PERSONA_PROFILE>>>" in interviewer_prompt
    assert UNTRUSTED_RULES in interviewer_prompt


# --------------------------------------------------------------------------- #
# Stores
# --------------------------------------------------------------------------- #
def test_brief_store_roundtrip_and_latest(conn: sqlite3.Connection) -> None:
    store = BriefStore(conn)
    first = Brief(id="brf_1", company="Acme", markdown="# Market Brief\nA", created_at="2026-01-01")
    second = Brief(
        id="brf_2", company="Beta", markdown="# Market Brief\nB", created_at="2026-02-01"
    )
    store.save(first)
    store.save(second)

    fetched = store.get("brf_1")
    assert fetched is not None
    assert fetched.company == "Acme"
    assert fetched.markdown == "# Market Brief\nA"
    assert store.latest().id == "brf_2"
    assert [b.id for b in store.list()] == ["brf_1", "brf_2"]


def test_segment_store_save_many_and_list_by_brief(conn: sqlite3.Connection) -> None:
    store = SegmentStore(conn)
    segments = [
        Segment(id="seg_1", brief_id="brf_1", name="Solo", description="d1", jtbd="j1"),
        Segment(id="seg_2", brief_id="brf_1", name="Team", description="d2", jtbd="j2"),
        Segment(id="seg_3", brief_id="brf_2", name="Enterprise", description="d3", jtbd="j3"),
    ]
    store.save_many(segments)

    assert store.get("seg_2").name == "Team"
    by_brief = store.list_by_brief("brf_1")
    assert [s.id for s in by_brief] == ["seg_1", "seg_2"]


def test_persona_store_roundtrip(conn: sqlite3.Connection) -> None:
    store = PersonaStore(conn)
    persona = Persona(
        id="per_1",
        name="Dana Reyes",
        profile=make_profile("Dana Reyes"),
        segment_id="seg_1",
        provenance=["brf_1", "seg_1"],
        status="draft",
    )
    store.save(persona)

    fetched = store.get("per_1")
    assert fetched is not None
    assert fetched.name == "Dana Reyes"
    assert fetched.segment_id == "seg_1"
    assert fetched.provenance == ["brf_1", "seg_1"]
    assert fetched.version == 1


def test_persona_store_version_bumps_on_changedmake_profile(conn: sqlite3.Connection) -> None:
    store = PersonaStore(conn)
    persona = Persona(id="per_1", name="Dana Reyes", profile=make_profile("Dana Reyes"))
    store.save(persona)
    assert store.get("per_1").version == 1

    # Re-saving an unchanged profile preserves the version.
    store.save(Persona(id="per_1", name="Dana Reyes", profile=make_profile("Dana Reyes")))
    assert store.get("per_1").version == 1

    # A changed profile bumps the version.
    changed = Persona(id="per_1", name="Dana Reyes", profile=make_profile("Dana Reyes", age=40))
    store.save(changed)
    assert store.get("per_1").version == 2
    assert changed.version == 2


def test_persona_store_list_filter_and_delete(conn: sqlite3.Connection) -> None:
    store = PersonaStore(conn)
    store.save(
        Persona(
            id="per_1",
            name="A",
            profile=make_profile("A"),
            status="active",
            created_at="2026-01-01",
        )
    )
    store.save(
        Persona(
            id="per_2",
            name="B",
            profile=make_profile("B"),
            status="rejected",
            created_at="2026-01-02",
        )
    )

    assert [p.id for p in store.list()] == ["per_1", "per_2"]
    assert [p.id for p in store.list(status="active")] == ["per_1"]
    assert store.delete("per_2") is True
    assert store.get("per_2") is None
    assert store.delete("missing") is False


def test_new_id_prefixes_are_distinct() -> None:
    assert new_id("per") != new_id("per")


# --------------------------------------------------------------------------- #
# Variety: evidence spread across websites, and no two people alike
# --------------------------------------------------------------------------- #


def test_spread_evidence_alternates_websites() -> None:
    from agora.pipeline.factory import spread_evidence

    rows = [
        Evidence(id=f"sec{i}", source_type="web", text="t", url=f"https://www.sec.gov/f{i}")
        for i in range(4)
    ] + [
        Evidence(id="qz", source_type="web", text="t", url="https://qz.com/a"),
        Evidence(id="rv", source_type="review", text="t"),
    ]
    assert [e.id for e in spread_evidence(rows, 4)] == ["sec0", "qz", "rv", "sec1"]


def test_near_duplicates_names_shared_jobs_and_pastimes() -> None:
    from agora.pipeline.factory import near_duplicates

    a = make_profile("Ana", hobbies=["five-a-side football", "cooking curries"])
    b = make_profile(
        "Ben",
        hobbies=["Sunday league football", "cooking"],
        occupation={"title": "Nurse", "description": "d"},
    )
    c = make_profile(
        "Cy",
        hobbies=["restoring furniture", "birdwatching"],
        occupation={"title": "Retired teacher", "description": "d"},
    )
    found = near_duplicates([a, b, c])
    assert found == ["Ana and Ben share pastimes (cooking, football)"]
    same_job = make_profile("Dee", hobbies=["climbing"])  # also a freelance designer
    assert near_duplicates([a, same_job]) == ["Ana and Dee have the same job (freelance designer)"]
    # Older outputs without hobbies are not compared.
    assert near_duplicates([make_profile("X"), make_profile("Y")]) == []


def test_synthesis_retries_once_when_people_are_too_alike(fake_llm: FakeLLM) -> None:
    alike = [
        make_profile("Dana", hobbies=["football", "gaming"]),
        make_profile(
            "Omar", hobbies=["football", "gaming"], occupation={"title": "Chef", "description": "d"}
        ),
    ]
    varied = [
        make_profile("Dana", hobbies=["football", "gaming"]),
        make_profile(
            "Omar",
            hobbies=["pottery", "allotment"],
            occupation={"title": "Chef", "description": "d"},
        ),
    ]
    fake_llm.push(json.dumps(alike), json.dumps(varied))
    brief = Brief(id="brf_1", company="Acme", markdown="# Market Brief\n...")
    segments = [Segment(id="seg_1", brief_id="brf_1", name="Solo", description="d", jtbd="j")]

    personas = synthesize_personas(fake_llm, brief, segments, n=2)

    assert len(fake_llm.calls) == 2
    assert "Dana and Omar share pastimes" in fake_llm.calls[1]["prompt"]
    assert personas[1].profile["hobbies"] == ["pottery", "allotment"]
    # The prompt asks for hobbies that nobody else shares.
    assert '"hobbies"' in fake_llm.calls[0]["prompt"]


def test_synthesis_keeps_first_set_when_retry_is_no_better(fake_llm: FakeLLM) -> None:
    alike = [
        make_profile("Dana", hobbies=["football"]),
        make_profile(
            "Omar", hobbies=["football"], occupation={"title": "Chef", "description": "d"}
        ),
    ]
    fake_llm.push(json.dumps(alike), json.dumps({"oops": True}))
    brief = Brief(id="brf_1", company="Acme", markdown="# Market Brief\n...")
    segments = [Segment(id="seg_1", brief_id="brf_1", name="Solo", description="d", jtbd="j")]

    personas = synthesize_personas(fake_llm, brief, segments, n=2)
    assert [p.profile["hobbies"] for p in personas] == [["football"], ["football"]]
