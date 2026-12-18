"""HTTP routes for the Customers hub: archetypes, people, audiences and history.

Every route reads stored rows and computes in code. None of them calls a
model, so browsing a thousand synthetic customers costs nothing.
"""

from __future__ import annotations

import sqlite3
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Annotated, Any

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field

from agora.pipeline import audience
from agora.pipeline.objectives import MIN_RESPONDENTS
from agora.store.db import connect
from agora.store.experiments import ExperimentPersonaStore, ExperimentStore
from agora.store.personas import PersonaStore
from agora.store.samples import SampleStore
from agora.types import Persona, Sample

MAX_PAGE = 200
# A repeatable query parameter (``?segment_id=a&segment_id=b``).
ListParam = Annotated[list[str], Query()]


class SavedAudienceBody(BaseModel):
    """Body for creating or editing a saved audience."""

    label: str = Field(default="", max_length=120)
    description: str = Field(default="", max_length=600)
    persona_ids: list[str] = Field(default_factory=list)


class PromoteBody(BaseModel):
    """Body for moving a person into or out of the interactive panel."""

    panel: bool = True


def audience_payload(
    sample: Sample,
    *,
    used_by: list[dict[str, Any]],
    present: int | None = None,
    members: Sequence[Persona] = (),
    segment_names: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Serialise an audience with who uses it, its make-up and whether it can still change.

    ``composition`` counts the present members by segment and ``in_panel`` how
    many of them are in the interactive panel, both computed from the rows.
    """
    by_segment: Counter[str | None] = Counter(m.segment_id for m in members)
    names = segment_names or {}
    composition = [
        {
            "segment_id": segment_id,
            "name": names.get(segment_id or "", "No segment") if segment_id else "No segment",
            "count": count,
        }
        for segment_id, count in by_segment.most_common()
    ]
    return {
        "id": sample.id,
        "label": sample.label,
        "description": sample.description,
        "kind": sample.kind,
        "size": sample.size,
        "count": len(sample.persona_ids),
        "present": len(sample.persona_ids) if present is None else present,
        "persona_ids": sample.persona_ids,
        "segments": sample.segments,
        "calibration": sample.calibration,
        "angle": sample.angle,
        "status": sample.status,
        "created_at": sample.created_at,
        "updated_at": sample.updated_at,
        "meta": sample.meta,
        "editable": True,
        "used_by": used_by,
        "composition": composition,
        "in_panel": sum(1 for m in members if m.status == "active"),
    }


def _usage(db: sqlite3.Connection) -> dict[str, list[dict[str, Any]]]:
    """``{sample_id: [experiment summaries]}`` for every experiment that points at a sample."""
    usage: dict[str, list[dict[str, Any]]] = {}
    for experiment in ExperimentStore(db).list():
        audience_plan = experiment.audience or {}
        frozen = (experiment.execution or {}).get("audience") or {}
        sample_id = frozen.get("sample_id") or audience_plan.get("sample_id")
        if not sample_id:
            continue
        usage.setdefault(sample_id, []).append(
            {
                "id": experiment.id,
                "name": experiment.name,
                "status": experiment.status,
                "snapshot": bool(frozen),
            }
        )
    return usage


def register_customer_routes(app: FastAPI) -> None:
    """Attach the Customers routes to ``app``."""

    def project() -> Path:
        return Path(app.state.config.project_dir)

    def conn() -> sqlite3.Connection:
        return connect(project() / "agora.db")

    @app.get("/api/customers")
    def customers(
        q: str = "",
        segment_id: ListParam = [],  # noqa: B006
        role: ListParam = [],  # noqa: B006
        status: ListParam = [],  # noqa: B006
        origin: ListParam = [],  # noqa: B006
        age_band: ListParam = [],  # noqa: B006
        price: ListParam = [],  # noqa: B006
        calibration: str | None = None,
        took_part: str | None = None,
        audience_id: str | None = None,
        sort: str = "name",
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        """Search, filter, sort and page the synthetic customers, with facet counts."""
        if sort not in audience.SORTS:
            raise HTTPException(status_code=400, detail=f"sort must be one of {audience.SORTS}")
        db = conn()
        try:
            return audience.query_people(
                db,
                q=q,
                segment_ids=segment_id,
                roles=role,
                statuses=status,
                origins=origin,
                age_bands=age_band,
                price=price,
                calibration=calibration,
                took_part=took_part,
                audience_id=audience_id,
                sort=sort,
                limit=max(1, min(limit, MAX_PAGE)),
                offset=max(0, offset),
            )
        finally:
            db.close()

    @app.get("/api/customers/archetypes")
    def customer_archetypes() -> list[dict[str, Any]]:
        """Every segment with its computed aggregate profile."""
        db = conn()
        try:
            return audience.archetypes(db)
        finally:
            db.close()

    @app.get("/api/customers/{persona_id}/history")
    def customer_history(persona_id: str) -> dict[str, Any]:
        """Everything one person took part in. Display only; never fed to a prompt."""
        db = conn()
        try:
            if PersonaStore(db).get(persona_id) is None:
                raise HTTPException(status_code=404, detail=f"persona not found: {persona_id}")
            return audience.history(db, persona_id)
        finally:
            db.close()

    @app.post("/api/customers/{persona_id}/panel")
    def customer_panel(persona_id: str, body: PromoteBody) -> dict[str, Any]:
        """Add a respondent to the interactive panel, or take one back out.

        Promotion sets status ``active`` so the square, chats, calls and
        round tables see the person; the role keeps saying they were built
        as a respondent. Only respondents can be demoted, back to ``sample``.
        """
        db = conn()
        try:
            store = PersonaStore(db)
            persona = store.get(persona_id)
            if persona is None:
                raise HTTPException(status_code=404, detail=f"persona not found: {persona_id}")
            if persona.status == "rejected":
                raise HTTPException(
                    status_code=409, detail="this person failed calibration and cannot join"
                )
            if body.panel:
                persona.status = "active"
            else:
                if persona.role != "respondent":
                    raise HTTPException(
                        status_code=409, detail="only experiment respondents can leave the panel"
                    )
                persona.status = "sample"
            store.save(persona)
            return {
                "id": persona.id,
                "status": persona.status,
                "role": persona.role,
                "in_panel": persona.status == "active",
            }
        finally:
            db.close()

    @app.get("/api/audiences")
    def audiences() -> list[dict[str, Any]]:
        """Every audience: generated samples and saved sets, with who uses them."""
        db = conn()
        try:
            usage = _usage(db)
            samples = SampleStore(db).list()
            known = PersonaStore(db).get_many([pid for s in samples for pid in s.persona_ids])
            segment_names = audience._segment_names(db)
            return [
                audience_payload(
                    s,
                    used_by=usage.get(s.id, []),
                    present=sum(1 for pid in s.persona_ids if pid in known),
                    members=[known[pid] for pid in s.persona_ids if pid in known],
                    segment_names=segment_names,
                )
                for s in samples
            ]
        finally:
            db.close()

    @app.post("/api/audiences")
    def create_audience(body: SavedAudienceBody) -> dict[str, Any]:
        """Save a hand-picked audience from existing people."""
        db = conn()
        try:
            ids = _existing(db, body.persona_ids)
            sample = SampleStore(db).create(
                body.label.strip() or f"Audience of {len(ids)}",
                len(ids),
                kind="saved",
                description=body.description.strip(),
                persona_ids=ids,
                status="ready",
                calibration=_calibration_of(db, ids),
            )
            return audience_payload(sample, used_by=[])
        finally:
            db.close()

    @app.put("/api/audiences/{sample_id}")
    def update_audience(sample_id: str, body: SavedAudienceBody) -> dict[str, Any]:
        """Rename an audience or change its members. Finished experiments keep their snapshot."""
        db = conn()
        try:
            store = SampleStore(db)
            sample = store.get(sample_id)
            if sample is None:
                raise HTTPException(status_code=404, detail=f"audience not found: {sample_id}")
            if sample.status == "building":
                raise HTTPException(status_code=409, detail="this sample is still being built")
            ids = _existing(db, body.persona_ids)
            if body.label.strip():
                sample.label = body.label.strip()
            sample.description = body.description.strip()
            sample.persona_ids = ids
            sample.size = max(sample.size, len(ids)) if sample.kind == "sample" else len(ids)
            sample.calibration = (
                _calibration_of(db, ids) if sample.kind == "saved" else sample.calibration
            )
            sample.status = "ready" if ids else sample.status
            store.save(sample)
            return audience_payload(sample, used_by=_usage(db).get(sample.id, []))
        finally:
            db.close()

    @app.post("/api/audiences/{sample_id}/duplicate")
    def duplicate_audience(sample_id: str) -> dict[str, Any]:
        """Copy an audience as a new editable saved set."""
        db = conn()
        try:
            try:
                copy = SampleStore(db).duplicate(sample_id)
            except KeyError as error:
                raise HTTPException(status_code=404, detail=str(error)) from error
            return audience_payload(copy, used_by=[])
        finally:
            db.close()

    @app.delete("/api/audiences/{sample_id}")
    def delete_audience(sample_id: str) -> dict[str, Any]:
        """Delete an audience row. The people stay, and finished experiments keep their snapshot."""
        db = conn()
        try:
            drafts = [e for e in _usage(db).get(sample_id, []) if e["status"] == "draft"]
            if drafts:
                raise HTTPException(
                    status_code=409,
                    detail=f"{len(drafts)} draft experiment(s) still point at this audience",
                )
            if not SampleStore(db).delete(sample_id):
                raise HTTPException(status_code=404, detail=f"audience not found: {sample_id}")
            return {"deleted": sample_id}
        finally:
            db.close()

    @app.get("/api/experiments/{experiment_id}/audience")
    def experiment_audience(experiment_id: str) -> dict[str, Any]:
        """The frozen audience of a run experiment: who took part, as they were then."""
        db = conn()
        try:
            experiment = ExperimentStore(db).get(experiment_id)
            if experiment is None:
                raise HTTPException(
                    status_code=404, detail=f"experiment not found: {experiment_id}"
                )
            frozen = ExperimentPersonaStore(db).list(experiment_id)
            names = audience._segment_names(db)
            samples = audience._sample_names(db)
            return {
                "experiment_id": experiment_id,
                "frozen": bool(frozen),
                "audience": (experiment.execution or {}).get("audience"),
                "people": [
                    audience.person_summary(p, segment_names=names, sample_names=samples)
                    for p in frozen
                ],
                "minimum": MIN_RESPONDENTS,
            }
        finally:
            db.close()


def _existing(db: sqlite3.Connection, persona_ids: list[str]) -> list[str]:
    """The ids among ``persona_ids`` that exist and are usable, in the order given."""
    known = PersonaStore(db).get_many(persona_ids)
    ids = [pid for pid in dict.fromkeys(persona_ids) if pid in known]
    bad = [pid for pid in ids if known[pid].status in ("rejected", "retired")]
    if bad:
        raise HTTPException(
            status_code=400, detail=f"{len(bad)} of these people are rejected or retired"
        )
    return ids


def _calibration_of(db: sqlite3.Connection, persona_ids: list[str]) -> str:
    """The weakest calibration among the members: what the audience can promise."""
    people = PersonaStore(db).get_many(persona_ids)
    modes = {(p.calibration or {}).get("mode") or "none" for p in people.values()}
    if not modes or "none" in modes or None in modes:
        return "none"
    return "light" if "light" in modes else "full"
