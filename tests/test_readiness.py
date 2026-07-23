"""Tests for the deterministic decision-readiness tiers.

The tiers translate two panel-internal signals (breadth across personas and
coder reliability) into a synthetic-strength label. These tests pin the
boundaries and the "one voice is one voice" rule so the vocabulary never drifts
toward implying market confidence.
"""

from __future__ import annotations

from agora.pipeline.readiness import READINESS_LABELS, readiness_label, readiness_tier


def test_single_persona_is_always_single_even_with_perfect_reliability() -> None:
    """A finding raised by one persona is 'single' regardless of coding stability."""
    assert readiness_tier(support=1, agreement=1.0, n_personas=10) == "single"
    assert readiness_tier(support=0, agreement=1.0, n_personas=10) == "single"


def test_broad_requires_majority_breadth_and_high_reliability() -> None:
    """'broad' needs both a panel majority and most coding passes agreeing."""
    assert readiness_tier(support=6, agreement=0.67, n_personas=10) == "broad"
    # Majority breadth but weak reliability drops to moderate.
    assert readiness_tier(support=6, agreement=0.5, n_personas=10) == "moderate"
    # High reliability but sub-majority breadth also drops to moderate.
    assert readiness_tier(support=4, agreement=1.0, n_personas=10) == "moderate"


def test_moderate_clears_either_bar() -> None:
    """A finding clearing the breadth OR reliability bar is 'moderate'."""
    assert readiness_tier(support=4, agreement=0.34, n_personas=10) == "moderate"
    assert readiness_tier(support=2, agreement=0.5, n_personas=10) == "moderate"


def test_narrow_clears_neither_bar() -> None:
    """A multi-persona finding below both bars is 'narrow', not 'single'."""
    assert readiness_tier(support=2, agreement=0.33, n_personas=10) == "narrow"


def test_invalid_denominator_grants_no_breadth_credit() -> None:
    """A missing panel size (n<=0) gives no breadth credit, so weak data is 'narrow'."""
    assert readiness_tier(support=2, agreement=0.0, n_personas=0) == "narrow"


def test_invalid_denominator_still_honors_reliability() -> None:
    """With no breadth credit, strong coder reliability alone can reach 'moderate'."""
    assert readiness_tier(support=3, agreement=0.8, n_personas=0) == "moderate"
    # But reliability alone never reaches 'broad' without breadth.
    assert readiness_tier(support=3, agreement=1.0, n_personas=-5) == "moderate"


def test_support_exceeding_panel_is_capped_at_full_breadth() -> None:
    """Stale data with support > panel caps breadth at 1.0 rather than overflowing."""
    assert readiness_tier(support=5, agreement=0.7, n_personas=3) == "broad"
    assert readiness_tier(support=5, agreement=0.4, n_personas=3) == "moderate"


def test_tiny_panel_perfect_proportion_is_not_broad() -> None:
    """A 2-of-2 panel with perfect breadth and reliability caps at 'moderate'.

    Recurrence needs enough distinct voices to mean anything, so the absolute
    support floor keeps a tiny panel from reading as strong evidence.
    """
    assert readiness_tier(support=2, agreement=1.0, n_personas=2) == "moderate"
    # Even a majority proportion below the floor cannot reach broad.
    assert readiness_tier(support=2, agreement=1.0, n_personas=3) == "moderate"


def test_broad_support_floor_boundary() -> None:
    """Exactly the minimum distinct personas can reach 'broad' when both bars clear."""
    assert readiness_tier(support=3, agreement=0.7, n_personas=3) == "broad"
    assert readiness_tier(support=3, agreement=0.7, n_personas=6) == "broad"


def test_agreement_is_clamped_into_unit_interval() -> None:
    """Out-of-range reliability is clamped before the comparison."""
    assert readiness_tier(support=6, agreement=5.0, n_personas=10) == "broad"
    assert readiness_tier(support=3, agreement=-1.0, n_personas=10) == "narrow"


def test_labels_cover_every_tier_key() -> None:
    """Every tier key returned by the classifier has a display label."""
    for key in ("single", "narrow", "moderate", "broad"):
        assert key in READINESS_LABELS
        assert readiness_label(key) == READINESS_LABELS[key]
    # Unknown keys fall back to themselves rather than raising.
    assert readiness_label("mystery") == "mystery"
