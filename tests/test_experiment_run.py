"""Tests for the execution engine: isolation, assignment, parsing, vision, CLI and routes."""

from __future__ import annotations

import io
import json
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

import agora.cli as cli
import agora.server as server
from agora.config import Config
from agora.llm.base import FakeLLM, LLMError
from agora.pipeline.experiment import (
    assign,
    elicit,
    estimate_run,
    load_variant_image,
    parse_answers,
    planned_calls,
    respondent_ids,
    run_experiment,
    save_variant_image,
)
from agora.pipeline.objectives import build_experiment
from agora.server import create_app
from agora.store.db import connect
from agora.store.experiments import ExperimentStore, ResponseStore
from agora.store.personas import PersonaStore
from agora.store.samples import SampleStore
from agora.types import Persona
from conftest import make_persona, make_profile

SPECS = [
    {"key": "rating", "type": "continuous", "scale": [1, 5], "question": "q", "label": "Appeal"},
    {"key": "click", "type": "binary", "scale": None, "question": "q", "label": "Click"},
]


def _answer(rating: int, click: bool, reason: str = "because") -> str:
    return json.dumps({"answers": {"rating": rating, "click": click}, "reason": reason})


def _sample(conn: sqlite3.Connection, n: int = 30, segments: int = 2) -> str:
    store = PersonaStore(conn)
    ids = []
    for i in range(n):
        persona = make_persona(
            f"per_{i}", f"Person {i}", status="sample", segment_id=f"seg_{i % segments}"
        )
        store.save(persona)
        ids.append(persona.id)
    sample = SampleStore(conn).create("Sample", n)
    sample.persona_ids = ids
    sample.status = "ready"
    SampleStore(conn).save(sample)
    return sample.id


def _experiment(conn: sqlite3.Connection, sample_id: str, **overrides):
    design = {
        "variants": [{"name": "Plain", "text": "Plain copy"}, {"name": "Bold", "text": "Bold copy"}]
    }
    design.update(overrides.pop("design", {}))
    experiment = build_experiment(
        name="Hook test",
        objective="clicks",
        design=design,
        audience={"source": "sample", "sample_id": sample_id, "size": 30},
        **overrides,
    )
    ExperimentStore(conn).create(experiment)
    return experiment


# ---------------------------------------------------------------- planning


def test_respondent_ids_resolves_sample_active_and_ids(conn: sqlite3.Connection) -> None:
    sample_id = _sample(conn, 35)
    experiment = _experiment(conn, sample_id)
    assert len(respondent_ids(conn, experiment)) == 30  # trimmed to the asked size
    experiment.audience["size"] = 40
    assert len(respondent_ids(conn, experiment)) == 35

    experiment.audience = {"source": "ids", "persona_ids": [f"per_{i}" for i in range(31)]}
    assert len(respondent_ids(conn, experiment)) == 31
    experiment.audience = {"source": "ids", "persona_ids": ["per_1"]}
    with pytest.raises(ValueError, match="at least 30"):
        respondent_ids(conn, experiment)
    experiment.audience = {"source": "sample", "sample_id": None}
    with pytest.raises(ValueError, match="choose or build"):
        respondent_ids(conn, experiment)
    building = SampleStore(conn).create("Later", 30)
    experiment.audience = {"source": "sample", "sample_id": building.id}
    with pytest.raises(ValueError, match="not ready"):
        respondent_ids(conn, experiment)
    experiment.audience = {"source": "active"}
    with pytest.raises(ValueError, match="only 0"):
        respondent_ids(conn, experiment)


def test_assign_paired_shuffles_per_respondent_from_the_seed() -> None:
    personas = [make_persona(f"per_{i}") for i in range(12)]
    experiment = build_experiment(
        name="x",
        objective="clicks",
        design={"variants": [{"text": "a"}, {"text": "b"}, {"text": "c"}], "seed": 7},
    )
    first = assign(experiment, personas)
    second = assign(experiment, personas)
    assert first == second
    assert all(sorted(order) == ["A", "B", "C"] for order in first.values())
    assert len({tuple(order) for order in first.values()}) > 1
    experiment.design["randomise_order"] = False
    rotated = assign(experiment, personas)
    assert rotated["per_0"] == ["A", "B", "C"]
    assert rotated["per_1"] == ["B", "C", "A"]
    experiment.design["seed"] = 8
    assert assign(experiment, personas) != first


def test_assign_independent_is_balanced_within_segments() -> None:
    personas = [make_persona(f"per_{i}", segment_id=f"seg_{i % 2}") for i in range(30)]
    experiment = build_experiment(
        name="x",
        objective="clicks",
        design={"kind": "independent", "variants": [{"text": "a"}, {"text": "b"}, {"text": "c"}]},
    )
    plan = assign(experiment, personas)
    assert all(len(order) == 1 for order in plan.values())
    for segment in ("seg_0", "seg_1"):
        letters = [plan[p.id][0] for p in personas if p.segment_id == segment]
        counts = {letter: letters.count(letter) for letter in "ABC"}
        assert max(counts.values()) - min(counts.values()) <= 1


def test_planned_calls_and_estimate(tmp_path: Path) -> None:
    config = Config(project_dir=tmp_path)
    paired = build_experiment(
        name="x",
        objective="clicks",
        design={"variants": [{"text": "a"}, {"text": "b"}], "repeats": 2},
    )
    assert planned_calls(paired, 30) == 120
    independent = build_experiment(
        name="x",
        objective="clicks",
        design={"kind": "independent", "variants": [{"text": "a"}, {"text": "b"}]},
    )
    assert planned_calls(independent, 30) == 30
    estimate = estimate_run(paired, 30, config, vision=True)
    assert estimate["calls"] == 120
    assert estimate["vision"] is False  # no images attached
    assert estimate["usd"] > 0
    paired.design["variants"][0]["image"] = "experiments/x/A.png"
    with_image = estimate_run(paired, 30, config, vision=True)
    assert with_image["vision"] is True
    assert with_image["usd"] > estimate["usd"]
    assert estimate_run(paired, 30, config, vision=False)["vision"] is False


# ----------------------------------------------------------------- parsing


def test_parse_answers_validates_each_measure() -> None:
    specs = SPECS + [
        {"key": "like", "type": "binary", "scale": None, "question": "q"},
        {"key": "share", "type": "binary", "scale": None, "question": "q"},
    ]
    measures, reason = parse_answers(
        {"answers": {"rating": "4", "click": "yes", "like": False, "share": 1}, "reason": " ok "},
        specs,
    )
    assert measures == {"rating": 4.0, "click": 1.0, "like": 0.0, "share": 1.0, "interaction": 1.0}
    assert reason == "ok"
    bad, _ = parse_answers(
        {"answers": {"rating": 7, "click": "maybe", "like": 0, "share": 0}}, specs
    )
    assert bad == {"like": 0.0, "share": 0.0, "interaction": 0.0}
    assert parse_answers({"answers": {"rating": 3.5, "click": True}}, SPECS)[0] == {"click": 1.0}
    assert parse_answers({"answers": {"rating": True}}, SPECS)[0] == {}
    with pytest.raises(LLMError):
        parse_answers(["not", "an", "object"], SPECS)
    with pytest.raises(LLMError):
        parse_answers({"answers": "nope"}, SPECS)


# ---------------------------------------------------------------- eliciting


def test_elicit_is_isolated_and_describes_images_without_vision(fake_llm: FakeLLM) -> None:
    persona = Persona(id="per_1", name="Dana", profile=make_profile("Dana"))
    fake_llm.push(_answer(4, True))
    variant = {
        "letter": "A",
        "text": "Glow all day",
        "image": "experiments/x/A.png",
        "image_description": "A woman on a beach",
    }
    measures, reason, raw = elicit(fake_llm, persona, variant, SPECS, image=None)
    assert measures == {"rating": 4.0, "click": 1.0}
    assert reason == "because"
    prompt = fake_llm.calls[0]["prompt"]
    assert "Glow all day" in prompt
    assert "A woman on a beach" in prompt
    assert "cannot see the picture" in prompt
    assert "[rating]" in prompt and "[click]" in prompt
    assert "Version B" not in prompt and "Bold" not in prompt
    assert fake_llm.calls[0]["role"] == "respondent"
    assert fake_llm.calls[0]["system"] is not None
    assert "images" not in fake_llm.calls[0]


def test_elicit_sends_the_image_when_the_backend_can_see(fake_llm: FakeLLM) -> None:
    persona = Persona(id="per_1", name="Dana", profile=make_profile("Dana"))
    fake_llm.push(_answer(2, False))
    variant = {"letter": "A", "text": "", "image": "x", "image_description": "A beach"}
    image = {"media_type": "image/png", "data": "AAAA"}
    measures, _, _ = elicit(fake_llm, persona, variant, SPECS, image=image)
    assert measures == {"rating": 2.0, "click": 0.0}
    call = fake_llm.calls[0]
    assert call["images"] == [image]
    assert "The image above is part of what you are shown" in call["prompt"]
    assert "cannot see" not in call["prompt"]


# ------------------------------------------------------------------ images


def _png_bytes() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (4, 4), "white").save(buffer, format="PNG")
    return buffer.getvalue()


def test_save_and_load_variant_image(tmp_path: Path) -> None:
    relative = save_variant_image(tmp_path, "exp_1", "A", _png_bytes())
    assert relative == "experiments/exp_1/A.png"
    assert (tmp_path / relative).is_file()
    block = load_variant_image(tmp_path, relative)
    assert block["media_type"] == "image/png"
    assert block["data"]
    assert load_variant_image(tmp_path, "experiments/exp_1/B.png") is None
    assert load_variant_image(tmp_path, "../etc/passwd") is None
    with pytest.raises(ValueError, match="not an image"):
        save_variant_image(tmp_path, "exp_1", "A", b"not a picture")
    with pytest.raises(ValueError, match="empty"):
        save_variant_image(tmp_path, "exp_1", "A", b"")


# ----------------------------------------------------------------- running


def test_run_experiment_paired_stores_isolated_sessions(
    conn: sqlite3.Connection, fake_llm: FakeLLM, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("AGORA_MAX_WORKERS", "1")
    sample_id = _sample(conn, 30)
    experiment = _experiment(conn, sample_id)
    for _ in range(60):
        fake_llm.push(_answer(4, True))
    lines: list[str] = []

    done = run_experiment(fake_llm, conn, experiment, project_dir=tmp_path, progress=lines.append)

    assert done.status == "complete"
    assert done.execution["calls_planned"] == 60
    assert done.execution["calls_failed"] == 0
    assert done.execution["vision"] is False
    assert done.execution["vision_note"] is None  # no images, so nothing to flag
    assert len(done.execution["assignment"]) == 30
    assert done.execution["measures"] == ["rating", "click", "attention"]
    assert len(fake_llm.calls) == 60
    rows = ResponseStore(conn).list(experiment.id)
    assert len(rows) == 60
    assert {row.variant for row in rows} == {"A", "B"}
    assert all(row.measures["click"] == 1.0 for row in rows)
    # Each prompt mentions exactly one variant.
    for call in fake_llm.calls:
        assert ("Plain copy" in call["prompt"]) != ("Bold copy" in call["prompt"])
    assert any("60 sessions" in line for line in lines)
    stored = ExperimentStore(conn).get(experiment.id)
    assert stored.status == "complete"
    assert stored.execution["finished_at"]
    # The plan is frozen now.
    stored.hypothesis["alpha"] = 0.2
    with pytest.raises(ValueError):
        ExperimentStore(conn).save(stored)


def test_run_experiment_records_failures_and_vision_fallback(
    conn: sqlite3.Connection, fake_llm: FakeLLM, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("AGORA_MAX_WORKERS", "1")
    sample_id = _sample(conn, 30)
    experiment = _experiment(
        conn,
        sample_id,
        design={
            "kind": "independent",
            "variants": [
                {"name": "Pic", "image": "experiments/x/A.png", "image_description": "A beach"},
                {"name": "Copy", "text": "Bold copy"},
            ],
        },
    )
    monkeypatch.delattr(FakeLLM, "complete_with_images")  # behave like the CLI backend
    for i in range(30):
        fake_llm.push("not json at all" if i % 10 == 0 else _answer(3, False))

    done = run_experiment(fake_llm, conn, experiment, project_dir=tmp_path)

    assert done.status == "complete"
    assert done.execution["calls_planned"] == 30
    assert done.execution["calls_failed"] == 3
    assert done.execution["vision"] is False
    assert "cannot view images" in done.execution["vision_note"]
    rows = ResponseStore(conn).list(experiment.id)
    assert sum(1 for r in rows if r.error) == 3
    assert all(len(r.measures) == 0 for r in rows if r.error)


def test_run_experiment_refuses_bad_states(
    conn: sqlite3.Connection, fake_llm: FakeLLM, tmp_path: Path
) -> None:
    sample_id = _sample(conn, 30)
    experiment = _experiment(conn, sample_id)
    experiment.status = "complete"
    ExperimentStore(conn).save(experiment)
    with pytest.raises(ValueError, match="only a draft"):
        run_experiment(fake_llm, conn, experiment, project_dir=tmp_path)
    broken = build_experiment(name="", objective="clicks")
    ExperimentStore(conn).create(broken)
    with pytest.raises(ValueError, match="fix the plan"):
        run_experiment(fake_llm, conn, broken, project_dir=tmp_path)
    assert fake_llm.calls == []


# ---------------------------------------------------------------------- cli


def test_cli_experiment_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("AGORA_MAX_WORKERS", "1")
    project = tmp_path / "proj"
    assert cli.main(["init", "-p", str(project)]) == 0
    conn = connect(project / "agora.db")
    experiment = _experiment(conn, _sample(conn, 30))
    conn.close()
    llm = FakeLLM([_answer(5, True)] * 60)
    monkeypatch.setattr(cli, "build_llm", lambda config, conn: llm)

    code = cli.main(["experiment", "run", "-p", str(project), "--experiment-id", experiment.id])

    assert code == 0
    out = capsys.readouterr().out
    assert "30 respondents, 60 sessions" in out
    assert "Done: 60 usable sessions" in out
    assert cli.main(["experiment", "run", "-p", str(project), "--experiment-id", "exp_nope"]) != 0


# ---------------------------------------------------------------------- api


def test_experiment_run_routes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project = tmp_path / "proj"
    project.mkdir()
    launched: list[list[str]] = []

    class StubJobs:
        def create(self, argv: list[str], project_dir: Path) -> dict:
            launched.append(argv)
            return {"id": "job_9", "argv": argv, "status": "running"}

        def list(self) -> list[dict]:
            return [{"id": "job_9", "argv": a, "status": "running"} for a in launched]

    monkeypatch.setattr(server, "JOBS", StubJobs())
    client = TestClient(create_app(project, workspace=tmp_path / "ws"))
    conn = connect(Config.load(project).db_path)
    experiment = _experiment(conn, _sample(conn, 30))
    empty = _experiment(conn, "smp_missing")
    conn.close()

    estimate = client.get(f"/api/experiments/{experiment.id}/estimate").json()
    assert estimate["calls"] == 60
    assert estimate["ready"] is True
    assert estimate["problems"] == []
    missing = client.get(f"/api/experiments/{empty.id}/estimate").json()
    assert missing["ready"] is False
    assert "choose or build" in missing["problems"][0]
    assert client.get("/api/experiments/exp_nope/estimate").status_code == 404

    blocked = client.post(f"/api/experiments/{empty.id}/run")
    assert blocked.status_code == 400
    started = client.post(f"/api/experiments/{experiment.id}/run").json()
    assert started == {"job_id": "job_9", "already_running": False, "calls": 60}
    assert launched == [["experiment", "run", "--experiment-id", experiment.id]]
    again = client.post(f"/api/experiments/{experiment.id}/run").json()
    assert again["already_running"] is True

    # Images: upload, serve, refuse junk, refuse after freeze.
    uploaded = client.post(
        f"/api/experiments/{experiment.id}/variants/a/image",
        files={"file": ("ad.png", _png_bytes(), "image/png")},
    ).json()
    assert uploaded["design"]["variants"][0]["image"] == f"experiments/{experiment.id}/A.png"
    served = client.get(f"/api/experiments/{experiment.id}/variants/A/image")
    assert served.status_code == 200
    assert served.headers["content-type"].startswith("image/png")
    assert client.get(f"/api/experiments/{experiment.id}/variants/B/image").status_code == 404
    junk = client.post(
        f"/api/experiments/{experiment.id}/variants/A/image",
        files={"file": ("ad.png", b"junk", "image/png")},
    )
    assert junk.status_code == 400
    assert (
        client.post(
            f"/api/experiments/{experiment.id}/variants/Z/image",
            files={"file": ("ad.png", _png_bytes(), "image/png")},
        ).status_code
        == 404
    )
    conn = connect(Config.load(project).db_path)
    store = ExperimentStore(conn)
    frozen = store.get(experiment.id)
    frozen.status = "running"
    store.save(frozen)
    conn.close()
    assert (
        client.post(
            f"/api/experiments/{experiment.id}/variants/A/image",
            files={"file": ("ad.png", _png_bytes(), "image/png")},
        ).status_code
        == 409
    )
    assert client.post(f"/api/experiments/{experiment.id}/run").status_code == 409


def test_run_freezes_the_audience_snapshot(
    conn: sqlite3.Connection, fake_llm: FakeLLM, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from agora.store.experiments import ExperimentPersonaStore

    monkeypatch.setenv("AGORA_MAX_WORKERS", "1")
    sample_id = _sample(conn, 30)
    experiment = _experiment(conn, sample_id)
    for _ in range(60):
        fake_llm.push(_answer(3, False))
    done = run_experiment(fake_llm, conn, experiment, project_dir=tmp_path)
    audience = done.execution["audience"]
    assert audience["sample_id"] == sample_id
    assert audience["kind"] == "sample"
    assert len(audience["persona_ids"]) == 30
    assert audience["versions"]["per_0"] == 1
    frozen = ExperimentPersonaStore(conn).list(experiment.id)
    assert len(frozen) == 30
    assert all(p.version == 1 for p in frozen)
