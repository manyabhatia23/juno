"""SQLite bootstrap and JSON helpers shared by every store module.

One database file per project. All JSON-valued columns are TEXT holding
``json.dumps`` output; use ``json_dumps`` / ``json_loads`` at the boundary.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

_DDL = """
CREATE TABLE IF NOT EXISTS evidence(
  id TEXT PRIMARY KEY,
  source_type TEXT NOT NULL,
  url TEXT,
  title TEXT,
  author_kind TEXT NOT NULL DEFAULT 'unknown',
  license_tier TEXT NOT NULL DEFAULT 'green',
  captured_at TEXT NOT NULL,
  text TEXT NOT NULL,
  meta TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS briefs(
  id TEXT PRIMARY KEY,
  company TEXT NOT NULL,
  markdown TEXT NOT NULL,
  created_at TEXT NOT NULL,
  meta TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS segments(
  id TEXT PRIMARY KEY,
  brief_id TEXT NOT NULL,
  name TEXT NOT NULL,
  description TEXT NOT NULL DEFAULT '',
  jtbd TEXT NOT NULL DEFAULT '',
  meta TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS personas(
  id TEXT PRIMARY KEY,
  version INTEGER NOT NULL DEFAULT 1,
  segment_id TEXT,
  name TEXT NOT NULL,
  profile TEXT NOT NULL,
  provenance TEXT NOT NULL DEFAULT '[]',
  calibration TEXT NOT NULL DEFAULT '{}',
  status TEXT NOT NULL DEFAULT 'draft',
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS studies(
  id TEXT PRIMARY KEY,
  kind TEXT NOT NULL,
  goal TEXT NOT NULL,
  guide TEXT NOT NULL DEFAULT '[]',
  persona_ids TEXT NOT NULL DEFAULT '[]',
  status TEXT NOT NULL DEFAULT 'created',
  created_at TEXT NOT NULL,
  meta TEXT NOT NULL DEFAULT '{}',
  research_questions TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS transcripts(
  id TEXT PRIMARY KEY,
  study_id TEXT NOT NULL,
  persona_id TEXT NOT NULL,
  turns TEXT NOT NULL DEFAULT '[]',
  status TEXT NOT NULL DEFAULT 'running',
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS themes(
  id TEXT PRIMARY KEY,
  study_id TEXT NOT NULL,
  label TEXT NOT NULL,
  description TEXT NOT NULL DEFAULT '',
  quotes TEXT NOT NULL DEFAULT '[]',
  support INTEGER NOT NULL DEFAULT 0,
  agreement REAL NOT NULL DEFAULT 0.0,
  research_question_ids TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS reports(
  id TEXT PRIMARY KEY,
  study_id TEXT NOT NULL,
  markdown TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS llm_cache(
  key TEXT PRIMARY KEY,
  model TEXT NOT NULL,
  response TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS deliverables(
  id TEXT PRIMARY KEY,
  kind TEXT NOT NULL,
  markdown TEXT NOT NULL,
  study_id TEXT,
  gate TEXT NOT NULL DEFAULT '{}',
  meta TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS persona_versions(
  persona_id TEXT NOT NULL,
  version INTEGER NOT NULL,
  snapshot TEXT NOT NULL,
  created_at TEXT NOT NULL,
  PRIMARY KEY (persona_id, version)
);
CREATE TABLE IF NOT EXISTS social_pulses(
  id TEXT PRIMARY KEY,
  query TEXT NOT NULL,
  compare_query TEXT,
  window_days INTEGER NOT NULL DEFAULT 30,
  stats TEXT NOT NULL DEFAULT '{}',
  markdown TEXT NOT NULL,
  evidence_ids TEXT NOT NULL DEFAULT '[]',
  created_at TEXT NOT NULL,
  meta TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS validations(
  id TEXT PRIMARY KEY,
  project_id TEXT NOT NULL DEFAULT '',
  question TEXT NOT NULL,
  scale_min INTEGER NOT NULL DEFAULT 1,
  scale_max INTEGER NOT NULL DEFAULT 5,
  simulated_responses TEXT NOT NULL DEFAULT '[]',
  real_responses TEXT NOT NULL DEFAULT '[]',
  t_stat REAL NOT NULL DEFAULT 0.0,
  t_pvalue REAL NOT NULL DEFAULT 0.0,
  ks_stat REAL NOT NULL DEFAULT 0.0,
  ks_pvalue REAL NOT NULL DEFAULT 0.0,
  same_distribution INTEGER NOT NULL DEFAULT 0,
  n_simulated INTEGER NOT NULL DEFAULT 0,
  n_real INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  meta TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS chats(
  chat_id TEXT NOT NULL,
  persona_id TEXT NOT NULL,
  turn_index INTEGER NOT NULL,
  role TEXT NOT NULL,
  content TEXT NOT NULL,
  evidence_ids TEXT NOT NULL DEFAULT '[]',
  created_at TEXT NOT NULL,
  PRIMARY KEY (chat_id, turn_index)
);
CREATE TABLE IF NOT EXISTS panels(
  id TEXT PRIMARY KEY,
  kind TEXT NOT NULL,
  prompt TEXT NOT NULL,
  persona_ids TEXT NOT NULL DEFAULT '[]',
  result TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL,
  meta TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS ab_tests(
  id TEXT PRIMARY KEY,
  label TEXT NOT NULL,
  variants TEXT NOT NULL DEFAULT '[]',
  persona_ids TEXT NOT NULL DEFAULT '[]',
  result TEXT NOT NULL DEFAULT '{}',
  markdown TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL,
  meta TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS language_phrases(
  id TEXT PRIMARY KEY,
  evidence_id TEXT NOT NULL,
  text TEXT NOT NULL,
  norm TEXT NOT NULL,
  sentiment TEXT NOT NULL,
  segment_id TEXT,
  segment_name TEXT,
  word_count INTEGER NOT NULL,
  created_at TEXT NOT NULL,
  UNIQUE (evidence_id, norm)
);
CREATE TABLE IF NOT EXISTS concepts(
  id TEXT PRIMARY KEY,
  persona_id TEXT NOT NULL,
  brief_id TEXT NOT NULL,
  hook TEXT NOT NULL,
  caption TEXT NOT NULL,
  visual TEXT NOT NULL DEFAULT '',
  format TEXT NOT NULL,
  phrase_ids TEXT NOT NULL DEFAULT '[]',
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS experiments(
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  objective TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'draft',
  hypothesis TEXT NOT NULL DEFAULT '{}',
  design TEXT NOT NULL DEFAULT '{}',
  audience TEXT NOT NULL DEFAULT '{}',
  execution TEXT NOT NULL DEFAULT '{}',
  result TEXT NOT NULL DEFAULT '{}',
  markdown TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  meta TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS experiment_responses(
  id TEXT PRIMARY KEY,
  experiment_id TEXT NOT NULL,
  persona_id TEXT NOT NULL,
  variant TEXT NOT NULL,
  session INTEGER NOT NULL DEFAULT 0,
  repeat INTEGER NOT NULL DEFAULT 0,
  measures TEXT NOT NULL DEFAULT '{}',
  reason TEXT NOT NULL DEFAULT '',
  raw TEXT NOT NULL DEFAULT '{}',
  error TEXT,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS samples(
  id TEXT PRIMARY KEY,
  label TEXT NOT NULL,
  size INTEGER NOT NULL,
  persona_ids TEXT NOT NULL DEFAULT '[]',
  segments TEXT NOT NULL DEFAULT '[]',
  calibration TEXT NOT NULL DEFAULT 'none',
  angle TEXT,
  status TEXT NOT NULL DEFAULT 'building',
  created_at TEXT NOT NULL,
  meta TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS experiment_personas(
  experiment_id TEXT NOT NULL,
  persona_id TEXT NOT NULL,
  version INTEGER NOT NULL,
  name TEXT NOT NULL,
  segment_id TEXT,
  profile TEXT NOT NULL,
  calibration TEXT NOT NULL DEFAULT '{}',
  role TEXT NOT NULL DEFAULT 'respondent',
  origin TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL,
  PRIMARY KEY (experiment_id, persona_id)
);
CREATE INDEX IF NOT EXISTS idx_experiment_responses_experiment
  ON experiment_responses(experiment_id, persona_id, variant);
CREATE INDEX IF NOT EXISTS idx_experiment_responses_persona
  ON experiment_responses(persona_id);
CREATE INDEX IF NOT EXISTS idx_personas_status ON personas(status, segment_id);
CREATE INDEX IF NOT EXISTS idx_concepts_persona ON concepts(persona_id, created_at);
CREATE INDEX IF NOT EXISTS idx_panels_kind ON panels(kind, created_at);
CREATE INDEX IF NOT EXISTS idx_chats_persona ON chats(persona_id, created_at);
CREATE INDEX IF NOT EXISTS idx_social_pulses_query ON social_pulses(query);
CREATE INDEX IF NOT EXISTS idx_transcripts_study ON transcripts(study_id);
CREATE INDEX IF NOT EXISTS idx_segments_brief ON segments(brief_id);
CREATE INDEX IF NOT EXISTS idx_themes_study ON themes(study_id);
CREATE INDEX IF NOT EXISTS idx_personas_segment ON personas(segment_id);
CREATE INDEX IF NOT EXISTS idx_deliverables_kind ON deliverables(kind);
CREATE INDEX IF NOT EXISTS idx_validations_project ON validations(project_id);
"""


# Columns introduced after the initial schema, added idempotently on open.
# Table and column names come from this fixed internal tuple, never user input,
# so the interpolated DDL below carries no injection surface.
_MIGRATIONS: tuple[tuple[str, str, str], ...] = (
    ("studies", "research_questions", "TEXT NOT NULL DEFAULT '[]'"),
    ("themes", "research_question_ids", "TEXT NOT NULL DEFAULT '[]'"),
    ("personas", "role", "TEXT NOT NULL DEFAULT 'panel'"),
    ("personas", "origin", "TEXT NOT NULL DEFAULT ''"),
    ("personas", "kind", "TEXT NOT NULL DEFAULT 'synthetic'"),
    ("segments", "profile", "TEXT NOT NULL DEFAULT '{}'"),
    ("segments", "share", "REAL"),
    ("samples", "kind", "TEXT NOT NULL DEFAULT 'sample'"),
    ("samples", "description", "TEXT NOT NULL DEFAULT ''"),
    ("samples", "updated_at", "TEXT NOT NULL DEFAULT ''"),
)


def _migrate(conn: sqlite3.Connection) -> None:
    """Add columns introduced after a project database was first created.

    ``executescript(_DDL)`` only creates missing tables; it never alters an
    existing one. Each entry adds its column when absent, so older project
    databases gain new fields on the next open without losing data. The check
    is idempotent: a column already present is skipped.

    Parameters
    ----------
    conn : sqlite3.Connection
        Open connection whose schema may predate a newer column.
    """
    for table, column, decl in _MIGRATIONS:
        existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
        if column not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")
    _backfill_roles(conn)


def _backfill_roles(conn: sqlite3.Connection) -> None:
    """Give pre-existing sample respondents their role and origin.

    Respondents built before ``role`` and ``origin`` existed carry status
    ``sample`` and nothing else. They become ``respondent`` rows whose origin
    is the sample that lists them, so the Customers explorer can show where
    they came from. Idempotent: rows with an origin are never touched.
    """
    pending = conn.execute(
        "SELECT COUNT(*) FROM personas WHERE status = 'sample' AND origin = ''"
    ).fetchone()[0]
    if not pending:
        return
    conn.execute("UPDATE personas SET role = 'respondent' WHERE status = 'sample' AND origin = ''")
    for row in conn.execute("SELECT id, persona_ids FROM samples").fetchall():
        for persona_id in json_loads(row["persona_ids"], []):
            conn.execute(
                "UPDATE personas SET origin = ? WHERE id = ? AND origin = ''",
                (f"sample:{row['id']}", persona_id),
            )
    conn.execute("UPDATE samples SET updated_at = created_at WHERE updated_at = ''")


def connect(db_path: str | Path) -> sqlite3.Connection:
    """Open (and initialize) the project database.

    Parameters
    ----------
    db_path : str or Path
        SQLite file path, or ``":memory:"`` for tests.

    Returns
    -------
    sqlite3.Connection
        Connection with ``sqlite3.Row`` row factory and schema applied.
        Opened with ``check_same_thread=False`` and a 30s ``busy_timeout``
        so a single connection can be shared across worker threads (guarded
        by a lock at each call site) and concurrent writers wait rather than
        raise. WAL keeps readers non-blocking.
    """
    if db_path != ":memory:":
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA busy_timeout = 30000")
    conn.executescript(_DDL)
    _migrate(conn)
    conn.commit()
    return conn


def json_dumps(value: Any) -> str:
    """Serialize a JSON-valued field deterministically (sorted keys)."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def json_loads(raw: str | None, default: Any) -> Any:
    """Deserialize a JSON-valued field, returning ``default`` for empty input."""
    if not raw:
        return default
    return json.loads(raw)
