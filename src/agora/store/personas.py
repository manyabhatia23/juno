"""SQLite persistence for synthetic personas.

The store wraps the ``personas`` table defined in ``agora.store.db``.
JSON-valued columns (``profile``, ``provenance``, ``calibration``) cross the
boundary through ``json_dumps`` / ``json_loads``. Saving a persona whose id
already exists bumps its version whenever any material field changes (name,
segment_id, profile, provenance, calibration, or status); ``created_at`` is
excluded from the comparison since callers rarely repeat it verbatim. When a
row is replaced by a changed save, the prior row is archived as a JSON
snapshot in the append-only ``persona_versions`` table before being
overwritten, so the full edit history is retrievable via :meth:`history`.
Every write commits immediately.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from typing import Any

from agora.store.db import json_dumps, json_loads
from agora.types import Persona, utcnow


def _materially_changed(existing: sqlite3.Row, persona: Persona) -> bool:
    """Return True if any material field of ``persona`` differs from ``existing``.

    Compares ``name``, ``segment_id``, ``profile``, ``provenance``,
    ``calibration``, and ``status``. ``created_at`` and ``version`` are
    deliberately excluded: they are not semantic content, and comparing
    ``created_at`` would spuriously trigger a bump whenever a caller omits
    it and a fresh default timestamp is generated.

    Parameters
    ----------
    existing : sqlite3.Row
        The currently stored row for this persona id.
    persona : Persona
        The incoming persona to compare against the stored row.

    Returns
    -------
    bool
        True if at least one material field differs.
    """
    return (
        existing["name"] != persona.name
        or existing["segment_id"] != persona.segment_id
        or existing["profile"] != json_dumps(persona.profile)
        or existing["provenance"] != json_dumps(persona.provenance)
        or existing["calibration"] != json_dumps(persona.calibration)
        or existing["status"] != persona.status
        or existing["role"] != persona.role
        or existing["origin"] != persona.origin
    )


def _row_snapshot(persona_id: str, row: sqlite3.Row) -> str:
    """Serialize a stored personas row into a JSON snapshot for archiving.

    Parameters
    ----------
    persona_id : str
        Identifier of the persona the row belongs to.
    row : sqlite3.Row
        The row being replaced, as selected from the ``personas`` table.

    Returns
    -------
    str
        JSON text capturing the prior field values, suitable for the
        ``persona_versions.snapshot`` column.
    """
    return json_dumps(
        {
            "id": persona_id,
            "segment_id": row["segment_id"],
            "name": row["name"],
            "profile": json_loads(row["profile"], {}),
            "provenance": json_loads(row["provenance"], []),
            "calibration": json_loads(row["calibration"], {}),
            "status": row["status"],
            "created_at": row["created_at"],
            "role": row["role"],
            "origin": row["origin"],
            "kind": row["kind"],
        }
    )


# Statuses that may be interviewed, called or seated at a round table. People
# built as experiment respondents (status ``sample``) wait outside until they
# are added to the interactive panel; rejected and retired people never join.
INTERACTIVE_STATUSES = ("active", "draft")


def interactive_block(persona: Persona) -> str | None:
    """Why a person cannot be interviewed or called right now, or ``None`` if they can."""
    if persona.status in INTERACTIVE_STATUSES:
        return None
    if persona.status == "sample":
        return (
            f"{persona.name} was built as an experiment respondent. "
            "Add them to the interactive panel first."
        )
    return f"{persona.name} is {persona.status} and cannot be interviewed."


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

    def save(self, persona: Persona, *, force: bool = False) -> Persona:
        """Insert or replace a persona, bumping version on any material change.

        If a row with the same id already exists, its stored ``name``,
        ``segment_id``, ``profile``, ``provenance``, ``calibration``, and
        ``status`` are compared against ``persona``'s corresponding fields
        (``created_at`` is excluded from the comparison). If any of them
        differ, the version is set to the existing version plus one and the
        prior row is archived as a JSON snapshot in ``persona_versions``
        before being overwritten. If nothing material changed, the existing
        version is preserved and no snapshot is written. The passed
        persona's ``version`` is updated in place to match what is written,
        so the returned object reflects the stored state.

        If a row already exists and ``persona.version`` is strictly less
        than the stored version, the incoming persona was loaded before a
        concurrent writer's save landed; this is rejected with
        ``ValueError`` unless ``force`` is set, to avoid silently
        clobbering a newer version with stale data.

        Parameters
        ----------
        persona : Persona
            The persona to persist.
        force : bool, optional
            When True, bypass the stale-version guard and save anyway. The
            normal material-change version bump still applies. Defaults to
            False.

        Returns
        -------
        Persona
            The same persona instance, with ``version`` reconciled.

        Raises
        ------
        ValueError
            If a row already exists, ``persona.version`` is older than the
            stored version, and ``force`` is False.
        """
        existing = self.conn.execute(
            "SELECT version, segment_id, name, profile, provenance, calibration, status, "
            "created_at, role, origin, kind FROM personas WHERE id = ?",
            (persona.id,),
        ).fetchone()
        if existing is not None:
            if persona.version < existing["version"] and not force:
                raise ValueError(
                    f"stale persona save for {persona.id}: stored v{existing['version']} is "
                    "newer; reload before saving or pass force=True"
                )
            if _materially_changed(existing, persona):
                self.conn.execute(
                    "INSERT INTO persona_versions(persona_id, version, snapshot, created_at) "
                    "VALUES (?, ?, ?, ?)",
                    (
                        persona.id,
                        existing["version"],
                        _row_snapshot(persona.id, existing),
                        utcnow(),
                    ),
                )
                persona.version = existing["version"] + 1
            else:
                persona.version = existing["version"]
        self.conn.execute(
            "INSERT OR REPLACE INTO personas("
            "id, version, segment_id, name, profile, provenance, calibration, status, "
            "created_at, role, origin, kind) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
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
                persona.role,
                persona.origin,
                persona.kind,
            ),
        )
        self.conn.commit()
        return persona

    def history(self, persona_id: str) -> list[dict]:
        """Return archived prior states of a persona, oldest first.

        Each save that changes a material field archives the row being
        replaced into ``persona_versions`` before overwriting it. This
        returns those archived snapshots in ascending version order; the
        current (live) row in ``personas`` is not included.

        Parameters
        ----------
        persona_id : str
            Identifier of the persona whose history is requested.

        Returns
        -------
        list of dict
            One entry per archived version, oldest first. Each entry has
            keys ``version``, ``snapshot`` (the archived row as a dict with
            keys ``segment_id``, ``name``, ``profile``, ``provenance``,
            ``calibration``, ``status``, ``created_at``), and
            ``created_at`` (when the snapshot was archived).
        """
        rows = self.conn.execute(
            "SELECT version, snapshot, created_at FROM persona_versions "
            "WHERE persona_id = ? ORDER BY version ASC",
            (persona_id,),
        ).fetchall()
        return [
            {
                "version": row["version"],
                "snapshot": json_loads(row["snapshot"], {}),
                "created_at": row["created_at"],
            }
            for row in rows
        ]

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

    def list(self, status: str | None = None, *, role: str | None = None) -> list[Persona]:
        """Return personas, optionally filtered by lifecycle status and role.

        Parameters
        ----------
        status : str or None, optional
            When given, only personas with this status are returned. When
            ``None`` (default), every persona is returned.
        role : str or None, optional
            When given, only personas with this role (``panel`` or
            ``respondent``) are returned.

        Returns
        -------
        list of Persona
            Matching personas, ordered by creation time then id.
        """
        clauses = []
        params: list[Any] = []
        if status is not None:
            clauses.append("status = ?")
            params.append(status)
        if role is not None:
            clauses.append("role = ?")
            params.append(role)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self.conn.execute(
            f"SELECT * FROM personas{where} ORDER BY created_at, id", params
        ).fetchall()
        return [self._row_to_persona(row) for row in rows]

    def get_many(self, persona_ids: Sequence[str]) -> dict[str, Persona]:
        """Return the personas among ``persona_ids`` that exist, keyed by id."""
        ids = list(dict.fromkeys(persona_ids))
        found: dict[str, Persona] = {}
        for start in range(0, len(ids), 500):
            chunk = ids[start : start + 500]
            marks = ",".join("?" * len(chunk))
            for row in self.conn.execute(
                f"SELECT * FROM personas WHERE id IN ({marks})", chunk
            ).fetchall():
                found[row["id"]] = self._row_to_persona(row)
        return found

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
            role=row["role"],
            origin=row["origin"],
            kind=row["kind"],
        )
