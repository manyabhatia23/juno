"""Run an experiment: every respondent judges every variant in an isolated session.

Each (respondent, variant) pair is one stateless model call with the same
persona system prompt and nothing about any other variant, so version A can
never colour the answer to version B. That isolation holds in both designs:

- ``paired``: every respondent sees every variant, one session each, in an
  order shuffled per respondent from the experiment's seed.
- ``independent``: each respondent is assigned to one variant at random,
  stratified by segment so the groups have the same mix, again from the seed.

Repeats (``design.repeats``) ask the same respondent the same question more
than once; the store averages them into one value per person before any
test, so a respondent is never counted twice.

Images: a variant can carry a picture. When the backend can see images (the
API client), the picture is sent alongside the copy and the run is marked
``vision: true``. When it cannot (the Claude CLI), the respondent reads the
analyst's one-line description of the image instead and the run is marked
``vision: false`` with the reason, so a report never implies the model saw
something it did not.

Everything numeric in a response is validated in code: a yes/no answer that
is not a boolean, or a scaled answer outside its scale, is dropped rather
than repaired. Nothing here computes a statistic; that is the report's job.
"""

from __future__ import annotations

import base64
import io
import random
import sqlite3
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from agora.config import Config
from agora.llm.base import LLM, LLMError, check_required_keys, extract_json, supports_vision
from agora.parallel import parallel_map
from agora.pipeline.interview import _respondent_system
from agora.pipeline.objectives import (
    MIN_RESPONDENTS,
    measure_spec,
    objective_measures,
    validate_experiment,
)
from agora.pricing import estimate_cost
from agora.prompting import RESPONDENT_RULES, fence_data, render_prompt
from agora.store.experiments import (
    ExperimentPersonaStore,
    ExperimentStore,
    Response,
    ResponseStore,
    response_rows,
)
from agora.store.personas import PersonaStore
from agora.store.samples import SampleStore
from agora.types import Experiment, Persona, utcnow

IMAGE_MAX_BYTES = 15 * 1024 * 1024
IMAGE_TYPES = {"jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp", "gif": "image/gif"}
INTERACTION_PARTS = ("like", "comment", "save", "share")
VISION_FALLBACK_NOTE = (
    "The model backend cannot view images, so respondents judged each image from "
    "the analyst's written description, not the picture itself."
)
_TRUE = {"true", "yes", "y", "1"}
_FALSE = {"false", "no", "n", "0"}


# ------------------------------------------------------------------ images


def variant_image_dir(project_dir: Path, experiment_id: str) -> Path:
    """Folder holding an experiment's uploaded creatives."""
    return Path(project_dir) / "experiments" / experiment_id


def save_variant_image(project_dir: Path, experiment_id: str, letter: str, data: bytes) -> str:
    """Validate and store an uploaded creative; returns the relative path to record.

    Raises
    ------
    ValueError
        When the bytes are empty, too large, or not a JPG, PNG, WebP or GIF.
    """
    from PIL import Image

    if not data or len(data) > IMAGE_MAX_BYTES:
        raise ValueError("that file is empty or larger than 15 MB")
    try:
        with Image.open(io.BytesIO(data)) as picture:
            picture.verify()
            kind = (picture.format or "").lower()
    except Exception as error:  # noqa: BLE001 - any unreadable file
        raise ValueError("that is not an image we can read (use JPG, PNG, WebP or GIF)") from error
    if kind not in IMAGE_TYPES:
        raise ValueError("use a JPG, PNG, WebP or GIF image")
    folder = variant_image_dir(project_dir, experiment_id)
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{letter}.{'jpg' if kind == 'jpeg' else kind}"
    for stale in folder.glob(f"{letter}.*"):
        stale.unlink()
    (folder / name).write_bytes(data)
    return f"experiments/{experiment_id}/{name}"


def load_variant_image(project_dir: Path, relative: str) -> dict[str, str] | None:
    """Read a stored creative as an API image block, or ``None`` when missing."""
    path = (Path(project_dir) / relative).resolve()
    root = (Path(project_dir) / "experiments").resolve()
    if root not in path.parents or not path.is_file():
        return None
    suffix = path.suffix.lower().lstrip(".")
    media = IMAGE_TYPES.get("jpeg" if suffix == "jpg" else suffix)
    if media is None:
        return None
    return {"media_type": media, "data": base64.b64encode(path.read_bytes()).decode("ascii")}


# ---------------------------------------------------------------- planning


def respondent_ids(conn: sqlite3.Connection, experiment: Experiment) -> list[str]:
    """Resolve the experiment's audience to persona ids, in a stable order.

    Raises
    ------
    ValueError
        When the sample is missing or not ready, or the audience is too small.
    """
    audience = experiment.audience or {}
    source = audience.get("source", "sample")
    if source == "sample":
        sample_id = audience.get("sample_id")
        sample = SampleStore(conn).get(sample_id) if sample_id else None
        if sample is None:
            raise ValueError("choose or build an audience sample first")
        if sample.status != "ready":
            raise ValueError(f"sample {sample.id} is {sample.status}, not ready")
        ids = list(sample.persona_ids)
    elif source == "active":
        ids = [p.id for p in PersonaStore(conn).list(status="active")]
    else:
        ids = [str(i) for i in audience.get("persona_ids") or []]
    size = int(audience.get("size") or len(ids))
    ids = ids[: max(size, MIN_RESPONDENTS)] if len(ids) > size else ids
    if len(ids) < MIN_RESPONDENTS:
        raise ValueError(
            f"only {len(ids)} respondents available; an experiment needs at least {MIN_RESPONDENTS}"
        )
    return ids


def assign(experiment: Experiment, personas: Sequence[Persona]) -> dict[str, list[str]]:
    """Decide which variants each respondent sees, and in what order.

    Returns ``{persona_id: [letters]}``. Paired designs give every respondent
    every letter, shuffled per respondent from the seed when
    ``randomise_order`` is on (otherwise rotated by one place per respondent,
    like Vera's quick test). Independent designs give each respondent one
    letter, assigned within each segment so every segment is spread evenly
    across the variants.
    """
    design = experiment.design or {}
    letters = [v["letter"] for v in design.get("variants") or []]
    seed = int(design.get("seed") or 0)
    rng = random.Random(f"{experiment.id}:{seed}")
    plan: dict[str, list[str]] = {}
    if design.get("kind", "paired") == "paired":
        for index, persona in enumerate(personas):
            order = list(letters)
            if design.get("randomise_order", True):
                rng.shuffle(order)
            else:
                shift = index % len(order)
                order = order[shift:] + order[:shift]
            plan[persona.id] = order
        return plan
    by_segment: dict[str | None, list[Persona]] = {}
    for persona in personas:
        by_segment.setdefault(persona.segment_id, []).append(persona)
    for members in by_segment.values():
        shuffled = list(members)
        rng.shuffle(shuffled)
        start = rng.randrange(len(letters))
        for offset, persona in enumerate(shuffled):
            plan[persona.id] = [letters[(start + offset) % len(letters)]]
    return plan


def planned_calls(experiment: Experiment, respondents: int) -> int:
    """Model calls in a run: respondents x variants (paired) or respondents alone, x repeats."""
    design = experiment.design or {}
    variants = len(design.get("variants") or [])
    repeats = int(design.get("repeats") or 1)
    per_respondent = variants if design.get("kind", "paired") == "paired" else 1
    return respondents * per_respondent * repeats


def estimate_run(
    experiment: Experiment, respondents: int, config: Config, *, vision: bool
) -> dict[str, Any]:
    """Calls and cost of running an experiment, before it starts."""
    calls = planned_calls(experiment, respondents)
    has_images = any(v.get("image") for v in (experiment.design or {}).get("variants") or [])
    kind = "vision" if (vision and has_images) else "respondent"
    cost = estimate_cost({kind: calls}, config)
    return {
        "respondents": respondents,
        "calls": calls,
        "vision": bool(vision and has_images),
        "has_images": has_images,
        **cost,
    }


# --------------------------------------------------------------- eliciting


def _questions(keys: Sequence[str], kpis: list[dict[str, Any]]) -> list[dict[str, Any]]:
    specs = []
    for key in keys:
        spec = measure_spec(key, kpis)
        if spec is None or not spec.get("question"):
            continue  # derived measures such as "interaction" are computed in code
        specs.append(spec)
    return specs


def _render_questions(specs: Sequence[dict[str, Any]]) -> str:
    lines = []
    for index, spec in enumerate(specs, start=1):
        if spec["type"] == "binary":
            kind = "true or false"
        else:
            low, high = spec["scale"]
            kind = f"a whole number from {low:g} to {high:g}"
        lines.append(f"{index}. [{spec['key']}] {spec['question']} ({kind})")
    return "\n".join(lines)


def _render_creative(variant: dict[str, Any], *, vision: bool) -> tuple[str, str]:
    parts = []
    text = str(variant.get("text") or "").strip()
    if text:
        parts.append(fence_data(text, "CREATIVE_COPY"))
    description = str(variant.get("image_description") or "").strip()
    note = ""
    if variant.get("image"):
        if vision:
            note = "The image above is part of what you are shown."
            if description:
                parts.append(fence_data(description, "IMAGE_CAPTION"))
        else:
            parts.append(fence_data(description or "(no description)", "IMAGE_DESCRIPTION"))
            note = (
                "You cannot see the picture itself; the description above says what it shows. "
                "Judge the idea as described."
            )
    return "\n\n".join(parts), note


def parse_answers(raw: Any, specs: Sequence[dict[str, Any]]) -> tuple[dict[str, float], str]:
    """Validate a respondent's JSON: binary answers to 0/1, scaled answers within scale.

    Invalid or missing answers are left out. Returns the measures and the
    reason text.
    """
    if not isinstance(raw, dict):
        raise LLMError("response is not a JSON object")
    answers = raw.get("answers")
    if not isinstance(answers, dict):
        raise LLMError("answers is not an object")
    measures: dict[str, float] = {}
    for spec in specs:
        value = answers.get(spec["key"])
        if spec["type"] == "binary":
            parsed = _as_binary(value)
        else:
            parsed = _as_scaled(value, spec["scale"])
        if parsed is not None:
            measures[spec["key"]] = parsed
    parts = [measures.get(part) for part in INTERACTION_PARTS]
    if any(p is not None for p in parts):
        measures["interaction"] = 1.0 if any(p == 1.0 for p in parts) else 0.0
    return measures, str(raw.get("reason", "")).strip()


def _as_binary(value: Any) -> float | None:
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    if isinstance(value, int | float) and value in (0, 1):
        return float(value)
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in _TRUE:
            return 1.0
        if lowered in _FALSE:
            return 0.0
    return None


def _as_scaled(value: Any, scale: Sequence[float]) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, str):
        try:
            value = float(value.strip())
        except ValueError:
            return None
    if not isinstance(value, int | float):
        return None
    number = float(value)
    if not number.is_integer() or not scale[0] <= number <= scale[1]:
        return None
    return number


def elicit(
    llm: LLM,
    persona: Persona,
    variant: dict[str, Any],
    specs: Sequence[dict[str, Any]],
    *,
    image: dict[str, str] | None = None,
) -> tuple[dict[str, float], str, Any]:
    """One isolated session: a persona judges one variant and answers the questions.

    Returns the validated measures, the reason and the raw JSON. ``image`` is
    sent to the model only when the backend supports vision.
    """
    creative, image_note = _render_creative(variant, vision=image is not None)
    prompt = render_prompt(
        "experiment_response",
        untrusted_rules=RESPONDENT_RULES,
        creative=creative,
        image_note=image_note,
        questions=_render_questions(specs),
    )
    system = _respondent_system(persona)
    if image is not None and supports_vision(llm):
        text = llm.complete_with_images(prompt, [image], system=system, role="respondent")
        raw = extract_json(text)
        check_required_keys(raw, ("answers",))
    else:
        raw = llm.complete_json(
            prompt, system=system, role="respondent", required_keys=("answers",)
        )
    measures, reason = parse_answers(raw, specs)
    return measures, reason, raw


# ----------------------------------------------------------------- running


def run_experiment(
    llm: LLM,
    conn: sqlite3.Connection,
    experiment: Experiment,
    *,
    project_dir: Path,
    config: Config | None = None,
    progress: Callable[[str], None] | None = None,
) -> Experiment:
    """Execute a draft experiment end to end and store every response.

    The experiment must validate and be in ``draft``. Its status becomes
    ``running`` (freezing the plan) and then ``complete`` or ``failed``. The
    analysis is not computed here; the report module reads the stored
    responses.

    Raises
    ------
    ValueError
        When the plan has problems, the status is not draft, or the audience
        cannot be resolved. The experiment is marked ``failed`` with the
        reason when it had already started.
    """
    say = progress or (lambda line: None)
    store = ExperimentStore(conn)
    if experiment.status != "draft":
        raise ValueError(f"experiment is {experiment.status}; only a draft can run")
    problems = validate_experiment(experiment)
    if problems:
        raise ValueError("fix the plan first: " + " ".join(problems))
    ids = respondent_ids(conn, experiment)
    personas_store = PersonaStore(conn)
    personas = [p for p in (personas_store.get(i) for i in ids) if p is not None]
    if len(personas) < MIN_RESPONDENTS:
        raise ValueError("some respondents no longer exist; rebuild the sample")

    design = experiment.design
    variants = {v["letter"]: v for v in design["variants"]}
    kpis = experiment.hypothesis.get("kpis") or []
    specs = _questions(objective_measures(experiment.objective, kpis), kpis)
    vision = supports_vision(llm)
    images = (
        {
            letter: load_variant_image(project_dir, variant["image"])
            for letter, variant in variants.items()
            if variant.get("image")
        }
        if vision
        else {}
    )
    has_images = any(v.get("image") for v in variants.values())
    plan = assign(experiment, personas)
    repeats = int(design.get("repeats") or 1)
    calls = planned_calls(experiment, len(personas))

    audience = experiment.audience or {}
    sample = (
        SampleStore(conn).get(audience.get("sample_id") or "")
        if audience.get("source", "sample") == "sample"
        else None
    )
    experiment.status = "running"
    experiment.execution = {
        "audience": {
            "source": audience.get("source", "sample"),
            "sample_id": sample.id if sample else None,
            "label": sample.label if sample else None,
            "kind": sample.kind if sample else None,
            "calibration": sample.calibration if sample else audience.get("calibration"),
            "persona_ids": [p.id for p in personas],
            "versions": {p.id: p.version for p in personas},
        },
        "started_at": utcnow(),
        "finished_at": None,
        "respondents": len(personas),
        "calls_planned": calls,
        "calls_failed": 0,
        "vision": bool(vision and has_images),
        "vision_note": None if (vision or not has_images) else VISION_FALLBACK_NOTE,
        "assignment": plan,
        "measures": [spec["key"] for spec in specs],
        "estimate": estimate_run(experiment, len(personas), config, vision=vision)
        if config is not None
        else None,
    }
    store.save(experiment)
    ResponseStore(conn).delete_for(experiment.id)
    # Freeze who took part, exactly as they are now, so later reworks or
    # promotions never change what this run's analysis describes.
    ExperimentPersonaStore(conn).freeze(experiment.id, personas)
    say(f"Running {experiment.name}: {len(personas)} respondents, {calls} sessions ...")

    tasks: list[tuple[Persona, str, int, int]] = []
    for persona in personas:
        for session, letter in enumerate(plan[persona.id]):
            for repeat in range(repeats):
                tasks.append((persona, letter, session, repeat))

    def one(task: tuple[Persona, str, int, int]) -> Response:
        persona, letter, session, repeat = task
        try:
            measures, reason, raw = elicit(
                llm, persona, variants[letter], specs, image=images.get(letter)
            )
            return response_rows(
                experiment.id,
                persona.id,
                letter,
                session=session,
                repeat=repeat,
                measures=measures,
                reason=reason,
                raw=raw if isinstance(raw, dict) else {},
            )
        except LLMError as error:
            return response_rows(
                experiment.id,
                persona.id,
                letter,
                session=session,
                repeat=repeat,
                measures={},
                error=str(error),
            )

    try:
        responses = parallel_map(one, tasks)
    except Exception as error:  # noqa: BLE001 - mark the run before re-raising
        experiment.status = "failed"
        experiment.execution["error"] = str(error)
        experiment.execution["finished_at"] = utcnow()
        store.save(experiment)
        raise
    ResponseStore(conn).add(responses)
    failed = sum(1 for r in responses if r.error)
    experiment.execution["calls_failed"] = failed
    experiment.execution["finished_at"] = utcnow()
    experiment.status = "complete"
    store.save(experiment)
    say(f"Done: {len(responses) - failed} usable sessions, {failed} failed.")
    return experiment


__all__ = [
    "assign",
    "elicit",
    "estimate_run",
    "load_variant_image",
    "parse_answers",
    "planned_calls",
    "respondent_ids",
    "run_experiment",
    "save_variant_image",
]
