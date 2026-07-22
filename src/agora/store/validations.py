"""SQLite persistence for empirical validation runs.

Wraps the ``validations`` table defined in ``agora.store.db``. Numeric response
samples (``simulated_responses``, ``real_responses``) and the ``meta`` diagnostic
bag cross the boundary through ``json_dumps`` / ``json_loads``; the boolean
``same_distribution`` is stored as a 0/1 integer. Every write commits
immediately so a partial run leaves durable state, mirroring
:class:`agora.store.social_pulse.SocialPulseStore`.
"""

from __future__ import annotations

import sqlite3

from agora.store.db import json_dumps, json_loads
from agora.types import Validation


class ValidationStore:
    """Create and read :class:`~agora.types.Validation` rows."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        """Bind the store to an open connection.

        Parameters
        ----------
        conn : sqlite3.Connection
            Open project database connection with the schema applied.
        """
        self.conn = conn

    def save(self, validation: Validation) -> Validation:
        """Insert or replace a validation and return it.

        Parameters
        ----------
        validation : Validation
            The validation run to persist.

        Returns
        -------
        Validation
            The same object, unchanged, for call chaining.
        """
        self.conn.execute(
            "INSERT OR REPLACE INTO validations"
            "(id, project_id, question, scale_min, scale_max, simulated_responses, "
            "real_responses, t_stat, t_pvalue, ks_stat, ks_pvalue, same_distribution, "
            "n_simulated, n_real, created_at, meta) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                validation.id,
                validation.project_id,
                validation.question,
                validation.scale_min,
                validation.scale_max,
                json_dumps(validation.simulated_responses),
                json_dumps(validation.real_responses),
                validation.t_stat,
                validation.t_pvalue,
                validation.ks_stat,
                validation.ks_pvalue,
                int(validation.same_distribution),
                validation.n_simulated,
                validation.n_real,
                validation.created_at,
                json_dumps(validation.meta),
            ),
        )
        self.conn.commit()
        return validation

    def get(self, validation_id: str) -> Validation | None:
        """Return the validation with ``validation_id`` or ``None`` if absent.

        Parameters
        ----------
        validation_id : str
            Identifier of the validation to fetch.

        Returns
        -------
        Validation or None
            The reconstructed validation, or ``None`` when no row matches.
        """
        row = self.conn.execute(
            "SELECT * FROM validations WHERE id = ?", (validation_id,)
        ).fetchone()
        return self._row_to_validation(row) if row is not None else None

    def list(self) -> list[Validation]:
        """Return every validation ordered by creation time.

        Returns
        -------
        list of Validation
            All persisted validations, oldest first.
        """
        rows = self.conn.execute("SELECT * FROM validations ORDER BY created_at, id").fetchall()
        return [self._row_to_validation(row) for row in rows]

    def count(self) -> int:
        """Return the number of persisted validations.

        Returns
        -------
        int
            Total validation rows.
        """
        return int(self.conn.execute("SELECT COUNT(*) AS n FROM validations").fetchone()["n"])

    @staticmethod
    def _row_to_validation(row: sqlite3.Row) -> Validation:
        """Rebuild a :class:`Validation` from a database row.

        Parameters
        ----------
        row : sqlite3.Row
            A row from the ``validations`` table.

        Returns
        -------
        Validation
            The reconstructed validation.
        """
        return Validation(
            id=row["id"],
            project_id=row["project_id"],
            question=row["question"],
            scale_min=row["scale_min"],
            scale_max=row["scale_max"],
            simulated_responses=json_loads(row["simulated_responses"], []),
            real_responses=json_loads(row["real_responses"], []),
            t_stat=row["t_stat"],
            t_pvalue=row["t_pvalue"],
            ks_stat=row["ks_stat"],
            ks_pvalue=row["ks_pvalue"],
            same_distribution=bool(row["same_distribution"]),
            n_simulated=row["n_simulated"],
            n_real=row["n_real"],
            created_at=row["created_at"],
            meta=json_loads(row["meta"], {}),
        )
