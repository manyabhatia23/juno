"""Quality gate for research-grounded marketing and consulting deliverables.

:func:`run_gate` scores a drafted deliverable across multiple dimensions in a single
LLM call (``role="analyst"``) using profile-specific dimension sets: a 5-dimension
marketing profile for user-facing artifacts, or an 8-dimension consulting profile for
exec memos and market analyses. The gate mechanics (a single veto caps the composite
at 59, two or more vetoes force BLOCK regardless of scores, and a dimension absent
from the model output is recorded as unknown and excluded from the mean rather than
treated as a failure) are adapted from aaron-marketing-skills (Apache-2.0):
references/auditor-runbook.md (veto and status policy) and references/tale-benchmark.md
(grounding-integrity dimensions).
"""

from __future__ import annotations

from collections.abc import Sequence

from agora.llm.base import LLM
from agora.pipeline.assumptions import (
    quantification_coverage,
    uncited_quantities,
    validate_citations,
)
from agora.pipeline.brief import format_evidence_snippets
from agora.pipeline.deliverables import render_personas, render_themes
from agora.prompting import UNTRUSTED_RULES, fence_data, render_prompt
from agora.provenance import summarize_trust
from agora.types import Brief, Deliverable, Evidence, Persona, Theme

DIMENSIONS_BY_PROFILE: dict[str, tuple[str, ...]] = {
    "marketing": (
        "grounding",
        "specificity",
        "differentiation_truth",
        "actionability",
        "internal_consistency",
    ),
    "consulting": (
        "answer_first",
        "mece_structure",
        "quantification_coverage",
        "so_what_discipline",
        "assumption_transparency",
        "grounding",
        "internal_consistency",
        "ethics_compliance",
    ),
}

GATE_PROFILE_BY_KIND: dict[str, str] = {
    "positioning": "marketing",
    "messaging": "marketing",
    "icp": "marketing",
    "gtm": "marketing",
    "context_pack": "marketing",
    "exec_memo": "consulting",
    "market_sizing": "consulting",
    "competitive_landscape": "consulting",
    "swot": "marketing",
    "pestle": "marketing",
    "bcg": "marketing",
    "perceptual_map": "marketing",
    "ansoff": "marketing",
    "brand_audit": "marketing",
    "porter": "marketing",
}

_VETO_CAP = 59
_PASS_THRESHOLD = 80
_WARN_THRESHOLD = 60
_GROUNDING_FLOOR = 70
_QUANTIFICATION_FLOOR = 70


def _clamp_score(value: object) -> float | None:
    """Clamp a raw score to the range [0, 100], or ``None`` if absent.

    Float scores are preserved at full precision (never truncated to an int) so
    that averaging happens before the single final rounding of the composite
    (CodexAudit3 G5). An integer input stays an integer; a float input stays a
    float.

    Parameters
    ----------
    value : object
        Raw score from the model output.

    Returns
    -------
    float or None
        The clamped score, or ``None`` when the value is not a real number
        (booleans are rejected).
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return max(0, min(100, value))


def run_gate(
    llm: LLM,
    deliverable: Deliverable,
    themes: Sequence[Theme],
    personas: Sequence[Persona],
    *,
    brief: Brief | None = None,
    evidence: Sequence[Evidence] = (),
) -> dict[str, object]:
    """Score a deliverable and reduce the scores to a gate verdict.

    Exactly one ``role="analyst"`` call scores the dimensions for the deliverable's
    profile from 0 to 100 with an evidence note and an optional veto per dimension.
    The composite is the mean of the known (present, numeric) dimension scores,
    rounded to an int; a dimension missing from the model output is recorded as
    ``"unknown"`` and excluded from the mean, never treated as a failure. Any veto
    caps the composite at 59; two or more vetoes force ``BLOCK``. Otherwise the
    verdict is ``PASS`` at 80 or above, ``WARN`` from 60 to 79, else ``BLOCK``.
    The verdict is stored into ``deliverable.gate`` and returned.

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
    brief : Brief or None, optional
        The research brief the deliverable should ground product-capability claims
        against. Fenced into the gate template when provided.
    evidence : Sequence[Evidence], optional
        Tagged evidence rows the deliverable should cite. Fenced into the gate
        template when provided.

    Returns
    -------
    dict[str, object]
        ``{"composite": int, "verdict": "PASS"|"WARN"|"BLOCK",
        "dimensions": {...}, "vetoes": [...]}``.
    """
    profile = GATE_PROFILE_BY_KIND.get(deliverable.kind, "marketing")
    dimensions_for_profile = DIMENSIONS_BY_PROFILE[profile]
    template_name = "deliverable_gate_consulting" if profile == "consulting" else "deliverable_gate"

    prompt_vars = {
        "untrusted_rules": UNTRUSTED_RULES,
        "kind": deliverable.kind,
        "artifact": fence_data(deliverable.markdown, "ARTIFACT"),
        "themes": fence_data(render_themes(themes, personas), "THEMES"),
        "personas": fence_data(render_personas(personas), "PERSONAS"),
    }

    if brief is not None:
        prompt_vars["brief"] = fence_data(brief.markdown, "BRIEF")
    else:
        prompt_vars["brief"] = "(not provided)"

    if evidence:
        evidence_md, _ = format_evidence_snippets(list(evidence), limit=len(evidence))
        prompt_vars["evidence"] = fence_data(evidence_md, "EVIDENCE")
    else:
        prompt_vars["evidence"] = "(not provided)"

    quant_tagged = 0
    quant_total = 0
    if profile == "consulting":
        ledger_values: list[str] = []
        meta_assumptions = deliverable.meta.get("assumptions", [])
        if isinstance(meta_assumptions, list):
            for assumption in meta_assumptions:
                if isinstance(assumption, dict):
                    for field_name in ("quantity", "value"):
                        field_value = assumption.get(field_name)
                        if field_value:
                            ledger_values.append(str(field_value))

        quant_tagged, quant_total = quantification_coverage(
            deliverable.markdown, ledger_values=tuple(ledger_values)
        )
        if quant_total == 0:
            quant_note = "No quantities found in the artifact."
        else:
            pct = round(100 * quant_tagged / quant_total)
            quant_note = (
                f"Quantification coverage (traceability): {pct}% "
                f"({quant_tagged}/{quant_total} quantities carry provenance)."
            )
        prompt_vars["quant_coverage_note"] = quant_note
    else:
        prompt_vars["quant_coverage_note"] = ""

    prompt = render_prompt(template_name, **prompt_vars)
    raw = llm.complete_json(prompt, role="analyst", required_keys=("dimensions",))
    raw_dimensions = raw.get("dimensions") if isinstance(raw, dict) else None
    if not isinstance(raw_dimensions, dict):
        raw_dimensions = {}

    dimensions: dict[str, dict[str, object]] = {}
    vetoes: list[dict[str, str]] = []
    for name in dimensions_for_profile:
        entry = raw_dimensions.get(name)
        if not isinstance(entry, dict):
            dimensions[name] = {"score": "unknown", "note": "", "veto": False, "veto_reason": ""}
            continue
        score = _clamp_score(entry.get("score"))
        veto = bool(entry.get("veto", False))
        veto_reason = str(entry.get("veto_reason", "")).strip()
        if not veto_reason and veto:
            veto_reason = "no reason given"
        note = str(entry.get("note", "")).strip()
        dimensions[name] = {
            "score": score if score is not None else "unknown",
            "note": note,
            "veto": veto,
            "veto_reason": veto_reason,
        }
        if veto:
            vetoes.append({"dimension": name, "reason": veto_reason})

    if profile == "consulting" and quant_total > 0 and "quantification_coverage" in dimensions:
        pct = round(100 * quant_tagged / quant_total)
        # The whole dimension is code-owned: drop any model-provided veto and note.
        vetoes = [v for v in vetoes if v.get("dimension") != "quantification_coverage"]
        code_veto = pct == 0
        veto_reason = (
            f"Zero of {quant_total} quantities carry a citation or ledger basis."
            if code_veto
            else ""
        )
        dimensions["quantification_coverage"] = {
            "score": pct,
            "note": (
                f"Quantification coverage: {pct}% "
                f"({quant_tagged}/{quant_total} unique quantities credited by "
                "citation or ledger)."
            ),
            "veto": code_veto,
            "veto_reason": veto_reason,
        }
        if code_veto:
            vetoes.append({"dimension": "quantification_coverage", "reason": veto_reason})

    if profile == "consulting":
        sizing_warnings = [
            line.strip()
            for line in deliverable.markdown.splitlines()
            if line.strip().startswith("MODEL WARNING:")
        ]
        if sizing_warnings:
            reason = (
                "deterministic sizing defect: "
                + sizing_warnings[0][len("MODEL WARNING:") :].strip()
            )
            if "grounding" in dimensions:
                dimensions["grounding"]["veto"] = True
                existing = str(dimensions["grounding"].get("veto_reason", "")).strip()
                if not existing or existing == "no reason given":
                    dimensions["grounding"]["veto_reason"] = reason
            if not any(v.get("dimension") == "grounding" for v in vetoes):
                vetoes.append({"dimension": "grounding", "reason": reason})

    # Code-owned grounding veto for unresolved citations, both profiles: a
    # cited [E:<id>], (theme: LABEL), or (persona: NAME) that resolves to no
    # supplied research object is a provable grounding defect the model must
    # not be able to overlook.
    unresolved = validate_citations(
        deliverable.markdown,
        evidence_ids={e.id for e in evidence},
        theme_labels={t.label for t in themes},
        persona_names={p.name for p in personas},
    )
    if unresolved:
        reason = f"unresolved citation reference: {unresolved[0]}"
        if "grounding" in dimensions:
            dimensions["grounding"]["veto"] = True
            existing = str(dimensions["grounding"].get("veto_reason", "")).strip()
            if not existing or existing == "no reason given":
                dimensions["grounding"]["veto_reason"] = reason
        if not any(v.get("dimension") == "grounding" for v in vetoes):
            vetoes.append({"dimension": "grounding", "reason": reason})

    # Code-owned grounding veto for uncited figures (marketing profile; the
    # consulting profile scores the same scan as quantification_coverage): a
    # number, percentage or amount stated with no citation in its sentence is
    # a claim of fact the evidence does not back.
    if profile != "consulting":
        uncited = uncited_quantities(deliverable.markdown)
        if uncited:
            shown = ", ".join(uncited[:3])
            reason = f"uncited figure(s): {shown} stated with no citation in the same sentence"
            if "grounding" in dimensions:
                dimensions["grounding"]["veto"] = True
                existing = str(dimensions["grounding"].get("veto_reason", "")).strip()
                if not existing or existing == "no reason given":
                    dimensions["grounding"]["veto_reason"] = reason
            if not any(v.get("dimension") == "grounding" for v in vetoes):
                vetoes.append({"dimension": "grounding", "reason": reason})

    scores = [
        value
        for entry in dimensions.values()
        if isinstance((value := entry["score"]), (int, float)) and not isinstance(value, bool)
    ]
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

    trust_counts = summarize_trust(evidence)
    total_ev = sum(trust_counts.values())
    blocking: list[str] = []
    if vetoes:
        blocking.append(f"{len(vetoes)} open veto(es)")

    def _meets_floor(score: object, floor: int) -> bool:
        return isinstance(score, (int, float)) and not isinstance(score, bool) and score >= floor

    grounding_score = dimensions.get("grounding", {}).get("score")
    if not _meets_floor(grounding_score, _GROUNDING_FLOOR):
        blocking.append(f"grounding {grounding_score} below floor {_GROUNDING_FLOOR}")
    if profile == "consulting":
        quant_score = dimensions.get("quantification_coverage", {}).get("score")
        if not _meets_floor(quant_score, _QUANTIFICATION_FLOOR):
            blocking.append(f"quantification {quant_score} below floor {_QUANTIFICATION_FLOOR}")
    dr_reasons = list(blocking)
    if (
        total_ev > 0
        and trust_counts.get("verified", 0) == 0
        and trust_counts.get("reported", 0) == 0
    ):
        dr_reasons.append(f"all {total_ev} evidence rows unverified; market facts not confirmed")
    # DECISION READY is intentionally unreachable here: it must derive from a
    # persisted real-human validation record (sample, instrument, source,
    # timestamp, result) linked to this study, not from unauthenticated caller
    # metadata that any caller could spoof. Until that validation pipeline
    # exists, the honest ceiling for a synthetic-persona-derived artifact is
    # HYPOTHESIS ONLY.
    if blocking:
        decision_readiness = "NOT USABLE"
    else:
        decision_readiness = "HYPOTHESIS ONLY"
        dr_reasons.append("derived from synthetic personas; not validated with real humans")

    result: dict[str, object] = {
        "composite": composite,
        "verdict": verdict,
        "decision_readiness": decision_readiness,
        "decision_readiness_reasons": dr_reasons,
        "dimensions": dimensions,
        "vetoes": vetoes,
    }
    if not scores:
        result["verdict"] = "BLOCK"
        result["note"] = "gate response unusable"
    deliverable.gate = result
    return result
