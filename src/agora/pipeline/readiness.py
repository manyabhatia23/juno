"""Deterministic per-finding decision-readiness for synthetic themes.

Decision-readiness answers one question for a founder reading a synthetic
report: how far can I lean on this finding as a working hypothesis before I test
it with real people? It is derived purely from panel-internal signals already
stored on a theme, so it never implies market validity.

Two axes drive it:

1. Breadth: the fraction of the synthetic panel that raised the finding
   (distinct personas quoted for it, over personas interviewed).
2. Coder reliability: the fraction of independent coding passes that
   re-identified the finding (``agora.types.Theme.agreement``).

The vocabulary is deliberately synthetic-panel language ("single panelist",
"narrow", "moderate", "broad"), never confidence language ("high confidence",
"validated"), because these signals are process-internal and are not evidence of
real-market prevalence. Every rendering pairs the tier with :data:`READINESS_CAVEAT`.
"""

from __future__ import annotations

# Tier keys ordered weakest to strongest, each with a short display label.
READINESS_LABELS: dict[str, str] = {
    "single": "Single panelist",
    "narrow": "Narrow",
    "moderate": "Moderate",
    "broad": "Broad",
}

# A finding is broadly recurring only when a majority of the panel raised it, most
# coding passes re-identified it, AND at least _MIN_BROAD_SUPPORT distinct personas
# voiced it. The absolute floor stops a clean proportion on a tiny panel (2 of 2)
# from reading as strong: "recurring across the panel" needs enough distinct
# voices for recurrence to mean anything. It is moderate when it clears either the
# breadth or the reliability bar; otherwise it is narrow.
_BROAD_BREADTH = 0.5
_BROAD_RELIABILITY = 0.67
_MIN_BROAD_SUPPORT = 3
_MODERATE_BREADTH = 0.34
_MODERATE_RELIABILITY = 0.5

READINESS_CAVEAT = (
    "Decision-readiness is synthetic-panel evidential strength (breadth across "
    "personas and coding stability), not market validity. Validate with real "
    "people before deciding."
)


def readiness_tier(support: int, agreement: float, n_personas: int) -> str:
    """Return the decision-readiness tier key for a finding.

    Parameters
    ----------
    support : int
        Distinct personas quoted for the finding.
    agreement : float
        Coder reliability in ``[0, 1]``: fraction of coding passes that found it.
    n_personas : int
        Personas interviewed in the study (the breadth denominator).

    Returns
    -------
    str
        One of ``"single"``, ``"narrow"``, ``"moderate"``, ``"broad"`` (keys of
        :data:`READINESS_LABELS`). A finding raised by at most one persona is
        always ``"single"`` regardless of coding reliability, since one voice is
        one voice. When the panel size is unavailable (``n_personas <= 0``) the
        finding is granted no breadth credit, so only coder reliability can lift
        it above ``"narrow"``: a malformed or stale denominator can never inflate
        decision-readiness. Breadth is capped at 1.0, so ``support`` exceeding the
        panel size cannot push the fraction past a full panel. Reaching ``"broad"``
        also requires at least ``_MIN_BROAD_SUPPORT`` distinct personas, so a tiny
        panel with a perfect proportion (for example 2 of 2) caps at ``"moderate"``.
    """
    support = max(0, int(support))
    if support <= 1:
        return "single"
    reliability = max(0.0, min(1.0, float(agreement)))
    n_personas = int(n_personas)
    if n_personas <= 0:
        breadth = 0.0
    else:
        breadth = min(1.0, support / n_personas)
    if (
        support >= _MIN_BROAD_SUPPORT
        and breadth >= _BROAD_BREADTH
        and reliability >= _BROAD_RELIABILITY
    ):
        return "broad"
    if breadth >= _MODERATE_BREADTH or reliability >= _MODERATE_RELIABILITY:
        return "moderate"
    return "narrow"


def readiness_label(tier: str) -> str:
    """Return the display label for a tier key, or the key itself when unknown."""
    return READINESS_LABELS.get(tier, tier)


def format_theme_reliability(agreement: float, runs: int | None = None) -> str:
    """Render one theme's coder-reliability clause in the shared panel vocabulary.

    This is the single agreed phrasing for coder reliability, reused by the
    study report, the marketing deliverables, and the CLI theme summary so the
    caveat that this measures coding stability and not market agreement is never
    dropped or silently reworded. When the coding-pass count is known the
    phrasing reports the raw ``seen/runs`` count (the report never shows a
    consensus percentage); otherwise it falls back to a bare percentage. Breadth
    stays with the caller, since each surface reports it differently (the study
    report carries the interviewed denominator, the others do not), so callers
    keep only their own breadth wording and surface chrome (bullets, parentheses,
    capitalization).

    Parameters
    ----------
    agreement : float
        Coder reliability in ``[0, 1]``: the fraction of independent coding
        passes that re-identified the theme. Clamped to ``[0, 1]``.
    runs : int or None, optional
        Total independent coding passes. When given and positive, the phrasing
        reports ``seen/runs`` raw passes instead of a percentage.

    Returns
    -------
    str
        A lowercase-initial clause carrying coder reliability and the coding
        stability caveat, suitable for inlining behind a bullet, a label, or
        parentheses.

    Example
    -------
    >>> format_theme_reliability(0.5, runs=2)
    're-identified in 1/2 independent coding passes of the same transcripts \
(coding stability, not market agreement)'
    >>> format_theme_reliability(0.8)
    'coder reliability 80% (coding stability, not market agreement)'
    """
    reliability = max(0.0, min(1.0, float(agreement)))
    caveat = "coding stability, not market agreement"
    if runs is not None and int(runs) > 0:
        runs = int(runs)
        seen = max(0, min(runs, int(round(reliability * runs))))
        return (
            f"re-identified in {seen}/{runs} independent coding passes "
            f"of the same transcripts ({caveat})"
        )
    return f"coder reliability {reliability:.0%} ({caveat})"
