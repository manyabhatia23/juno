"""Tests for the audience model: roles, origins, snapshots, saved audiences, migrations."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from agora.pipeline.objectives import build_experiment
from agora.store.db import connect
from agora.store.experiments import ExperimentPersonaStore, ExperimentStore
from agora.store.personas import PersonaStore
from agora.store.research import BriefStore, SegmentStore
from agora.store.samples import SampleStore
from agora.types import Brief, Segment
from conftest import make_persona


def test_persona_role_origin_and_kind_round_trip(conn: sqlite3.Connection) -> None:
    store = PersonaStore(conn)
    panel = store.save(make_persona("per_a", "Ada"))
    assert (panel.role, panel.origin, panel.kind) == ("panel", "", "synthetic")
    respondent = store.save(
        make_persona("per_b", "Bo", status="sample", role="respondent", origin="sample:smp_1")
    )
    loaded = store.get("per_b")
    assert loaded is not None
    assert (loaded.role, loaded.origin, loaded.status) == ("respondent", "sample:smp_1", "sample")
    # Promotion to the panel changes status and bumps the version; role keeps the history.
    loaded.status = "active"
    store.save(loaded)
    again = store.get("per_b")
    assert again is not None
    assert again.version == respondent.version + 1
    assert again.role == "respondent"
    assert [p.id for p in store.list(role="respondent")] == ["per_b"]
    assert [p.id for p in store.list("active", role="panel")] == ["per_a"]
    assert set(store.get_many(["per_a", "per_b", "per_missing"])) == {"per_a", "per_b"}


def test_segment_profile_and_share_round_trip(conn: sqlite3.Connection) -> None:
    brief = BriefStore(conn).save(Brief(id="brf_1", company="Acme", markdown="# Acme"))
    SegmentStore(conn).save_many(
        [
            Segment(
                id="seg_1",
                brief_id=brief.id,
                name="Busy",
                description="",
                jtbd="",
                profile={"size": 3, "age": {"median": 34}},
                share=0.4,
            )
        ]
    )
    segment = SegmentStore(conn).get("seg_1")
    assert segment is not None
    assert segment.profile == {"size": 3, "age": {"median": 34}}
    assert segment.share == 0.4


def test_saved_audiences_are_editable_and_duplicable(conn: sqlite3.Connection) -> None:
    store = SampleStore(conn)
    built = store.create("Spring", 30, calibration="light")
    assert (built.kind, built.status) == ("sample", "building")
    saved = store.create(
        "Students only",
        2,
        kind="saved",
        description="Hand picked",
        persona_ids=["p1", "p2", "p1"],
        status="ready",
    )
    assert saved.kind == "saved"
    assert saved.persona_ids == ["p1", "p2"]  # duplicates collapsed
    assert saved.status == "ready"
    saved.persona_ids.append("p3")
    saved.label = "Students and one parent"
    before = saved.updated_at
    store.save(saved)
    reloaded = store.get(saved.id)
    assert reloaded is not None
    assert reloaded.persona_ids == ["p1", "p2", "p3"]
    assert reloaded.label == "Students and one parent"
    assert reloaded.updated_at >= before
    copy = store.duplicate(saved.id)
    assert copy.id != saved.id
    assert copy.kind == "saved"
    assert copy.label == "Students and one parent (copy)"
    assert copy.persona_ids == ["p1", "p2", "p3"]
    assert copy.meta["copied_from"] == saved.id
    assert [s.id for s in store.containing("p3")] == [copy.id, saved.id]
    assert store.delete(copy.id) is True
    assert store.get(copy.id) is None
    with pytest.raises(ValueError, match="kind"):
        store.create("x", 30, kind="bogus")
    with pytest.raises(KeyError):
        store.duplicate("smp_missing")


def test_experiment_snapshot_is_frozen_and_cascades(conn: sqlite3.Connection) -> None:
    personas = PersonaStore(conn)
    people = [personas.save(make_persona(f"per_{i}", f"P{i}", status="sample")) for i in range(3)]
    experiment = build_experiment(name="x", objective="clicks")
    ExperimentStore(conn).create(experiment)
    snapshots = ExperimentPersonaStore(conn)
    assert snapshots.freeze(experiment.id, people) == 3
    # Rework the live persona: the frozen copy keeps the old profile and version.
    live = personas.get("per_0")
    assert live is not None
    live.profile = {**live.profile, "age": 99}
    personas.save(live)
    frozen = {p.id: p for p in snapshots.list(experiment.id)}
    assert frozen["per_0"].version == 1
    assert frozen["per_0"].profile["age"] == 34
    assert personas.get("per_0").version == 2  # type: ignore[union-attr]
    assert snapshots.experiments_for("per_1") == [experiment.id]
    assert ExperimentStore(conn).delete(experiment.id) is True
    assert snapshots.list(experiment.id) == []
    assert snapshots.experiments_for("per_1") == []


def test_migration_backfills_roles_for_old_sample_respondents(tmp_path: Path) -> None:
    path = tmp_path / "old.db"
    conn = connect(path)
    # Simulate a database written before the columns existed.
    conn.execute("ALTER TABLE personas DROP COLUMN role")
    conn.execute("ALTER TABLE personas DROP COLUMN origin")
    conn.execute("ALTER TABLE samples DROP COLUMN updated_at")
    conn.execute(
        "INSERT INTO personas (id, version, segment_id, name, profile, provenance, calibration, "
        "status, created_at, kind) VALUES ('per_old', 1, NULL, 'Old', '{}', '[]', '{}', 'sample', "
        "'2026-01-01T00:00:00Z', 'synthetic')"
    )
    conn.execute(
        "INSERT INTO personas (id, version, segment_id, name, profile, provenance, calibration, "
        "status, created_at, kind) VALUES ('per_panel', 1, NULL, 'Panel', '{}', '[]', '{}', "
        "'active', '2026-01-01T00:00:00Z', 'synthetic')"
    )
    conn.execute(
        "INSERT INTO samples (id, label, size, persona_ids, segments, calibration, angle, status, "
        "created_at, meta, kind, description) VALUES ('smp_old', 'Old', 30, '[\"per_old\"]', '[]', "
        "'none', NULL, 'ready', '2026-01-02T00:00:00Z', '{}', 'sample', '')"
    )
    conn.commit()
    conn.close()

    reopened = connect(path)
    old = PersonaStore(reopened).get("per_old")
    panel = PersonaStore(reopened).get("per_panel")
    sample = SampleStore(reopened).get("smp_old")
    reopened.close()
    assert old is not None and panel is not None and sample is not None
    assert (old.role, old.origin) == ("respondent", "sample:smp_old")
    assert (panel.role, panel.origin) == ("panel", "")
    assert sample.updated_at == "2026-01-02T00:00:00Z"
