"""SQLite persistence for audience samples: reusable synthetic respondent pools.

A sample records how a pool of respondents was built (size, segment quotas,
calibration mode, angle) and which persona ids ended up in it. The personas
themselves live in ``personas`` with ``status="sample"``. Experiments point at
a sample by id, and a sample built once can serve several experiments, which
is how a second experiment on the same audience costs nothing to field.

Two kinds share the table: ``sample`` rows were built by the generator and
``saved`` rows were assembled by hand from existing people. Both stay
editable. Running an experiment never locks them, because the experiment
keeps its own frozen copy of who took part (``experiment_personas``).
"""

from __future__ import annotations

import sqlite3
from typing import Any

from agora.store.db import json_dumps, json_loads
from agora.types import Sample, new_id, utcnow

SAMPLE_STATUSES = ("building", "ready", "failed")
SAMPLE_KINDS = ("sample", "saved")


def _row_to_sample(row: sqlite3.Row) -> Sample:
    return Sample(
        id=row["id"],
        label=row["label"],
        size=row["size"],
        persona_ids=json_loads(row["persona_ids"], []),
        segments=json_loads(row["segments"], []),
        calibration=row["calibration"],
        angle=row["angle"],
        status=row["status"],
        created_at=row["created_at"],
        meta=json_loads(row["meta"], {}),
        kind=row["kind"],
        description=row["description"],
        updated_at=row["updated_at"] or row["created_at"],
    )


class SampleStore:
    """Create, read and update :class:`~agora.types.Sample` rows."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        """Bind the store to an open connection with the schema applied."""
        self.conn = conn

    def create(
        self,
        label: str,
        size: int,
        *,
        segments: list[dict[str, Any]] | None = None,
        calibration: str = "none",
        angle: str | None = None,
        meta: dict[str, Any] | None = None,
        sample_id: str | None = None,
        kind: str = "sample",
        description: str = "",
        persona_ids: list[str] | None = None,
        status: str = "building",
    ) -> Sample:
        """Insert a sample and return it.

        Generated samples start ``building``; a ``saved`` audience assembled
        from existing people is ``ready`` at once and carries ``persona_ids``.
        """
        if kind not in SAMPLE_KINDS:
            raise ValueError(f"unknown sample kind {kind!r}")
        if status not in SAMPLE_STATUSES:
            raise ValueError(f"unknown sample status {status!r}")
        sample = Sample(
            id=sample_id or new_id("smp"),
            label=label,
            size=int(size),
            persona_ids=list(dict.fromkeys(persona_ids or [])),
            segments=list(segments or []),
            calibration=calibration,
            angle=angle,
            status=status,
            meta=dict(meta or {}),
            kind=kind,
            description=description,
        )
        self.conn.execute(
            "INSERT INTO samples (id, label, size, persona_ids, segments, calibration, angle, "
            "status, created_at, meta, kind, description, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                sample.id,
                sample.label,
                sample.size,
                json_dumps(sample.persona_ids),
                json_dumps(sample.segments),
                sample.calibration,
                sample.angle,
                sample.status,
                sample.created_at,
                json_dumps(sample.meta),
                sample.kind,
                sample.description,
                sample.updated_at,
            ),
        )
        self.conn.commit()
        return sample

    def save(self, sample: Sample) -> Sample:
        """Update a sample's members, status and notes.

        Raises
        ------
        KeyError
            If the sample is unknown.
        ValueError
            If ``status`` is not one of :data:`SAMPLE_STATUSES`.
        """
        if sample.status not in SAMPLE_STATUSES:
            raise ValueError(f"unknown sample status {sample.status!r}")
        if sample.kind not in SAMPLE_KINDS:
            raise ValueError(f"unknown sample kind {sample.kind!r}")
        sample.persona_ids = list(dict.fromkeys(sample.persona_ids))
        sample.updated_at = utcnow()
        cursor = self.conn.execute(
            "UPDATE samples SET label = ?, size = ?, persona_ids = ?, segments = ?, "
            "calibration = ?, angle = ?, status = ?, meta = ?, kind = ?, description = ?, "
            "updated_at = ? WHERE id = ?",
            (
                sample.label,
                sample.size,
                json_dumps(sample.persona_ids),
                json_dumps(sample.segments),
                sample.calibration,
                sample.angle,
                sample.status,
                json_dumps(sample.meta),
                sample.kind,
                sample.description,
                sample.updated_at,
                sample.id,
            ),
        )
        if cursor.rowcount == 0:
            raise KeyError(f"sample not found: {sample.id}")
        self.conn.commit()
        return sample

    def duplicate(self, sample_id: str, *, label: str | None = None) -> Sample:
        """Copy a sample as a new editable ``saved`` audience with the same people.

        Raises
        ------
        KeyError
            If the sample is unknown.
        """
        source = self.get(sample_id)
        if source is None:
            raise KeyError(f"sample not found: {sample_id}")
        return self.create(
            label or f"{source.label} (copy)",
            len(source.persona_ids) or source.size,
            segments=source.segments,
            calibration=source.calibration,
            angle=source.angle,
            meta={"copied_from": source.id},
            kind="saved",
            description=source.description,
            persona_ids=source.persona_ids,
            status="ready" if source.persona_ids else source.status,
        )

    def delete(self, sample_id: str) -> bool:
        """Delete a sample row; the people in it are kept."""
        cursor = self.conn.execute("DELETE FROM samples WHERE id = ?", (sample_id,))
        self.conn.commit()
        return cursor.rowcount > 0

    def containing(self, persona_id: str) -> list[Sample]:
        """Every sample that lists ``persona_id``."""
        return [s for s in self.list() if persona_id in s.persona_ids]

    def get(self, sample_id: str) -> Sample | None:
        """Return one sample, or None if unknown."""
        row = self.conn.execute("SELECT * FROM samples WHERE id = ?", (sample_id,)).fetchone()
        return _row_to_sample(row) if row is not None else None

    def list(self, status: str | None = None) -> list[Sample]:
        """Return samples newest first, optionally filtered by status."""
        if status is None:
            rows = self.conn.execute(
                "SELECT * FROM samples ORDER BY created_at DESC, rowid DESC"
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM samples WHERE status = ? ORDER BY created_at DESC, rowid DESC",
                (status,),
            ).fetchall()
        return [_row_to_sample(row) for row in rows]
