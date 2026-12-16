"""REST routes for Vera's experiments: the catalogue, drafts, samples.

Every route here reads and writes the project database; none of them calls
the model. The run and analysis routes that do the work arrive with the
execution engine and the report, and register onto the same app.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from agora.pipeline import objectives as obj
from agora.pipeline.objectives import build_experiment, validate_experiment
from agora.pipeline.sample import compatible_samples, estimate_sample
from agora.pipeline.stats import ALTERNATIVES, DESIGNS
from agora.store.db import connect
from agora.store.experiments import ExperimentStore, ResponseStore
from agora.store.samples import SampleStore
from agora.types import Experiment, Sample


class SampleBody(BaseModel):
    """Body for building an audience sample in the background."""

    label: str = Field(default="", max_length=120)
    size: int = Field(default=obj.DEFAULT_RESPONDENTS, ge=obj.MIN_RESPONDENTS, le=500)
    segments: list[dict[str, Any]] = Field(default_factory=list)
    calibration: str = Field(default="none", max_length=10)
    angle: str | None = Field(default=None, max_length=400)


class ExperimentBody(BaseModel):
    """Body for creating or updating an experiment draft."""

    name: str = Field(default="", max_length=200)
    objective: str = Field(default="clicks", max_length=40)
    hypothesis: dict[str, Any] = Field(default_factory=dict)
    design: dict[str, Any] = Field(default_factory=dict)
    audience: dict[str, Any] = Field(default_factory=dict)


def experiment_payload(experiment: Experiment, *, full: bool = True) -> dict[str, Any]:
    """Serialise an experiment; summaries leave out the result and report."""
    payload: dict[str, Any] = {
        "id": experiment.id,
        "name": experiment.name,
        "objective": experiment.objective,
        "status": experiment.status,
        "hypothesis": experiment.hypothesis,
        "design": experiment.design,
        "audience": experiment.audience,
        "execution": experiment.execution,
        "created_at": experiment.created_at,
        "updated_at": experiment.updated_at,
        "problems": validate_experiment(experiment),
    }
    if full:
        payload["result"] = experiment.result
        payload["markdown"] = experiment.markdown
    return payload


def sample_payload(sample: Sample) -> dict[str, Any]:
    """Serialise a sample row."""
    return {
        "id": sample.id,
        "label": sample.label,
        "size": sample.size,
        "persona_ids": sample.persona_ids,
        "count": len(sample.persona_ids),
        "segments": sample.segments,
        "calibration": sample.calibration,
        "angle": sample.angle,
        "status": sample.status,
        "created_at": sample.created_at,
        "meta": sample.meta,
    }


def catalogue() -> dict[str, Any]:
    """Everything the wizard needs to draw step one without a model call."""
    return {
        "objectives": [
            {
                "key": key,
                "label": spec["label"],
                "description": spec["description"],
                "primary": spec["primary"],
                "measures": obj.objective_measures(key),
                "caveat": spec["caveat"],
            }
            for key, spec in obj.OBJECTIVES.items()
        ],
        "measures": {key: {"key": key, **spec} for key, spec in obj.MEASURES.items()},
        "designs": list(DESIGNS),
        "directions": list(ALTERNATIVES),
        "calibration_modes": list(obj.CALIBRATION_MODES),
        "audience_sources": list(obj.AUDIENCE_SOURCES),
        "min_respondents": obj.MIN_RESPONDENTS,
        "default_respondents": obj.DEFAULT_RESPONDENTS,
        "sample_presets": list(obj.SAMPLE_PRESETS),
        "min_variants": obj.MIN_VARIANTS,
        "max_variants": obj.MAX_VARIANTS,
        "max_repeats": obj.MAX_REPEATS,
    }


def register_experiment_routes(app: FastAPI, jobs: Any) -> None:
    """Attach the experiment and sample routes (uses ``app.state.config`` and ``jobs``)."""

    def project() -> Path:
        return Path(app.state.config.project_dir)

    def conn() -> sqlite3.Connection:
        return connect(project() / "agora.db")

    @app.get("/api/experiments/catalogue")
    def experiment_catalogue() -> dict[str, Any]:
        """Objectives, measures and limits for the wizard."""
        return catalogue()

    @app.get("/api/experiments")
    def list_experiments() -> list[dict[str, Any]]:
        """Every experiment, newest first, without results."""
        db = conn()
        try:
            return [experiment_payload(e, full=False) for e in ExperimentStore(db).list()]
        finally:
            db.close()

    @app.post("/api/experiments")
    def create_experiment(body: ExperimentBody) -> dict[str, Any]:
        """Save a draft. Problems are returned, not raised, so a half-filled step can be kept."""
        experiment = build_experiment(
            name=body.name,
            objective=body.objective,
            hypothesis=body.hypothesis,
            design=body.design,
            audience=body.audience,
        )
        db = conn()
        try:
            ExperimentStore(db).create(experiment)
        finally:
            db.close()
        return experiment_payload(experiment)

    @app.get("/api/experiments/{experiment_id}")
    def get_experiment(experiment_id: str) -> dict[str, Any]:
        """One experiment in full, or 404."""
        db = conn()
        try:
            experiment = ExperimentStore(db).get(experiment_id)
        finally:
            db.close()
        if experiment is None:
            raise HTTPException(status_code=404, detail=f"experiment not found: {experiment_id}")
        return experiment_payload(experiment)

    @app.put("/api/experiments/{experiment_id}")
    def update_experiment(experiment_id: str, body: ExperimentBody) -> dict[str, Any]:
        """Replace a draft's plan. Once run, the plan is frozen and this returns 409."""
        db = conn()
        try:
            store = ExperimentStore(db)
            current = store.get(experiment_id)
            if current is None:
                raise HTTPException(
                    status_code=404, detail=f"experiment not found: {experiment_id}"
                )
            updated = build_experiment(
                name=body.name or current.name,
                objective=body.objective,
                hypothesis=body.hypothesis,
                design=body.design,
                audience=body.audience,
                experiment_id=current.id,
            )
            updated.status = current.status
            updated.execution = current.execution
            updated.result = current.result
            updated.markdown = current.markdown
            updated.created_at = current.created_at
            updated.meta = current.meta
            try:
                store.save(updated)
            except ValueError as error:
                raise HTTPException(status_code=409, detail=str(error)) from error
        finally:
            db.close()
        return experiment_payload(updated)

    @app.delete("/api/experiments/{experiment_id}")
    def delete_experiment(experiment_id: str) -> dict[str, Any]:
        """Delete an experiment and its responses."""
        db = conn()
        try:
            removed = ExperimentStore(db).delete(experiment_id)
        finally:
            db.close()
        if not removed:
            raise HTTPException(status_code=404, detail=f"experiment not found: {experiment_id}")
        return {"deleted": experiment_id}

    @app.get("/api/experiments/{experiment_id}/responses")
    def list_responses(experiment_id: str) -> list[dict[str, Any]]:
        """Every stored respondent-level response, for drill-downs."""
        db = conn()
        try:
            if ExperimentStore(db).get(experiment_id) is None:
                raise HTTPException(
                    status_code=404, detail=f"experiment not found: {experiment_id}"
                )
            rows = ResponseStore(db).list(experiment_id)
        finally:
            db.close()
        return [
            {
                "id": row.id,
                "persona_id": row.persona_id,
                "variant": row.variant,
                "session": row.session,
                "repeat": row.repeat,
                "measures": row.measures,
                "reason": row.reason,
                "error": row.error,
                "created_at": row.created_at,
            }
            for row in rows
        ]

    @app.get("/api/samples/estimate")
    def sample_estimate(
        size: int = obj.DEFAULT_RESPONDENTS, calibration: str = "none"
    ) -> dict[str, Any]:
        """Calls and cost to build a sample, before anything runs."""
        if size < obj.MIN_RESPONDENTS:
            raise HTTPException(
                status_code=400, detail=f"size must be at least {obj.MIN_RESPONDENTS}"
            )
        db = conn()
        try:
            from agora.store.research import BriefStore, SegmentStore

            brief = BriefStore(db).latest()
            need_segments = brief is None or not SegmentStore(db).list_by_brief(brief.id)
        finally:
            db.close()
        try:
            return estimate_sample(size, calibration, app.state.config, need_segments=need_segments)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    @app.get("/api/samples/compatible")
    def samples_compatible(
        size: int = obj.DEFAULT_RESPONDENTS,
        calibration: str | None = None,
        angle: str | None = None,
    ) -> list[dict[str, Any]]:
        """Ready samples that could serve a new experiment, best fit first."""
        db = conn()
        try:
            samples = SampleStore(db).list()
        finally:
            db.close()
        return compatible_samples(samples, size=size, calibration=calibration, angle=angle)

    @app.post("/api/samples")
    def create_sample(body: SampleBody) -> dict[str, Any]:
        """Create a sample row and build it in the background (uses AI credits)."""
        if body.calibration not in obj.CALIBRATION_MODES:
            raise HTTPException(status_code=400, detail="unknown calibration mode")
        for quota in body.segments:
            share = quota.get("share", 1)
            if not isinstance(share, int | float) or share < 0:
                raise HTTPException(status_code=400, detail="segment shares must be numbers")
        db = conn()
        try:
            sample = SampleStore(db).create(
                body.label.strip() or f"Sample of {body.size}",
                body.size,
                segments=body.segments,
                calibration=body.calibration,
                angle=body.angle,
            )
        finally:
            db.close()
        record = jobs.create(["experiment", "sample", "--sample-id", sample.id], project())
        return {"sample": sample_payload(sample), "job_id": record["id"]}

    @app.get("/api/samples")
    def list_samples() -> list[dict[str, Any]]:
        """Every audience sample, newest first."""
        db = conn()
        try:
            return [sample_payload(s) for s in SampleStore(db).list()]
        finally:
            db.close()

    @app.get("/api/samples/{sample_id}")
    def get_sample(sample_id: str) -> dict[str, Any]:
        """One sample, or 404."""
        db = conn()
        try:
            sample = SampleStore(db).get(sample_id)
        finally:
            db.close()
        if sample is None:
            raise HTTPException(status_code=404, detail=f"sample not found: {sample_id}")
        return sample_payload(sample)
