"""SQLite persistence for audience samples: reusable synthetic respondent pools.

A sample records how a pool of respondents was built (size, segment quotas,
calibration mode, angle) and which persona ids ended up in it. The personas
themselves live in ``personas`` with ``status="sample"``. Experiments point at
a sample by id, and a sample built once can serve several experiments, which
is how a second experiment on the same audience costs nothing to field.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from agora.store.db import json_dumps, json_loads
from agora.types import Sample, new_id

SAMPLE_STATUSES = ("building", "ready", "failed")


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
    ) -> Sample:
        """Insert a sample in ``building`` state and return it."""
        sample = Sample(
            id=sample_id or new_id("smp"),
            label=label,
            size=int(size),
            segments=list(segments or []),
            calibration=calibration,
            angle=angle,
            meta=dict(meta or {}),
        )
        self.conn.execute(
            "INSERT INTO samples (id, label, size, persona_ids, segments, calibration, angle, "
            "status, created_at, meta) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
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
        cursor = self.conn.execute(
            "UPDATE samples SET label = ?, size = ?, persona_ids = ?, segments = ?, "
            "calibration = ?, angle = ?, status = ?, meta = ? WHERE id = ?",
            (
                sample.label,
                sample.size,
                json_dumps(sample.persona_ids),
                json_dumps(sample.segments),
                sample.calibration,
                sample.angle,
                sample.status,
                json_dumps(sample.meta),
                sample.id,
            ),
        )
        if cursor.rowcount == 0:
            raise KeyError(f"sample not found: {sample.id}")
        self.conn.commit()
        return sample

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
