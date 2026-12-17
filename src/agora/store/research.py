"""SQLite persistence for market briefs and their discovered segments.

Two stores wrap the ``briefs`` and ``segments`` tables defined in
``agora.store.db``. JSON-valued columns (``meta``) cross the boundary through
``json_dumps`` / ``json_loads``. Every write commits immediately so partial
pipeline runs leave durable state.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence

from agora.store.db import json_dumps, json_loads
from agora.types import Brief, Segment


class BriefStore:
    """Create and read :class:`~agora.types.Brief` rows."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        """Bind the store to an open connection.

        Parameters
        ----------
        conn : sqlite3.Connection
            Open project database connection.
        """
        self.conn = conn

    def save(self, brief: Brief) -> Brief:
        """Insert or replace a brief and return it.

        Parameters
        ----------
        brief : Brief
            The brief to persist.

        Returns
        -------
        Brief
            The same brief instance, for call chaining.
        """
        self.conn.execute(
            "INSERT OR REPLACE INTO briefs(id, company, markdown, created_at, meta) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                brief.id,
                brief.company,
                brief.markdown,
                brief.created_at,
                json_dumps(brief.meta),
            ),
        )
        self.conn.commit()
        return brief

    def get(self, brief_id: str) -> Brief | None:
        """Return the brief with ``brief_id`` or ``None`` if absent.

        Parameters
        ----------
        brief_id : str
            Identifier of the brief to fetch.

        Returns
        -------
        Brief or None
            The reconstructed brief, or ``None`` when no row matches.
        """
        row = self.conn.execute("SELECT * FROM briefs WHERE id = ?", (brief_id,)).fetchone()
        return self._row_to_brief(row) if row is not None else None

    def latest(self) -> Brief | None:
        """Return the most recently created brief, or ``None`` if none exist.

        Returns
        -------
        Brief or None
            The newest brief by creation time, or ``None``.
        """
        row = self.conn.execute(
            "SELECT * FROM briefs ORDER BY created_at DESC, id DESC LIMIT 1"
        ).fetchone()
        return self._row_to_brief(row) if row is not None else None

    def list(self) -> list[Brief]:
        """Return every brief ordered by creation time.

        Returns
        -------
        list of Brief
            All persisted briefs, oldest first.
        """
        rows = self.conn.execute("SELECT * FROM briefs ORDER BY created_at, id").fetchall()
        return [self._row_to_brief(row) for row in rows]

    @staticmethod
    def _row_to_brief(row: sqlite3.Row) -> Brief:
        """Rebuild a :class:`Brief` from a database row.

        Parameters
        ----------
        row : sqlite3.Row
            A row from the ``briefs`` table.

        Returns
        -------
        Brief
            The reconstructed brief.
        """
        return Brief(
            id=row["id"],
            company=row["company"],
            markdown=row["markdown"],
            created_at=row["created_at"],
            meta=json_loads(row["meta"], {}),
        )


class SegmentStore:
    """Persist and read :class:`~agora.types.Segment` rows."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        """Bind the store to an open connection.

        Parameters
        ----------
        conn : sqlite3.Connection
            Open project database connection.
        """
        self.conn = conn

    def save_many(self, segments: Sequence[Segment]) -> list[Segment]:
        """Insert or replace several segments in one transaction.

        Parameters
        ----------
        segments : Sequence of Segment
            The segments to persist.

        Returns
        -------
        list of Segment
            The persisted segments as a list, for call chaining.
        """
        rows = [
            (
                segment.id,
                segment.brief_id,
                segment.name,
                segment.description,
                segment.jtbd,
                json_dumps(segment.meta),
                json_dumps(segment.profile),
                segment.share,
            )
            for segment in segments
        ]
        self.conn.executemany(
            "INSERT OR REPLACE INTO segments(id, brief_id, name, description, jtbd, meta, "
            "profile, share) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            rows,
        )
        self.conn.commit()
        return list(segments)

    def get(self, segment_id: str) -> Segment | None:
        """Return the segment with ``segment_id`` or ``None`` if absent.

        Parameters
        ----------
        segment_id : str
            Identifier of the segment to fetch.

        Returns
        -------
        Segment or None
            The reconstructed segment, or ``None`` when no row matches.
        """
        row = self.conn.execute("SELECT * FROM segments WHERE id = ?", (segment_id,)).fetchone()
        return self._row_to_segment(row) if row is not None else None

    def list_by_brief(self, brief_id: str) -> list[Segment]:
        """Return every segment discovered from a given brief.

        Parameters
        ----------
        brief_id : str
            Identifier of the parent brief.

        Returns
        -------
        list of Segment
            All segments for the brief, ordered by id.
        """
        rows = self.conn.execute(
            "SELECT * FROM segments WHERE brief_id = ? ORDER BY id", (brief_id,)
        ).fetchall()
        return [self._row_to_segment(row) for row in rows]

    @staticmethod
    def _row_to_segment(row: sqlite3.Row) -> Segment:
        """Rebuild a :class:`Segment` from a database row.

        Parameters
        ----------
        row : sqlite3.Row
            A row from the ``segments`` table.

        Returns
        -------
        Segment
            The reconstructed segment.
        """
        return Segment(
            id=row["id"],
            brief_id=row["brief_id"],
            name=row["name"],
            description=row["description"],
            jtbd=row["jtbd"],
            meta=json_loads(row["meta"], {}),
            profile=json_loads(row["profile"], {}),
            share=row["share"],
        )
