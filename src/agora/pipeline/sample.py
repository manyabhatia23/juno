"""Build an audience sample: 30 or more synthetic respondents for an experiment.

The persona factory writes a batch of personas in one completion, and a batch
larger than :data:`BATCH_SIZE` loses detail and variety, so a sample is built
as many batches, each tied to one segment, run in parallel. The segment mix
follows the quotas the analyst sets (or an even split), allocated with the
largest-remainder method so the counts add up exactly.

Respondents are saved as personas with ``status="sample"``. The square, the
panels and Vera's quick tests read ``"active"`` personas, so a sample never
changes what those rooms show.

Calibration is a choice, because it is the expensive part:

- ``none``: no gate; every synthesised respondent joins the sample.
- ``light``: the sycophancy check only (two calls per respondent): a
  respondent who agrees with a deliberately bad idea is rejected.
- ``full``: the eight-call calibration gate used for the square's personas.

If the gate rejects enough respondents to leave the sample short, one or two
top-up batches are generated for the segments that lost people. Every count,
including the estimate shown before a build starts, is computed here.
"""

from __future__ import annotations

import math
import sqlite3
from collections.abc import Callable, Sequence
from typing import Any

from agora.config import Config
from agora.llm.base import LLM, LLMError
from agora.parallel import parallel_map
from agora.pipeline.calibration import calibrate, sycophancy_check
from agora.pipeline.factory import discover_segments, synthesize_personas
from agora.pipeline.objectives import CALIBRATION_MODES, MIN_RESPONDENTS
from agora.pricing import estimate_cost
from agora.store.personas import PersonaStore
from agora.store.research import BriefStore, SegmentStore
from agora.store.samples import SampleStore
from agora.types import Brief, Evidence, Persona, Sample, Segment

BATCH_SIZE = 6
DEFAULT_SEGMENTS = 4
MAX_TOPUP_ROUNDS = 2
SAMPLE_STATUS = "sample"
CALIBRATION_CALLS = {"none": 0, "light": 2, "full": 8}
# Full calibration rejects a share of personas; the estimate allows for a top-up.
EXPECTED_REJECTION = {"none": 0.0, "light": 0.15, "full": 0.35}


def allocate(
    size: int, segments: Sequence[Segment], quotas: Sequence[dict[str, Any]] | None
) -> list[tuple[Segment, int]]:
    """Split ``size`` respondents across segments by quota share (largest remainder).

    Parameters
    ----------
    size : int
        Respondents wanted.
    segments : Sequence[Segment]
        The segments available in the project.
    quotas : sequence of dict or None
        ``{"segment_id" | "name", "share"}`` entries. Shares are relative;
        they need not sum to one. Empty or ``None`` splits evenly.

    Returns
    -------
    list of (Segment, int)
        Segments with a positive count, in quota order.

    Raises
    ------
    ValueError
        If there are no segments, a quota names an unknown segment, or
        every share is zero.
    """
    if size <= 0:
        raise ValueError("size must be positive")
    if not segments:
        raise ValueError("no segments to sample from")
    chosen: list[tuple[Segment, float]] = []
    if quotas:
        by_id = {segment.id: segment for segment in segments}
        by_name = {segment.name.strip().lower(): segment for segment in segments}
        for quota in quotas:
            key = str(quota.get("segment_id") or "")
            name = str(quota.get("name") or "").strip().lower()
            segment = by_id.get(key) or by_name.get(name)
            if segment is None:
                raise ValueError(f"unknown segment in quotas: {quota.get('name') or key!r}")
            chosen.append((segment, float(quota.get("share") or 0)))
    else:
        chosen = [(segment, 1.0) for segment in segments]
    total_share = sum(share for _, share in chosen)
    if total_share <= 0:
        raise ValueError("segment shares must add up to more than zero")
    exact = [(segment, size * share / total_share) for segment, share in chosen]
    counts = [math.floor(value) for _, value in exact]
    remainder = size - sum(counts)
    order = sorted(range(len(exact)), key=lambda i: (-(exact[i][1] - counts[i]), i))
    for i in order[:remainder]:
        counts[i] += 1
    return [(segment, count) for (segment, _), count in zip(exact, counts, strict=True) if count]


def batches_for(allocation: Sequence[tuple[Segment, int]]) -> list[tuple[Segment, int, int, int]]:
    """Chunk an allocation into (segment, n, index, total) batches of at most BATCH_SIZE."""
    batches: list[tuple[Segment, int, int, int]] = []
    for segment, count in allocation:
        per_segment = math.ceil(count / BATCH_SIZE)
        remaining = count
        for index in range(per_segment):
            n = min(BATCH_SIZE, remaining)
            remaining -= n
            batches.append((segment, n, index, per_segment))
    return batches


def estimate_sample(
    size: int, calibration: str, config: Config, *, need_segments: bool = False
) -> dict[str, Any]:
    """Calls and cost to build a sample, before anything runs.

    Parameters
    ----------
    size : int
        Respondents wanted.
    calibration : str
        One of :data:`agora.pipeline.objectives.CALIBRATION_MODES`.
    config : Config
        Model routing for prices.
    need_segments : bool, optional
        True when the project has no segments yet, adding one discovery call.
    """
    if calibration not in CALIBRATION_MODES:
        raise ValueError(f"calibration must be one of {CALIBRATION_MODES}")
    generated = math.ceil(size / (1 - EXPECTED_REJECTION[calibration]))
    synthesis_calls = math.ceil(generated / BATCH_SIZE)
    per_persona = CALIBRATION_CALLS[calibration]
    calls: dict[str, int] = {"analyst": synthesis_calls + (1 if need_segments else 0)}
    if calibration == "light":
        calls["respondent"] = generated
        calls["judge"] = generated
    elif calibration == "full":
        calls["moderator"] = generated
        calls["respondent"] = generated * 5
        calls["judge"] = generated * 2
    cost = estimate_cost(calls, config)
    return {
        "size": size,
        "calibration": calibration,
        "personas_generated": generated,
        "synthesis_calls": synthesis_calls,
        "calibration_calls": generated * per_persona,
        **cost,
    }


def light_calibrate(llm: LLM, persona: Persona) -> Persona:
    """Run only the sycophancy check (two calls) and set the persona's status."""
    objected, notes = sycophancy_check(llm, persona)
    persona.calibration = {
        "mode": "light",
        "sycophancy_ok": objected,
        "passed": objected,
        "notes": f"sycophancy: {notes}",
    }
    persona.status = SAMPLE_STATUS if objected else "rejected"
    return persona


def _gate(llm: LLM, persona: Persona, calibration: str) -> Persona:
    if calibration == "none":
        persona.calibration = {"mode": "none", "passed": True}
        persona.status = SAMPLE_STATUS
        return persona
    if calibration == "light":
        return light_calibrate(llm, persona)
    calibrate(llm, persona)
    persona.calibration["mode"] = "full"
    if persona.status == "active":
        persona.status = SAMPLE_STATUS
    return persona


def _batch_angle(angle: str | None, index: int, total: int) -> str | None:
    hint = (
        f"Batch {index + 1} of {total} for this segment: pick people a typical first batch "
        "would not include (other ages, jobs, cities, names)."
        if index > 0
        else None
    )
    parts = [part for part in (angle, hint) if part]
    return " ".join(parts) if parts else None


def compatible_samples(
    samples: Sequence[Sample],
    *,
    size: int,
    calibration: str | None = None,
    angle: str | None = None,
) -> list[dict[str, Any]]:
    """Rank ready samples by how well they fit a request, without any model call.

    A sample fits when it is ready and holds at least ``size`` respondents.
    A smaller ready sample that still meets the minimum is offered as a
    partial fit. Calibration and angle differences are noted, not excluded,
    so the analyst can decide.
    """
    fits: list[dict[str, Any]] = []
    wanted_angle = " ".join((angle or "").split()).lower()
    for sample in samples:
        if sample.status != "ready":
            continue
        count = len(sample.persona_ids)
        if count < MIN_RESPONDENTS:
            continue
        notes: list[str] = []
        if count >= size:
            fit = "full"
        else:
            fit = "partial"
            notes.append(f"{count} respondents, fewer than the {size} asked for")
        if calibration and sample.calibration != calibration:
            notes.append(f"calibrated {sample.calibration}, not {calibration}")
        have_angle = " ".join((sample.angle or "").split()).lower()
        if wanted_angle and have_angle != wanted_angle:
            notes.append("built around a different angle")
        fits.append(
            {
                "sample_id": sample.id,
                "label": sample.label,
                "count": count,
                "calibration": sample.calibration,
                "angle": sample.angle,
                "fit": fit,
                "notes": notes,
                "created_at": sample.created_at,
            }
        )
    fits.sort(key=lambda row: (row["fit"] != "full", len(row["notes"]), -row["count"]))
    return fits


def build_sample(
    llm: LLM,
    conn: sqlite3.Connection,
    sample: Sample,
    *,
    brief: Brief | None = None,
    evidence: Sequence[Evidence] = (),
    progress: Callable[[str], None] | None = None,
) -> Sample:
    """Synthesise, gate and save a sample's respondents; returns the updated sample.

    Parameters
    ----------
    llm : LLM
        Completion backend.
    conn : sqlite3.Connection
        Project database; personas, segments and the sample row are written.
    sample : Sample
        The sample row to build (``size``, ``segments``, ``calibration`` and
        ``angle`` are read from it).
    brief : Brief or None, optional
        The brief to ground respondents in; defaults to the latest.
    evidence : Sequence[Evidence], optional
        Evidence snippets passed to the persona factory.
    progress : callable, optional
        Receives one line per stage, for the CLI and the job log.

    Raises
    ------
    ValueError
        If there is no brief, no segments can be found, or the sample's
        settings are invalid. The sample row is marked ``failed`` first.
    """
    say = progress or (lambda line: None)
    samples = SampleStore(conn)
    personas = PersonaStore(conn)
    try:
        if sample.calibration not in CALIBRATION_MODES:
            raise ValueError(f"calibration must be one of {CALIBRATION_MODES}")
        brief = brief or BriefStore(conn).latest()
        if brief is None:
            raise ValueError("no brief found; research the company first")
        segment_store = SegmentStore(conn)
        segments = segment_store.list_by_brief(brief.id)
        if not segments:
            say("Finding customer segments ...")
            segments = discover_segments(llm, brief, n=DEFAULT_SEGMENTS)
            segment_store.save_many(segments)
        allocation = allocate(sample.size, segments, sample.segments)
        say("Sample plan: " + ", ".join(f"{segment.name} {count}" for segment, count in allocation))

        accepted: list[Persona] = []
        rejected: list[Persona] = []
        rounds = 0
        wanted = allocation
        while True:
            batches = batches_for(wanted)
            planned = sum(n for _, n, _, _ in batches)
            say(f"Writing {planned} respondents in {len(batches)} batches ...")

            def run_batch(batch: tuple[Segment, int, int, int]) -> list[Persona]:
                segment, n, index, total = batch
                return synthesize_personas(
                    llm,
                    brief,
                    [segment],
                    n=n,
                    evidence=evidence,
                    angle=_batch_angle(sample.angle, index, total),
                )

            drafted = [p for group in parallel_map(run_batch, batches) for p in group]
            if sample.calibration != "none":
                say(f"Calibrating ({sample.calibration}) ...")
            gated = parallel_map(lambda p: _gate(llm, p, sample.calibration), drafted)
            for persona in gated:
                persona.role = "respondent"
                persona.origin = f"sample:{sample.id}"
                personas.save(persona)
                (accepted if persona.status == SAMPLE_STATUS else rejected).append(persona)
            say(f"{len(accepted)} accepted, {len(rejected)} rejected so far.")
            short = sample.size - len(accepted)
            if short <= 0 or rounds >= MAX_TOPUP_ROUNDS:
                break
            rounds += 1
            have = {segment.id: 0 for segment, _ in allocation}
            for persona in accepted:
                if persona.segment_id in have:
                    have[persona.segment_id] += 1
            wanted = [
                (segment, count - have[segment.id])
                for segment, count in allocation
                if count - have[segment.id] > 0
            ]
            if not wanted:
                wanted = [(allocation[0][0], short)]
            say(f"Short by {short}; topping up (round {rounds}) ...")

        sample.persona_ids = [p.id for p in accepted]
        sample.status = "ready" if len(accepted) >= MIN_RESPONDENTS else "failed"
        sample.meta = {
            **sample.meta,
            "brief_id": brief.id,
            "generated": len(accepted) + len(rejected),
            "rejected": len(rejected),
            "topup_rounds": rounds,
            "segments_used": [
                {"segment_id": s.id, "name": s.name, "count": c} for s, c in allocation
            ],
        }
        if sample.status == "failed":
            sample.meta["error"] = (
                f"only {len(accepted)} respondents passed; at least {MIN_RESPONDENTS} are needed"
            )
        samples.save(sample)
        say(f"Sample {sample.status}: {len(accepted)} respondents.")
        return sample
    except (ValueError, LLMError) as error:
        sample.status = "failed"
        sample.meta = {**sample.meta, "error": str(error)}
        samples.save(sample)
        raise
