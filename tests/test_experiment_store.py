"""Tests for the experiment, response and sample stores: freezing, matrices, round trips."""

from __future__ import annotations

import sqlite3

import pytest

from agora.pipeline.objectives import build_experiment
from agora.store.experiments import ExperimentStore, ResponseStore, response_rows
from agora.store.samples import SampleStore


def _experiment(name: str = "Hook test"):
    return build_experiment(
        name=name,
        objective="clicks",
        design={"variants": [{"name": "Plain", "text": "a"}, {"name": "Bold", "text": "b"}]},
    )


def test_experiment_round_trip_and_listing(conn: sqlite3.Connection) -> None:
    store = ExperimentStore(conn)
    first = store.create(_experiment("First"))
    second = store.create(_experiment("Second"))
    fetched = store.get(first.id)
    assert fetched is not None
    assert fetched.name == "First"
    assert fetched.design["variants"][1]["letter"] == "B"
    assert fetched.hypothesis["statements"]["null"]
    assert [e.id for e in store.list()] == [second.id, first.id]
    assert store.get("exp_missing") is None
    assert store.list(status="complete") == []


def test_draft_edits_are_allowed_but_frozen_after_running(conn: sqlite3.Connection) -> None:
    store = ExperimentStore(conn)
    experiment = store.create(_experiment())
    experiment.hypothesis["alpha"] = 0.01
    experiment.name = "Renamed"
    store.save(experiment)
    assert store.get(experiment.id).hypothesis["alpha"] == 0.01

    experiment.status = "running"
    store.save(experiment)
    experiment.hypothesis["alpha"] = 0.1
    with pytest.raises(ValueError, match="hypothesis cannot change"):
        store.save(experiment)
    stored = store.get(experiment.id)
    assert stored.hypothesis["alpha"] == 0.01

    # What happened is still editable: name, status, execution, result, report.
    stored.name = "Done"
    stored.status = "complete"
    stored.execution = {"calls": 60}
    stored.result = {"decision": {"winner": "A"}}
    stored.markdown = "# Report"
    store.save(stored)
    again = store.get(experiment.id)
    assert again.status == "complete"
    assert again.result["decision"]["winner"] == "A"
    assert again.execution["calls"] == 60


def test_save_unknown_experiment_raises(conn: sqlite3.Connection) -> None:
    with pytest.raises(KeyError):
        ExperimentStore(conn).save(_experiment())


def test_responses_round_trip_and_matrix_collapses_repeats(conn: sqlite3.Connection) -> None:
    experiments = ExperimentStore(conn)
    experiment = experiments.create(_experiment())
    responses = ResponseStore(conn)
    rows = [
        response_rows(
            experiment.id,
            "p1",
            "A",
            session=0,
            repeat=0,
            measures={"rating": 4, "click": 1},
            reason="nice",
        ),
        response_rows(
            experiment.id, "p1", "A", session=0, repeat=1, measures={"rating": 5, "click": 0}
        ),
        response_rows(
            experiment.id, "p1", "B", session=1, repeat=0, measures={"rating": 2, "click": 0}
        ),
        response_rows(
            experiment.id, "p2", "A", session=0, repeat=0, measures={"rating": 3, "click": 1}
        ),
        response_rows(experiment.id, "p2", "B", session=1, repeat=0, measures={}, error="no json"),
        response_rows(
            experiment.id,
            "p3",
            "B",
            session=0,
            repeat=0,
            measures={"rating": "high", "click": True},
        ),
    ]
    assert responses.add(rows) == 6
    stored = responses.list(experiment.id)
    assert len(stored) == 6
    assert stored[0].reason == "nice"
    assert stored[4].error == "no json"

    ratings = responses.matrix(experiment.id, "rating", metric_type="continuous")
    assert ratings == {"A": {"p1": 4.5, "p2": 3.0}, "B": {"p1": 2.0}}
    clicks = responses.matrix(experiment.id, "click", metric_type="binary")
    assert clicks == {"A": {"p1": 1.0, "p2": 1.0}, "B": {"p1": 0.0}}  # 0.5 rounds to yes

    only_p2 = responses.matrix(
        experiment.id, "rating", metric_type="continuous", persona_ids=["p2"]
    )
    assert only_p2 == {"A": {"p2": 3.0}}
    only_b = responses.matrix(experiment.id, "rating", metric_type="continuous", variants=["B"])
    assert only_b == {"B": {"p1": 2.0}}
    reused = responses.matrix(
        experiment.id, "rating", metric_type="continuous", responses=stored[:1]
    )
    assert reused == {"A": {"p1": 4.0}}


def test_deleting_an_experiment_removes_its_responses(conn: sqlite3.Connection) -> None:
    experiments = ExperimentStore(conn)
    experiment = experiments.create(_experiment())
    other = experiments.create(_experiment("Other"))
    responses = ResponseStore(conn)
    responses.add(
        [response_rows(experiment.id, "p1", "A", session=0, repeat=0, measures={"rating": 4})]
    )
    responses.add([response_rows(other.id, "p1", "A", session=0, repeat=0, measures={"rating": 1})])
    assert experiments.delete(experiment.id) is True
    assert experiments.get(experiment.id) is None
    assert responses.list(experiment.id) == []
    assert len(responses.list(other.id)) == 1
    assert experiments.delete(experiment.id) is False


def test_sample_round_trip_and_status_rules(conn: sqlite3.Connection) -> None:
    store = SampleStore(conn)
    sample = store.create(
        "Gen Z shoppers", 30, segments=[{"name": "Students", "share": 1}], angle="students"
    )
    assert sample.status == "building"
    assert sample.persona_ids == []
    sample.persona_ids = [f"per_{i}" for i in range(30)]
    sample.status = "ready"
    store.save(sample)
    fetched = store.get(sample.id)
    assert fetched.status == "ready"
    assert len(fetched.persona_ids) == 30
    assert fetched.segments[0]["name"] == "Students"
    assert fetched.angle == "students"
    assert store.list(status="ready") == [fetched]
    assert store.list(status="building") == []
    sample.status = "weird"
    with pytest.raises(ValueError):
        store.save(sample)
    missing = store.create("Gone", 30)
    missing.id = "smp_missing"
    with pytest.raises(KeyError):
        store.save(missing)
