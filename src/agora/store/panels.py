"""SQLite persistence for panel sessions (round tables and reaction walls).

One row per session: ``kind`` is ``"table"`` or ``"wall"``, ``prompt`` holds
the moderator prompt or the concept, and ``result`` the JSON the pipeline
returned (the ordered transcript for a table; reactions plus the code-computed
summary for a wall). Writes commit immediately.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from typing import Any

from agora.store.db import json_dumps, json_loads
from agora.types import new_id, utcnow

PANEL_KINDS = ("table", "wall")


@dataclass
class Panel:
    """One persisted panel session."""

    id: str
    kind: str
    prompt: str
    persona_ids: list[str] = field(default_factory=list)
    result: Any = field(default_factory=dict)
    created_at: str = field(default_factory=utcnow)
    meta: dict[str, Any] = field(default_factory=dict)


def _row_to_panel(row: sqlite3.Row) -> Panel:
    return Panel(
        id=row["id"],
        kind=row["kind"],
        prompt=row["prompt"],
        persona_ids=json_loads(row["persona_ids"], []),
        result=json_loads(row["result"], {}),
        created_at=row["created_at"],
        meta=json_loads(row["meta"], {}),
    )


class PanelStore:
    """Create and read :class:`Panel` rows."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        """Bind the store to an open connection with the schema applied."""
        self.conn = conn

    def create(
        self,
        kind: str,
        prompt: str,
        persona_ids: list[str],
        result: Any,
        meta: dict[str, Any] | None = None,
    ) -> Panel:
        """Persist a finished panel session and return it.

        Raises
        ------
        ValueError
            If ``kind`` is not one of :data:`PANEL_KINDS`.
        """
        if kind not in PANEL_KINDS:
            raise ValueError(f"unknown panel kind {kind!r}; expected one of {PANEL_KINDS}")
        panel = Panel(
            id=new_id("pnl"),
            kind=kind,
            prompt=prompt,
            persona_ids=list(persona_ids),
            result=result,
            meta=dict(meta or {}),
        )
        self.conn.execute(
            "INSERT INTO panels (id, kind, prompt, persona_ids, result, created_at, meta) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                panel.id,
                panel.kind,
                panel.prompt,
                json_dumps(panel.persona_ids),
                json_dumps(panel.result),
                panel.created_at,
                json_dumps(panel.meta),
            ),
        )
        self.conn.commit()
        return panel

    def get(self, panel_id: str) -> Panel | None:
        """Return one panel session, or None if unknown."""
        row = self.conn.execute("SELECT * FROM panels WHERE id = ?", (panel_id,)).fetchone()
        return _row_to_panel(row) if row is not None else None

    def list(self, kind: str | None = None) -> list[Panel]:
        """Return panel sessions newest first, optionally filtered by kind."""
        if kind is None:
            rows = self.conn.execute(
                "SELECT * FROM panels ORDER BY created_at DESC, rowid DESC"
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM panels WHERE kind = ? ORDER BY created_at DESC, rowid DESC",
                (kind,),
            ).fetchall()
        return [_row_to_panel(row) for row in rows]
