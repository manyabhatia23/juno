"""SQLite persistence for studies and their interview transcripts.

Two stores wrap the ``studies`` and ``transcripts`` tables defined in
``agora.store.db``. JSON-valued columns (``guide``, ``persona_ids``,
``turns``, ``meta``) cross the boundary through ``json_dumps`` / ``json_loads``.
Every write commits immediately so a crash mid-study leaves durable state.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from agora.store.db import json_dumps, json_loads
from agora.types import Study, StudyKind, Transcript


class StudyStore:
    """Create, read, and update :class:`~agora.types.Study` rows."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        """Bind the store to an open connection.

        Parameters
        ----------
        conn : sqlite3.Connection
            Connection with the Agora schema already applied.
        """
        self.conn = conn

    def create(self, study: Study) -> Study:
        """Insert a study and return it unchanged.

        Parameters
        ----------
        study : Study
            The study to persist.

        Returns
        -------
        Study
            The same study instance, for call chaining.
        """
        self.conn.execute(
            "INSERT INTO studies"
            "(id, kind, goal, guide, persona_ids, status, created_at, meta, research_questions) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                study.id,
                study.kind,
                study.goal,
                json_dumps(study.guide),
                json_dumps(study.persona_ids),
                study.status,
                study.created_at,
                json_dumps(study.meta),
                json_dumps(study.research_questions),
            ),
        )
        self.conn.commit()
        return study

    def get(self, study_id: str) -> Study | None:
        """Return the study with ``study_id`` or ``None`` if absent.

        Parameters
        ----------
        study_id : str
            Identifier of the study to fetch.

        Returns
        -------
        Study or None
            The reconstructed study, or ``None`` when no row matches.
        """
        row = self.conn.execute("SELECT * FROM studies WHERE id = ?", (study_id,)).fetchone()
        return self._row_to_study(row) if row is not None else None

    def list(self) -> list[Study]:
        """Return every study ordered by creation time.

        Returns
        -------
        list of Study
            All persisted studies, oldest first.
        """
        rows = self.conn.execute("SELECT * FROM studies ORDER BY created_at").fetchall()
        return [self._row_to_study(row) for row in rows]

    def set_status(self, study_id: str, status: str) -> None:
        """Update a study's lifecycle status in place.

        Parameters
        ----------
        study_id : str
            Identifier of the study to update.
        status : str
            New status value (e.g. ``"running"``, ``"completed"``).
        """
        self.conn.execute("UPDATE studies SET status = ? WHERE id = ?", (status, study_id))
        self.conn.commit()

    def set_meta(self, study_id: str, meta: dict[str, Any], *, commit: bool = True) -> None:
        """Replace a study's meta bag in place.

        Parameters
        ----------
        study_id : str
            Identifier of the study to update.
        meta : dict
            The full replacement meta mapping (callers merge before saving).
        commit : bool, optional
            Commit immediately, by default ``True``. Pass ``False`` to stage the
            update inside a larger transaction the caller commits, so meta and
            related writes land atomically.
        """
        self.conn.execute("UPDATE studies SET meta = ? WHERE id = ?", (json_dumps(meta), study_id))
        if commit:
            self.conn.commit()

    @staticmethod
    def _row_to_study(row: sqlite3.Row) -> Study:
        """Rebuild a :class:`Study` from a database row.

        Parameters
        ----------
        row : sqlite3.Row
            A row from the ``studies`` table.

        Returns
        -------
        Study
            The reconstructed study.
        """
        kind: StudyKind = row["kind"]
        return Study(
            id=row["id"],
            kind=kind,
            goal=row["goal"],
            guide=json_loads(row["guide"], []),
            persona_ids=json_loads(row["persona_ids"], []),
            status=row["status"],
            created_at=row["created_at"],
            meta=json_loads(row["meta"], {}),
            research_questions=json_loads(row["research_questions"], []),
        )


class TranscriptStore:
    """Persist and read :class:`~agora.types.Transcript` rows."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        """Bind the store to an open connection.

        Parameters
        ----------
        conn : sqlite3.Connection
            Connection with the Agora schema already applied.
        """
        self.conn = conn

    def save(self, transcript: Transcript) -> Transcript:
        """Insert or replace a transcript and return it.

        Parameters
        ----------
        transcript : Transcript
            The transcript to persist; an existing row with the same id is
            overwritten.

        Returns
        -------
        Transcript
            The same transcript instance, for call chaining.
        """
        self.conn.execute(
            "INSERT OR REPLACE INTO "
            "transcripts(id, study_id, persona_id, turns, status, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                transcript.id,
                transcript.study_id,
                transcript.persona_id,
                json_dumps(transcript.turns),
                transcript.status,
                transcript.created_at,
            ),
        )
        self.conn.commit()
        return transcript

    def get(self, transcript_id: str) -> Transcript | None:
        """Return the transcript with ``transcript_id`` or ``None``.

        Parameters
        ----------
        transcript_id : str
            Identifier of the transcript to fetch.

        Returns
        -------
        Transcript or None
            The reconstructed transcript, or ``None`` when no row matches.
        """
        row = self.conn.execute(
            "SELECT * FROM transcripts WHERE id = ?", (transcript_id,)
        ).fetchone()
        return self._row_to_transcript(row) if row is not None else None

    def list_by_study(self, study_id: str) -> list[Transcript]:
        """Return every transcript for a study ordered by creation time.

        Parameters
        ----------
        study_id : str
            Identifier of the parent study.

        Returns
        -------
        list of Transcript
            All transcripts belonging to the study, oldest first.
        """
        rows = self.conn.execute(
            "SELECT * FROM transcripts WHERE study_id = ? ORDER BY created_at",
            (study_id,),
        ).fetchall()
        return [self._row_to_transcript(row) for row in rows]

    @staticmethod
    def _row_to_transcript(row: sqlite3.Row) -> Transcript:
        """Rebuild a :class:`Transcript` from a database row.

        Parameters
        ----------
        row : sqlite3.Row
            A row from the ``transcripts`` table.

        Returns
        -------
        Transcript
            The reconstructed transcript.
        """
        return Transcript(
            id=row["id"],
            study_id=row["study_id"],
            persona_id=row["persona_id"],
            turns=json_loads(row["turns"], []),
            status=row["status"],
            created_at=row["created_at"],
        )
