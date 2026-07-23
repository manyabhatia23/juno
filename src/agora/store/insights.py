"""SQLite-backed stores for coded themes and consolidated reports.

``ThemeStore`` persists :class:`agora.types.Theme` rows to the ``themes`` table;
``ReportStore`` persists :class:`agora.types.Report` rows to the ``reports``
table. Both take a connection and commit after writes.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence

from agora.store.db import json_dumps, json_loads
from agora.types import Report, Theme


def _row_to_theme(row: sqlite3.Row) -> Theme:
    """Convert a raw ``themes`` table row into a :class:`Theme`.

    Parameters
    ----------
    row : sqlite3.Row
        Row fetched from the ``themes`` table.

    Returns
    -------
    Theme
        Reconstructed theme with its JSON quote list decoded.
    """
    return Theme(
        id=row["id"],
        study_id=row["study_id"],
        label=row["label"],
        description=row["description"],
        quotes=json_loads(row["quotes"], []),
        support=int(row["support"]),
        agreement=float(row["agreement"]),
        research_question_ids=json_loads(row["research_question_ids"], []),
    )


def _row_to_report(row: sqlite3.Row) -> Report:
    """Convert a raw ``reports`` table row into a :class:`Report`.

    Parameters
    ----------
    row : sqlite3.Row
        Row fetched from the ``reports`` table.

    Returns
    -------
    Report
        Reconstructed report.
    """
    return Report(
        id=row["id"],
        study_id=row["study_id"],
        markdown=row["markdown"],
        created_at=row["created_at"],
    )


class ThemeStore:
    """CRUD access to the ``themes`` table.

    Parameters
    ----------
    conn : sqlite3.Connection
        Open project database connection.
    """

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def save_many(self, themes: Sequence[Theme]) -> int:
        """Insert or replace a batch of themes.

        Parameters
        ----------
        themes : Sequence[Theme]
            Themes to persist.

        Returns
        -------
        int
            Number of themes written.
        """
        rows = [
            (
                theme.id,
                theme.study_id,
                theme.label,
                theme.description,
                json_dumps(theme.quotes),
                theme.support,
                theme.agreement,
                json_dumps(theme.research_question_ids),
            )
            for theme in themes
        ]
        self._conn.executemany(
            "INSERT OR REPLACE INTO themes"
            "(id, study_id, label, description, quotes, support, agreement, "
            "research_question_ids) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            rows,
        )
        self._conn.commit()
        return len(rows)

    def replace_for_study(
        self, study_id: str, themes: Sequence[Theme], *, commit: bool = True
    ) -> int:
        """Replace all of a study's themes with a fresh coded set, atomically.

        Coding mints new theme ids on every run, so a plain insert would leave
        the previous run's themes behind, inflating coverage and duplicating
        findings. This deletes the study's existing themes and inserts the new
        set in one transaction, so only the latest coding run survives a re-run
        of ``agora study report``.

        Parameters
        ----------
        study_id : str
            Study whose themes are being replaced.
        themes : Sequence[Theme]
            The latest coded themes for the study. May be empty, which clears
            the study's themes.

        Returns
        -------
        int
            Number of themes written.
        """
        rows = [
            (
                theme.id,
                theme.study_id,
                theme.label,
                theme.description,
                json_dumps(theme.quotes),
                theme.support,
                theme.agreement,
                json_dumps(theme.research_question_ids),
            )
            for theme in themes
        ]
        self._conn.execute("DELETE FROM themes WHERE study_id = ?", (study_id,))
        if rows:
            self._conn.executemany(
                "INSERT OR REPLACE INTO themes"
                "(id, study_id, label, description, quotes, support, agreement, "
                "research_question_ids) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                rows,
            )
        if commit:
            self._conn.commit()
        return len(rows)

    def list_by_study(self, study_id: str) -> list[Theme]:
        """Return every theme for a study, ordered by agreement then support.

        Parameters
        ----------
        study_id : str
            Study id to filter by.

        Returns
        -------
        list[Theme]
            Matching themes, highest agreement first, then highest support.
        """
        rows = self._conn.execute(
            "SELECT * FROM themes WHERE study_id = ? ORDER BY agreement DESC, support DESC, id ASC",
            (study_id,),
        ).fetchall()
        return [_row_to_theme(row) for row in rows]

    def list_all(self) -> list[Theme]:
        """Return every theme across all studies, ordered by study then label.

        Returns
        -------
        list[Theme]
            All themes, ordered by ``study_id`` ascending then ``label``
            ascending (with ``id`` as a final tiebreak).
        """
        rows = self._conn.execute(
            "SELECT * FROM themes ORDER BY study_id ASC, label ASC, id ASC"
        ).fetchall()
        return [_row_to_theme(row) for row in rows]


class ReportStore:
    """CRUD access to the ``reports`` table.

    Parameters
    ----------
    conn : sqlite3.Connection
        Open project database connection.
    """

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def save(self, report: Report, *, commit: bool = True) -> str:
        """Insert or replace a single report.

        Parameters
        ----------
        report : Report
            Report to persist.
        commit : bool, optional
            Commit immediately, by default ``True``. Pass ``False`` to stage the
            insert inside a larger transaction the caller commits.

        Returns
        -------
        str
            The stored report id.
        """
        self._conn.execute(
            "INSERT OR REPLACE INTO reports(id, study_id, markdown, created_at) "
            "VALUES (?, ?, ?, ?)",
            (report.id, report.study_id, report.markdown, report.created_at),
        )
        if commit:
            self._conn.commit()
        return report.id

    def get(self, report_id: str) -> Report | None:
        """Fetch a single report by id.

        Parameters
        ----------
        report_id : str
            Report id to look up.

        Returns
        -------
        Report or None
            The report, or ``None`` if no row matches.
        """
        row = self._conn.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
        return _row_to_report(row) if row is not None else None

    def latest_for_study(self, study_id: str) -> Report | None:
        """Fetch the most recently created report for a study.

        Parameters
        ----------
        study_id : str
            Study id to filter by.

        Returns
        -------
        Report or None
            The newest report for the study, or ``None`` if none exist. Reports
            created within the same second (``created_at`` is second-precision)
            are broken by insertion order (``rowid`` descending), so a fast or
            cached re-run deterministically returns the report written last, not
            an arbitrary one ordered by random id.
        """
        row = self._conn.execute(
            "SELECT * FROM reports WHERE study_id = ? ORDER BY created_at DESC, rowid DESC LIMIT 1",
            (study_id,),
        ).fetchone()
        return _row_to_report(row) if row is not None else None
