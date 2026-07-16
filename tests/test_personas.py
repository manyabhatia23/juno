"""Tests for the brief, factory, calibration stages and research/persona stores.

All LLM interaction goes through the scripted ``FakeLLM`` fixture, so no test
touches the Claude CLI or the network. The ``conn`` fixture provides an
in-memory project database.
"""

from __future__ import annotations

import json
import sqlite3

from agora.llm.base import FakeLLM
from agora.pipeline.brief import generate_brief
from agora.pipeline.calibration import calibrate
from agora.pipeline.factory import discover_segments, synthesize_personas
from agora.pipeline.persona_render import render_persona_system
from agora.store.personas import PersonaStore
from agora.store.research import BriefStore, SegmentStore
from agora.types import Brief, Evidence, Persona, Segment, new_id


def _profile(name: str, age: object = 34) -> dict:
    """Build a complete persona profile with every required key.

    Parameters
    ----------
    name : str
        Persona name.
    age : object, optional
        Age value (int or str) to exercise coercion.

    Returns
    -------
    dict
        A profile dict following the Contract shape.
    """
    return {
        "name": name,
        "age": age,
        "gender": "Female",
        "nationality": "Canadian",
        "residence": "Toronto, Canada",
        "occupation": {"title": "Freelance designer", "description": "Runs a solo studio."},
        "personality": {
            "traits": ["pragmatic", "skeptical", "budget-conscious"],
            "big_five": {"openness": "High", "conscientiousness": "High"},
        },
        "preferences": {"likes": ["clear pricing"], "dislikes": ["lock-in"]},
        "beliefs": ["privacy matters", "tools should earn their keep"],
        "behaviors": ["compares prices carefully", "reads reviews"],
        "goals": ["grow the studio"],
        "pains": ["cash flow swings"],
        "media_diet": ["design newsletters", "a podcast"],
        "buying_behavior": "Researches thoroughly and hates subscriptions.",
        "quote": "I will not pay for something I cannot control.",
    }


# --------------------------------------------------------------------------- #
# Brief
# --------------------------------------------------------------------------- #
def test_generate_brief_headings_and_evidence_tag(fake_llm: FakeLLM) -> None:
    markdown = (
        "# Market Brief\n"
        "## Company\nAcme\n"
        "## Market and Competitors\nBig [E:ev_x]\n"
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

    call = fake_llm.calls[0]
    assert call["role"] == "writer"
    assert "[E:ev_abc123]" in call["prompt"]
    assert "Understand churn" in call["prompt"]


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


# --------------------------------------------------------------------------- #
# Synthesis
# --------------------------------------------------------------------------- #
def test_synthesize_personas_diversity_feedback_loop(fake_llm: FakeLLM) -> None:
    fake_llm.push(json.dumps(_profile("Dana Reyes", age="34")))
    fake_llm.push(json.dumps(_profile("Omar Haddad", age=41)))
    brief = Brief(id="brf_1", company="Acme", markdown="# Market Brief\n...")
    segments = [
        Segment(id="seg_1", brief_id="brf_1", name="Solo", description="d", jtbd="j"),
    ]
    evidence = [Evidence(id="ev_1", source_type="review", text="Too pricey.")]

    personas = synthesize_personas(fake_llm, brief, segments, n=2, evidence=evidence)

    assert len(personas) == 2
    assert personas[0].name == "Dana Reyes"
    assert personas[0].profile["age"] == 34  # coerced from "34"
    assert personas[0].status == "draft"
    assert personas[0].provenance == ["brf_1", "seg_1", "ev_1"]
    # The second synthesis prompt must feed back the first persona's name.
    assert "Dana Reyes" in fake_llm.calls[1]["prompt"]
    assert "None yet." in fake_llm.calls[0]["prompt"]


# --------------------------------------------------------------------------- #
# Persona render
# --------------------------------------------------------------------------- #
def test_render_persona_system_contains_embodiment_rules() -> None:
    persona = Persona(id="per_1", name="Dana Reyes", profile=_profile("Dana Reyes"))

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
    persona = Persona(id="per_1", name="Dana Reyes", profile=_profile("Dana Reyes"))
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
    persona = Persona(id="per_2", name="Omar Haddad", profile=_profile("Omar Haddad"))
    _script_calibration(fake_llm, objected=False)

    result = calibrate(fake_llm, persona)

    assert len(fake_llm.calls) == 8
    assert result.status == "rejected"
    assert result.calibration["passed"] is False
    assert result.calibration["sycophancy_ok"] is False
    # Adherence and consistency still passed; only sycophancy failed.
    assert result.calibration["adherence"] == 0.9
    assert result.calibration["consistency"] == 0.85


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
        profile=_profile("Dana Reyes"),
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


def test_persona_store_version_bumps_on_changed_profile(conn: sqlite3.Connection) -> None:
    store = PersonaStore(conn)
    persona = Persona(id="per_1", name="Dana Reyes", profile=_profile("Dana Reyes"))
    store.save(persona)
    assert store.get("per_1").version == 1

    # Re-saving an unchanged profile preserves the version.
    store.save(Persona(id="per_1", name="Dana Reyes", profile=_profile("Dana Reyes")))
    assert store.get("per_1").version == 1

    # A changed profile bumps the version.
    changed = Persona(id="per_1", name="Dana Reyes", profile=_profile("Dana Reyes", age=40))
    store.save(changed)
    assert store.get("per_1").version == 2
    assert changed.version == 2


def test_persona_store_list_filter_and_delete(conn: sqlite3.Connection) -> None:
    store = PersonaStore(conn)
    store.save(
        Persona(
            id="per_1", name="A", profile=_profile("A"), status="active", created_at="2026-01-01"
        )
    )
    store.save(
        Persona(
            id="per_2", name="B", profile=_profile("B"), status="rejected", created_at="2026-01-02"
        )
    )

    assert [p.id for p in store.list()] == ["per_1", "per_2"]
    assert [p.id for p in store.list(status="active")] == ["per_1"]
    assert store.delete("per_2") is True
    assert store.get("per_2") is None
    assert store.delete("missing") is False


def test_new_id_prefixes_are_distinct() -> None:
    assert new_id("per") != new_id("per")
