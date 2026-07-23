"""Persistence tests for the research-question spine.

Covers two things the fresh-schema round trip cannot: that an OLD project
database (created before the spine columns existed) gains the columns on open
via :func:`agora.store.db._migrate`, and that studies and themes round-trip
their new fields through the stores.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from agora.store.db import connect
from agora.store.insights import ThemeStore
from agora.store.studies import StudyStore
from agora.types import Study, Theme

# Minimal pre-spine schema: studies without ``research_questions`` and themes
# without ``research_question_ids``. Mirrors the columns those tables shipped
# with before the spine was added.
_OLD_DDL = """
CREATE TABLE studies(
  id TEXT PRIMARY KEY,
  kind TEXT NOT NULL,
  goal TEXT NOT NULL,
  guide TEXT NOT NULL DEFAULT '[]',
  persona_ids TEXT NOT NULL DEFAULT '[]',
  status TEXT NOT NULL DEFAULT 'created',
  created_at TEXT NOT NULL,
  meta TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE themes(
  id TEXT PRIMARY KEY,
  study_id TEXT NOT NULL,
  label TEXT NOT NULL,
  description TEXT NOT NULL DEFAULT '',
  quotes TEXT NOT NULL DEFAULT '[]',
  support INTEGER NOT NULL DEFAULT 0,
  agreement REAL NOT NULL DEFAULT 0.0
);
"""


def _column_names(conn: sqlite3.Connection, table: str) -> set[str]:
    """Return the set of column names currently on ``table``."""
    return {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}


def test_open_migrates_old_database_and_reads_legacy_rows(tmp_path: Path) -> None:
    """Opening a pre-spine database adds the columns and legacy rows default to []."""
    db_path = tmp_path / "legacy.db"
    legacy = sqlite3.connect(str(db_path))
    legacy.row_factory = sqlite3.Row
    legacy.executescript(_OLD_DDL)
    legacy.execute(
        "INSERT INTO studies(id, kind, goal, guide, persona_ids, status, created_at, meta) "
        "VALUES ('stu_old', 'interview', 'legacy goal', '[]', '[]', 'created', '2020-01-01', '{}')",
    )
    legacy.execute(
        "INSERT INTO themes(id, study_id, label, description, quotes, support, agreement) "
        "VALUES ('thm_old', 'stu_old', 'Legacy theme', '', '[]', 2, 0.5)",
    )
    legacy.commit()
    legacy.close()

    conn = connect(db_path)
    try:
        assert "research_questions" in _column_names(conn, "studies")
        assert "research_question_ids" in _column_names(conn, "themes")

        study = StudyStore(conn).get("stu_old")
        assert study is not None
        assert study.research_questions == []

        theme = ThemeStore(conn).list_by_study("stu_old")[0]
        assert theme.research_question_ids == []
    finally:
        conn.close()


def test_migrate_is_idempotent_on_second_open(tmp_path: Path) -> None:
    """A second open does not attempt to re-add existing columns."""
    db_path = tmp_path / "twice.db"
    connect(db_path).close()
    # Would raise "duplicate column name" if the migration were not guarded.
    conn = connect(db_path)
    try:
        assert "research_questions" in _column_names(conn, "studies")
    finally:
        conn.close()


def test_study_round_trips_research_questions(conn: sqlite3.Connection) -> None:
    """A study persists and reloads its research questions verbatim."""
    questions = ["What drives willingness to pay?", "What blocks adoption?"]
    StudyStore(conn).create(
        Study(
            id="stu_rq",
            kind="interview",
            goal="pricing and adoption",
            guide=["How do you decide?", "What stops you?"],
            persona_ids=["per_a", "per_b"],
            research_questions=questions,
        )
    )
    loaded = StudyStore(conn).get("stu_rq")
    assert loaded is not None
    assert loaded.research_questions == questions


def test_theme_round_trips_research_question_ids(conn: sqlite3.Connection) -> None:
    """A theme persists and reloads its research-question index mapping."""
    ThemeStore(conn).save_many(
        [
            Theme(
                id="thm_rq",
                study_id="stu_rq",
                label="Price anchoring",
                description="Buyers anchor on a competitor price.",
                quotes=[],
                support=3,
                agreement=0.67,
                research_question_ids=[0, 1],
            )
        ]
    )
    loaded = ThemeStore(conn).list_by_study("stu_rq")[0]
    assert loaded.research_question_ids == [0, 1]
