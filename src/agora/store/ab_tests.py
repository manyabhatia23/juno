"""SQLite persistence for Vera A/B tests.

One row per test: the variant texts, the panel, the full result dict from
:func:`agora.pipeline.ab_test.ab_test` (every per-persona rating plus the
code-computed stats), and the rendered markdown report. Writes commit
immediately.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from typing import Any

from agora.store.db import json_dumps, json_loads
from agora.types import new_id, utcnow


@dataclass
class ABTest:
    """One persisted A/B test."""

    id: str
    label: str
    variants: list[str]
    persona_ids: list[str] = field(default_factory=list)
    result: dict[str, Any] = field(default_factory=dict)
    markdown: str = ""
    created_at: str = field(default_factory=utcnow)
    meta: dict[str, Any] = field(default_factory=dict)


def _row_to_test(row: sqlite3.Row) -> ABTest:
    return ABTest(
        id=row["id"],
        label=row["label"],
        variants=json_loads(row["variants"], []),
        persona_ids=json_loads(row["persona_ids"], []),
        result=json_loads(row["result"], {}),
        markdown=row["markdown"],
        created_at=row["created_at"],
        meta=json_loads(row["meta"], {}),
    )


class ABTestStore:
    """Create and read :class:`ABTest` rows."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        """Bind the store to an open connection with the schema applied."""
        self.conn = conn

    def create(
        self,
        result: dict[str, Any],
        markdown: str,
        meta: dict[str, Any] | None = None,
    ) -> ABTest:
        """Persist a finished test built from an ``ab_test`` result dict."""
        test = ABTest(
            id=new_id("abt"),
            label=str(result.get("label", "A/B test")),
            variants=[variant["text"] for variant in result.get("variants", [])],
            persona_ids=[member["persona_id"] for member in result.get("panel", [])],
            result=result,
            markdown=markdown,
            meta=dict(meta or {}),
        )
        self.conn.execute(
            "INSERT INTO ab_tests (id, label, variants, persona_ids, result, markdown, "
            "created_at, meta) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                test.id,
                test.label,
                json_dumps(test.variants),
                json_dumps(test.persona_ids),
                json_dumps(test.result),
                test.markdown,
                test.created_at,
                json_dumps(test.meta),
            ),
        )
        self.conn.commit()
        return test

    def get(self, test_id: str) -> ABTest | None:
        """Return one test, or None if unknown."""
        row = self.conn.execute("SELECT * FROM ab_tests WHERE id = ?", (test_id,)).fetchone()
        return _row_to_test(row) if row is not None else None

    def list(self) -> list[ABTest]:
        """Return every test, newest first."""
        rows = self.conn.execute(
            "SELECT * FROM ab_tests ORDER BY created_at DESC, rowid DESC"
        ).fetchall()
        return [_row_to_test(row) for row in rows]
