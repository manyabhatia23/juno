"""The research objectives Vera's experiments can be run for, and what each measures.

An objective (clicks, views, impressions, interactions, conversions or
profitability) decides which questions every synthetic respondent is asked and
which measure is the primary metric the hypothesis is tested on. Every
objective also records an overall 1 to 5 rating and a one-line reason, so the
dashboard always has a distribution to show and a voice to quote.

The analyst can add custom KPIs: any measurable yes/no or scaled question with
a monetary value per outcome. They are asked alongside the built-in measures
and can be chosen as the primary metric.

This module also validates an experiment configuration in code before any
model call is made, and states the null and alternative hypotheses in plain
words from the chosen metric and direction, so the plan is registered before
the data exists.
"""

from __future__ import annotations

import re
from typing import Any

from agora.pipeline.stats import ALTERNATIVES, DEFAULT_ALPHA, DEFAULT_POWER, DESIGNS
from agora.types import Experiment, new_id

MIN_RESPONDENTS = 30
DEFAULT_RESPONDENTS = 30
SAMPLE_PRESETS = (30, 50)
MIN_VARIANTS = 2
MAX_VARIANTS = 5
MAX_REPEATS = 5
CALIBRATION_MODES = ("none", "light", "full")
AUDIENCE_SOURCES = ("sample", "active", "ids")
EXPERIMENT_STATUSES = ("draft", "running", "complete", "failed")
FROZEN_STATUSES = ("running", "complete", "failed")

# Every measure a respondent can be asked for. ``type`` is the metric type the
# statistics engine needs; ``scale`` bounds a continuous answer.
MEASURES: dict[str, dict[str, Any]] = {
    "rating": {
        "label": "Overall appeal",
        "type": "continuous",
        "scale": [1, 5],
        "question": "How much does this appeal to you, from 1 (puts me off) to 5 "
        "(I would act on it)?",
        "unit": "points",
    },
    "click": {
        "label": "Would click",
        "type": "binary",
        "scale": None,
        "question": "If this appeared in your feed, would you click or tap on it?",
        "unit": "clicks",
    },
    "attention": {
        "label": "Stops the scroll",
        "type": "continuous",
        "scale": [1, 5],
        "question": "How likely is this to make you stop scrolling and notice it, "
        "from 1 (I would scroll past) to 5 (it would stop me)?",
        "unit": "points",
    },
    "recall": {
        "label": "Would remember",
        "type": "binary",
        "scale": None,
        "question": "Would you remember this brand tomorrow after seeing it once?",
        "unit": "recalls",
    },
    "would_view": {
        "label": "Would watch or view",
        "type": "binary",
        "scale": None,
        "question": "Would you watch or view this rather than skip it?",
        "unit": "views",
    },
    "view_seconds": {
        "label": "Seconds of attention",
        "type": "continuous",
        "scale": [0, 60],
        "question": "Roughly how many seconds would you give it before moving on, from 0 to 60?",
        "unit": "seconds",
    },
    "like": {
        "label": "Would like",
        "type": "binary",
        "scale": None,
        "question": "Would you like or react to this?",
        "unit": "likes",
    },
    "comment": {
        "label": "Would comment",
        "type": "binary",
        "scale": None,
        "question": "Would you leave a comment on it?",
        "unit": "comments",
    },
    "save": {
        "label": "Would save",
        "type": "binary",
        "scale": None,
        "question": "Would you save or bookmark it?",
        "unit": "saves",
    },
    "share": {
        "label": "Would share",
        "type": "binary",
        "scale": None,
        "question": "Would you share or send it to someone?",
        "unit": "shares",
    },
    "interaction": {
        "label": "Any interaction",
        "type": "binary",
        "scale": None,
        "question": None,  # derived in code: any of like, comment, save, share
        "unit": "interactions",
    },
    "purchase_intent": {
        "label": "Purchase intention",
        "type": "continuous",
        "scale": [1, 5],
        "question": "How likely are you to buy after seeing this, from 1 (definitely "
        "not) to 5 (definitely would)?",
        "unit": "points",
    },
    "would_buy": {
        "label": "Would buy",
        "type": "binary",
        "scale": None,
        "question": "Would you actually buy it in the next month because of this?",
        "unit": "purchases",
    },
}

# Measures every objective asks for, whatever the primary metric.
COMMON_MEASURES = ("rating",)

OBJECTIVES: dict[str, dict[str, Any]] = {
    "clicks": {
        "label": "Clicks",
        "description": "Which variant gets more people to click or tap.",
        "primary": "click",
        "measures": ["click", "attention"],
        "caveat": None,
    },
    "views": {
        "label": "Views",
        "description": "Which variant gets watched or viewed rather than skipped.",
        "primary": "would_view",
        "measures": ["would_view", "view_seconds"],
        "caveat": None,
    },
    "impressions": {
        "label": "Impressions",
        "description": "Which variant is noticed and remembered.",
        "primary": "attention",
        "measures": ["attention", "recall"],
        "caveat": (
            "Impressions are a delivery count set by the platform, not by the creative. "
            "A simulation can only judge whether a creative would be noticed and "
            "remembered once delivered, so attention and recall stand in for impressions."
        ),
    },
    "interactions": {
        "label": "Interactions",
        "description": "Which variant earns likes, comments, saves and shares.",
        "primary": "interaction",
        "measures": ["like", "comment", "save", "share", "interaction"],
        "caveat": None,
    },
    "conversions": {
        "label": "Conversions",
        "description": "Which variant turns more people into buyers.",
        "primary": "would_buy",
        "measures": ["purchase_intent", "would_buy"],
        "caveat": None,
    },
    "profitability": {
        "label": "Profitability",
        "description": (
            "Which variant earns the most once each outcome is given a monetary value "
            "and each variant a cost."
        ),
        "primary": "would_buy",
        "measures": ["purchase_intent", "would_buy", "click"],
        "caveat": (
            "Profit figures multiply simulated rates by the values you entered. They "
            "show which variant would earn more if the simulation held, not what it "
            "will earn."
        ),
    },
}

_KEY_RE = re.compile(r"^[a-z][a-z0-9_]{1,39}$")


def objective_measures(objective: str, kpis: list[dict[str, Any]] | None = None) -> list[str]:
    """Every measure asked for under ``objective``: common, built-in, then custom KPIs."""
    spec = OBJECTIVES[objective]
    keys = [*COMMON_MEASURES, *spec["measures"]]
    for kpi in kpis or []:
        key = str(kpi.get("key", ""))
        if key and key not in keys:
            keys.append(key)
    return keys


def measure_spec(key: str, kpis: list[dict[str, Any]] | None = None) -> dict[str, Any] | None:
    """The definition of a built-in measure or a custom KPI, or ``None``."""
    if key in MEASURES:
        return {"key": key, **MEASURES[key]}
    for kpi in kpis or []:
        if kpi.get("key") == key:
            return {
                "key": key,
                "label": str(kpi.get("label") or key),
                "type": kpi.get("type", "binary"),
                "scale": kpi.get("scale"),
                "question": kpi.get("question"),
                "unit": str(kpi.get("unit") or "outcomes"),
                "custom": True,
            }
    return None


def state_hypotheses(
    metric_label: str, variants: list[str], direction: str, control: str | None = None
) -> dict[str, str]:
    """Write the null and alternative hypotheses in plain words.

    Parameters
    ----------
    metric_label : str
        The primary metric as the dashboard names it ("Would click").
    variants : list of str
        Variant letters, in order.
    direction : str
        ``"two-sided"`` (any difference), ``"greater"`` (the later variants
        beat the control) or ``"less"``.
    control : str or None, optional
        The reference variant; defaults to the first.
    """
    control = control or variants[0]
    others = [v for v in variants if v != control]
    named = (
        " and ".join(others) if len(others) <= 2 else ", ".join(others[:-1]) + f" and {others[-1]}"
    )
    metric = metric_label.lower()
    null = f"There is no difference in {metric} between {control} and {named}."
    if direction == "two-sided":
        alternative = f"At least one of {named} differs from {control} in {metric}."
    elif direction == "greater":
        alternative = (
            f"{named} score{'s' if len(others) == 1 else ''} higher than {control} in {metric}."
        )
    else:
        alternative = (
            f"{named} score{'s' if len(others) == 1 else ''} lower than {control} in {metric}."
        )
    return {"null": null, "alternative": alternative}


def validate_experiment(experiment: Experiment) -> list[str]:
    """Return every problem with an experiment's configuration, in plain words.

    An empty list means the experiment can be registered. Nothing here calls
    the model.
    """
    problems: list[str] = []
    if not experiment.name.strip():
        problems.append("Give the experiment a name.")
    if experiment.objective not in OBJECTIVES:
        problems.append(f"Choose an objective from: {', '.join(OBJECTIVES)}.")
        return problems

    hyp = experiment.hypothesis or {}
    kpis = hyp.get("kpis") or []
    if not isinstance(kpis, list):
        problems.append("Custom KPIs must be a list.")
        kpis = []
    seen_keys: set[str] = set()
    for kpi in kpis:
        key = str(kpi.get("key", "")) if isinstance(kpi, dict) else ""
        if not _KEY_RE.match(key):
            problems.append(f"KPI key {key!r} must be lowercase letters, digits and underscores.")
        elif key in MEASURES:
            problems.append(f"KPI key {key!r} clashes with a built-in measure.")
        elif key in seen_keys:
            problems.append(f"KPI key {key!r} is used twice.")
        seen_keys.add(key)
        if isinstance(kpi, dict):
            if kpi.get("type") not in ("binary", "continuous"):
                problems.append(f"KPI {key!r} needs a type of binary or continuous.")
            if not str(kpi.get("question", "")).strip():
                problems.append(f"KPI {key!r} needs the question respondents are asked.")
            if kpi.get("type") == "continuous":
                scale = kpi.get("scale")
                if not (
                    isinstance(scale, list)
                    and len(scale) == 2
                    and all(isinstance(v, int | float) for v in scale)
                    and scale[0] < scale[1]
                ):
                    problems.append(f"KPI {key!r} needs a scale like [1, 5].")
            value = kpi.get("value_per_outcome")
            if value is not None and (not isinstance(value, int | float) or value < 0):
                problems.append(f"KPI {key!r} value per outcome must be zero or more.")

    measures = objective_measures(experiment.objective, kpis)
    primary = hyp.get("primary_metric") or OBJECTIVES[experiment.objective]["primary"]
    if primary not in measures:
        problems.append(f"Primary metric {primary!r} is not measured under this objective.")
    alpha = hyp.get("alpha", DEFAULT_ALPHA)
    if not isinstance(alpha, int | float) or not 0 < alpha < 1:
        problems.append("Alpha must be between 0 and 1 (0.05 is usual).")
    power = hyp.get("power", DEFAULT_POWER)
    if not isinstance(power, int | float) or not 0 < power < 1:
        problems.append("Power must be between 0 and 1 (0.8 is usual).")
    threshold = hyp.get("threshold")
    if threshold is not None and (not isinstance(threshold, int | float) or threshold < 0):
        problems.append("The practical threshold must be zero or more.")
    direction = hyp.get("direction", "two-sided")
    if direction not in ALTERNATIVES:
        problems.append(f"Direction must be one of {', '.join(ALTERNATIVES)}.")
    values = hyp.get("values") or {}
    if not isinstance(values, dict):
        problems.append("Monetary values must map a measure to a value per outcome.")
        values = {}
    for key, value in values.items():
        if key not in measures:
            problems.append(f"A value is set for {key!r}, which is not measured.")
        elif not isinstance(value, int | float) or value < 0:
            problems.append(f"The value per outcome for {key!r} must be zero or more.")
    if experiment.objective == "profitability" and not any(
        isinstance(values.get(k), int | float) and values.get(k) > 0
        for k in measures
        if (measure_spec(k, kpis) or {}).get("type") == "binary"
    ):
        problems.append(
            "Profitability needs a monetary value for at least one yes/no outcome, "
            "such as a purchase or a click."
        )

    design = experiment.design or {}
    kind = design.get("kind", "paired")
    if kind not in DESIGNS:
        problems.append("Design must be paired (everyone sees every variant) or independent.")
    variants = design.get("variants") or []
    if not isinstance(variants, list) or not MIN_VARIANTS <= len(variants) <= MAX_VARIANTS:
        problems.append(f"Give between {MIN_VARIANTS} and {MAX_VARIANTS} variants.")
        variants = variants if isinstance(variants, list) else []
    names: set[str] = set()
    for index, variant in enumerate(variants):
        letter = chr(ord("A") + index)
        if not isinstance(variant, dict):
            problems.append(f"Variant {letter} is malformed.")
            continue
        name = str(variant.get("name", "")).strip()
        if not name:
            problems.append(f"Variant {letter} needs a name.")
        elif name.lower() in names:
            problems.append(f"Two variants are called {name!r}.")
        names.add(name.lower())
        text = str(variant.get("text", "")).strip()
        image = variant.get("image")
        description = str(variant.get("image_description", "")).strip()
        if not text and not image:
            problems.append(f"Variant {letter} needs copy, an image, or both.")
        if image and not description:
            problems.append(
                f"Variant {letter} has an image; add a one-line description so respondents "
                "without vision still know what it shows."
            )
        cost = variant.get("cost_per_mille")
        if cost is not None and (not isinstance(cost, int | float) or cost < 0):
            problems.append(f"Variant {letter} cost per 1,000 must be zero or more.")
    repeats = design.get("repeats", 1)
    if not isinstance(repeats, int) or not 1 <= repeats <= MAX_REPEATS:
        problems.append(f"Repeats per respondent must be between 1 and {MAX_REPEATS}.")
    seed = design.get("seed", 0)
    if not isinstance(seed, int):
        problems.append("The randomisation seed must be a whole number.")

    audience = experiment.audience or {}
    source = audience.get("source", "sample")
    if source not in AUDIENCE_SOURCES:
        problems.append(f"Audience source must be one of {', '.join(AUDIENCE_SOURCES)}.")
    size = audience.get("size", DEFAULT_RESPONDENTS)
    if not isinstance(size, int) or size < MIN_RESPONDENTS:
        problems.append(f"Use at least {MIN_RESPONDENTS} respondents.")
    if source == "ids" and len(audience.get("persona_ids") or []) < MIN_RESPONDENTS:
        problems.append(f"Pick at least {MIN_RESPONDENTS} respondents.")
    calibration = audience.get("calibration", "none")
    if calibration not in CALIBRATION_MODES:
        problems.append(f"Calibration must be one of {', '.join(CALIBRATION_MODES)}.")
    segments = audience.get("segments") or []
    if segments:
        total = 0.0
        for segment in segments:
            share = segment.get("share") if isinstance(segment, dict) else None
            if not isinstance(share, int | float) or share < 0:
                problems.append("Each segment needs a share of the sample, zero or more.")
                break
            total += share
        else:
            if total <= 0:
                problems.append("Segment shares must add up to more than zero.")
    return problems


def build_experiment(
    *,
    name: str,
    objective: str,
    hypothesis: dict[str, Any] | None = None,
    design: dict[str, Any] | None = None,
    audience: dict[str, Any] | None = None,
    experiment_id: str | None = None,
) -> Experiment:
    """Assemble an experiment with defaults filled in and letters assigned to variants.

    Does not validate; call :func:`validate_experiment` on the result. Written
    so a half-filled wizard step can be saved as a draft and completed later.
    """
    spec = OBJECTIVES.get(objective, {})
    hyp = dict(hypothesis or {})
    hyp.setdefault("primary_metric", spec.get("primary"))
    hyp.setdefault("alpha", DEFAULT_ALPHA)
    hyp.setdefault("power", DEFAULT_POWER)
    hyp.setdefault("direction", "two-sided")
    hyp.setdefault("threshold", None)
    hyp.setdefault("kpis", [])
    hyp.setdefault("values", {})
    des = dict(design or {})
    des.setdefault("kind", "paired")
    des.setdefault("repeats", 1)
    des.setdefault("seed", 0)
    des.setdefault("randomise_order", True)
    variants = []
    for index, variant in enumerate(des.get("variants") or []):
        row = dict(variant) if isinstance(variant, dict) else {"text": str(variant)}
        row["letter"] = chr(ord("A") + index)
        row.setdefault("name", f"Version {row['letter']}")
        row.setdefault("text", "")
        row.setdefault("image", None)
        row.setdefault("image_description", "")
        row.setdefault("cost_per_mille", None)
        variants.append(row)
    des["variants"] = variants
    aud = dict(audience or {})
    aud.setdefault("source", "sample")
    aud.setdefault("size", DEFAULT_RESPONDENTS)
    aud.setdefault("calibration", "none")
    aud.setdefault("segments", [])
    aud.setdefault("persona_ids", [])
    aud.setdefault("sample_id", None)
    aud.setdefault("angle", None)
    experiment = Experiment(
        id=experiment_id or new_id("exp"),
        name=name.strip(),
        objective=objective,
        hypothesis=hyp,
        design=des,
        audience=aud,
    )
    primary = measure_spec(hyp["primary_metric"] or "", hyp["kpis"])
    if primary and variants and len(variants) >= 2:
        letters = [v["letter"] for v in variants]
        experiment.hypothesis["statements"] = state_hypotheses(
            primary["label"], letters, hyp["direction"], letters[0]
        )
    return experiment
