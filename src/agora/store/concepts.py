"""SQLite persistence for Nora's Instagram concepts.

One row per concept, tied to the persona it targets and the brief it was
grounded in, with the language-bank phrase ids it provably reuses. Writes
commit immediately.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from typing import Any

from agora.store.db import json_dumps, json_loads
from agora.types import new_id, utcnow


def _row(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    data["phrase_ids"] = json_loads(data["phrase_ids"], [])
    return data


class ConceptStore:
    """Save and read concepts."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        """Bind the store to an open connection with the schema applied."""
        self.conn = conn

    def save_many(
        self, persona_id: str, brief_id: str, concepts: Iterable[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Persist concepts for one persona and brief; return them with ids."""
        saved: list[dict[str, Any]] = []
        for concept in concepts:
            row = {
                "id": new_id("cpt"),
                "persona_id": persona_id,
                "brief_id": brief_id,
                "hook": concept["hook"],
                "caption": concept["caption"],
                "visual": concept.get("visual", ""),
                "format": concept["format"],
                "phrase_ids": list(concept.get("phrase_ids", [])),
                "created_at": utcnow(),
            }
            self.conn.execute(
                "INSERT INTO concepts (id, persona_id, brief_id, hook, caption, visual, format, "
                "phrase_ids, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    row["id"], row["persona_id"], row["brief_id"], row["hook"], row["caption"],
                    row["visual"], row["format"], json_dumps(row["phrase_ids"]), row["created_at"],
                ),
            )
            saved.append(row)
        self.conn.commit()
        return saved

    def get(self, concept_id: str) -> dict[str, Any] | None:
        """Return one concept, or None if unknown."""
        row = self.conn.execute("SELECT * FROM concepts WHERE id = ?", (concept_id,)).fetchone()
        return _row(row) if row is not None else None

    def list(self, persona_id: str | None = None) -> list[dict[str, Any]]:
        """Return concepts newest first, optionally for one persona."""
        if persona_id:
            rows = self.conn.execute(
                "SELECT * FROM concepts WHERE persona_id = ? ORDER BY created_at DESC, rowid DESC",
                (persona_id,),
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM concepts ORDER BY created_at DESC, rowid DESC"
            ).fetchall()
        return [_row(row) for row in rows]
