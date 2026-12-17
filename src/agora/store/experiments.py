"""SQLite persistence for Vera's experiments and their respondent-level responses.

``ExperimentStore`` holds one row per experiment. Once an experiment has
started running, its hypothesis, design and audience are frozen:
:meth:`ExperimentStore.save` refuses to change them, so the registered plan
can never drift to fit the data. Name, status, execution notes, result and
report stay editable, because they describe what happened rather than what
was planned.

``ResponseStore`` holds one row per respondent per variant per repeat: the
measures that respondent gave (``{"rating": 4, "click": 1, ...}``), their
one-line reason, the raw model output and any error. :meth:`ResponseStore.matrix`
turns them into the ``{variant: {persona_id: value}}`` shape the statistics
engine takes, collapsing repeats to one value per respondent so a person is
never counted twice.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from agora.store.db import json_dumps, json_loads
from agora.types import Experiment, Persona, new_id, utcnow

FROZEN_FIELDS = ("objective", "hypothesis", "design", "audience")
FROZEN_STATUSES = ("running", "complete", "failed")


def _row_to_experiment(row: sqlite3.Row) -> Experiment:
    return Experiment(
        id=row["id"],
        name=row["name"],
        objective=row["objective"],
        status=row["status"],
        hypothesis=json_loads(row["hypothesis"], {}),
        design=json_loads(row["design"], {}),
        audience=json_loads(row["audience"], {}),
        execution=json_loads(row["execution"], {}),
        result=json_loads(row["result"], {}),
        markdown=row["markdown"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        meta=json_loads(row["meta"], {}),
    )


class ExperimentStore:
    """Create, read and update :class:`~agora.types.Experiment` rows."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        """Bind the store to an open connection with the schema applied."""
        self.conn = conn

    def create(self, experiment: Experiment) -> Experiment:
        """Insert a new experiment (any status) and return it."""
        experiment.updated_at = utcnow()
        self.conn.execute(
            "INSERT INTO experiments (id, name, objective, status, hypothesis, design, "
            "audience, execution, result, markdown, created_at, updated_at, meta) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                experiment.id,
                experiment.name,
                experiment.objective,
                experiment.status,
                json_dumps(experiment.hypothesis),
                json_dumps(experiment.design),
                json_dumps(experiment.audience),
                json_dumps(experiment.execution),
                json_dumps(experiment.result),
                experiment.markdown,
                experiment.created_at,
                experiment.updated_at,
                json_dumps(experiment.meta),
            ),
        )
        self.conn.commit()
        return experiment

    def save(self, experiment: Experiment) -> Experiment:
        """Update an existing experiment.

        Raises
        ------
        KeyError
            If the experiment is unknown.
        ValueError
            If the stored row has left ``draft`` and any frozen field
            (objective, hypothesis, design, audience) would change.
        """
        current = self.get(experiment.id)
        if current is None:
            raise KeyError(f"experiment not found: {experiment.id}")
        if current.status in FROZEN_STATUSES:
            changed = [
                name
                for name in FROZEN_FIELDS
                if getattr(current, name) != getattr(experiment, name)
            ]
            if changed:
                raise ValueError(
                    f"experiment {experiment.id} has run; {', '.join(changed)} cannot change. "
                    "Create a new experiment to test a different plan."
                )
        experiment.updated_at = utcnow()
        self.conn.execute(
            "UPDATE experiments SET name = ?, objective = ?, status = ?, hypothesis = ?, "
            "design = ?, audience = ?, execution = ?, result = ?, markdown = ?, "
            "updated_at = ?, meta = ? WHERE id = ?",
            (
                experiment.name,
                experiment.objective,
                experiment.status,
                json_dumps(experiment.hypothesis),
                json_dumps(experiment.design),
                json_dumps(experiment.audience),
                json_dumps(experiment.execution),
                json_dumps(experiment.result),
                experiment.markdown,
                experiment.updated_at,
                json_dumps(experiment.meta),
                experiment.id,
            ),
        )
        self.conn.commit()
        return experiment

    def get(self, experiment_id: str) -> Experiment | None:
        """Return one experiment, or None if unknown."""
        row = self.conn.execute(
            "SELECT * FROM experiments WHERE id = ?", (experiment_id,)
        ).fetchone()
        return _row_to_experiment(row) if row is not None else None

    def list(self, status: str | None = None) -> list[Experiment]:
        """Return experiments newest first, optionally filtered by status."""
        if status is None:
            rows = self.conn.execute(
                "SELECT * FROM experiments ORDER BY created_at DESC, rowid DESC"
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM experiments WHERE status = ? ORDER BY created_at DESC, rowid DESC",
                (status,),
            ).fetchall()
        return [_row_to_experiment(row) for row in rows]

    def delete(self, experiment_id: str) -> bool:
        """Delete an experiment and its responses; True when a row was removed."""
        ResponseStore(self.conn).delete_for(experiment_id)
        ExperimentPersonaStore(self.conn).delete_for(experiment_id)
        cursor = self.conn.execute("DELETE FROM experiments WHERE id = ?", (experiment_id,))
        self.conn.commit()
        return cursor.rowcount > 0


@dataclass
class Response:
    """One respondent's answers to one variant in one isolated session."""

    id: str
    experiment_id: str
    persona_id: str
    variant: str
    session: int = 0
    repeat: int = 0
    measures: dict[str, float] = field(default_factory=dict)
    reason: str = ""
    raw: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    created_at: str = field(default_factory=utcnow)


def _row_to_response(row: sqlite3.Row) -> Response:
    return Response(
        id=row["id"],
        experiment_id=row["experiment_id"],
        persona_id=row["persona_id"],
        variant=row["variant"],
        session=row["session"],
        repeat=row["repeat"],
        measures=json_loads(row["measures"], {}),
        reason=row["reason"],
        raw=json_loads(row["raw"], {}),
        error=row["error"],
        created_at=row["created_at"],
    )


class ResponseStore:
    """Write and read respondent-level experiment responses."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        """Bind the store to an open connection with the schema applied."""
        self.conn = conn

    def add(self, responses: Iterable[Response]) -> int:
        """Insert responses in one transaction; returns how many were written."""
        rows = [
            (
                response.id or new_id("rsp"),
                response.experiment_id,
                response.persona_id,
                response.variant,
                int(response.session),
                int(response.repeat),
                json_dumps(response.measures),
                response.reason,
                json_dumps(response.raw),
                response.error,
                response.created_at,
            )
            for response in responses
        ]
        self.conn.executemany(
            "INSERT INTO experiment_responses (id, experiment_id, persona_id, variant, session, "
            "repeat, measures, reason, raw, error, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            rows,
        )
        self.conn.commit()
        return len(rows)

    def list(self, experiment_id: str) -> list[Response]:
        """Every response for an experiment, in the order they were written."""
        rows = self.conn.execute(
            "SELECT * FROM experiment_responses WHERE experiment_id = ? ORDER BY rowid",
            (experiment_id,),
        ).fetchall()
        return [_row_to_response(row) for row in rows]

    def delete_for(self, experiment_id: str) -> int:
        """Remove every response of an experiment; returns the count removed."""
        cursor = self.conn.execute(
            "DELETE FROM experiment_responses WHERE experiment_id = ?", (experiment_id,)
        )
        self.conn.commit()
        return cursor.rowcount

    def matrix(
        self,
        experiment_id: str,
        measure: str,
        *,
        metric_type: str,
        persona_ids: Iterable[str] | None = None,
        variants: Iterable[str] | None = None,
        responses: Iterable[Response] | None = None,
    ) -> dict[str, dict[str, float]]:
        """Build ``{variant: {persona_id: value}}`` for one measure.

        Repeats from the same respondent collapse to one value: the mean for
        a continuous measure, the majority (ties count as yes) for a binary
        one. Rows with an error or without the measure are skipped.
        ``persona_ids`` and ``variants`` filter the rows; ``responses`` lets a
        caller reuse rows it already loaded.
        """
        rows = list(responses) if responses is not None else self.list(experiment_id)
        keep_personas = set(persona_ids) if persona_ids is not None else None
        keep_variants = set(variants) if variants is not None else None
        collected: dict[str, dict[str, list[float]]] = {}
        for row in rows:
            if row.error or measure not in row.measures:
                continue
            if keep_personas is not None and row.persona_id not in keep_personas:
                continue
            if keep_variants is not None and row.variant not in keep_variants:
                continue
            value = row.measures[measure]
            if not isinstance(value, int | float) or isinstance(value, bool):
                continue
            collected.setdefault(row.variant, {}).setdefault(row.persona_id, []).append(
                float(value)
            )
        return {
            variant: {pid: _collapse(values, metric_type) for pid, values in by_persona.items()}
            for variant, by_persona in collected.items()
        }


def _collapse(values: list[float], metric_type: str) -> float:
    mean = sum(values) / len(values)
    if metric_type == "binary":
        return 1.0 if mean >= 0.5 else 0.0
    return mean


def response_rows(
    experiment_id: str,
    persona_id: str,
    variant: str,
    *,
    session: int,
    repeat: int,
    measures: Mapping[str, float],
    reason: str = "",
    raw: Mapping[str, Any] | None = None,
    error: str | None = None,
) -> Response:
    """Build one :class:`Response` with a fresh id (a small factory for the engine)."""
    return Response(
        id=new_id("rsp"),
        experiment_id=experiment_id,
        persona_id=persona_id,
        variant=variant,
        session=session,
        repeat=repeat,
        measures=dict(measures),
        reason=reason,
        raw=dict(raw or {}),
        error=error,
    )


class ExperimentPersonaStore:
    """The frozen copy of who took part in an experiment, as they were when it ran.

    Persona rows keep changing (reworks bump the version, promotion changes
    the status), so an analysis that read the live table could drift from
    the run it describes. At execution the engine writes one row per
    respondent here with the exact profile version, calibration record,
    segment and origin used, and every later analysis reads this table first.
    """

    def __init__(self, conn: sqlite3.Connection) -> None:
        """Bind the store to an open connection with the schema applied."""
        self.conn = conn

    def freeze(self, experiment_id: str, personas: Iterable[Persona]) -> int:
        """Replace the snapshot for ``experiment_id`` with ``personas``; returns the count."""
        rows = [
            (
                experiment_id,
                p.id,
                p.version,
                p.name,
                p.segment_id,
                json_dumps(p.profile),
                json_dumps(p.calibration),
                p.role,
                p.origin,
                utcnow(),
            )
            for p in personas
        ]
        self.conn.execute(
            "DELETE FROM experiment_personas WHERE experiment_id = ?", (experiment_id,)
        )
        self.conn.executemany(
            "INSERT INTO experiment_personas (experiment_id, persona_id, version, name, "
            "segment_id, profile, calibration, role, origin, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            rows,
        )
        self.conn.commit()
        return len(rows)

    def list(self, experiment_id: str) -> list[Persona]:
        """The frozen respondents of an experiment, as :class:`Persona` objects."""
        rows = self.conn.execute(
            "SELECT * FROM experiment_personas WHERE experiment_id = ? ORDER BY persona_id",
            (experiment_id,),
        ).fetchall()
        return [
            Persona(
                id=row["persona_id"],
                name=row["name"],
                profile=json_loads(row["profile"], {}),
                segment_id=row["segment_id"],
                version=row["version"],
                calibration=json_loads(row["calibration"], {}),
                status="sample",
                created_at=row["created_at"],
                role=row["role"],
                origin=row["origin"],
            )
            for row in rows
        ]

    def experiments_for(self, persona_id: str) -> list[str]:
        """Ids of the experiments whose frozen audience includes ``persona_id``."""
        rows = self.conn.execute(
            "SELECT experiment_id FROM experiment_personas WHERE persona_id = ? "
            "ORDER BY created_at",
            (persona_id,),
        ).fetchall()
        return [row["experiment_id"] for row in rows]

    def delete_for(self, experiment_id: str) -> None:
        """Drop the snapshot of one experiment."""
        self.conn.execute(
            "DELETE FROM experiment_personas WHERE experiment_id = ?", (experiment_id,)
        )
        self.conn.commit()
