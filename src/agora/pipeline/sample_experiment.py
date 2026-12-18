"""A worked example of a finished experiment, served without touching the project.

Vera's dashboard is easiest to understand with a real result on it, and a new
project has none until an experiment has been run and paid for. This module
serves a finished experiment from a fixture shipped with Juno: the plan, the
thirty frozen respondents and every stored answer from a run on Rhode, the
skincare brand. The analysis and the report are computed by the same code as
any other experiment, so the page shows exactly what a run of your own would
show, and every filter works, because the rows sit in a private in-memory
database. Nothing is written to the project, nothing reaches Customers or
the deliverables, and nothing here calls the model.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from collections.abc import Mapping, Sequence
from importlib import resources
from typing import Any

from agora.config import Config
from agora.pipeline.experiment_report import analyse, finalize
from agora.store.db import connect
from agora.store.experiments import (
    ExperimentPersonaStore,
    ExperimentStore,
    ResponseStore,
    response_rows,
)
from agora.store.personas import PersonaStore
from agora.types import Experiment, Persona, utcnow

SAMPLE_ID = "sample"
SAMPLE_KEY = "rhode-gift-set-hook"

_lock = threading.Lock()
_cache: tuple[sqlite3.Connection, Experiment] | None = None


def load_fixture() -> dict[str, Any]:
    """Read the packaged fixture."""
    text = resources.files("agora.data").joinpath("sample_experiment.json").read_text("utf-8")
    return json.loads(text)


def build_sample(config: Config | None = None) -> tuple[sqlite3.Connection, Experiment]:
    """Load the fixture into a fresh in-memory database and analyse it."""
    fixture = load_fixture()
    conn = connect(":memory:")
    now = utcnow()
    personas = [
        Persona(
            id=p["id"],
            name=p["name"],
            profile=p["profile"],
            segment_id=p["segment_id"],
            version=int(p.get("version") or 1),
            calibration=p["calibration"],
            status="sample",
            created_at=now,
            role="respondent",
            origin="sample-experiment",
        )
        for p in fixture["personas"]
    ]
    people = PersonaStore(conn)
    for persona in personas:
        people.save(persona)

    plan = fixture["experiment"]
    execution = dict(plan["execution"])
    audience = dict(execution.get("audience") or {})
    audience.update(
        {"source": "ids", "sample_id": None, "kind": None, "label": "Sample experiment respondents"}
    )
    execution["audience"] = audience
    execution["started_at"] = execution.get("started_at") or now
    execution["finished_at"] = execution.get("finished_at") or now
    execution["estimate"] = None

    experiment = Experiment(
        id=SAMPLE_ID,
        name=plan["name"],
        objective=plan["objective"],
        status="complete",
        hypothesis=plan["hypothesis"],
        design=plan["design"],
        audience={
            "source": "ids",
            "persona_ids": list(audience.get("persona_ids") or []),
            "sample_id": None,
            "size": len(personas),
            "segments": [],
            "calibration": "none",
            "angle": None,
        },
        execution=execution,
        created_at=now,
        updated_at=now,
        meta={
            "sample": SAMPLE_KEY,
            "brand": fixture["brand"],
            "note": fixture["note"],
            "segment_names": fixture["segments"],
        },
    )
    ExperimentStore(conn).create(experiment)
    ExperimentPersonaStore(conn).freeze(experiment.id, personas)
    ResponseStore(conn).add(
        response_rows(
            experiment.id,
            r["persona_id"],
            r["variant"],
            session=r["session"],
            repeat=r["repeat"],
            measures=r["measures"],
            reason=r["reason"],
            raw=r["raw"],
        )
        for r in fixture["responses"]
    )
    return conn, finalize(conn, experiment, config=config)


def sample_experiment(config: Config | None = None) -> Experiment:
    """The sample experiment with its registered analysis and report, built once."""
    global _cache
    with _lock:
        if _cache is None:
            _cache = build_sample(config)
        return _cache[1]


def analyse_sample(
    config: Config | None = None,
    *,
    variants: Sequence[str] | None = None,
    segment_ids: Sequence[str] | None = None,
    persona_ids: Sequence[str] | None = None,
    metric: str | None = None,
    alpha: float | None = None,
    threshold: float | None = None,
    assumptions: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Re-analyse the sample with filters, exactly as for a stored experiment."""
    sample_experiment(config)
    assert _cache is not None
    conn, experiment = _cache
    with _lock:
        return analyse(
            conn,
            experiment,
            config=config,
            variants=variants,
            segment_ids=segment_ids,
            persona_ids=persona_ids,
            metric=metric,
            alpha=alpha,
            threshold=threshold,
            assumptions=assumptions,
        )


def reset_sample() -> None:
    """Forget the cached sample (tests)."""
    global _cache
    with _lock:
        if _cache is not None:
            _cache[0].close()
        _cache = None
