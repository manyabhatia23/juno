"""Quality gate for research-grounded marketing deliverables.

:func:`run_gate` scores a drafted deliverable across five dimensions in a single
LLM call (``role="analyst"``) and reduces those scores to a composite and a
PASS / WARN / BLOCK verdict in code. The gate mechanics (a single veto caps the
composite at 59, two or more vetoes force BLOCK regardless of scores, and a
dimension absent from the model output is recorded as unknown and excluded from
the mean rather than treated as a failure) are adapted from aaron-marketing-skills
(Apache-2.0): references/auditor-runbook.md (veto and status policy) and
references/tale-benchmark.md (grounding-integrity dimensions).
"""

from __future__ import annotations

from collections.abc import Sequence

from agora.llm.base import LLM
from agora.pipeline.deliverables import render_personas, render_themes
from agora.prompting import UNTRUSTED_RULES, fence_data, render_prompt
from agora.types import Deliverable, Persona, Theme

DIMENSIONS: tuple[str, ...] = (
    "grounding",
    "specificity",
    "differentiation_truth",
    "actionability",
    "internal_consistency",
)

_VETO_CAP = 59
_PASS_THRESHOLD = 80
_WARN_THRESHOLD = 60


def _clamp_score(value: object) -> int | None:
    """Clamp a raw score to the integer range [0, 100], or ``None`` if absent.

    Parameters
    ----------
    value : object
        Raw score from the model output.

    Returns
    -------
    int or None
        The clamped integer score, or ``None`` when the value is not a real
        number (booleans are rejected).
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return int(max(0, min(100, value)))


def run_gate(
    llm: LLM,
    deliverable: Deliverable,
    themes: Sequence[Theme],
    personas: Sequence[Persona],
) -> dict[str, object]:
    """Score a deliverable and reduce the scores to a gate verdict.

    Exactly one ``role="analyst"`` call scores the five :data:`DIMENSIONS` from
    0 to 100 with an evidence note and an optional veto per dimension. The
    composite is the mean of the known (present, numeric) dimension scores,
    rounded to an int; a dimension missing from the model output is recorded as
    ``"unknown"`` and excluded from the mean, never treated as a failure. Any
    veto caps the composite at 59; two or more vetoes force ``BLOCK``. Otherwise
    the verdict is ``PASS`` at 80 or above, ``WARN`` from 60 to 79, else
    ``BLOCK``. The verdict is stored into ``deliverable.gate`` and returned.

    Parameters
    ----------
    llm : LLM
        Completion backend; the scoring call uses ``role="analyst"``.
    deliverable : Deliverable
        The drafted deliverable to audit; its markdown is the fenced artifact.
    themes : Sequence[Theme]
        Themes the artifact should trace to, provided as grounding evidence.
    personas : Sequence[Persona]
        Personas the artifact should trace to, provided as grounding evidence.

    Returns
    -------
    dict[str, object]
        ``{"composite": int, "verdict": "PASS"|"WARN"|"BLOCK",
        "dimensions": {...}, "vetoes": [...]}``.
    """
    prompt = render_prompt(
        "deliverable_gate",
        untrusted_rules=UNTRUSTED_RULES,
        kind=deliverable.kind,
        artifact=fence_data(deliverable.markdown, "ARTIFACT"),
        themes=fence_data(render_themes(themes, personas), "THEMES"),
        personas=fence_data(render_personas(personas), "PERSONAS"),
    )
    raw = llm.complete_json(prompt, role="analyst", required_keys=("dimensions",))
    raw_dimensions = raw.get("dimensions") if isinstance(raw, dict) else None
    if not isinstance(raw_dimensions, dict):
        raw_dimensions = {}

    dimensions: dict[str, dict[str, object]] = {}
    scores: list[int] = []
    vetoes: list[dict[str, str]] = []
    for name in DIMENSIONS:
        entry = raw_dimensions.get(name)
        if not isinstance(entry, dict):
            dimensions[name] = {"score": "unknown", "note": "", "veto": False, "veto_reason": ""}
            continue
        score = _clamp_score(entry.get("score"))
        veto = bool(entry.get("veto", False))
        veto_reason = str(entry.get("veto_reason", "")).strip()
        note = str(entry.get("note", "")).strip()
        dimensions[name] = {
            "score": score if score is not None else "unknown",
            "note": note,
            "veto": veto,
            "veto_reason": veto_reason,
        }
        if score is not None:
            scores.append(score)
        if veto:
            vetoes.append({"dimension": name, "reason": veto_reason})

    composite = round(sum(scores) / len(scores)) if scores else 0
    if vetoes:
        composite = min(composite, _VETO_CAP)

    if len(vetoes) >= 2:
        verdict = "BLOCK"
    elif composite >= _PASS_THRESHOLD:
        verdict = "PASS"
    elif composite >= _WARN_THRESHOLD:
        verdict = "WARN"
    else:
        verdict = "BLOCK"

    result: dict[str, object] = {
        "composite": composite,
        "verdict": verdict,
        "dimensions": dimensions,
        "vetoes": vetoes,
    }
    deliverable.gate = result
    return result
