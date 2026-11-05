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
from agora.types import Brief, Deliverable, Evidence, Theme
from conftest import make_persona, make_theme


def _brief() -> Brief:
    """Build a minimal cited brief."""
    return Brief(id="bri_1", company="Acme", markdown="Acme helps teams. Evidence [E:e1].")


def _deliverable() -> Deliverable:
    """Build a minimal deliverable for gate tests."""
    return Deliverable(id="del_1", kind="positioning", markdown="## Positioning\nWe are fast.")


def test_kinds_contract_is_exact() -> None:
    """The public KINDS tuple matches the shared contract (14 kinds)."""
    assert KINDS == (
        "positioning",
        "messaging",
        "icp",
        "gtm",
        "context_pack",
        "exec_memo",
        "market_sizing",
        "competitive_landscape",
        "swot",
        "pestle",
        "bcg",
        "perceptual_map",
        "ansoff",
        "brand_audit",
        "porter",
    )


def test_missing_context_lists_exact_missing_inputs() -> None:
    """positioning without brief or personas reports both, and makes no LLM call."""
    llm = FakeLLM()
    with pytest.raises(MissingContextError) as excinfo:
        generate_deliverable(llm, "positioning", None, [], [make_theme()])
    assert excinfo.value.missing == ["brief", "personas"]
    assert llm.calls == []


def test_missing_context_for_messaging_flags_only_themes() -> None:
    """messaging requires brief and themes; personas are irrelevant to its gate."""
    llm = FakeLLM()
    with pytest.raises(MissingContextError) as excinfo:
        generate_deliverable(llm, "messaging", _brief(), [make_persona(name="Dana")], [])
    assert excinfo.value.missing == ["themes"]
    assert llm.calls == []


def test_positioning_generation_fences_brief_and_theme_quote() -> None:
    """The prompt fences the brief and a theme quote; output carries Limitations."""
    llm = FakeLLM([json.dumps({"markdown": "## Positioning\nFOR ops leads (persona: Dana)."})])
    deliverable = generate_deliverable(
        llm,
        "positioning",
        _brief(),
        [make_persona(name="Dana")],
        [make_theme()],
        product_name="Acme",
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
    persona = make_persona(name="Dana")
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
            "title": "Pricing reaction is favorable",
            "governing_thought": "Personas accept the price.",
            "executive_summary": "Personas found the price fair.",
            "pillars": [
                {
                    "label": "Pricing",
                    "governing_line": "Price is accepted.",
                    "theme_numbers": ["1"],
                }
            ],
            "theme_narratives": {"1": "They liked the price."},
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


def _evidence(evidence_id: str = "ev_1") -> Evidence:
    """Build a minimal evidence item."""
    return Evidence(
        id=evidence_id,
        source_type="interview",
        text="Market data: 1000 buyers at $100 each.",
        title="Market study",
    )


def test_market_sizing_without_evidence_lists_evidence() -> None:
    """market_sizing without evidence raises MissingContextError listing evidence."""
    llm = FakeLLM()
    with pytest.raises(MissingContextError) as excinfo:
        generate_deliverable(
            llm,
            "market_sizing",
            _brief(),
            [make_persona(name="Dana")],
            [make_theme()],
            evidence=[],
        )
    assert "evidence" in excinfo.value.missing
    assert llm.calls == []


def test_competitive_landscape_without_evidence_lists_evidence() -> None:
    """competitive_landscape without evidence raises MissingContextError listing evidence."""
    llm = FakeLLM()
    with pytest.raises(MissingContextError) as excinfo:
        generate_deliverable(
            llm,
            "competitive_landscape",
            _brief(),
            [make_persona(name="Dana")],
            [make_theme()],
            evidence=[],
        )
    assert "evidence" in excinfo.value.missing
    assert llm.calls == []


def test_exec_memo_appends_ledger_and_evidence_map_one_writer_call() -> None:
    """exec_memo appends ledger and Evidence Map; one writer call when lint is clean."""
    written = json.dumps(
        {
            "markdown": (
                "## Governing Thought\nAdopt the plan.\n\n"
                "## Key Line\n### Pricing works\nBuyers accept price (persona: Dana)."
            ),
            "assumptions": [
                {
                    "quantity": "Adoption",
                    "value": "50%",
                    "basis": "assumption",
                    "citation": "",
                    "assumption_text": "segment median",
                    "sensitivity": "Moderate",
                }
            ],
        }
    )
    llm = FakeLLM([written])
    deliverable = generate_deliverable(
        llm, "exec_memo", _brief(), [make_persona(name="Dana")], [make_theme()], product_name="Acme"
    )
    assert len(llm.calls) == 1  # lint clean, no retry
    assert "## Assumptions Ledger" in deliverable.markdown
    assert "| Quantity | Value | Source | Sensitivity |" in deliverable.markdown
    assert "## Evidence Map" in deliverable.markdown
    assert "(persona: Dana)" in deliverable.markdown
    assert "## Limitations" in deliverable.markdown
    assert deliverable.meta["citation_warnings"] == []


def test_exec_memo_lint_retry_consumes_two_calls() -> None:
    """A lint violation triggers exactly one retry, consuming two writer calls."""
    dirty = json.dumps(
        {
            "markdown": "## Governing Thought\nThis is proven and verified beyond doubt.",
            "assumptions": [],
        }
    )
    clean = json.dumps(
        {
            "markdown": "## Governing Thought\nThis is strongly supported.",
            "assumptions": [],
        }
    )
    llm = FakeLLM([dirty, clean])
    deliverable = generate_deliverable(
        llm, "exec_memo", _brief(), [make_persona(name="Dana")], [make_theme()], product_name="Acme"
    )
    assert len(llm.calls) == 2  # one retry after lint failure
    assert "LINT REPORT" in llm.calls[1]["prompt"]
    assert deliverable.meta["citation_warnings"] == []


def test_exec_memo_revision_and_recommendations_fenced_in_prompt() -> None:
    """revision and recommendations_feed appear fenced in the prompt."""
    written = json.dumps(
        {
            "markdown": "## Governing Thought\nProceed.",
            "assumptions": [],
        }
    )
    llm = FakeLLM([written])
    generate_deliverable(
        llm,
        "exec_memo",
        _brief(),
        [make_persona(name="Dana")],
        [make_theme()],
        product_name="Acme",
        revision={"prior_markdown": "old draft", "gate_vetoes": ["too vague"]},
        recommendations_feed="Consider tiered pricing.",
    )
    prompt = llm.calls[0]["prompt"]
    assert "<<<REVISION_INPUT>>>" in prompt
    assert "old draft" in prompt
    assert "<<<REPORT_RECOMMENDATIONS>>>" in prompt
    assert "Consider tiered pricing" in prompt


def test_panel_test_records_deliverable_id_and_hash(conn, monkeypatch) -> None:
    """panel_test records deliverable id and content hash in study meta."""
    import hashlib

    monkeypatch.setattr("agora.pipeline.interview.new_id", lambda prefix: f"{prefix}_test")
    persona = make_persona(name="Dana")
    answer = "My reaction: clear and fair."
    stop = json.dumps({"action": "stop"})
    coding = json.dumps(
        [
            {
                "label": "Reaction",
                "description": "General reaction.",
                "quotes": [{"transcript_id": "tra_test", "turn_idx": 1, "text": "clear and fair"}],
            }
        ]
    )
    merge = json.dumps(
        [
            {
                "label": "Reaction",
                "description": "General reaction.",
                "source": [{"run": 0}],
                "quotes": [{"transcript_id": "tra_test", "turn_idx": 1, "text": "clear and fair"}],
            }
        ]
    )
    report_json = json.dumps(
        {
            "title": "Reaction favorable",
            "governing_thought": "Positive reaction.",
            "executive_summary": "Personas reacted well.",
            "pillars": [{"label": "R", "governing_line": "Good.", "theme_numbers": ["1"]}],
            "theme_narratives": {"1": "Positive."},
            "recommendations": ["Validate."],
        }
    )
    responses: list[str] = []
    for _ in range(5):
        responses.append(answer)
        responses.append(stop)
    responses.extend([coding, merge, report_json])
    llm = FakeLLM(responses)

    artifact_md = "# Draft\nOur product is great."
    deliverable = Deliverable(id="del_99", kind="positioning", markdown=artifact_md)
    study, _themes, _report = panel_test(
        llm,
        conn,
        artifact_md,
        [persona],
        goal="Panel",
        runs=1,
        max_probes=1,
        deliverable=deliverable,
    )

    stored_study = StudyStore(conn).get(study.id)
    assert stored_study is not None
    assert stored_study.meta.get("deliverable_id") == "del_99"
    expected_hash = hashlib.sha1(artifact_md.encode("utf-8")).hexdigest()
    assert stored_study.meta.get("deliverable_hash") == expected_hash


def test_exec_memo_persists_writer_assumptions_in_meta() -> None:
    """The writer's structured assumptions are persisted into deliverable.meta."""
    assumptions_payload = [
        {
            "quantity": "Weekly spend",
            "value": "$250",
            "basis": "assumption",
            "citation": "",
            "assumption_text": "segment median",
            "sensitivity": "Moderate",
        }
    ]
    written = json.dumps(
        {
            "markdown": "## Governing Thought\nProceed (persona: Dana).",
            "assumptions": assumptions_payload,
        }
    )
    llm = FakeLLM([written])
    deliverable = generate_deliverable(
        llm, "exec_memo", _brief(), [make_persona(name="Dana")], [make_theme()], product_name="Acme"
    )
    assert deliverable.meta["assumptions"] == assumptions_payload


def test_exec_memo_evidence_map_resolves_compound_tags() -> None:
    """A compound (theme; persona) tag still yields both Evidence Map entries."""
    written = json.dumps(
        {
            "markdown": (
                "## Governing Thought\nAdopt the plan (theme: Price sensitivity; persona: Dana)."
            ),
            "assumptions": [],
        }
    )
    llm = FakeLLM([written])
    deliverable = generate_deliverable(
        llm, "exec_memo", _brief(), [make_persona(name="Dana")], [make_theme()], product_name="Acme"
    )
    assert "## Evidence Map" in deliverable.markdown
    assert "- (theme: Price sensitivity)" in deliverable.markdown
    assert "- (persona: Dana)" in deliverable.markdown
    assert deliverable.meta["citation_warnings"] == []


def _market_sizing_written() -> str:
    """Return a clean, lint-safe market_sizing writer JSON payload."""
    return json.dumps(
        {
            "markdown": "## Governing Thought\nThe opportunity is real.",
            "sizing": {
                "tam": {
                    "top_down": {"formula": "product", "inputs": [], "total_label": "TAM"},
                    "bottom_up": {"formula": "product", "inputs": [], "total_label": "TAM"},
                }
            },
            "assumptions": [],
        }
    )


def test_market_sizing_prompt_tags_evidence_trust() -> None:
    """The market_sizing prompt tags each evidence line with its trust tier."""
    llm = FakeLLM([_market_sizing_written()])
    generate_deliverable(
        llm,
        "market_sizing",
        _brief(),
        [make_persona(name="Dana")],
        [make_theme()],
        evidence=[_evidence()],
        product_name="Acme",
    )
    prompt = llm.calls[0]["prompt"]
    assert "| trust: unverified" in prompt


def test_market_sizing_output_has_evidence_basis_when_unverified() -> None:
    """A consulting output gains an Evidence Basis section and an unverified limitations note."""
    llm = FakeLLM([_market_sizing_written()])
    deliverable = generate_deliverable(
        llm,
        "market_sizing",
        _brief(),
        [make_persona(name="Dana")],
        [make_theme()],
        evidence=[_evidence()],
        product_name="Acme",
    )
    assert "## Evidence Basis" in deliverable.markdown
    assert "1 unverified" in deliverable.markdown
    assert "includes unverified" in deliverable.markdown
    # Evidence Basis precedes the Limitations section.
    assert deliverable.markdown.index("## Evidence Basis") < deliverable.markdown.index(
        "## Limitations"
    )


def test_competitive_landscape_prompt_tags_evidence_trust() -> None:
    """The competitive_landscape prompt also tags evidence lines with a trust tier."""
    written = json.dumps(
        {
            "markdown": "## Governing Thought\nWe lead on price.",
            "positioning_map": {"x_axis": "low to high", "y_axis": "low to high", "points": []},
            "capabilities": {"dimensions": ["Price"], "rows": []},
            "battlecards": [],
            "assumptions": [],
        }
    )
    llm = FakeLLM([written])
    generate_deliverable(
        llm,
        "competitive_landscape",
        _brief(),
        [make_persona(name="Dana")],
        [make_theme()],
        evidence=[_evidence()],
        product_name="Acme",
    )
    assert "| trust: unverified" in llm.calls[0]["prompt"]


def test_marketing_kind_retries_once_with_valid_lists() -> None:
    """A marketing kind with an unresolved cite retries once, guided by valid lists."""
    bad = json.dumps({"markdown": "# Positioning\n\nBig claim (persona: Ghost Person)."})
    good = json.dumps({"markdown": "# Positioning\n\nBig claim (persona: Dana)."})
    llm = FakeLLM([bad, good])
    deliverable = generate_deliverable(
        llm,
        "positioning",
        _brief(),
        [make_persona(name="Dana Okafor-Reyes")],
        [make_theme()],
        product_name="Acme",
    )
    assert len(llm.calls) == 2
    retry_prompt = llm.calls[1]["prompt"]
    assert "Valid persona names: Dana Okafor-Reyes" in retry_prompt
    assert "LINT REPORT" in retry_prompt
    assert deliverable.meta["citation_warnings"] == []


def test_marketing_kind_clean_output_single_call() -> None:
    """A clean marketing artifact stays a single writer call (no retry)."""
    clean = json.dumps({"markdown": "# Positioning\n\nGrounded claim (persona: Dana)."})
    llm = FakeLLM([clean])
    generate_deliverable(
        llm,
        "positioning",
        _brief(),
        [make_persona(name="Dana Okafor-Reyes")],
        [make_theme()],
        product_name="Acme",
    )
    assert len(llm.calls) == 1
