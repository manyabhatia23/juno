"""REST routes for Vera's experiments: the catalogue, drafts, samples.

Every route here reads and writes the project database; none of them calls
the model. The run and analysis routes that do the work arrive with the
execution engine and the report, and register onto the same app.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Annotated, Any

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from agora.llm.base import supports_vision
from agora.pipeline import objectives as obj
from agora.pipeline.experiment import (
    estimate_run,
    planned_calls,
    respondent_ids,
    save_variant_image,
    variant_image_dir,
)
from agora.pipeline.experiment_report import TRADITIONAL_DEFAULTS, analyse
from agora.pipeline.objectives import build_experiment, validate_experiment
from agora.pipeline.sample import REUSE_MODES, compatible_samples, estimate_sample, plan_reuse
from agora.pipeline.sample_experiment import SAMPLE_ID, analyse_sample, sample_experiment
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
    # none: build everyone fresh; prefer: fill from compatible existing people
    # first; only: no generation at all.
    reuse: str = Field(default="none", max_length=10)
    # People picked by hand to reuse first, when compatible.
    persona_ids: list[str] = Field(default_factory=list)


class AnalyseBody(BaseModel):
    """Filters and overrides for re-analysing stored responses (no model calls)."""

    variants: list[str] | None = None
    segment_ids: list[str] | None = None
    persona_ids: list[str] | None = None
    metric: str | None = Field(default=None, max_length=40)
    alpha: float | None = Field(default=None, gt=0, lt=1)
    threshold: float | None = Field(default=None, ge=0)
    assumptions: dict[str, float] = Field(default_factory=dict)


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
        "meta": experiment.meta,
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
        "assumptions": dict(TRADITIONAL_DEFAULTS),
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

    @app.get(f"/api/experiments/{SAMPLE_ID}")
    def get_sample_experiment() -> dict[str, Any]:
        """A finished experiment from a packaged fixture: a worked example, never stored."""
        return experiment_payload(sample_experiment(app.state.config))

    @app.post(f"/api/experiments/{SAMPLE_ID}/analyse")
    def sample_experiment_analyse(body: AnalyseBody) -> dict[str, Any]:
        """Filter the sample experiment with the same engine; nothing is written."""
        try:
            return analyse_sample(
                app.state.config,
                variants=body.variants,
                segment_ids=body.segment_ids,
                persona_ids=body.persona_ids,
                metric=body.metric,
                alpha=body.alpha,
                threshold=body.threshold,
                assumptions=body.assumptions,
            )
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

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

    @app.get("/api/experiments/{experiment_id}/estimate")
    def experiment_estimate(experiment_id: str) -> dict[str, Any]:
        """Calls, cost and whether images will be seen, before a run starts."""
        from agora.server import build_llm

        db = conn()
        try:
            experiment = ExperimentStore(db).get(experiment_id)
            if experiment is None:
                raise HTTPException(
                    status_code=404, detail=f"experiment not found: {experiment_id}"
                )
            problems = validate_experiment(experiment)
            try:
                count = len(respondent_ids(db, experiment))
                audience_problem = None
            except ValueError as error:
                count = 0
                audience_problem = str(error)
            try:
                vision = supports_vision(build_llm(app.state.config, db))
            except Exception:  # noqa: BLE001 - no backend configured yet
                vision = False
        finally:
            db.close()
        estimate = estimate_run(experiment, count, app.state.config, vision=vision)
        estimate["problems"] = problems + ([audience_problem] if audience_problem else [])
        estimate["ready"] = not estimate["problems"] and experiment.status == "draft"
        estimate["status"] = experiment.status
        return estimate

    @app.post("/api/experiments/{experiment_id}/run")
    def experiment_run(experiment_id: str) -> dict[str, Any]:
        """Start a draft experiment in the background (uses AI credits)."""
        db = conn()
        try:
            experiment = ExperimentStore(db).get(experiment_id)
            if experiment is None:
                raise HTTPException(
                    status_code=404, detail=f"experiment not found: {experiment_id}"
                )
            if experiment.status != "draft":
                raise HTTPException(
                    status_code=409, detail=f"experiment is {experiment.status}, not a draft"
                )
            problems = validate_experiment(experiment)
            try:
                count = len(respondent_ids(db, experiment))
            except ValueError as error:
                problems.append(str(error))
                count = 0
        finally:
            db.close()
        if problems:
            raise HTTPException(status_code=400, detail=" ".join(problems))
        for job in jobs.list():
            argv = job.get("argv") or []
            if job.get("status") == "running" and argv[:4] == [
                "experiment",
                "run",
                "--experiment-id",
                experiment_id,
            ]:
                return {
                    "job_id": job["id"],
                    "already_running": True,
                    "calls": planned_calls(experiment, count),
                }
        record = jobs.create(["experiment", "run", "--experiment-id", experiment_id], project())
        return {
            "job_id": record["id"],
            "already_running": False,
            "calls": planned_calls(experiment, count),
        }

    @app.post("/api/experiments/{experiment_id}/variants/{letter}/image")
    async def variant_image_upload(
        experiment_id: str, letter: str, file: Annotated[UploadFile, File()]
    ) -> dict[str, Any]:
        """Attach a creative image to a variant of a draft experiment."""
        letter = letter.upper()
        db = conn()
        try:
            store = ExperimentStore(db)
            experiment = store.get(experiment_id)
            if experiment is None:
                raise HTTPException(
                    status_code=404, detail=f"experiment not found: {experiment_id}"
                )
            if experiment.status != "draft":
                raise HTTPException(
                    status_code=409, detail="the plan is frozen; images cannot change"
                )
            variants = experiment.design.get("variants") or []
            target = next((v for v in variants if v.get("letter") == letter), None)
            if target is None:
                raise HTTPException(status_code=404, detail=f"no variant {letter}")
            try:
                target["image"] = save_variant_image(
                    project(), experiment_id, letter, await file.read()
                )
            except ValueError as error:
                raise HTTPException(status_code=400, detail=str(error)) from error
            store.save(experiment)
        finally:
            db.close()
        return experiment_payload(experiment)

    @app.get("/api/experiments/{experiment_id}/variants/{letter}/image")
    def variant_image(experiment_id: str, letter: str) -> FileResponse:
        """Serve a variant's stored creative image."""
        folder = variant_image_dir(project(), experiment_id)
        matches = sorted(folder.glob(f"{letter.upper()}.*")) if folder.is_dir() else []
        if not matches:
            raise HTTPException(status_code=404, detail="no image for this variant")
        return FileResponse(str(matches[0]))

    @app.post("/api/experiments/{experiment_id}/analyse")
    def experiment_analyse(experiment_id: str, body: AnalyseBody) -> dict[str, Any]:
        """Recompute the analysis from stored responses with filters; never calls the model."""
        db = conn()
        try:
            experiment = ExperimentStore(db).get(experiment_id)
            if experiment is None:
                raise HTTPException(
                    status_code=404, detail=f"experiment not found: {experiment_id}"
                )
            if experiment.status not in ("complete", "failed"):
                raise HTTPException(
                    status_code=409, detail=f"experiment is {experiment.status}; no results yet"
                )
            try:
                return analyse(
                    db,
                    experiment,
                    config=app.state.config,
                    variants=body.variants,
                    segment_ids=body.segment_ids,
                    persona_ids=body.persona_ids,
                    metric=body.metric,
                    alpha=body.alpha,
                    threshold=body.threshold,
                    assumptions=body.assumptions,
                )
            except ValueError as error:
                raise HTTPException(status_code=400, detail=str(error)) from error
        finally:
            db.close()

    @app.get("/api/export/experiments/{experiment_id}.docx")
    def experiment_docx(experiment_id: str) -> Response:
        """Cleo's Word copy of an experiment report."""
        from agora.pipeline.deck import render_docx

        db = conn()
        try:
            experiment = ExperimentStore(db).get(experiment_id)
        finally:
            db.close()
        if experiment is None:
            raise HTTPException(status_code=404, detail=f"experiment not found: {experiment_id}")
        if not experiment.markdown:
            raise HTTPException(status_code=409, detail="this experiment has no report yet")
        filename = f"experiment-{experiment.id}.docx"
        return Response(
            render_docx(experiment.name, experiment.markdown),
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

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
        size: int = obj.DEFAULT_RESPONDENTS, calibration: str = "none", reuse: str = "none"
    ) -> dict[str, Any]:
        """Calls and cost to build a sample, before anything runs.

        With ``reuse`` set to ``prefer`` or ``only``, compatible people already
        in the project are counted first and only the shortfall is priced.
        """
        if size < obj.MIN_RESPONDENTS:
            raise HTTPException(
                status_code=400, detail=f"size must be at least {obj.MIN_RESPONDENTS}"
            )
        if reuse not in REUSE_MODES:
            raise HTTPException(status_code=400, detail=f"reuse must be one of {REUSE_MODES}")
        db = conn()
        try:
            from agora.store.research import BriefStore, SegmentStore

            brief = BriefStore(db).latest()
            need_segments = brief is None or not SegmentStore(db).list_by_brief(brief.id)
            try:
                plan = plan_reuse(
                    db,
                    Sample(
                        id="plan",
                        label="",
                        size=size,
                        calibration=calibration,
                        meta={"reuse": reuse},
                    ),
                    brief=brief,
                )
            except ValueError as error:
                raise HTTPException(status_code=400, detail=str(error)) from error
        finally:
            db.close()
        try:
            estimate = estimate_sample(
                size,
                calibration,
                app.state.config,
                need_segments=need_segments,
                reused=plan["reused"],
            )
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        if reuse == "only":
            # Nothing is generated: the shortfall is simply not filled.
            estimate = {
                **estimate_sample(0, calibration, app.state.config),
                "size": size,
                "reused": plan["reused"],
            }
        return {**estimate, "reuse": plan}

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
        if body.reuse not in REUSE_MODES:
            raise HTTPException(status_code=400, detail=f"reuse must be one of {REUSE_MODES}")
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
                meta={"reuse": body.reuse, "reuse_ids": list(dict.fromkeys(body.persona_ids))},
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
