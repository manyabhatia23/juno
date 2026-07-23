"""Evidence trust tiers derived from provenance, with no schema change.

Trust is a derived property of an :class:`agora.types.Evidence` row, not a
stored field. A row carries an explicit tier only when its ``meta["trust"]`` is
one of :data:`TRUST_TIERS`; otherwise the tier is inferred from whether the row
has a resolvable ``url``. This lets deliverables and the quality gate distinguish
a verified external source from a hand-written, user-supplied fixture that has
never been independently confirmed, without touching the persisted schema.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

TRUST_TIERS: tuple[str, str, str] = ("verified", "reported", "unverified")


def evidence_trust(ev: Any) -> str:
    """Derive the trust tier of one evidence row.

    The tier is ``ev.meta["trust"]`` when that value is one of
    :data:`TRUST_TIERS`. Otherwise it is ``"reported"`` when the row has a
    truthy ``url`` (an external source we can point at, even if not
    independently verified) and ``"unverified"`` when it does not (a
    user-supplied row resting on no external locator).

    Parameters
    ----------
    ev : Any
        An evidence row exposing ``meta`` (a mapping) and ``url`` attributes,
        matching :class:`agora.types.Evidence`.

    Returns
    -------
    str
        One of ``"verified"``, ``"reported"``, or ``"unverified"``.

    Example
    -------
    >>> from agora.types import Evidence
    >>> evidence_trust(Evidence(id="e1", source_type="web", text="x", url="http://a"))
    'reported'
    >>> evidence_trust(Evidence(id="e2", source_type="upload", text="x"))
    'unverified'
    """
    meta = getattr(ev, "meta", None) or {}
    declared = meta.get("trust")
    if declared in TRUST_TIERS:
        return str(declared)
    return "reported" if getattr(ev, "url", None) else "unverified"


def trust_by_id(evidence: Sequence[Any]) -> dict[str, str]:
    """Map each evidence id to its derived trust tier.

    Parameters
    ----------
    evidence : Sequence
        Evidence rows to classify.

    Returns
    -------
    dict of str to str
        A mapping from ``ev.id`` to its tier from :func:`evidence_trust`.
    """
    return {str(ev.id): evidence_trust(ev) for ev in evidence}


def summarize_trust(evidence: Sequence[Any]) -> dict[str, int]:
    """Count evidence rows per trust tier.

    Parameters
    ----------
    evidence : Sequence
        Evidence rows to classify.

    Returns
    -------
    dict of str to int
        A mapping with a key for every tier in :data:`TRUST_TIERS`, each holding
        the number of rows at that tier. Tiers with no rows report ``0``.
    """
    counts: dict[str, int] = {tier: 0 for tier in TRUST_TIERS}
    for ev in evidence:
        counts[evidence_trust(ev)] += 1
    return counts


def evidence_basis_note(evidence: Sequence[Any]) -> str:
    """Render a one-paragraph disclosure of the evidence base's trust profile.

    The note states the count at each tier and warns that unverified rows are
    user-supplied and not independently confirmed, so any quantity resting on
    them is an assumption rather than a fact.

    Parameters
    ----------
    evidence : Sequence
        Evidence rows backing the deliverable.

    Returns
    -------
    str
        A single-paragraph markdown disclosure. When no evidence is supplied,
        it says so explicitly.
    """
    counts = summarize_trust(evidence)
    total = sum(counts.values())
    if total == 0:
        return (
            "This deliverable rests on no supplied evidence rows. Every quantity "
            "in it is an assumption, not a fact, and should be validated against "
            "external sources before any high-stakes decision."
        )
    verified = counts["verified"]
    reported = counts["reported"]
    unverified = counts["unverified"]
    parts = [
        f"This deliverable draws on {total} evidence "
        f"{'row' if total == 1 else 'rows'}: {verified} independently confirmed, "
        f"{reported} reported with a source locator, and {unverified} unverified."
    ]
    if unverified:
        parts.append(
            f"The {unverified} unverified "
            f"{'row is' if unverified == 1 else 'rows are'} user-supplied and "
            "not independently confirmed, so any quantity resting on "
            f"{'it' if unverified == 1 else 'them'} is an assumption, not a "
            "fact, and must be validated against an external source before any "
            "high-stakes decision."
        )
    else:
        parts.append(
            "No quantity rests on unverified, user-supplied material, though "
            "reported rows still warrant confirmation before high-stakes use."
        )
    return " ".join(parts)
