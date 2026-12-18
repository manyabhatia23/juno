"""Analyse a finished experiment from its stored responses, and write the report.

Everything here is computed from rows already in the database. No model is
called, so the dashboard can re-run :func:`analyse` with a different filter
or a different dollar value as often as it likes at no cost.

The registered plan is the default view: the primary metric, alpha, the
practical threshold and the direction frozen when the run started. Any
departure from it (a subset of variants, a segment or persona filter, another
metric, another alpha) is still computed, but the result is labelled
exploratory and says why, so a reader can tell a pre-registered finding from
a post-hoc one. Paired designs keep their pairing under every filter because
the statistics engine only compares respondents who answered both variants.

Three things are kept apart throughout: the simulated outcome (what the
synthetic respondents said), statistical significance (whether the sample
could have said it by chance) and practical significance (whether the
difference clears the threshold the analyst said would matter). A variant can
be the highest-performing without being a statistically supported winner, and
an experiment can be inconclusive.
"""

from __future__ import annotations

import sqlite3
from collections import Counter
from collections.abc import Mapping, Sequence
from typing import Any

from agora.config import Config
from agora.pipeline import stats
from agora.pipeline.objectives import OBJECTIVES, measure_spec, objective_measures
from agora.pipeline.sample import estimate_sample
from agora.pricing import PRICES_AS_OF, estimate_cost
from agora.store.experiments import (
    ExperimentPersonaStore,
    ExperimentStore,
    Response,
    ResponseStore,
)
from agora.store.personas import PersonaStore
from agora.store.research import BriefStore, SegmentStore
from agora.store.samples import SampleStore
from agora.types import Experiment

# Traditional-research assumptions the cost-benefit comparison starts from.
# Every figure is editable in the analyse call; the sources are shown with it.
TRADITIONAL_DEFAULTS: dict[str, Any] = {
    "cost_per_complete_usd": 7.35,
    "respondents_per_variant": 200,
    "full_service_low_usd": 11_000,
    "full_service_high_usd": 30_000,
    "fielding_days": 10,
}
TRADITIONAL_SOURCES: list[dict[str, str]] = [
    {
        "figure": "cost_per_complete_usd",
        "note": "IBISWorld 2026 benchmark market price for online market research "
        "services, USD 7.35 per survey response.",
        "url": "https://www.ibisworld.com/united-states/procurement/online-market-research-services/53965181",
        "as_of": "2026-12-16",
    },
    {
        "figure": "cost_per_complete_usd",
        "note": "CleverX 2026 panel pricing: consumer completes roughly USD 5 to 35 "
        "each depending on incidence and length (vendor figure).",
        "url": "https://cleverx.com/blog/research-panel-pricing-benchmarks-2026/",
        "as_of": "2026-12-16",
    },
    {
        "figure": "respondents_per_variant",
        "note": "SurveyMonkey creative testing guidance: about 200 to 400 target "
        "respondents per concept; Drive Research: about 150 to 300.",
        "url": "https://www.surveymonkey.com/learn/market-research/creative-testing/",
        "as_of": "2026-12-16",
    },
    {
        "figure": "full_service_low_usd, full_service_high_usd",
        "note": "Drive Research: full-service ad concept testing surveys typically "
        "USD 11,000 to 30,000 (vendor figure).",
        "url": "https://www.driveresearch.com/market-research-company-blog/how-much-does-ad-concept-testing-cost-market-research-company/",
        "as_of": "2026-12-16",
    },
    {
        "figure": "fielding_days",
        "note": "An assumption, not a sourced figure: edit it to your own experience.",
        "url": "",
        "as_of": "2026-12-16",
    },
]
SIMULATION_NOTE = (
    "Every figure here comes from synthetic respondents: AI personas built from the "
    "research, answering in character. They show how such people might react, not how "
    "real customers did. Nothing on this page has been validated against real-world "
    "behaviour unless the validation section says so."
)


# ----------------------------------------------------------------- helpers


def _segment_names(conn: sqlite3.Connection) -> dict[str, str]:
    names: dict[str, str] = {}
    segments = SegmentStore(conn)
    for brief in BriefStore(conn).list():
        for segment in segments.list_by_brief(brief.id):
            names[segment.id] = segment.name
    return names


def _respondent_rows(
    conn: sqlite3.Connection, experiment: Experiment, responses: Sequence[Response]
) -> list[dict[str, Any]]:
    """One row per respondent: who they are, what they saw, what they answered."""
    # Segment names come from the project; a sample experiment served from a
    # fixture carries its own, since its segments belong to another brand.
    names = {**_segment_names(conn), **((experiment.meta or {}).get("segment_names") or {})}
    personas = PersonaStore(conn)
    # The frozen audience is the record of who took part; the live table is
    # only a fallback for runs made before snapshots existed.
    frozen = {p.id: p for p in ExperimentPersonaStore(conn).list(experiment.id)}
    assignment = (experiment.execution or {}).get("assignment") or {}
    by_persona: dict[str, dict[str, Any]] = {}
    for response in responses:
        row = by_persona.get(response.persona_id)
        if row is None:
            persona = frozen.get(response.persona_id) or personas.get(response.persona_id)
            profile = persona.profile if persona is not None else {}
            occupation = profile.get("occupation")
            row = {
                "persona_id": response.persona_id,
                "name": persona.name if persona is not None else response.persona_id,
                "segment_id": persona.segment_id if persona is not None else None,
                "segment": names.get(persona.segment_id or "", None) if persona else None,
                "age": profile.get("age"),
                "occupation": (
                    occupation.get("title") if isinstance(occupation, dict) else occupation
                ),
                "order": assignment.get(response.persona_id, []),
                "variants": {},
            }
            by_persona[response.persona_id] = row
        slot = row["variants"].setdefault(
            response.variant, {"measures": {}, "reasons": [], "errors": 0, "repeats": 0}
        )
        slot["repeats"] += 1
        if response.error:
            slot["errors"] += 1
            continue
        for key, value in response.measures.items():
            slot["measures"].setdefault(key, []).append(value)
        if response.reason:
            slot["reasons"].append(response.reason)
    return list(by_persona.values())


def _collapse(values: list[float], metric_type: str) -> float:
    mean = sum(values) / len(values)
    return (1.0 if mean >= 0.5 else 0.0) if metric_type == "binary" else mean


def _matrix(
    rows: Sequence[dict[str, Any]], measure: str, metric_type: str, letters: Sequence[str]
) -> dict[str, dict[str, float]]:
    matrix: dict[str, dict[str, float]] = {letter: {} for letter in letters}
    for row in rows:
        for letter in letters:
            slot = row["variants"].get(letter)
            if not slot or measure not in slot["measures"]:
                continue
            matrix[letter][row["persona_id"]] = _collapse(slot["measures"][measure], metric_type)
    return matrix


def _distribution(
    matrix: Mapping[str, Mapping[str, float]], spec: dict[str, Any]
) -> dict[str, list[dict[str, Any]]]:
    """Counts per answer value for each variant, for the rating and yes/no charts."""
    out: dict[str, list[dict[str, Any]]] = {}
    for letter, values in matrix.items():
        counts = Counter(values.values())
        if spec["type"] == "binary":
            points = [(0.0, "No"), (1.0, "Yes")]
        else:
            low, high = spec.get("scale") or [1, 5]
            points = [(float(v), str(v)) for v in range(int(low), int(high) + 1)]
            if high - low > 12:  # long scales (seconds) are bucketed by value seen
                points = [(v, f"{v:g}") for v in sorted(counts)]
        out[letter] = [
            {"value": value, "label": label, "count": counts.get(value, 0)}
            for value, label in points
        ]
    return out


def _by_segment(
    rows: Sequence[dict[str, Any]], measure: str, metric_type: str, letters: Sequence[str]
) -> list[dict[str, Any]]:
    """Mean or rate per segment and variant, for the heatmap."""
    cells: dict[tuple[str, str], list[float]] = {}
    segments: dict[str, str] = {}
    for row in rows:
        segment_id = row["segment_id"] or "none"
        segments[segment_id] = row["segment"] or "No segment"
        for letter in letters:
            slot = row["variants"].get(letter)
            if not slot or measure not in slot["measures"]:
                continue
            cells.setdefault((segment_id, letter), []).append(
                _collapse(slot["measures"][measure], metric_type)
            )
    table = []
    for segment_id, name in segments.items():
        entry: dict[str, Any] = {"segment_id": segment_id, "segment": name, "cells": {}}
        for letter in letters:
            values = cells.get((segment_id, letter), [])
            entry["cells"][letter] = {
                "n": len(values),
                "estimate": sum(values) / len(values) if values else None,
            }
        table.append(entry)
    return table


# ---------------------------------------------------------------- analysis


def analyse(
    conn: sqlite3.Connection,
    experiment: Experiment,
    *,
    config: Config | None = None,
    variants: Sequence[str] | None = None,
    segment_ids: Sequence[str] | None = None,
    persona_ids: Sequence[str] | None = None,
    metric: str | None = None,
    alpha: float | None = None,
    threshold: float | None = None,
    assumptions: Mapping[str, Any] | None = None,
    responses: Sequence[Response] | None = None,
) -> dict[str, Any]:
    """Compute the full analysis of an experiment from stored responses.

    Parameters
    ----------
    conn : sqlite3.Connection
        Project database (responses, personas, segments, samples).
    experiment : Experiment
        A run experiment; its frozen plan is the default view.
    config : Config or None, optional
        Model routing for the cost side of the cost-benefit comparison.
    variants, segment_ids, persona_ids : sequences or None, optional
        Filters. Any of them makes the view exploratory.
    metric, alpha, threshold : optional
        Overrides of the registered primary metric, alpha and practical
        threshold; any of them makes the view exploratory.
    assumptions : mapping or None, optional
        Overrides of :data:`TRADITIONAL_DEFAULTS` for the cost comparison.
    responses : sequence of Response or None, optional
        Rows already loaded, to avoid a second read.

    Returns
    -------
    dict
        ``plan`` (the registered view), ``view`` (the filters applied),
        ``exploratory`` with ``reasons``, ``respondents`` (per-respondent
        rows for drill-downs), ``metrics`` (one entry per measure with the
        comparison, distributions and segment table), ``primary`` (the
        metric analysed for the hypothesis), ``hypothesis_result``,
        ``decision``, ``ranking``, ``profitability``, ``cost_benefit``,
        ``validation`` and ``simulation_note``.
    """
    hyp = experiment.hypothesis or {}
    design = experiment.design or {}
    all_letters = [v["letter"] for v in design.get("variants") or []]
    kpis = hyp.get("kpis") or []
    registered_metric = hyp.get("primary_metric") or OBJECTIVES[experiment.objective]["primary"]
    registered_alpha = float(hyp.get("alpha", stats.DEFAULT_ALPHA))
    registered_threshold = hyp.get("threshold")
    direction = hyp.get("direction", "two-sided")

    letters = [letter for letter in (variants or all_letters) if letter in all_letters]
    if len(letters) < 2:
        raise ValueError("an analysis needs at least two variants")
    use_metric = metric or registered_metric
    use_alpha = float(alpha) if alpha is not None else registered_alpha
    use_threshold = threshold if threshold is not None else registered_threshold
    reasons: list[str] = []
    if set(letters) != set(all_letters):
        reasons.append("only some variants are compared")
    if segment_ids:
        reasons.append("filtered to chosen segments")
    if persona_ids:
        reasons.append("filtered to chosen respondents")
    if use_metric != registered_metric:
        reasons.append(f"analysed on {use_metric}, not the registered primary metric")
    if use_alpha != registered_alpha:
        reasons.append(f"alpha changed from {registered_alpha:g} to {use_alpha:g}")
    if use_threshold != registered_threshold:
        reasons.append("the practical threshold was changed")

    rows_all = _respondent_rows(
        conn,
        experiment,
        responses if responses is not None else ResponseStore(conn).list(experiment.id),
    )
    rows = rows_all
    if segment_ids:
        keep = set(segment_ids)
        rows = [r for r in rows if r["segment_id"] in keep]
    if persona_ids:
        keep = set(persona_ids)
        rows = [r for r in rows if r["persona_id"] in keep]

    measures = objective_measures(experiment.objective, kpis)
    if use_metric not in measures:
        raise ValueError(f"{use_metric!r} is not measured in this experiment")
    design_kind = design.get("kind", "paired")
    metrics: dict[str, Any] = {}
    for key in measures:
        spec = measure_spec(key, kpis)
        if spec is None:
            continue
        matrix = _matrix(rows, key, spec["type"], letters)
        populated = {letter: values for letter, values in matrix.items() if values}
        comparison = None
        if len(populated) >= 2:
            comparison = stats.compare_variants(
                populated,
                design=design_kind,
                metric_type=spec["type"],
                control=letters[0] if letters[0] in populated else next(iter(populated)),
                alpha=use_alpha,
                threshold=use_threshold if key == use_metric else None,
                alternative=direction if key == use_metric else "two-sided",
                seed=int(design.get("seed") or 0),
            )
        metrics[key] = {
            "key": key,
            "label": spec["label"],
            "type": spec["type"],
            "scale": spec.get("scale"),
            "unit": spec.get("unit"),
            "custom": bool(spec.get("custom")),
            "primary": key == use_metric,
            "comparison": comparison,
            "distribution": _distribution(matrix, spec),
            "by_segment": _by_segment(rows, key, spec["type"], letters),
        }

    primary = metrics[use_metric]
    comparison = primary["comparison"]
    hypothesis_result = _hypothesis_result(comparison, use_alpha, len(letters))
    decision = (
        comparison["decision"]
        if comparison
        else {
            "highest": None,
            "winner": None,
            "status": "inconclusive",
            "reason": "No usable responses.",
        }
    )
    profitability = _profitability(experiment, metrics, letters, kpis)
    ranking = _ranking(experiment, metrics, use_metric, profitability)
    cost_benefit = _cost_benefit(conn, experiment, config, assumptions)

    return {
        "experiment_id": experiment.id,
        "name": experiment.name,
        "objective": experiment.objective,
        "objective_caveat": OBJECTIVES[experiment.objective]["caveat"],
        "status": experiment.status,
        "plan": {
            "primary_metric": registered_metric,
            "alpha": registered_alpha,
            "threshold": registered_threshold,
            "direction": direction,
            "design": design_kind,
            "variants": all_letters,
            "statements": hyp.get("statements"),
            "power": hyp.get("power"),
        },
        "view": {
            "variants": letters,
            "segment_ids": list(segment_ids or []),
            "persona_ids": list(persona_ids or []),
            "metric": use_metric,
            "alpha": use_alpha,
            "threshold": use_threshold,
        },
        "exploratory": bool(reasons),
        "exploratory_reasons": reasons,
        "respondents_total": len(rows_all),
        "respondents_in_view": len(rows),
        "respondents": rows,
        "variants": {
            v["letter"]: {
                "letter": v["letter"],
                "name": v.get("name"),
                "text": v.get("text"),
                "image": v.get("image"),
                "image_description": v.get("image_description"),
                "cost_per_mille": v.get("cost_per_mille"),
            }
            for v in design.get("variants") or []
        },
        "metrics": metrics,
        "primary": use_metric,
        "hypothesis_result": hypothesis_result,
        "decision": decision,
        "ranking": ranking,
        "profitability": profitability,
        "cost_benefit": cost_benefit,
        "execution": experiment.execution,
        "validation": {
            "validated": False,
            "note": (
                "Not validated against real consumers. Treat the ranking as a hypothesis "
                "for a real test, not as a result."
            ),
        },
        "simulation_note": SIMULATION_NOTE,
    }


def _hypothesis_result(comparison: dict[str, Any] | None, alpha: float, k: int) -> dict[str, Any]:
    if comparison is None:
        return {
            "test": None,
            "p_value": None,
            "reject_null": None,
            "statement": "No usable responses.",
        }
    if k > 2 and comparison.get("omnibus") and comparison["omnibus"].get("p_value") is not None:
        omnibus = comparison["omnibus"]
        p = omnibus["p_value"]
        test = omnibus["test"]
    else:
        pairs = comparison.get("vs_control") or []
        if not pairs or pairs[0].get("adjusted_p") is None:
            return {
                "test": None,
                "p_value": None,
                "reject_null": None,
                "statement": "Not enough data to test.",
            }
        best = min(pairs, key=lambda pair: pair["adjusted_p"])
        p = best["adjusted_p"]
        test = comparison["selection"]["pairwise"]
    reject = bool(p < alpha)
    label = stats.TEST_LABELS.get(test, test)
    p_text = "p < 0.001" if p < 0.001 else f"p = {p:.3f}"
    statement = (
        f"{label}: {p_text}, below alpha {alpha:g}, so the null hypothesis of no "
        "difference is rejected."
        if reject
        else f"{label}: {p_text}, not below alpha {alpha:g}, so the null hypothesis of no "
        "difference is not rejected."
    )
    return {
        "test": test,
        "test_label": label,
        "p_value": p,
        "reject_null": reject,
        "statement": statement,
    }


def _profitability(
    experiment: Experiment, metrics: Mapping[str, Any], letters: Sequence[str], kpis: list
) -> dict[str, Any] | None:
    values = (experiment.hypothesis or {}).get("values") or {}
    valued = [
        key
        for key, value in values.items()
        if isinstance(value, int | float)
        and value > 0
        and key in metrics
        and metrics[key]["type"] == "binary"
    ]
    if not valued:
        return None
    costs = {
        v["letter"]: float(v.get("cost_per_mille") or 0.0)
        for v in (experiment.design or {}).get("variants") or []
    }
    rows = []
    for letter in letters:
        lines = []
        total = 0.0
        low = 0.0
        high = 0.0
        usable = True
        for key in valued:
            comparison = metrics[key]["comparison"]
            summary = None
            if comparison:
                summary = next((v for v in comparison["variants"] if v["letter"] == letter), None)
            rate = summary["rate"] if summary else None
            ci = summary["ci"] if summary else None
            ev = stats.expected_value_per_mille(rate, ci, value_per_outcome=float(values[key]))
            lines.append(
                {
                    "measure": key,
                    "label": metrics[key]["label"],
                    "rate": rate,
                    "value_per_outcome": float(values[key]),
                    **ev,
                }
            )
            if ev["value"] is None or ev["ci"] is None:
                usable = False
                continue
            total += ev["gross"]
            low += ev["ci"][0]
            high += ev["ci"][1]
        cost = costs.get(letter, 0.0)
        rows.append(
            {
                "letter": letter,
                "gross_per_mille": total if usable else None,
                "cost_per_mille": cost,
                "net_per_mille": (total - cost) if usable else None,
                "ci": [low - cost, high - cost] if usable else None,
                "lines": lines,
            }
        )
    ranked = sorted(rows, key=lambda r: (r["net_per_mille"] is None, -(r["net_per_mille"] or 0)))
    for rank, row in enumerate(ranked, start=1):
        row["rank"] = rank if row["net_per_mille"] is not None else None
    best = ranked[0] if ranked and ranked[0]["net_per_mille"] is not None else None
    return {
        "valued_measures": valued,
        "per_mille": True,
        "variants": ranked,
        "best": best["letter"] if best else None,
        "note": (
            "Expected net value per 1,000 exposures: simulated outcome rate x the value you "
            "entered, minus the variant's cost per 1,000. The interval follows the rate's "
            "confidence interval. Overlapping intervals mean the ranking is not settled."
        ),
    }


def _ranking(
    experiment: Experiment, metrics: Mapping[str, Any], use_metric: str, profitability: dict | None
) -> dict[str, Any]:
    if experiment.objective == "profitability" and profitability and profitability["best"]:
        return {
            "by": "net_per_mille",
            "label": "Expected net value per 1,000",
            "order": [r["letter"] for r in profitability["variants"] if r["rank"] is not None],
        }
    comparison = metrics[use_metric]["comparison"]
    order = (
        [v["letter"] for v in comparison["variants"] if v["rank"] is not None] if comparison else []
    )
    return {"by": use_metric, "label": metrics[use_metric]["label"], "order": order}


def _cost_benefit(
    conn: sqlite3.Connection,
    experiment: Experiment,
    config: Config | None,
    assumptions: Mapping[str, Any] | None,
) -> dict[str, Any]:
    assume = dict(TRADITIONAL_DEFAULTS)
    for key, value in (assumptions or {}).items():
        if key in assume and isinstance(value, int | float) and value >= 0:
            assume[key] = value
    execution = experiment.execution or {}
    calls = int(execution.get("calls_planned") or 0)
    juno_lines: list[dict[str, Any]] = []
    juno_usd: float | None = None
    if config is not None and calls:
        kind = "vision" if execution.get("vision") else "respondent"
        run_cost = estimate_cost({kind: calls}, config)
        juno_lines.append(
            {"item": "Running the experiment", "calls": calls, "usd": run_cost["usd"]}
        )
        juno_usd = run_cost["usd"]
        audience = experiment.audience or {}
        sample = (
            SampleStore(conn).get(audience.get("sample_id") or "")
            if audience.get("source", "sample") == "sample"
            else None
        )
        if sample is not None:
            sample_cost = estimate_sample(sample.size, sample.calibration, config)
            juno_lines.append(
                {
                    "item": "Building the audience sample",
                    "calls": sample_cost["calls"],
                    "usd": sample_cost["usd"],
                }
            )
            if juno_usd is not None and sample_cost["usd"] is not None:
                juno_usd += sample_cost["usd"]
    variants = len((experiment.design or {}).get("variants") or [])
    design_kind = (experiment.design or {}).get("kind", "paired")
    per_variant = int(assume["respondents_per_variant"])
    traditional_respondents = per_variant * (variants if design_kind == "independent" else 1)
    panel_only = traditional_respondents * float(assume["cost_per_complete_usd"])
    return {
        "juno": {
            "usd": None if juno_usd is None else round(juno_usd, 2),
            "lines": juno_lines,
            "respondents": int(execution.get("respondents") or 0),
            "time": "minutes to a few hours, depending on sample size",
            "prices_as_of": PRICES_AS_OF,
        },
        "traditional": {
            "respondents": traditional_respondents,
            "panel_only_usd": round(panel_only, 2),
            "full_service_low_usd": float(assume["full_service_low_usd"]),
            "full_service_high_usd": float(assume["full_service_high_usd"]),
            "fielding_days": assume["fielding_days"],
            "assumptions": assume,
            "sources": TRADITIONAL_SOURCES,
        },
        "note": (
            "Juno's figure is an estimate at list prices; the traditional figures are "
            "benchmarks you can edit. The comparison is about cost and speed only: a "
            "synthetic panel does not replace real respondents for a decision that matters."
        ),
    }


# ------------------------------------------------------------------ report


def _fmt(value: float | None, digits: int = 2) -> str:
    return "n/a" if value is None else f"{value:.{digits}f}"


def _pct(value: float | None) -> str:
    return "n/a" if value is None else f"{100 * value:.0f}%"


def _cell(text: Any) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def render_experiment_report(analysis: Mapping[str, Any]) -> str:
    """Render the analysis as markdown, entirely in code."""
    plan = analysis["plan"]
    primary = analysis["metrics"][analysis["primary"]]
    comparison = primary["comparison"]
    binary = primary["type"] == "binary"
    design_text = (
        "every respondent judged every variant"
        if plan["design"] == "paired"
        else "each respondent judged one variant"
    )
    lines = [
        f"# {analysis['name']}",
        "",
        f"Objective: {OBJECTIVES[analysis['objective']]['label']}. Design: "
        f"{design_text}. "
        f"{analysis['respondents_in_view']} synthetic respondents"
        + (
            f" of {analysis['respondents_total']}"
            if analysis["respondents_in_view"] != analysis["respondents_total"]
            else ""
        )
        + ".",
        "",
    ]
    if analysis["exploratory"]:
        lines += [
            "**Exploratory view.** This is not the registered analysis: "
            + "; ".join(analysis["exploratory_reasons"])
            + ".",
            "",
        ]
    statements = plan.get("statements") or {}
    lines += [
        "## Hypotheses",
        "",
        f"- Null: {statements.get('null', 'not stated')}",
        f"- Alternative: {statements.get('alternative', 'not stated')}",
        f"- Primary metric: {primary['label']}. Alpha {analysis['view']['alpha']:g}."
        + (
            f" Practical threshold {analysis['view']['threshold']:g} {primary.get('unit') or ''}."
            if analysis["view"]["threshold"] is not None
            else " No practical threshold set."
        ),
        "",
        "## Results",
        "",
    ]
    if comparison:
        header = "| Rank | Variant | " + ("Rate" if binary else "Mean") + " | 95% CI | n |"
        lines += [header, "|---|---|---|---|---|"]
        for row in comparison["variants"]:
            name = analysis["variants"].get(row["letter"], {}).get("name") or row["letter"]
            estimate = _pct(row["estimate"]) if binary else _fmt(row["estimate"])
            ci = row.get("ci")
            ci_text = (
                "n/a"
                if not ci
                else (
                    f"{_pct(ci[0])} to {_pct(ci[1])}"
                    if binary
                    else f"{_fmt(ci[0])} to {_fmt(ci[1])}"
                )
            )
            lines.append(
                f"| {row['rank'] or '-'} | {row['letter']}: {_cell(name)} | {estimate} | "
                f"{ci_text} | {row['n']} |"
            )
        lines += ["", f"**Decision:** {analysis['decision']['reason']}", ""]
        lines += [
            "## Statistical test",
            "",
            analysis["hypothesis_result"]["statement"],
            "",
            comparison["selection"]["rationale"],
            "",
            "| Comparison | Difference | 95% CI | p (adjusted) | Effect size | Verdict |",
            "|---|---|---|---|---|---|",
        ]
        for pair in comparison["pairwise"]:
            effect = pair.get("effect_size") or {}
            ci = pair.get("ci")
            ci_text = "n/a" if not ci else f"{_fmt(ci[0])} to {_fmt(ci[1])}"
            lines.append(
                f"| {pair['a']} vs {pair['b']} | {_fmt(pair['estimate'])} | {ci_text} | "
                f"{_fmt(pair['adjusted_p'], 3)} | {effect.get('name', '')} "
                f"{_fmt(effect.get('value'))} | "
                f"{pair['classification']['verdict']} |"
            )
        lines.append("")
    else:
        lines += ["No usable responses for this metric.", ""]

    profitability = analysis.get("profitability")
    if profitability:
        lines += [
            "## Profitability",
            "",
            "| Rank | Variant | Gross per 1,000 | Cost per 1,000 | Net per 1,000 | 95% CI |",
            "|---|---|---|---|---|---|",
        ]
        for row in profitability["variants"]:
            ci = row.get("ci")
            ci_text = "n/a" if not ci else f"{_fmt(ci[0])} to {_fmt(ci[1])}"
            lines.append(
                f"| {row['rank'] or '-'} | {row['letter']} | {_fmt(row['gross_per_mille'])} | "
                f"{_fmt(row['cost_per_mille'])} | {_fmt(row['net_per_mille'])} | {ci_text} |"
            )
        lines += ["", profitability["note"], ""]

    cb = analysis["cost_benefit"]
    per_complete = cb["traditional"]["assumptions"]["cost_per_complete_usd"]
    lines += [
        "## Cost and time compared with traditional research",
        "",
        f"- Juno: about ${_fmt(cb['juno']['usd'])} at list prices as of "
        f"{cb['juno']['prices_as_of']}, "
        f"{cb['juno']['respondents']} synthetic respondents, {cb['juno']['time']}.",
        f"- Panel survey: about ${cb['traditional']['panel_only_usd']:,.0f} for "
        f"{cb['traditional']['respondents']} real respondents at ${per_complete:g} each, "
        f"plus roughly {cb['traditional']['fielding_days']} fielding days.",
        f"- Full-service concept test: ${cb['traditional']['full_service_low_usd']:,.0f} to "
        f"${cb['traditional']['full_service_high_usd']:,.0f}.",
        "",
        cb["note"],
        "",
        "## Simulated, not validated",
        "",
        analysis["simulation_note"],
        "",
        analysis["validation"]["note"],
        "",
    ]
    if analysis.get("objective_caveat"):
        lines += [analysis["objective_caveat"], ""]
    if (analysis.get("execution") or {}).get("vision_note"):
        lines += [analysis["execution"]["vision_note"], ""]
    return "\n".join(lines)


def finalize(
    conn: sqlite3.Connection, experiment: Experiment, *, config: Config | None = None
) -> Experiment:
    """Store the registered analysis and report on a completed experiment."""
    analysis = analyse(conn, experiment, config=config)
    experiment.result = analysis
    experiment.markdown = render_experiment_report(analysis)
    ExperimentStore(conn).save(experiment)
    return experiment
