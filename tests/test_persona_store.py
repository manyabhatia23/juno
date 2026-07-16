"""Tests for PersonaStore's full-row version bumping and history archiving.

Covers audit finding F8: the version must bump on any material field
change (not just ``profile``), and the prior row must be archived into
``persona_versions`` before being overwritten. The ``conn`` fixture
provides an in-memory project database; no LLM or network is involved.
"""

from __future__ import annotations

import sqlite3

import pytest

from agora.store.personas import PersonaStore
from agora.types import Persona


def _profile(name: str) -> dict:
    """Build a minimal persona profile dict.

    Parameters
    ----------
    name : str
        Persona name to embed in the profile.

    Returns
    -------
    dict
        A small profile dict; only its identity as a JSON blob matters
        for these tests.
    """
    return {"name": name, "age": 34, "occupation": "Freelance designer"}


def test_version_bumps_on_calibration_only_change(conn: sqlite3.Connection) -> None:
    """Changing only calibration bumps the version, unlike the old profile-only check."""
    store = PersonaStore(conn)
    persona = Persona(id="per_1", name="Dana Reyes", profile=_profile("Dana Reyes"))
    store.save(persona)
    assert store.get("per_1").version == 1

    recalibrated = Persona(
        id="per_1",
        name="Dana Reyes",
        profile=_profile("Dana Reyes"),
        calibration={"adherence": 0.9, "consistency": 0.85, "sycophancy_objected": False},
    )
    store.save(recalibrated)

    fetched = store.get("per_1")
    assert fetched.version == 2
    assert recalibrated.version == 2
    assert fetched.calibration == {
        "adherence": 0.9,
        "consistency": 0.85,
        "sycophancy_objected": False,
    }


def test_version_bumps_on_status_only_change(conn: sqlite3.Connection) -> None:
    """Changing only status (e.g. draft -> active) bumps the version."""
    store = PersonaStore(conn)
    persona = Persona(id="per_1", name="Dana Reyes", profile=_profile("Dana Reyes"), status="draft")
    store.save(persona)
    assert store.get("per_1").version == 1

    promoted = Persona(
        id="per_1", name="Dana Reyes", profile=_profile("Dana Reyes"), status="active"
    )
    store.save(promoted)

    assert store.get("per_1").version == 2
    assert store.get("per_1").status == "active"


def test_identical_resave_does_not_bump_or_snapshot(conn: sqlite3.Connection) -> None:
    """Re-saving an identical persona (aside from created_at) preserves version and history."""
    store = PersonaStore(conn)
    persona = Persona(
        id="per_1",
        name="Dana Reyes",
        profile=_profile("Dana Reyes"),
        segment_id="seg_1",
        provenance=["brf_1", "seg_1"],
        calibration={"adherence": 0.9},
        status="active",
    )
    store.save(persona)
    assert store.get("per_1").version == 1

    # A fresh Persona instance with identical material fields but a new
    # default created_at timestamp must not be treated as a material change.
    resave = Persona(
        id="per_1",
        name="Dana Reyes",
        profile=_profile("Dana Reyes"),
        segment_id="seg_1",
        provenance=["brf_1", "seg_1"],
        calibration={"adherence": 0.9},
        status="active",
    )
    store.save(resave)

    assert store.get("per_1").version == 1
    assert resave.version == 1
    assert store.history("per_1") == []


def test_snapshot_holds_prior_state_and_history_returns_it(conn: sqlite3.Connection) -> None:
    """Changing a field archives the prior row, retrievable via history()."""
    store = PersonaStore(conn)
    original = Persona(
        id="per_1",
        name="Dana Reyes",
        profile=_profile("Dana Reyes"),
        segment_id="seg_1",
        provenance=["brf_1"],
        calibration={},
        status="draft",
    )
    store.save(original)

    changed = Persona(
        id="per_1",
        name="Dana Reyes",
        profile=_profile("Dana Reyes"),
        segment_id="seg_1",
        provenance=["brf_1"],
        calibration={},
        status="active",
    )
    store.save(changed)

    history = store.history("per_1")
    assert len(history) == 1
    entry = history[0]
    assert entry["version"] == 1
    snapshot = entry["snapshot"]
    assert snapshot["status"] == "draft"
    assert snapshot["name"] == "Dana Reyes"
    assert snapshot["segment_id"] == "seg_1"
    assert snapshot["profile"] == _profile("Dana Reyes")
    assert snapshot["provenance"] == ["brf_1"]
    assert "created_at" in entry


def test_two_successive_edits_produce_two_snapshots(conn: sqlite3.Connection) -> None:
    """Each material edit archives its own snapshot, in ascending version order.

    Sequential editors reload the stored row (or reuse the version-updated
    object) between saves, per the stale-save contract.
    """
    store = PersonaStore(conn)
    store.save(
        Persona(id="per_1", name="Dana Reyes", profile=_profile("Dana Reyes"), status="draft")
    )
    promoted = store.get("per_1")
    promoted.status = "active"
    store.save(promoted)
    rejected = store.get("per_1")
    rejected.status = "rejected"
    store.save(rejected)

    history = store.history("per_1")
    assert [entry["version"] for entry in history] == [1, 2]
    assert [entry["snapshot"]["status"] for entry in history] == ["draft", "active"]
    assert store.get("per_1").version == 3
    assert store.get("per_1").status == "rejected"


def test_stale_version_save_raises_without_force(conn: sqlite3.Connection) -> None:
    """Saving a persona with a version older than the stored one is rejected."""
    store = PersonaStore(conn)
    store.save(Persona(id="per_1", name="Dana Reyes", profile=_profile("Dana Reyes")))
    assert store.get("per_1").version == 1

    # A concurrent writer bumps the stored row to version 2.
    promoted = store.get("per_1")
    promoted.status = "active"
    store.save(promoted)
    assert store.get("per_1").version == 2

    # This caller still holds a stale, version-1 view.
    stale = Persona(
        id="per_1",
        name="Dana Reyes",
        profile=_profile("Dana Reyes"),
        version=1,
        status="rejected",
    )
    with pytest.raises(ValueError, match="stale persona save for per_1"):
        store.save(stale)

    # The stored row is untouched by the rejected save.
    assert store.get("per_1").version == 2
    assert store.get("per_1").status == "active"


def test_stale_version_save_with_force_bypasses_and_bumps(conn: sqlite3.Connection) -> None:
    """Passing force=True lets a stale save through and it still bumps normally."""
    store = PersonaStore(conn)
    store.save(Persona(id="per_1", name="Dana Reyes", profile=_profile("Dana Reyes")))

    promoted = store.get("per_1")
    promoted.status = "active"
    store.save(promoted)
    assert store.get("per_1").version == 2

    stale = Persona(
        id="per_1",
        name="Dana Reyes",
        profile=_profile("Dana Reyes"),
        version=1,
        status="rejected",
    )
    store.save(stale, force=True)

    assert stale.version == 3
    assert store.get("per_1").version == 3
    assert store.get("per_1").status == "rejected"


def test_equal_or_newer_version_save_is_unaffected(conn: sqlite3.Connection) -> None:
    """A save whose version is >= the stored version never hits the stale guard."""
    store = PersonaStore(conn)
    store.save(Persona(id="per_1", name="Dana Reyes", profile=_profile("Dana Reyes")))
    assert store.get("per_1").version == 1

    # version explicitly higher than stored: no ValueError, normal bump logic applies.
    ahead = Persona(
        id="per_1",
        name="Dana Reyes",
        profile=_profile("Dana Reyes"),
        version=99,
        status="active",
    )
    store.save(ahead)

    assert ahead.version == 2
    assert store.get("per_1").version == 2
    assert store.get("per_1").status == "active"
