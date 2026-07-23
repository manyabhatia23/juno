"""Tests for evidence trust-tier derivation and disclosure helpers."""

from agora.provenance import (
    TRUST_TIERS,
    evidence_basis_note,
    evidence_trust,
    summarize_trust,
    trust_by_id,
)
from agora.types import Evidence


def _ev(evidence_id: str, *, url: str | None = None, trust: str | None = None) -> Evidence:
    """Build an evidence row with an optional url and explicit meta trust tier."""
    meta = {"trust": trust} if trust is not None else {}
    return Evidence(id=evidence_id, source_type="web", text="snippet", url=url, meta=meta)


def test_trust_tiers_contract() -> None:
    """The tier tuple matches the shared contract order."""
    assert TRUST_TIERS == ("verified", "reported", "unverified")


def test_evidence_trust_meta_override_wins() -> None:
    """An explicit valid meta trust tier overrides url-based inference."""
    assert evidence_trust(_ev("e1", url="http://a", trust="verified")) == "verified"
    assert evidence_trust(_ev("e2", url=None, trust="verified")) == "verified"


def test_evidence_trust_invalid_meta_falls_through_to_url_rule() -> None:
    """A meta trust value outside the tiers is ignored; url presence decides."""
    assert evidence_trust(_ev("e3", url="http://a", trust="bogus")) == "reported"
    assert evidence_trust(_ev("e4", url=None, trust="bogus")) == "unverified"


def test_evidence_trust_url_defaults_to_reported() -> None:
    """A row with a url and no explicit tier is reported."""
    assert evidence_trust(_ev("e5", url="http://source")) == "reported"


def test_evidence_trust_no_url_defaults_to_unverified() -> None:
    """A row with no url and no explicit tier is unverified."""
    assert evidence_trust(_ev("e6")) == "unverified"


def test_trust_by_id_maps_each_row() -> None:
    """trust_by_id maps every evidence id to its derived tier."""
    evidence = [_ev("a", url="http://x"), _ev("b"), _ev("c", trust="verified")]
    assert trust_by_id(evidence) == {"a": "reported", "b": "unverified", "c": "verified"}


def test_summarize_trust_counts_all_tiers() -> None:
    """summarize_trust returns a count for every tier, including zeros."""
    evidence = [
        _ev("a", url="http://x"),
        _ev("b"),
        _ev("c"),
        _ev("d", trust="verified"),
    ]
    counts = summarize_trust(evidence)
    assert counts == {"verified": 1, "reported": 1, "unverified": 2}


def test_summarize_trust_empty_is_all_zero() -> None:
    """summarize_trust of no evidence reports zero for every tier."""
    assert summarize_trust([]) == {"verified": 0, "reported": 0, "unverified": 0}


def test_evidence_basis_note_mentions_unverified_and_counts() -> None:
    """The disclosure states counts and warns unverified rows are user-supplied assumptions."""
    evidence = [_ev("a", url="http://x"), _ev("b"), _ev("c")]
    note = evidence_basis_note(evidence)
    assert "3 evidence rows" in note
    assert "unverified" in note
    assert "user-supplied" in note
    assert "assumption" in note
    # A single paragraph, no banned proof-word triggers.
    assert "\n" not in note


def test_evidence_basis_note_no_unverified_is_clean() -> None:
    """With no unverified rows the note says nothing rests on user-supplied material."""
    evidence = [_ev("a", url="http://x"), _ev("b", trust="verified")]
    note = evidence_basis_note(evidence)
    assert "0 unverified" in note
    assert "No quantity rests on unverified" in note


def test_evidence_basis_note_empty_evidence() -> None:
    """With no evidence the note states every quantity is an assumption."""
    note = evidence_basis_note([])
    assert "no supplied evidence" in note
    assert "assumption" in note
