"""Tests for the objective catalogue, hypothesis wording and experiment validation."""

from __future__ import annotations

from agora.pipeline import objectives
from agora.pipeline.objectives import build_experiment, validate_experiment


def _variants(n: int = 2) -> list[dict]:
    return [{"name": f"Option {i}", "text": f"Copy {i}"} for i in range(n)]


def test_every_objective_measures_known_keys_with_a_primary() -> None:
    for name, spec in objectives.OBJECTIVES.items():
        keys = objectives.objective_measures(name)
        assert keys[0] == "rating"
        assert spec["primary"] in keys
        for key in keys:
            assert key in objectives.MEASURES, (name, key)
            assert objectives.MEASURES[key]["type"] in ("binary", "continuous")


def test_measure_spec_covers_custom_kpis() -> None:
    kpis = [{"key": "signup", "label": "Would sign up", "type": "binary", "question": "q"}]
    assert objectives.measure_spec("click")["label"] == "Would click"
    custom = objectives.measure_spec("signup", kpis)
    assert custom["custom"] is True
    assert custom["label"] == "Would sign up"
    assert objectives.measure_spec("nothing") is None
    assert objectives.objective_measures("clicks", kpis)[-1] == "signup"


def test_hypotheses_are_stated_in_plain_words() -> None:
    two = objectives.state_hypotheses("Would click", ["A", "B"], "two-sided")
    assert two["null"] == "There is no difference in would click between A and B."
    assert two["alternative"] == "At least one of B differs from A in would click."
    one = objectives.state_hypotheses("Would click", ["A", "B", "C"], "greater")
    assert one["alternative"] == "B and C score higher than A in would click."
    four = objectives.state_hypotheses("Appeal", ["A", "B", "C", "D"], "less", control="B")
    assert "A, C and D score lower than B" in four["alternative"]


def test_build_experiment_fills_defaults_and_letters() -> None:
    experiment = build_experiment(
        name="  Launch hook  ",
        objective="clicks",
        design={"variants": ["Plain text", {"name": "Bold", "text": "Bold copy"}]},
    )
    assert experiment.id.startswith("exp_")
    assert experiment.name == "Launch hook"
    assert experiment.status == "draft"
    assert experiment.hypothesis["primary_metric"] == "click"
    assert experiment.hypothesis["alpha"] == 0.05
    assert experiment.hypothesis["statements"]["null"].startswith("There is no difference")
    letters = [v["letter"] for v in experiment.design["variants"]]
    assert letters == ["A", "B"]
    assert experiment.design["variants"][0]["name"] == "Version A"
    assert experiment.design["variants"][1]["text"] == "Bold copy"
    assert experiment.audience["size"] == objectives.DEFAULT_RESPONDENTS
    assert experiment.audience["calibration"] == "none"
    assert validate_experiment(experiment) == []


def test_validate_reports_every_problem_at_once() -> None:
    experiment = build_experiment(
        name="",
        objective="clicks",
        hypothesis={"alpha": 1.5, "direction": "sideways", "primary_metric": "would_buy"},
        design={"kind": "crossover", "variants": [{"name": "Only"}], "repeats": 9, "seed": "x"},
        audience={"source": "ids", "size": 10, "calibration": "deep"},
    )
    problems = validate_experiment(experiment)
    text = " ".join(problems)
    assert "name" in text
    assert "Alpha" in text
    assert "Direction" in text
    assert "Primary metric" in text
    assert "paired" in text
    assert "between 2 and 5 variants" in text
    assert "Repeats" in text
    assert "seed" in text
    assert "at least 30 respondents" in text
    assert "Pick at least 30" in text
    assert "Calibration" in text


def test_validate_variant_rules() -> None:
    experiment = build_experiment(
        name="Creative test",
        objective="views",
        design={
            "variants": [
                {"name": "Same", "text": "x"},
                {"name": "same", "image": "a.png"},
                {"name": "Empty"},
            ]
        },
    )
    problems = validate_experiment(experiment)
    assert any("called 'same'" in p for p in problems)
    assert any("Variant B has an image" in p for p in problems)
    assert any("Variant C needs copy" in p for p in problems)


def test_validate_custom_kpis_and_values() -> None:
    experiment = build_experiment(
        name="KPI test",
        objective="conversions",
        hypothesis={
            "kpis": [
                {"key": "Bad Key", "type": "binary", "question": "q"},
                {"key": "click", "type": "binary", "question": "q"},
                {"key": "signup", "type": "continuous", "question": "", "scale": [5, 1]},
                {"key": "signup", "type": "binary", "question": "q", "value_per_outcome": -1},
            ],
            "values": {"would_buy": -5, "unknown": 2},
        },
        design={"variants": _variants()},
    )
    problems = validate_experiment(experiment)
    text = " ".join(problems)
    assert "'Bad Key' must be lowercase" in text
    assert "clashes with a built-in" in text
    assert "needs the question" in text
    assert "needs a scale" in text
    assert "used twice" in text
    assert "value per outcome must be zero" in text
    assert "'would_buy' must be zero or more" in text
    assert "'unknown', which is not measured" in text


def test_profitability_needs_a_monetary_value() -> None:
    bare = build_experiment(
        name="Profit", objective="profitability", design={"variants": _variants()}
    )
    assert any("monetary value" in p for p in validate_experiment(bare))
    priced = build_experiment(
        name="Profit",
        objective="profitability",
        hypothesis={"values": {"would_buy": 40.0}},
        design={"variants": [{**v, "cost_per_mille": 12.0} for v in _variants()]},
    )
    assert validate_experiment(priced) == []


def test_validate_segment_shares() -> None:
    zero = build_experiment(
        name="Seg",
        objective="clicks",
        design={"variants": _variants()},
        audience={"segments": [{"name": "Students", "share": 0}, {"name": "Parents", "share": 0}]},
    )
    assert any("more than zero" in p for p in validate_experiment(zero))
    bad = build_experiment(
        name="Seg",
        objective="clicks",
        design={"variants": _variants()},
        audience={"segments": [{"name": "Students", "share": "lots"}]},
    )
    assert any("share of the sample" in p for p in validate_experiment(bad))


def test_unknown_objective_stops_early() -> None:
    experiment = build_experiment(name="x", objective="virality", design={"variants": _variants()})
    problems = validate_experiment(experiment)
    assert len(problems) == 1
    assert problems[0].startswith("Choose an objective")
