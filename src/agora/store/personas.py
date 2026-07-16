"""SQLite persistence for synthetic personas.

The store wraps the ``personas`` table defined in ``agora.store.db``.
JSON-valued columns (``profile``, ``provenance``, ``calibration``) cross the
boundary through ``json_dumps`` / ``json_loads``. Saving a persona whose id
already exists with a changed ``profile`` bumps its version, so edits are
tracked without a separate history table. Every write commits immediately.
"""

from __future__ import annotations

import sqlite3

from agora.store.db import json_dumps, json_loads
from agora.types import Persona


class PersonaStore:
    """Create, read, and delete :class:`~agora.types.Persona` rows."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        """Bind the store to an open connection.

        Parameters
        ----------
        conn : sqlite3.Connection
            Open project database connection.
        """
        self.conn = conn

    def save(self, persona: Persona) -> Persona:
        """Insert or replace a persona, bumping version on a changed profile.

        If a row with the same id already exists and its stored ``profile``
        differs from ``persona.profile``, the version is set to the existing
        version plus one. If the profile is unchanged, the existing version is
        preserved. The passed persona's ``version`` is updated in place to match
        what is written, so the returned object reflects the stored state.

        Parameters
        ----------
        persona : Persona
            The persona to persist.

        Returns
        -------
        Persona
            The same persona instance, with ``version`` reconciled.
        """
        existing = self.conn.execute(
            "SELECT version, profile FROM personas WHERE id = ?", (persona.id,)
        ).fetchone()
        if existing is not None:
            if existing["profile"] != json_dumps(persona.profile):
                persona.version = existing["version"] + 1
            else:
                persona.version = existing["version"]
        self.conn.execute(
            "INSERT OR REPLACE INTO personas("
            "id, version, segment_id, name, profile, provenance, calibration, status, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                persona.id,
                persona.version,
                persona.segment_id,
                persona.name,
                json_dumps(persona.profile),
                json_dumps(persona.provenance),
                json_dumps(persona.calibration),
                persona.status,
                persona.created_at,
            ),
        )
        self.conn.commit()
        return persona

    def get(self, persona_id: str) -> Persona | None:
        """Return the persona with ``persona_id`` or ``None`` if absent.

        Parameters
        ----------
        persona_id : str
            Identifier of the persona to fetch.

        Returns
        -------
        Persona or None
            The reconstructed persona, or ``None`` when no row matches.
        """
        row = self.conn.execute("SELECT * FROM personas WHERE id = ?", (persona_id,)).fetchone()
        return self._row_to_persona(row) if row is not None else None

    def list(self, status: str | None = None) -> list[Persona]:
        """Return personas, optionally filtered by lifecycle status.

        Parameters
        ----------
        status : str or None, optional
            When given, only personas with this status are returned. When
            ``None`` (default), every persona is returned.

        Returns
        -------
        list of Persona
            Matching personas, ordered by creation time then id.
        """
        if status is None:
            rows = self.conn.execute("SELECT * FROM personas ORDER BY created_at, id").fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM personas WHERE status = ? ORDER BY created_at, id", (status,)
            ).fetchall()
        return [self._row_to_persona(row) for row in rows]

    def delete(self, persona_id: str) -> bool:
        """Delete a persona by id.

        Parameters
        ----------
        persona_id : str
            Identifier of the persona to delete.

        Returns
        -------
        bool
            ``True`` if a row was deleted, ``False`` if none matched.
        """
        cursor = self.conn.execute("DELETE FROM personas WHERE id = ?", (persona_id,))
        self.conn.commit()
        return cursor.rowcount > 0

    @staticmethod
    def _row_to_persona(row: sqlite3.Row) -> Persona:
        """Rebuild a :class:`Persona` from a database row.

        Parameters
        ----------
        row : sqlite3.Row
            A row from the ``personas`` table.

        Returns
        -------
        Persona
            The reconstructed persona.
        """
        return Persona(
            id=row["id"],
            name=row["name"],
            profile=json_loads(row["profile"], {}),
            segment_id=row["segment_id"],
            version=row["version"],
            provenance=json_loads(row["provenance"], []),
            calibration=json_loads(row["calibration"], {}),
            status=row["status"],
            created_at=row["created_at"],
        )
