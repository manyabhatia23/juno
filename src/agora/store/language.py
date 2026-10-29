"""SQLite persistence for the language bank (verbatim consumer phrases).

Each row is one guarded phrase with the evidence row it was copied from. A
phrase is unique per ``(evidence_id, lowercased text)``, so re-running the
extraction adds only new phrases. Writes commit immediately.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from typing import Any

from agora.types import new_id, utcnow


class LanguageStore:
    """Add and read language-bank phrases."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        """Bind the store to an open connection with the schema applied."""
        self.conn = conn

    def add_many(self, phrases: Iterable[dict[str, Any]]) -> int:
        """Insert guarded phrases, skipping duplicates; return how many were new."""
        inserted = 0
        for phrase in phrases:
            cursor = self.conn.execute(
                "INSERT OR IGNORE INTO language_phrases (id, evidence_id, text, norm, sentiment, "
                "segment_id, segment_name, word_count, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    new_id("lph"),
                    phrase["evidence_id"],
                    phrase["text"],
                    phrase["text"].lower(),
                    phrase["sentiment"],
                    phrase.get("segment_id"),
                    phrase.get("segment_name"),
                    int(phrase["word_count"]),
                    utcnow(),
                ),
            )
            inserted += cursor.rowcount
        self.conn.commit()
        return inserted

    def list(
        self,
        *,
        sentiment: str | None = None,
        segment: str | None = None,
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        """Return phrases, oldest first, optionally filtered.

        Parameters
        ----------
        sentiment : str or None
            Keep only this sentiment.
        segment : str or None
            Keep only phrases whose segment id or name matches (case-insensitive).
        limit : int or None
            Maximum rows.
        """
        query = "SELECT * FROM language_phrases WHERE 1 = 1"
        params: list[Any] = []
        if sentiment:
            query += " AND sentiment = ?"
            params.append(sentiment.lower())
        if segment:
            query += " AND (segment_id = ? OR LOWER(segment_name) = ?)"
            params += [segment, segment.lower()]
        query += " ORDER BY created_at, rowid"
        if limit:
            query += " LIMIT ?"
            params.append(int(limit))
        return [dict(row) for row in self.conn.execute(query, params).fetchall()]

    def get_many(self, phrase_ids: Iterable[str]) -> list[dict[str, Any]]:
        """Return the phrases with the given ids, in the order asked, skipping unknowns."""
        rows = []
        for phrase_id in phrase_ids:
            row = self.conn.execute(
                "SELECT * FROM language_phrases WHERE id = ?", (phrase_id,)
            ).fetchone()
            if row is not None:
                rows.append(dict(row))
        return rows

    def count(self) -> int:
        """Return the number of phrases in the bank."""
        return int(self.conn.execute("SELECT COUNT(*) AS n FROM language_phrases").fetchone()["n"])
