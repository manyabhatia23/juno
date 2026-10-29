"""Tests for Vera's ab_test: code-computed stats, ranking, readiness cap."""

from __future__ import annotations

import json

import pytest

from agora.llm.base import FakeLLM
from agora.pipeline.ab_test import SINGLE_PASS_CAP_REASON, ab_test
from conftest import make_persona


def _ratings(*rows: tuple[str, object, bool]) -> str:
    return json.dumps(
        {
            "ratings": [
                {"variant": v, "score": s, "reason": f"why {v}", "objection": f"doubt {v}",
                 "would_share": share}
                for v, s, share in rows
            ]
        }
    )


def _panel(n: int):
    return [make_persona(f"per_{i}", f"P{i}") for i in range(n)]


def test_ab_test_computes_mean_spread_rank_alienates_in_code() -> None:
    llm = FakeLLM(
        [
            _ratings(("A", 5, True), ("B", 2, False)),
            _ratings(("A", 4, True), ("B", 1, False)),
            _ratings(("A", 3, False), ("B", 5, True)),
        ]
    )
    result = ab_test(llm, _panel(3), ["Glow all day", "Shine on"], label="Launch caption")

    by_letter = {row["letter"]: row for row in result["results"]}
    assert by_letter["A"]["mean"] == 4.0
    assert by_letter["A"]["spread"] == pytest.approx(0.82)
    assert by_letter["A"]["rank"] == 1
    assert by_letter["B"]["mean"] == pytest.approx(2.67)
    assert by_letter["B"]["rank"] == 2
    assert by_letter["B"]["alienates"] == ["P0", "P1"]
    assert by_letter["A"]["alienates"] == []
    assert by_letter["A"]["share_count"] == 2
    assert {"persona": "P2", "text": "doubt B", "score": 5} in by_letter["B"]["objections"]
    assert [row["letter"] for row in result["results"]] == ["A", "B"]
    assert result["label"] == "Launch caption"
    assert all(call["role"] == "respondent" for call in llm.calls)


def test_display_order_rotates_per_persona() -> None:
    llm = FakeLLM([_ratings(("A", 3, False), ("B", 3, False))] * 2)
    result = ab_test(llm, _panel(2), ["first text", "second text"])
    assert [r["display_order"] for r in result["responses"]] == [["A", "B"], ["B", "A"]]
    second_prompt = llm.calls[1]["prompt"]
    assert second_prompt.index("Version B") < second_prompt.index("Version A")


def test_invalid_scores_and_unknown_letters_are_dropped() -> None:
    llm = FakeLLM(
        [
            _ratings(("A", 7, False), ("B", "4", True), ("Z", 5, True)),
            "not json",
        ]
    )
    result = ab_test(llm, _panel(2), ["x", "y"])
    by_letter = {row["letter"]: row for row in result["results"]}
    assert by_letter["A"]["n"] == 0 and by_letter["A"]["rank"] is None
    assert by_letter["B"]["mean"] == 4.0 and by_letter["B"]["rank"] == 1
    assert "error" in result["responses"][1]
    assert result["readiness"]["breadth"] == 1
    assert result["readiness"]["tier"] == "single"


def test_ties_break_on_lower_spread() -> None:
    llm = FakeLLM(
        [_ratings(("A", 5, False), ("B", 3, False)), _ratings(("A", 1, False), ("B", 3, False))]
    )
    result = ab_test(llm, _panel(2), ["a", "b"])
    assert [row["letter"] for row in result["results"]] == ["B", "A"]


def test_readiness_is_capped_at_moderate_for_one_pass() -> None:
    llm = FakeLLM([_ratings(("A", 4, False), ("B", 2, False))] * 5)
    result = ab_test(llm, _panel(5), ["a", "b"])
    readiness = result["readiness"]
    assert readiness["tier"] == "moderate"
    assert readiness["label"] == "Moderate"
    assert readiness["capped"] is True
    assert readiness["cap_reason"] == SINGLE_PASS_CAP_REASON


@pytest.mark.parametrize("variants", [["only one"], ["a", "b", "c", "d", "e", "f"], ["a", " "]])
def test_variant_count_and_blank_validation(variants: list[str]) -> None:
    with pytest.raises(ValueError):
        ab_test(FakeLLM(), _panel(1), variants)


def test_requires_personas() -> None:
    with pytest.raises(ValueError):
        ab_test(FakeLLM(), [], ["a", "b"])


def test_report_has_ranking_table_sections_and_limitations() -> None:
    from agora.pipeline.ab_test import render_ab_report

    llm = FakeLLM(
        [
            _ratings(("A", 5, True), ("B", 2, False)),
            _ratings(("A", 4, True), ("B", 1, False)),
            "garbage",
        ]
    )
    result = ab_test(llm, _panel(3), ["Glow | all day", "Shine on"], label="Caption test")
    report = render_ab_report(result)

    assert report.startswith("# Caption test")
    assert "| 1 | A: Glow \\| all day | 4.50 | 0.50 | 2 | 2 of 2 | none |" in report
    assert "| 2 | B: Shine on | 1.50 | 0.50 | 2 | 0 of 2 | P0, P1 |" in report
    assert "## Variant A" in report and "## Variant B" in report
    assert "- P1 (score 1): doubt B" in report
    assert "**Alienates:** P0, P1." in report
    assert "No usable ratings from: P2." in report
    assert "can reach at most Moderate" in report
    assert "## Limitations" in report
    assert "not a prediction of how any variant will perform in the market" in report
