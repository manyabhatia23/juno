"""SQLite-backed store for downstream marketing deliverables.

``DeliverableStore`` persists :class:`agora.types.Deliverable` rows to the
``deliverables`` table. The ``gate`` and ``meta`` columns are JSON-valued TEXT
that cross the boundary through ``json_dumps`` / ``json_loads``. Every write
commits immediately so an interrupted run leaves durable state.
"""

from __future__ import annotations

import sqlite3

from agora.store.db import json_dumps, json_loads
from agora.types import Deliverable


def _row_to_deliverable(row: sqlite3.Row) -> Deliverable:
    """Rebuild a :class:`Deliverable` from a database row.

    Parameters
    ----------
    row : sqlite3.Row
        Row fetched from the ``deliverables`` table.

    Returns
    -------
    Deliverable
        Reconstructed deliverable with its JSON columns decoded.
    """
    return Deliverable(
        id=row["id"],
        kind=row["kind"],
        markdown=row["markdown"],
        study_id=row["study_id"],
        gate=json_loads(row["gate"], {}),
        meta=json_loads(row["meta"], {}),
        created_at=row["created_at"],
    )


class DeliverableStore:
    """CRUD access to the ``deliverables`` table.

    Parameters
    ----------
    conn : sqlite3.Connection
        Open project database connection.
    """

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def save(self, deliverable: Deliverable) -> str:
        """Insert or replace a single deliverable.

        Parameters
        ----------
        deliverable : Deliverable
            The deliverable to persist.

        Returns
        -------
        str
            The deliverable id.
        """
        self._conn.execute(
            "INSERT OR REPLACE INTO deliverables"
            "(id, kind, markdown, study_id, gate, meta, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                deliverable.id,
                deliverable.kind,
                deliverable.markdown,
                deliverable.study_id,
                json_dumps(deliverable.gate),
                json_dumps(deliverable.meta),
                deliverable.created_at,
            ),
        )
        self._conn.commit()
        return deliverable.id

    def get(self, deliverable_id: str) -> Deliverable | None:
        """Fetch a single deliverable by id.

        Parameters
        ----------
        deliverable_id : str
            Id to look up.

        Returns
        -------
        Deliverable or None
            The deliverable, or ``None`` when absent.
        """
        row = self._conn.execute(
            "SELECT * FROM deliverables WHERE id = ?", (deliverable_id,)
        ).fetchone()
        return _row_to_deliverable(row) if row is not None else None

    def list(self, kind: str | None = None) -> list[Deliverable]:
        """Return deliverables, most recent first, optionally filtered by kind.

        Parameters
        ----------
        kind : str or None, optional
            When given, restrict results to this deliverable kind.

        Returns
        -------
        list[Deliverable]
            Matching deliverables, newest first (then by id, descending).
        """
        if kind is None:
            rows = self._conn.execute(
                "SELECT * FROM deliverables ORDER BY created_at DESC, id DESC"
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM deliverables WHERE kind = ? ORDER BY created_at DESC, id DESC",
                (kind,),
            ).fetchall()
        return [_row_to_deliverable(row) for row in rows]

    def latest(self, kind: str) -> Deliverable | None:
        """Return the most recently created deliverable of a kind.

        Parameters
        ----------
        kind : str
            Deliverable kind to filter by.

        Returns
        -------
        Deliverable or None
            The newest matching deliverable, or ``None`` when none exist.
        """
        row = self._conn.execute(
            "SELECT * FROM deliverables WHERE kind = ? ORDER BY created_at DESC, id DESC LIMIT 1",
            (kind,),
        ).fetchone()
        return _row_to_deliverable(row) if row is not None else None
