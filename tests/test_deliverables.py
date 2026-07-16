"""Tests for marketing deliverables, the quality gate, and the panel-test loop."""

from __future__ import annotations

import json

import pytest

from agora.llm.base import FakeLLM
from agora.pipeline.deliverables import (
    KINDS,
    MissingContextError,
    generate_deliverable,
    panel_test,
)
from agora.pipeline.gates import run_gate
from agora.store.deliverables import DeliverableStore
from agora.store.insights import ReportStore, ThemeStore
from agora.store.studies import StudyStore, TranscriptStore
from agora.types import Brief, Deliverable, Persona, Theme


def _brief() -> Brief:
    """Build a minimal cited brief."""
    return Brief(id="bri_1", company="Acme", markdown="Acme helps teams. Evidence [E:e1].")


def _persona(persona_id: str = "per_1", name: str = "Dana") -> Persona:
    """Build a minimal persona with a TinyTroupe-shaped profile."""
    return Persona(
        id=persona_id,
        name=name,
        profile={
            "age": 34,
            "occupation": {"title": "Operations Lead"},
            "goals": ["cut recurring costs"],
            "frustrations": ["manual reconciliation"],
            "vocabulary": ["too expensive"],
        },
    )


def _theme() -> Theme:
    """Build a theme grounded in one verbatim persona quote."""
    return Theme(
        id="thm_1",
        study_id="stu_1",
        label="Price sensitivity",
        description="Buyers worry about price.",
        quotes=[
            {
                "persona_id": "per_1",
                "transcript_id": "tra_1",
                "turn_idx": 1,
                "text": "too expensive",
            }
        ],
        support=2,
        agreement=1.0,
    )


def _deliverable() -> Deliverable:
    """Build a minimal deliverable for gate tests."""
    return Deliverable(id="del_1", kind="positioning", markdown="## Positioning\nWe are fast.")


def test_kinds_contract_is_exact() -> None:
    """The public KINDS tuple matches the shared contract."""
    assert KINDS == ("positioning", "messaging", "icp", "gtm", "context_pack")


def test_missing_context_lists_exact_missing_inputs() -> None:
    """positioning without brief or personas reports both, and makes no LLM call."""
    llm = FakeLLM()
    with pytest.raises(MissingContextError) as excinfo:
        generate_deliverable(llm, "positioning", None, [], [_theme()])
    assert excinfo.value.missing == ["brief", "personas"]
    assert llm.calls == []


def test_missing_context_for_messaging_flags_only_themes() -> None:
    """messaging requires brief and themes; personas are irrelevant to its gate."""
    llm = FakeLLM()
    with pytest.raises(MissingContextError) as excinfo:
        generate_deliverable(llm, "messaging", _brief(), [_persona()], [])
    assert excinfo.value.missing == ["themes"]
    assert llm.calls == []


def test_positioning_generation_fences_brief_and_theme_quote() -> None:
    """The prompt fences the brief and a theme quote; output carries Limitations."""
    llm = FakeLLM([json.dumps({"markdown": "## Positioning\nFOR ops leads (persona: Dana)."})])
    deliverable = generate_deliverable(
        llm, "positioning", _brief(), [_persona()], [_theme()], product_name="Acme"
    )
    prompt = llm.calls[0]["prompt"]
    assert "<<<BRIEF>>>" in prompt
    assert "Acme helps teams" in prompt
    assert "too expensive" in prompt
    assert llm.calls[0]["role"] == "writer"
    assert len(llm.calls) == 1
    assert "## Limitations" in deliverable.markdown
    assert deliverable.kind == "positioning"
    assert deliverable.meta["brief_id"] == "bri_1"
    assert deliverable.meta["persona_ids"] == ["per_1"]
    assert deliverable.meta["theme_ids"] == ["thm_1"]
    assert deliverable.meta["product_name"] == "Acme"


def test_gate_single_veto_caps_composite_at_59() -> None:
    """One veto caps the composite at 59 and yields a BLOCK verdict."""
    llm = FakeLLM(
        [
            json.dumps(
                {
                    "dimensions": {
                        "grounding": {"score": 90},
                        "specificity": {"score": 90},
                        "differentiation_truth": {
                            "score": 90,
                            "veto": True,
                            "veto_reason": "unsupported superlative",
                        },
                        "actionability": {"score": 90},
                        "internal_consistency": {"score": 90},
                    }
                }
            )
        ]
    )
    deliverable = _deliverable()
    verdict = run_gate(llm, deliverable, [], [])
    assert verdict["composite"] == 59
    assert verdict["verdict"] == "BLOCK"
    assert len(verdict["vetoes"]) == 1
    assert deliverable.gate == verdict


def test_gate_two_vetoes_block_regardless_of_scores() -> None:
    """Two vetoes force BLOCK no matter the numeric scores."""
    llm = FakeLLM(
        [
            json.dumps(
                {
                    "dimensions": {
                        "grounding": {"score": 90},
                        "specificity": {"score": 90},
                        "differentiation_truth": {"score": 40, "veto": True, "veto_reason": "a"},
                        "actionability": {"score": 90},
                        "internal_consistency": {"score": 30, "veto": True, "veto_reason": "b"},
                    }
                }
            )
        ]
    )
    verdict = run_gate(llm, _deliverable(), [], [])
    assert verdict["verdict"] == "BLOCK"
    assert len(verdict["vetoes"]) == 2


def test_gate_unknown_dimension_excluded_not_failed() -> None:
    """A dimension absent from the output is unknown, not a zero drag on the mean."""
    llm = FakeLLM(
        [
            json.dumps(
                {
                    "dimensions": {
                        "grounding": {"score": 80},
                        "specificity": {"score": 80},
                        "differentiation_truth": {"score": 80},
                        "actionability": {"score": 80},
                    }
                }
            )
        ]
    )
    verdict = run_gate(llm, _deliverable(), [], [])
    assert verdict["dimensions"]["internal_consistency"]["score"] == "unknown"
    assert verdict["composite"] == 80
    assert verdict["verdict"] == "PASS"


def test_gate_clamps_scores_to_range() -> None:
    """Out-of-range scores are clamped to [0, 100] before the mean."""
    llm = FakeLLM(
        [
            json.dumps(
                {
                    "dimensions": {
                        "grounding": {"score": 150},
                        "specificity": {"score": -10},
                        "differentiation_truth": {"score": 100},
                        "actionability": {"score": 0},
                        "internal_consistency": {"score": 50},
                    }
                }
            )
        ]
    )
    verdict = run_gate(llm, _deliverable(), [], [])
    assert verdict["dimensions"]["grounding"]["score"] == 100
    assert verdict["dimensions"]["specificity"]["score"] == 0
    assert verdict["composite"] == 50


def test_deliverable_store_roundtrip_and_latest(conn) -> None:
    """Deliverables persist with JSON columns intact; latest picks the newest."""
    store = DeliverableStore(conn)
    d1 = Deliverable(
        id="del_1",
        kind="positioning",
        markdown="v1",
        gate={"verdict": "PASS"},
        meta={"brief_id": "bri_1"},
        created_at="2026-01-01T00:00:00+00:00",
    )
    d2 = Deliverable(
        id="del_2", kind="positioning", markdown="v2", created_at="2026-02-01T00:00:00+00:00"
    )
    d3 = Deliverable(id="del_3", kind="icp", markdown="icp", created_at="2026-01-15T00:00:00+00:00")
    store.save(d1)
    store.save(d2)
    store.save(d3)

    got = store.get("del_1")
    assert got is not None
    assert got.markdown == "v1"
    assert got.gate["verdict"] == "PASS"
    assert got.meta["brief_id"] == "bri_1"

    assert store.latest("positioning").id == "del_2"
    assert store.latest("gtm") is None
    assert {d.id for d in store.list()} == {"del_1", "del_2", "del_3"}
    assert [d.id for d in store.list(kind="positioning")] == ["del_2", "del_1"]


def test_theme_store_list_all_ordered_by_study_then_label(conn) -> None:
    """list_all orders across studies by study id then label."""
    store = ThemeStore(conn)
    store.save_many(
        [
            Theme(id="t1", study_id="stu_b", label="Beta", description=""),
            Theme(id="t2", study_id="stu_a", label="Zeta", description=""),
            Theme(id="t3", study_id="stu_a", label="Alpha", description=""),
        ]
    )
    assert [theme.id for theme in store.list_all()] == ["t3", "t2", "t1"]


def test_panel_test_end_to_end(conn, monkeypatch) -> None:
    """A one-persona panel test persists study, themes, and report; Q1 holds the artifact."""
    monkeypatch.setattr("agora.pipeline.interview.new_id", lambda prefix: f"{prefix}_test")
    persona = _persona()
    answer = "My reaction: the price feels fair and the promise is clear."
    stop = json.dumps({"action": "stop"})
    coding = json.dumps(
        [
            {
                "label": "Pricing reaction",
                "description": "Reaction to price.",
                "quotes": [
                    {"transcript_id": "tra_test", "turn_idx": 1, "text": "the price feels fair"}
                ],
            }
        ]
    )
    merge = json.dumps(
        [
            {
                "label": "Pricing reaction",
                "description": "Reaction to price.",
                "source": [{"run": 0}],
                "quotes": [
                    {"transcript_id": "tra_test", "turn_idx": 1, "text": "the price feels fair"}
                ],
            }
        ]
    )
    report_json = json.dumps(
        {
            "executive_summary": "Personas found the price fair.",
            "theme_narratives": {"Pricing reaction": "They liked the price."},
            "recommendations": ["Validate pricing with real users."],
        }
    )
    responses: list[str] = []
    for _ in range(5):
        responses.append(answer)
        responses.append(stop)
    responses.extend([coding, merge, report_json])
    llm = FakeLLM(responses)

    artifact = "# Big Launch\nOur product saves you ten hours a week."
    study, themes, report = panel_test(
        llm, conn, artifact, [persona], goal="Panel reaction", runs=1, max_probes=1
    )

    stored_study = StudyStore(conn).get(study.id)
    assert stored_study is not None
    assert stored_study.meta.get("panel_test") is True
    assert stored_study.kind == "interview"
    assert len(stored_study.guide) == 5

    stored_themes = ThemeStore(conn).list_by_study(study.id)
    assert [theme.label for theme in stored_themes] == ["Pricing reaction"]
    assert themes and themes[0].label == "Pricing reaction"

    assert ReportStore(conn).latest_for_study(study.id) is not None
    assert report.study_id == study.id

    transcript = TranscriptStore(conn).get("tra_test")
    assert transcript is not None
    first_turn = transcript.turns[0]
    assert first_turn["role"] == "moderator"
    assert "saves you ten hours a week" in first_turn["text"]
    assert "<<<ARTIFACT>>>" in first_turn["text"]
