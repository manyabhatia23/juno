"""Persistence tests for the research-question spine.

Covers two things the fresh-schema round trip cannot: that an OLD project
database (created before the spine columns existed) gains the columns on open
via :func:`agora.store.db._migrate`, and that studies and themes round-trip
their new fields through the stores.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from agora.store.db import connect
from agora.store.insights import ReportStore, ThemeStore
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


def _theme(theme_id: str, study_id: str) -> Theme:
    """Build a minimal theme for store rerun tests."""
    return Theme(
        id=theme_id,
        study_id=study_id,
        label=theme_id,
        description="",
        quotes=[],
        support=1,
        agreement=1.0,
    )


def test_replace_for_study_drops_prior_coding_run(conn: sqlite3.Connection) -> None:
    """Re-coding replaces a study's themes wholesale instead of accumulating them.

    Coding mints fresh ids each run, so a plain insert would leave stale themes
    behind and inflate coverage. ``replace_for_study`` must leave only the newest
    set for the target study while other studies are untouched.
    """
    store = ThemeStore(conn)
    # First coding run for stu_a, plus an unrelated study's themes.
    store.save_many([_theme("thm_a1", "stu_a"), _theme("thm_a2", "stu_a")])
    store.save_many([_theme("thm_b1", "stu_b")])

    # Second run mints new ids; replace must not accumulate the old ones.
    store.replace_for_study("stu_a", [_theme("thm_a3", "stu_a")])

    assert [t.id for t in store.list_by_study("stu_a")] == ["thm_a3"]
    # A different study keeps its themes.
    assert [t.id for t in store.list_by_study("stu_b")] == ["thm_b1"]


def test_replace_for_study_with_empty_clears_themes(conn: sqlite3.Connection) -> None:
    """Replacing with an empty set clears the study's themes."""
    store = ThemeStore(conn)
    store.save_many([_theme("thm_c1", "stu_c")])
    store.replace_for_study("stu_c", [])
    assert store.list_by_study("stu_c") == []


def test_report_transaction_rolls_back_on_failure(conn: sqlite3.Connection) -> None:
    """A failure while persisting a re-run leaves the prior themes and meta intact.

    The report handler stages theme replacement plus the mapping-status update in
    one ``with conn`` transaction. If anything raises mid-transaction, SQLite must
    roll back both, so complete coverage can never end up sitting over stale or
    half-written themes.
    """
    StudyStore(conn).create(
        Study(
            id="stu_tx",
            kind="interview",
            goal="g",
            guide=["q"],
            persona_ids=["p1"],
            research_questions=["Q0"],
            meta={"question_mapping": "complete"},
        )
    )
    ThemeStore(conn).save_many([_theme("thm_old", "stu_tx")])

    with pytest.raises(RuntimeError):
        with conn:
            ThemeStore(conn).replace_for_study(
                "stu_tx", [_theme("thm_new", "stu_tx")], commit=False
            )
            StudyStore(conn).set_meta("stu_tx", {"question_mapping": "unavailable"}, commit=False)
            raise RuntimeError("boom mid-transaction")

    assert [t.id for t in ThemeStore(conn).list_by_study("stu_tx")] == ["thm_old"]
    reloaded = StudyStore(conn).get("stu_tx")
    assert reloaded is not None
    assert reloaded.meta.get("question_mapping") == "complete"


def test_latest_report_breaks_same_second_tie_by_insertion(conn: sqlite3.Connection) -> None:
    """Two reports written in the same second resolve to the one inserted last.

    ``created_at`` is second-precision, so a fast or cached re-run can collide.
    The ids here sort so that a lexical ``id DESC`` tiebreak would wrongly pick
    the first-inserted report; insertion-order (``rowid``) must win instead.
    """
    from agora.types import Report

    store = ReportStore(conn)
    stamp = "2026-07-23T12:00:00+00:00"
    store.save(Report(id="rep_zzz_first", study_id="stu_r", markdown="first", created_at=stamp))
    store.save(Report(id="rep_aaa_second", study_id="stu_r", markdown="second", created_at=stamp))

    latest = store.latest_for_study("stu_r")
    assert latest is not None
    assert latest.markdown == "second"
