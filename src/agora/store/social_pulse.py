"""SQLite persistence for social-pulse snapshots.

Wraps the ``social_pulses`` table defined in ``agora.store.db``. JSON-valued
columns (``stats``, ``evidence_ids``, ``meta``) cross the boundary through
``json_dumps`` / ``json_loads``. Every write commits immediately so partial
pipeline runs leave durable state, mirroring
:class:`agora.store.research.BriefStore`.
"""

from __future__ import annotations

import sqlite3

from agora.store.db import json_dumps, json_loads
from agora.types import SocialPulse


class SocialPulseStore:
    """Create and read :class:`~agora.types.SocialPulse` rows."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        """Bind the store to an open connection.

        Parameters
        ----------
        conn : sqlite3.Connection
            An open project database connection.
        """
        self.conn = conn

    def save(self, pulse: SocialPulse) -> SocialPulse:
        """Insert or replace a social pulse and return it.

        Parameters
        ----------
        pulse : SocialPulse
            The pulse to persist.

        Returns
        -------
        SocialPulse
            The same pulse instance, for call chaining.
        """
        self.conn.execute(
            "INSERT OR REPLACE INTO social_pulses"
            "(id, query, compare_query, window_days, stats, markdown, "
            "evidence_ids, created_at, meta) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                pulse.id,
                pulse.query,
                pulse.compare_query,
                pulse.window_days,
                json_dumps(pulse.stats),
                pulse.markdown,
                json_dumps(pulse.evidence_ids),
                pulse.created_at,
                json_dumps(pulse.meta),
            ),
        )
        self.conn.commit()
        return pulse

    def get(self, pulse_id: str) -> SocialPulse | None:
        """Return the pulse with ``pulse_id`` or ``None`` if absent.

        Parameters
        ----------
        pulse_id : str
            Identifier of the pulse to fetch.

        Returns
        -------
        SocialPulse or None
            The reconstructed pulse, or ``None`` when no row matches.
        """
        row = self.conn.execute("SELECT * FROM social_pulses WHERE id = ?", (pulse_id,)).fetchone()
        return self._row_to_pulse(row) if row is not None else None

    def latest_for_query(self, query: str) -> SocialPulse | None:
        """Return the most recent pulse for ``query``, or ``None``.

        Parameters
        ----------
        query : str
            The pulse query to match exactly.

        Returns
        -------
        SocialPulse or None
            The newest matching pulse by creation time, or ``None``.
        """
        row = self.conn.execute(
            "SELECT * FROM social_pulses WHERE query = ? ORDER BY created_at DESC, id DESC LIMIT 1",
            (query,),
        ).fetchone()
        return self._row_to_pulse(row) if row is not None else None

    def list(self) -> list[SocialPulse]:
        """Return every pulse ordered by creation time.

        Returns
        -------
        list of SocialPulse
            All persisted pulses, oldest first.
        """
        rows = self.conn.execute("SELECT * FROM social_pulses ORDER BY created_at, id").fetchall()
        return [self._row_to_pulse(row) for row in rows]

    @staticmethod
    def _row_to_pulse(row: sqlite3.Row) -> SocialPulse:
        """Rebuild a :class:`SocialPulse` from a database row.

        Parameters
        ----------
        row : sqlite3.Row
            A row from the ``social_pulses`` table.

        Returns
        -------
        SocialPulse
            The reconstructed pulse.
        """
        return SocialPulse(
            id=row["id"],
            query=row["query"],
            markdown=row["markdown"],
            stats=json_loads(row["stats"], {}),
            compare_query=row["compare_query"],
            window_days=row["window_days"],
            evidence_ids=json_loads(row["evidence_ids"], []),
            created_at=row["created_at"],
            meta=json_loads(row["meta"], {}),
        )
