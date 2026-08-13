"""Tests for quality gate profile selection and consulting-specific mechanics."""

from __future__ import annotations

import json

from agora.llm.base import FakeLLM
from agora.pipeline.gates import DIMENSIONS_BY_PROFILE, GATE_PROFILE_BY_KIND, run_gate
from agora.types import Brief, Deliverable, Evidence
from conftest import make_persona, make_theme

_THEME_OVERRIDES: dict[str, object] = {
    "theme_id": "the_1",
    "description": "Respondents question the value at the stated price.",
    "quotes": [
        {
            "persona_id": "per_1",
            "transcript_id": "tra_1",
            "turn_idx": 3,
            "text": "That price is steep for what it does.",
        }
    ],
    "support": 1,
}


def _marketing_dims(**overrides: dict[str, object]) -> str:
    """Serialize a full marketing dimension set with optional per-dimension overrides."""
    dims: dict[str, dict[str, object]] = {
        "grounding": {"score": 85, "note": "", "veto": False, "veto_reason": ""},
        "specificity": {"score": 80, "note": "", "veto": False, "veto_reason": ""},
        "differentiation_truth": {"score": 75, "note": "", "veto": False, "veto_reason": ""},
        "actionability": {"score": 80, "note": "", "veto": False, "veto_reason": ""},
        "internal_consistency": {"score": 85, "note": "", "veto": False, "veto_reason": ""},
    }
    for name, entry in overrides.items():
        dims[name] = entry
    return json.dumps({"dimensions": dims})


def _consulting_dims(**overrides: dict[str, object]) -> str:
    """Serialize a full consulting dimension set with optional per-dimension overrides."""
    dims: dict[str, dict[str, object]] = {
        "answer_first": {"score": 80, "note": "", "veto": False, "veto_reason": ""},
        "mece_structure": {"score": 80, "note": "", "veto": False, "veto_reason": ""},
        "quantification_coverage": {"score": 99, "note": "", "veto": False, "veto_reason": ""},
        "so_what_discipline": {"score": 80, "note": "", "veto": False, "veto_reason": ""},
        "assumption_transparency": {"score": 80, "note": "", "veto": False, "veto_reason": ""},
        "grounding": {"score": 80, "note": "", "veto": False, "veto_reason": ""},
        "internal_consistency": {"score": 80, "note": "", "veto": False, "veto_reason": ""},
        "ethics_compliance": {"score": 80, "note": "", "veto": False, "veto_reason": ""},
    }
    for name, entry in overrides.items():
        dims[name] = entry
    return json.dumps({"dimensions": dims})


def _brief() -> Brief:
    """Build a minimal cited brief."""
    return Brief(id="bri_1", company="Acme", markdown="Acme has optimized checkout [E:e1].")


def _evidence() -> Evidence:
    """Build a minimal evidence row."""
    return Evidence(
        id="ev_1",
        source_type="manual",
        text="Checkout optimized for mobile.",
        url="https://example.com",
        title="Product Brief",
    )


def _deliverable(
    kind: str = "positioning", markdown: str = "## Positioning\nWe are fast."
) -> Deliverable:
    """Build a minimal deliverable for gate tests."""
    return Deliverable(id="del_1", kind=kind, markdown=markdown)


def test_gate_profile_selected_by_kind_exec_memo_consulting() -> None:
    """exec_memo uses the consulting profile."""
    assert GATE_PROFILE_BY_KIND["exec_memo"] == "consulting"


def test_gate_profile_selected_by_kind_market_sizing_consulting() -> None:
    """market_sizing uses the consulting profile."""
    assert GATE_PROFILE_BY_KIND["market_sizing"] == "consulting"


def test_gate_profile_selected_by_kind_competitive_landscape_consulting() -> None:
    """competitive_landscape uses the consulting profile."""
    assert GATE_PROFILE_BY_KIND["competitive_landscape"] == "consulting"


def test_gate_profile_selected_by_kind_positioning_marketing() -> None:
    """positioning uses the marketing profile."""
    assert GATE_PROFILE_BY_KIND["positioning"] == "marketing"


def test_gate_profile_selected_by_kind_messaging_marketing() -> None:
    """messaging uses the marketing profile."""
    assert GATE_PROFILE_BY_KIND["messaging"] == "marketing"


def test_gate_fences_brief_when_provided() -> None:
    """When brief is provided, it is fenced into the marketing gate prompt."""
    llm = FakeLLM()
    llm.push(_marketing_dims())
    deliverable = _deliverable()
    brief = _brief()
    verdict = run_gate(
        llm, deliverable, [make_theme(**_THEME_OVERRIDES)], [make_persona()], brief=brief
    )
    assert "<<<BRIEF>>>" in llm.calls[0]["prompt"]
    assert "Acme has optimized checkout" in llm.calls[0]["prompt"]
    assert verdict["composite"] == 81


def test_gate_fences_evidence_when_provided() -> None:
    """When evidence is provided, it is fenced into the gate prompt."""
    llm = FakeLLM()
    llm.push(_marketing_dims())
    deliverable = _deliverable()
    evidence = [_evidence()]
    verdict = run_gate(
        llm, deliverable, [make_theme(**_THEME_OVERRIDES)], [make_persona()], evidence=evidence
    )
    assert "<<<EVIDENCE>>>" in llm.calls[0]["prompt"]
    assert "Checkout optimized for mobile" in llm.calls[0]["prompt"]
    assert verdict["composite"] == 81


def test_gate_consulting_uses_consulting_template() -> None:
    """The consulting profile renders the consulting gate template."""
    llm = FakeLLM()
    llm.push(_consulting_dims())
    deliverable = _deliverable(kind="exec_memo", markdown="## Governing Thought\nGrow now.")
    run_gate(llm, deliverable, [make_theme(**_THEME_OVERRIDES)], [make_persona()])
    prompt = llm.calls[0]["prompt"]
    assert "Consulting deliverable quality gate" in prompt


def test_gate_consulting_quantification_override_uses_computed_score() -> None:
    """Consulting profile overrides quantification_coverage with code-computed value.

    The markdown carries four numeric tokens, two of which are followed by a
    citation tag, so the code-computed coverage score is round(100 * 2 / 4) = 50,
    overriding the model's self-reported 99.
    """
    markdown = (
        "Revenue is $500K [E:ev_1]. Margin is 20% [assumption: industry median]. "
        "Headcount is 10. Burn is $50K."
    )
    llm = FakeLLM()
    llm.push(_consulting_dims())
    deliverable = _deliverable(kind="exec_memo", markdown=markdown)
    verdict = run_gate(llm, deliverable, [make_theme(**_THEME_OVERRIDES)], [make_persona()])
    assert verdict["dimensions"]["quantification_coverage"]["score"] == 50


def test_gate_consulting_quantification_override_averaged_into_composite() -> None:
    """The code-computed quantification score replaces the model's in the composite mean."""
    markdown = (
        "Revenue is $500K [E:ev_1]. Margin is 20% [assumption: industry median]. "
        "Headcount is 10. Burn is $50K."
    )
    llm = FakeLLM()
    llm.push(_consulting_dims())
    deliverable = _deliverable(kind="exec_memo", markdown=markdown)
    verdict = run_gate(
        llm,
        deliverable,
        [make_theme(**_THEME_OVERRIDES)],
        [make_persona()],
        evidence=[Evidence(id="ev_1", source_type="upload", text="n")],
    )
    # Seven model dims at 80 plus the overridden 50 -> (80*7 + 50) / 8 = 76.25 -> 76.
    assert verdict["composite"] == 76


def test_gate_consulting_quantification_unknown_when_no_numbers() -> None:
    """When markdown has no quantities, the model's quantification score is kept as-is."""
    markdown = "We should focus on growth. The market is expanding."
    llm = FakeLLM()
    llm.push(_consulting_dims())
    deliverable = _deliverable(kind="market_sizing", markdown=markdown)
    verdict = run_gate(llm, deliverable, [make_theme(**_THEME_OVERRIDES)], [make_persona()])
    assert verdict["dimensions"]["quantification_coverage"]["score"] == 99


def test_gate_float_scores_averaged_then_rounded_once() -> None:
    """Float scores are preserved and averaged before a single final rounding.

    The task's canonical example (79.5 + 80.5 averaged -> 80) is checked, and the
    stored dimension score is asserted to stay 79.5, proving no per-score
    truncation to 79 (CodexAudit3 G5).
    """
    llm = FakeLLM()
    llm.push(
        _marketing_dims(
            grounding={"score": 79.5, "note": "Float", "veto": False, "veto_reason": ""},
            specificity={"score": 80.5, "note": "Float", "veto": False, "veto_reason": ""},
            differentiation_truth={"score": 80, "note": "", "veto": False, "veto_reason": ""},
            actionability={"score": 80, "note": "", "veto": False, "veto_reason": ""},
            internal_consistency={"score": 80, "note": "", "veto": False, "veto_reason": ""},
        )
    )
    deliverable = _deliverable()
    verdict = run_gate(llm, deliverable, [make_theme(**_THEME_OVERRIDES)], [make_persona()])
    assert verdict["composite"] == 80
    assert verdict["dimensions"]["grounding"]["score"] == 79.5


def test_gate_float_scores_not_truncated_before_averaging() -> None:
    """All-79.5 scores average to 79.5 and round to 80 (PASS), not 79 (WARN).

    Under the old int-truncating behavior every 79.5 became 79, yielding a
    composite of 79 and a WARN verdict. Preserving the float raises the mean to
    79.5, which rounds once to 80 and passes.
    """
    llm = FakeLLM()
    llm.push(
        _marketing_dims(
            grounding={"score": 79.5, "note": "", "veto": False, "veto_reason": ""},
            specificity={"score": 79.5, "note": "", "veto": False, "veto_reason": ""},
            differentiation_truth={"score": 79.5, "note": "", "veto": False, "veto_reason": ""},
            actionability={"score": 79.5, "note": "", "veto": False, "veto_reason": ""},
            internal_consistency={"score": 79.5, "note": "", "veto": False, "veto_reason": ""},
        )
    )
    deliverable = _deliverable()
    verdict = run_gate(llm, deliverable, [make_theme(**_THEME_OVERRIDES)], [make_persona()])
    assert verdict["composite"] == 80
    assert verdict["verdict"] == "PASS"


def test_gate_empty_veto_reason_replaced() -> None:
    """A veto with an empty reason gets 'no reason given'."""
    llm = FakeLLM()
    llm.push(
        _marketing_dims(
            grounding={"score": 50, "note": "Weak", "veto": True, "veto_reason": ""},
        )
    )
    deliverable = _deliverable()
    verdict = run_gate(llm, deliverable, [make_theme(**_THEME_OVERRIDES)], [make_persona()])
    assert verdict["dimensions"]["grounding"]["veto_reason"] == "no reason given"
    assert verdict["composite"] == 59


def test_gate_veto_cap_unchanged() -> None:
    """Single veto caps composite at 59 and yields BLOCK."""
    llm = FakeLLM()
    llm.push(
        _marketing_dims(
            grounding={
                "score": 90,
                "note": "Strong",
                "veto": True,
                "veto_reason": "Contradicted claim",
            },
            specificity={"score": 90, "note": "", "veto": False, "veto_reason": ""},
            differentiation_truth={"score": 90, "note": "", "veto": False, "veto_reason": ""},
            actionability={"score": 90, "note": "", "veto": False, "veto_reason": ""},
            internal_consistency={"score": 90, "note": "", "veto": False, "veto_reason": ""},
        )
    )
    deliverable = _deliverable()
    verdict = run_gate(llm, deliverable, [make_theme(**_THEME_OVERRIDES)], [make_persona()])
    assert verdict["composite"] == 59
    assert verdict["verdict"] == "BLOCK"


def test_gate_two_vetoes_block_unchanged() -> None:
    """Two vetoes force BLOCK regardless of scores."""
    llm = FakeLLM()
    llm.push(
        _marketing_dims(
            grounding={"score": 95, "note": "", "veto": True, "veto_reason": "First problem"},
            specificity={"score": 95, "note": "", "veto": True, "veto_reason": "Second problem"},
            differentiation_truth={"score": 95, "note": "", "veto": False, "veto_reason": ""},
            actionability={"score": 95, "note": "", "veto": False, "veto_reason": ""},
            internal_consistency={"score": 95, "note": "", "veto": False, "veto_reason": ""},
        )
    )
    deliverable = _deliverable()
    verdict = run_gate(llm, deliverable, [make_theme(**_THEME_OVERRIDES)], [make_persona()])
    assert len(verdict["vetoes"]) == 2
    assert verdict["verdict"] == "BLOCK"


def test_gate_consulting_dimensions_for_exec_memo() -> None:
    """exec_memo scores all eight consulting dimensions, none of the marketing set."""
    markdown = "## Governing Thought\nRevenue is $500K [E:ev_1]."
    llm = FakeLLM()
    llm.push(
        _consulting_dims(
            quantification_coverage={"score": 100, "note": "", "veto": False, "veto_reason": ""}
        )
    )
    deliverable = _deliverable(kind="exec_memo", markdown=markdown)
    verdict = run_gate(llm, deliverable, [make_theme(**_THEME_OVERRIDES)], [make_persona()])
    for name in (
        "answer_first",
        "mece_structure",
        "quantification_coverage",
        "so_what_discipline",
        "assumption_transparency",
        "grounding",
        "internal_consistency",
        "ethics_compliance",
    ):
        assert name in verdict["dimensions"]
    assert "specificity" not in verdict["dimensions"]
    assert "differentiation_truth" not in verdict["dimensions"]


def test_gate_marketing_dimensions_for_positioning() -> None:
    """positioning scores the five marketing dimensions, none of the consulting set."""
    llm = FakeLLM()
    llm.push(_marketing_dims())
    deliverable = _deliverable()
    verdict = run_gate(llm, deliverable, [make_theme(**_THEME_OVERRIDES)], [make_persona()])
    for name in (
        "grounding",
        "specificity",
        "differentiation_truth",
        "actionability",
        "internal_consistency",
    ):
        assert name in verdict["dimensions"]
    assert "answer_first" not in verdict["dimensions"]
    assert "mece_structure" not in verdict["dimensions"]
    assert verdict["composite"] == 81


def test_gate_override_clears_model_quant_veto_at_full_coverage() -> None:
    """A model quant veto is dropped when code computes 100% coverage."""
    markdown = "Revenue is $500K [E:ev_1]."
    llm = FakeLLM()
    llm.push(
        _consulting_dims(
            quantification_coverage={
                "score": 20,
                "note": "",
                "veto": True,
                "veto_reason": "zero of 1 quantities carry formal markup",
            }
        )
    )
    deliverable = _deliverable(kind="exec_memo", markdown=markdown)
    verdict = run_gate(
        llm,
        deliverable,
        [make_theme(**_THEME_OVERRIDES)],
        [make_persona()],
        evidence=[Evidence(id="ev_1", source_type="upload", text="n")],
    )
    assert verdict["dimensions"]["quantification_coverage"]["score"] == 100
    assert verdict["dimensions"]["quantification_coverage"]["veto"] is False
    assert verdict["vetoes"] == []


def test_gate_override_sets_code_veto_at_zero_coverage() -> None:
    """Zero computed coverage with numbers present forces a code-authored veto."""
    markdown = "Revenue is $500K. Headcount is 40."
    llm = FakeLLM()
    llm.push(_consulting_dims())
    deliverable = _deliverable(kind="exec_memo", markdown=markdown)
    verdict = run_gate(llm, deliverable, [make_theme(**_THEME_OVERRIDES)], [make_persona()])
    assert verdict["dimensions"]["quantification_coverage"]["score"] == 0
    assert verdict["dimensions"]["quantification_coverage"]["veto"] is True
    assert any(v["dimension"] == "quantification_coverage" for v in verdict["vetoes"])
    assert verdict["composite"] <= 59


def test_gate_ledger_values_from_meta_credit_prose_numbers() -> None:
    """Ledger values in deliverable.meta credit otherwise-untagged prose numbers."""
    markdown = "Weekly spend is $250. Unrelated figure 40."
    meta = {"assumptions": [{"quantity": "weekly spend", "value": "$250"}]}
    llm = FakeLLM()
    llm.push(_consulting_dims())
    deliverable = Deliverable(id="del_1", kind="exec_memo", markdown=markdown, meta=meta)
    verdict = run_gate(llm, deliverable, [make_theme(**_THEME_OVERRIDES)], [make_persona()])
    # 250 credited via ledger, 40 uncredited -> 1/2 -> 50.
    assert verdict["dimensions"]["quantification_coverage"]["score"] == 50


def test_gate_all_dimensions_unknown_blocks_with_note() -> None:
    """When no dimension parses, verdict is BLOCK with a code note and composite 0."""
    llm = FakeLLM()
    llm.push(json.dumps({"dimensions": {}}))
    deliverable = _deliverable(kind="positioning", markdown="## Positioning\nWe are fast.")
    verdict = run_gate(llm, deliverable, [make_theme(**_THEME_OVERRIDES)], [make_persona()])
    assert verdict["verdict"] == "BLOCK"
    assert verdict["composite"] == 0
    assert verdict["note"] == "gate response unusable"


def test_gate_consulting_profile_has_eight_dimensions() -> None:
    """The consulting profile defines eight dimensions including ethics_compliance."""
    consulting = DIMENSIONS_BY_PROFILE["consulting"]
    assert len(consulting) == 8
    assert "ethics_compliance" in consulting


def test_gate_marketing_profile_stays_five_dimensions() -> None:
    """The marketing profile stays at five dimensions with no ethics dimension."""
    marketing = DIMENSIONS_BY_PROFILE["marketing"]
    assert len(marketing) == 5
    assert "ethics_compliance" not in marketing


def test_gate_ethics_veto_caps_composite_at_59() -> None:
    """An ethics_compliance veto caps the composite at 59 and yields BLOCK."""
    llm = FakeLLM()
    llm.push(
        _consulting_dims(
            ethics_compliance={
                "score": 90,
                "note": "Astroturf recommendation",
                "veto": True,
                "veto_reason": "Recommends seeded independent cook-throughs concealing outreach",
            },
        )
    )
    deliverable = _deliverable(kind="exec_memo", markdown="## Governing Thought\nGrow now.")
    verdict = run_gate(llm, deliverable, [make_theme(**_THEME_OVERRIDES)], [make_persona()])
    assert verdict["composite"] == 59
    assert verdict["verdict"] == "BLOCK"
    assert any(v["dimension"] == "ethics_compliance" for v in verdict["vetoes"])


def test_gate_two_vetoes_across_dimensions_block() -> None:
    """A grounding veto plus an ethics_compliance veto force BLOCK."""
    llm = FakeLLM()
    llm.push(
        _consulting_dims(
            grounding={
                "score": 95,
                "note": "",
                "veto": True,
                "veto_reason": "Universe mismatch in sizing",
            },
            ethics_compliance={
                "score": 95,
                "note": "",
                "veto": True,
                "veto_reason": "Undisclosed paid endorsement",
            },
        )
    )
    deliverable = _deliverable(kind="exec_memo", markdown="## Governing Thought\nGrow now.")
    verdict = run_gate(llm, deliverable, [make_theme(**_THEME_OVERRIDES)], [make_persona()])
    assert len(verdict["vetoes"]) == 2
    assert verdict["verdict"] == "BLOCK"


def test_gate_unknown_ethics_excluded_from_mean() -> None:
    """A missing ethics_compliance dimension is unknown and excluded, not a failure."""
    dims = {
        "answer_first": {"score": 80, "note": "", "veto": False, "veto_reason": ""},
        "mece_structure": {"score": 80, "note": "", "veto": False, "veto_reason": ""},
        "quantification_coverage": {"score": 80, "note": "", "veto": False, "veto_reason": ""},
        "so_what_discipline": {"score": 80, "note": "", "veto": False, "veto_reason": ""},
        "assumption_transparency": {"score": 80, "note": "", "veto": False, "veto_reason": ""},
        "grounding": {"score": 80, "note": "", "veto": False, "veto_reason": ""},
        "internal_consistency": {"score": 80, "note": "", "veto": False, "veto_reason": ""},
    }
    llm = FakeLLM()
    llm.push(json.dumps({"dimensions": dims}))
    deliverable = _deliverable(kind="exec_memo", markdown="## Governing Thought\nGrow now.")
    verdict = run_gate(llm, deliverable, [make_theme(**_THEME_OVERRIDES)], [make_persona()])
    assert verdict["dimensions"]["ethics_compliance"]["score"] == "unknown"
    assert verdict["dimensions"]["ethics_compliance"]["veto"] is False
    # The seven known dims average to 80; the unknown eighth is excluded, not zeroed.
    assert verdict["composite"] == 80
    assert verdict["verdict"] == "PASS"


def test_run_gate_coverage_is_traceability_not_reliability() -> None:
    """The gate's quantification dimension measures traceability, trust-agnostic.

    A quantity that carries any provenance tag is covered regardless of the
    cited row's trust tier. Reliability (unverified fixtures should not read as
    fact) is enforced categorically elsewhere: the ledger renders unverified
    sources distinctly, the Evidence Basis section discloses the trust mix, and
    the grounding dimension vetoes presenting unverified-only quantities as fact.
    """
    markdown = "## TAM\nThe market is worth $4.53B in 2025 [E:e1].\n"
    deliverable = Deliverable(
        id="del_ms1", kind="market_sizing", markdown=markdown, meta={"assumptions": []}
    )
    unverified = Evidence(id="e1", source_type="upload", text="market note", url=None)
    llm = FakeLLM([_consulting_dims()])
    result = run_gate(
        llm, deliverable, themes=[], personas=[], brief=_brief(), evidence=[unverified]
    )
    assert result["dimensions"]["quantification_coverage"]["score"] == 100

    bare = "## TAM\nThe market is worth $4.53B in 2025.\n"
    deliverable_bare = Deliverable(
        id="del_ms2", kind="market_sizing", markdown=bare, meta={"assumptions": []}
    )
    llm2 = FakeLLM([_consulting_dims()])
    result2 = run_gate(llm2, deliverable_bare, themes=[], personas=[], brief=_brief(), evidence=[])
    assert result2["dimensions"]["quantification_coverage"]["score"] == 0


def test_run_gate_blocks_on_deterministic_sizing_model_warning() -> None:
    """A code-proven MODEL WARNING forces a grounding veto regardless of model scores."""
    markdown = (
        "## SOM\nCapture is $90M [E:e1].\n\n"
        "MODEL WARNING: SAM bottom-up reuses the same inputs as TAM bottom-up; "
        "not an independent triangulation path\n"
    )
    deliverable = Deliverable(
        id="del_w", kind="market_sizing", markdown=markdown, meta={"assumptions": []}
    )
    ev = Evidence(id="e1", source_type="upload", text="note", url=None)
    llm = FakeLLM([_consulting_dims()])
    result = run_gate(llm, deliverable, themes=[], personas=[], brief=_brief(), evidence=[ev])
    assert any(
        v["dimension"] == "grounding" and "deterministic sizing defect" in v["reason"]
        for v in result["vetoes"]
    )
    assert result["composite"] <= 59
    assert result["verdict"] == "BLOCK"


def test_run_gate_review_alone_does_not_block() -> None:
    """A MODEL REVIEW line is advisory only and does not force a deterministic veto."""
    markdown = (
        "## SAM\nThe market is worth $4.5B [E:e1].\n\n"
        "MODEL REVIEW: SAM input applies a population share or ratio; confirm "
        "numerator and denominator share the TAM population universe\n"
    )
    deliverable = Deliverable(
        id="del_r", kind="market_sizing", markdown=markdown, meta={"assumptions": []}
    )
    ev = Evidence(
        id="e1",
        source_type="report",
        text="note",
        url="https://example.gov/report",
        meta={"trust": "verified"},
    )
    llm = FakeLLM([_consulting_dims()])
    result = run_gate(llm, deliverable, themes=[], personas=[], brief=_brief(), evidence=[ev])
    assert not any("deterministic sizing defect" in v["reason"] for v in result["vetoes"])
    assert result["verdict"] == "PASS"


def _ms_deliverable() -> Deliverable:
    """A market-sizing deliverable with one tagged quantity for gate tests."""
    return Deliverable(
        id="del_dr",
        kind="market_sizing",
        markdown="## TAM\nThe market is $4.5B [E:e1].\n",
        meta={"assumptions": []},
    )


def _verified_ev() -> Evidence:
    """A verified evidence row so the all-unverified note does not fire."""
    return Evidence(
        id="e1", source_type="report", text="n", url="https://x.gov", meta={"trust": "verified"}
    )


def test_readiness_not_usable_when_grounding_below_floor() -> None:
    """Strong structure cannot lift readiness when grounding is below the floor."""
    dims = _consulting_dims(grounding={"score": 62, "note": "", "veto": False, "veto_reason": ""})
    result = run_gate(
        FakeLLM([dims]),
        _ms_deliverable(),
        themes=[],
        personas=[],
        brief=_brief(),
        evidence=[_verified_ev()],
    )
    assert result["verdict"] == "PASS"
    assert result["decision_readiness"] == "NOT USABLE"
    assert any("grounding" in r for r in result["decision_readiness_reasons"])


def test_readiness_fail_closed_on_unknown_grounding() -> None:
    """A missing or non-numeric grounding score blocks readiness (fail closed)."""
    dims = _consulting_dims(
        grounding={"score": "n/a", "note": "", "veto": False, "veto_reason": ""}
    )
    result = run_gate(
        FakeLLM([dims]),
        _ms_deliverable(),
        themes=[],
        personas=[],
        brief=_brief(),
        evidence=[_verified_ev()],
    )
    assert result["decision_readiness"] == "NOT USABLE"


def test_readiness_hypothesis_only_on_clean_pass() -> None:
    """A clean pass caps at HYPOTHESIS ONLY: synthetic personas are never decision ready."""
    result = run_gate(
        FakeLLM([_consulting_dims()]),
        _ms_deliverable(),
        themes=[],
        personas=[],
        brief=_brief(),
        evidence=[_verified_ev()],
    )
    assert result["verdict"] == "PASS"
    assert result["decision_readiness"] == "HYPOTHESIS ONLY"
    assert any("synthetic personas" in r for r in result["decision_readiness_reasons"])


def test_run_gate_vetoes_unresolved_citation() -> None:
    """A cited evidence id that resolves to nothing supplied is a code-owned veto."""
    deliverable = Deliverable(
        id="del_uc",
        kind="positioning",
        markdown="# Positioning\n\nThe market is huge [E:ev_ghost].\n",
        meta={},
    )
    llm = FakeLLM([_marketing_dims()])
    result = run_gate(llm, deliverable, themes=[], personas=[], brief=_brief(), evidence=[])
    assert any(
        v["dimension"] == "grounding" and "unresolved citation" in v["reason"]
        for v in result["vetoes"]
    )
    assert result["composite"] <= 59


def test_run_gate_resolved_citation_no_deterministic_veto() -> None:
    """The same citation with its evidence row supplied carries no code-owned veto."""
    deliverable = Deliverable(
        id="del_rc",
        kind="positioning",
        markdown="# Positioning\n\nThe market is huge [E:ev_real].\n",
        meta={},
    )
    ev = Evidence(id="ev_real", source_type="upload", text="note", url=None)
    llm = FakeLLM([_marketing_dims()])
    result = run_gate(llm, deliverable, themes=[], personas=[], brief=_brief(), evidence=[ev])
    assert not any("unresolved citation" in v["reason"] for v in result["vetoes"])
