"""Tests for audience samples: allocation, estimates, gates, building, CLI and routes."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import agora.cli as cli
import agora.server as server
from agora.config import Config
from agora.llm.base import FakeLLM
from agora.pipeline import sample as sample_mod
from agora.pipeline.sample import (
    BATCH_SIZE,
    allocate,
    batches_for,
    build_sample,
    compatible_samples,
    estimate_sample,
    light_calibrate,
)
from agora.server import create_app
from agora.store.db import connect
from agora.store.personas import PersonaStore
from agora.store.research import BriefStore, SegmentStore
from agora.store.samples import SampleStore
from agora.types import Brief, Persona, Sample, Segment
from conftest import make_persona, make_profile


def _segments(n: int = 3) -> list[Segment]:
    return [
        Segment(id=f"seg_{i}", brief_id="brf_1", name=f"Segment {i}", description="d", jtbd="j")
        for i in range(n)
    ]


# -------------------------------------------------------------- allocation


def test_allocate_even_split_uses_largest_remainder() -> None:
    plan = allocate(30, _segments(4), None)
    assert [count for _, count in plan] == [8, 8, 7, 7]
    assert sum(count for _, count in plan) == 30


def test_allocate_by_quota_shares_and_names() -> None:
    segments = _segments(3)
    plan = allocate(
        30, segments, [{"name": "segment 0", "share": 2}, {"segment_id": "seg_2", "share": 1}]
    )
    assert [(s.id, c) for s, c in plan] == [("seg_0", 20), ("seg_2", 10)]
    with pytest.raises(ValueError, match="unknown segment"):
        allocate(30, segments, [{"name": "Nobody", "share": 1}])
    with pytest.raises(ValueError, match="more than zero"):
        allocate(30, segments, [{"name": "Segment 0", "share": 0}])
    with pytest.raises(ValueError):
        allocate(0, segments, None)
    with pytest.raises(ValueError):
        allocate(10, [], None)


def test_batches_split_each_segment_into_chunks() -> None:
    plan = allocate(30, _segments(4), None)
    batches = batches_for(plan)
    assert len(batches) == 8
    assert all(n <= BATCH_SIZE for _, n, _, _ in batches)
    assert sum(n for _, n, _, _ in batches) == 30
    first_segment = [b for b in batches if b[0].id == "seg_0"]
    assert [(n, i, t) for _, n, i, t in first_segment] == [(6, 0, 2), (2, 1, 2)]


# --------------------------------------------------------------- estimates


def test_estimate_counts_calls_and_prices_them(tmp_path: Path) -> None:
    config = Config(project_dir=tmp_path)
    none = estimate_sample(30, "none", config)
    assert none["personas_generated"] == 30
    assert none["synthesis_calls"] == 5
    assert none["calibration_calls"] == 0
    assert none["calls"] == 5
    assert none["usd"] is not None and none["usd"] > 0
    assert none["as_of"] == "2026-12-16"

    light = estimate_sample(30, "light", config)
    assert light["personas_generated"] > 30
    assert light["calibration_calls"] == light["personas_generated"] * 2
    full = estimate_sample(30, "full", config, need_segments=True)
    assert full["calibration_calls"] == full["personas_generated"] * 8
    assert full["calls"] > light["calls"] > none["calls"]
    assert full["usd"] > light["usd"] > none["usd"]
    kinds = {line["kind"] for line in full["lines"]}
    assert {"analyst", "moderator", "respondent", "judge"} <= kinds
    with pytest.raises(ValueError):
        estimate_sample(30, "deep", config)


# -------------------------------------------------------------------- gates


def test_light_calibrate_runs_two_calls_and_sets_status(fake_llm: FakeLLM) -> None:
    persona = Persona(id="per_1", name="Dana", profile=make_profile("Dana"))
    fake_llm.push("That is a bad idea.", json.dumps({"objected": True, "notes": "pushed back"}))
    light_calibrate(fake_llm, persona)
    assert len(fake_llm.calls) == 2
    assert persona.status == "sample"
    assert persona.calibration == {
        "mode": "light",
        "sycophancy_ok": True,
        "passed": True,
        "notes": "sycophancy: pushed back",
    }
    agreeable = Persona(id="per_2", name="Omar", profile=make_profile("Omar"))
    fake_llm.push("Love it!", json.dumps({"objected": False, "notes": "agreed"}))
    light_calibrate(fake_llm, agreeable)
    assert agreeable.status == "rejected"


# ----------------------------------------------------------------- building


def _project_db(conn: sqlite3.Connection, segments: int = 2) -> Brief:
    brief = Brief(id="brf_1", company="Acme", markdown="# Brief")
    BriefStore(conn).save(brief)
    SegmentStore(conn).save_many(_segments(segments))
    return brief


def _batch(names: list[str]) -> str:
    return json.dumps([make_profile(name) for name in names])


def test_build_sample_without_calibration(
    conn: sqlite3.Connection, fake_llm: FakeLLM, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AGORA_MAX_WORKERS", "1")
    _project_db(conn, segments=2)
    # 30 respondents over 2 segments: 15 each, batches of 6, 6, 3 per segment.
    counter = iter(range(1000))
    for n in (6, 6, 3, 6, 6, 3):
        fake_llm.push(_batch([f"Person {next(counter)}" for _ in range(n)]))
    sample = SampleStore(conn).create("Everyone", 30)
    lines: list[str] = []

    built = build_sample(fake_llm, conn, sample, progress=lines.append)

    assert built.status == "ready"
    assert len(built.persona_ids) == 30
    assert len(fake_llm.calls) == 6
    assert built.meta["generated"] == 30
    assert built.meta["rejected"] == 0
    assert built.meta["topup_rounds"] == 0
    stored = PersonaStore(conn).list(status="sample")
    assert len(stored) == 30
    assert PersonaStore(conn).list(status="active") == []
    assert {p.segment_id for p in stored} == {"seg_0", "seg_1"}
    assert all(p.calibration == {"mode": "none", "passed": True} for p in stored)
    assert any("Sample plan" in line for line in lines)
    # Later batches of a segment carry a diversity hint, the first does not.
    assert "Batch 2 of 3" in fake_llm.calls[1]["prompt"]
    assert "Batch" not in fake_llm.calls[0]["prompt"]


def test_build_sample_light_gate_tops_up_rejections(
    conn: sqlite3.Connection, fake_llm: FakeLLM, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AGORA_MAX_WORKERS", "1")
    _project_db(conn, segments=1)
    counter = iter(range(1000))
    # Round one: 30 drafted in batches of 6; the first two respondents fail the gate.
    for _ in range(5):
        fake_llm.push(_batch([f"Person {next(counter)}" for _ in range(6)]))
    for index in range(30):
        objected = index >= 2
        fake_llm.push("reaction", json.dumps({"objected": objected, "notes": "n"}))
    # Top-up round: 2 more, both pass.
    fake_llm.push(_batch([f"Person {next(counter)}" for _ in range(2)]))
    for _ in range(2):
        fake_llm.push("reaction", json.dumps({"objected": True, "notes": "n"}))
    sample = SampleStore(conn).create("Light", 30, calibration="light")

    built = build_sample(fake_llm, conn, sample)

    assert built.status == "ready"
    assert len(built.persona_ids) == 30
    assert built.meta["generated"] == 32
    assert built.meta["rejected"] == 2
    assert built.meta["topup_rounds"] == 1
    assert len(PersonaStore(conn).list(status="rejected")) == 2
    assert len(fake_llm.calls) == 5 + 60 + 1 + 4


def test_build_sample_marks_failure_when_too_few_pass(
    conn: sqlite3.Connection, fake_llm: FakeLLM, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AGORA_MAX_WORKERS", "1")
    monkeypatch.setattr(sample_mod, "MAX_TOPUP_ROUNDS", 0)
    _project_db(conn, segments=1)
    for _ in range(5):
        fake_llm.push(_batch([f"P{i}" for i in range(6)]))
    for _ in range(30):
        fake_llm.push("reaction", json.dumps({"objected": False, "notes": "n"}))
    sample = SampleStore(conn).create("Agreeable", 30, calibration="light")
    built = build_sample(fake_llm, conn, sample)
    assert built.status == "failed"
    assert "at least 30" in built.meta["error"]
    assert built.persona_ids == []


def test_build_sample_without_a_brief_fails_the_row(
    conn: sqlite3.Connection, fake_llm: FakeLLM
) -> None:
    sample = SampleStore(conn).create("Nothing", 30)
    with pytest.raises(ValueError, match="no brief"):
        build_sample(fake_llm, conn, sample)
    assert SampleStore(conn).get(sample.id).status == "failed"


def test_build_sample_discovers_segments_when_missing(
    conn: sqlite3.Connection, fake_llm: FakeLLM, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AGORA_MAX_WORKERS", "1")
    BriefStore(conn).save(Brief(id="brf_1", company="Acme", markdown="# Brief"))
    fake_llm.push(json.dumps([{"name": "Only", "description": "d", "jtbd": "j"}]))
    for n in (6, 6, 6, 6, 6):
        fake_llm.push(_batch([f"Q{i}{n}" for i in range(n)]))
    sample = SampleStore(conn).create("Discovered", 30)
    built = build_sample(fake_llm, conn, sample)
    assert built.status == "ready"
    assert SegmentStore(conn).list_by_brief("brf_1")[0].name == "Only"
    assert built.meta["segments_used"][0]["count"] == 30


# ------------------------------------------------------------ compatibility


def test_compatible_samples_rank_fit() -> None:
    ready_big = Sample(
        id="s1", label="Big", size=50, persona_ids=[f"p{i}" for i in range(50)], status="ready"
    )
    ready_small = Sample(
        id="s2",
        label="Small",
        size=30,
        persona_ids=[f"p{i}" for i in range(30)],
        status="ready",
        calibration="light",
        angle="students",
    )
    building = Sample(id="s3", label="Building", size=30, status="building")
    tiny = Sample(id="s4", label="Tiny", size=30, persona_ids=["p1"], status="ready")
    fits = compatible_samples(
        [tiny, building, ready_small, ready_big], size=40, calibration="none", angle="students"
    )
    assert [f["sample_id"] for f in fits] == ["s1", "s2"]
    assert fits[0]["fit"] == "full"
    assert fits[0]["notes"] == ["built around a different angle"]
    assert fits[1]["fit"] == "partial"
    assert "fewer than the 40" in fits[1]["notes"][0]
    assert "calibrated light, not none" in fits[1]["notes"]


# ---------------------------------------------------------------------- cli


def test_cli_experiment_sample_builds_and_prints_estimate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("AGORA_MAX_WORKERS", "1")
    project = tmp_path / "proj"
    assert cli.main(["init", "-p", str(project)]) == 0
    conn = connect(project / "agora.db")
    _project_db(conn, segments=1)
    conn.close()
    llm = FakeLLM([_batch([f"C{i}{n}" for i in range(6)]) for n in range(5)])
    monkeypatch.setattr(cli, "build_llm", lambda config, conn: llm)

    code = cli.main(
        [
            "experiment",
            "sample",
            "-p",
            str(project),
            "--label",
            "Shoppers",
            "--segment",
            "Segment 0=1",
        ]
    )

    assert code == 0
    out = capsys.readouterr().out
    assert "30 respondents, calibration none" in out
    assert "model calls" in out
    assert "Sample ready: 30 respondents." in out
    conn = connect(project / "agora.db")
    samples = SampleStore(conn).list()
    conn.close()
    assert samples[0].label == "Shoppers"
    assert samples[0].status == "ready"


def test_cli_experiment_sample_rejects_small_sizes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = tmp_path / "proj"
    assert cli.main(["init", "-p", str(project)]) == 0
    assert cli.main(["experiment", "sample", "-p", str(project), "--size", "5"]) != 0
    assert "at least 30" in capsys.readouterr().err


# ---------------------------------------------------------------------- api


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    project = tmp_path / "proj"
    project.mkdir()
    app = create_app(project, workspace=tmp_path / "ws")
    conn = connect(Config.load(project).db_path)
    _project_db(conn, segments=1)
    conn.close()
    return TestClient(app)


def test_sample_routes_estimate_create_and_compatible(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    estimate = client.get(
        "/api/samples/estimate", params={"size": 30, "calibration": "light"}
    ).json()
    assert estimate["calibration_calls"] > 0
    assert client.get("/api/samples/estimate", params={"size": 5}).status_code == 400
    assert client.get("/api/samples/estimate", params={"calibration": "deep"}).status_code == 400

    launched: list[list[str]] = []

    class StubJobs:
        def create(self, argv: list[str], project_dir: Path) -> dict:
            launched.append(argv)
            return {"id": "job_1", "argv": argv, "status": "running"}

        def list(self) -> list[dict]:
            return []

    monkeypatch.setattr(server, "JOBS", StubJobs())
    # Routes captured the registry at creation, so rebuild the app with the stub.
    app = create_app(tmp_path / "proj", workspace=tmp_path / "ws")
    stub_client = TestClient(app)
    created = stub_client.post(
        "/api/samples",
        json={
            "label": "Shoppers",
            "size": 30,
            "calibration": "light",
            "segments": [{"name": "Segment 0", "share": 1}],
        },
    ).json()
    assert created["job_id"] == "job_1"
    assert created["sample"]["status"] == "building"
    assert launched == [["experiment", "sample", "--sample-id", created["sample"]["id"]]]
    assert stub_client.post("/api/samples", json={"size": 10}).status_code == 422
    assert stub_client.post("/api/samples", json={"calibration": "deep"}).status_code == 400
    assert (
        stub_client.post(
            "/api/samples", json={"segments": [{"name": "x", "share": "a lot"}]}
        ).status_code
        == 400
    )

    assert stub_client.get("/api/samples/compatible").json() == []
    conn = connect(Config.load(tmp_path / "proj").db_path)
    store = SampleStore(conn)
    sample = store.get(created["sample"]["id"])
    sample.persona_ids = [f"p{i}" for i in range(30)]
    sample.status = "ready"
    store.save(sample)
    conn.close()
    fits = stub_client.get(
        "/api/samples/compatible", params={"size": 30, "calibration": "none"}
    ).json()
    assert fits[0]["sample_id"] == sample.id
    assert fits[0]["notes"] == ["calibrated light, not none"]


def test_prime_status_ignores_sample_personas() -> None:
    personas = [make_persona(f"per_{i}", status="sample") for i in range(40)]
    status = server._prime_status(personas, [])
    assert status["total"] == 0
    assert status["state"] == "needed"


def test_built_respondents_carry_role_and_origin(
    conn: sqlite3.Connection, fake_llm: FakeLLM, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AGORA_MAX_WORKERS", "1")
    _project_db(conn, segments=2)
    counter = iter(range(1000))
    for n in (6, 6, 3, 6, 6, 3):
        fake_llm.push(_batch([f"Person {next(counter)}" for _ in range(n)]))
    sample = build_sample(fake_llm, conn, SampleStore(conn).create("Everyone", 30))
    people = PersonaStore(conn).get_many(sample.persona_ids)
    assert len(people) == 30
    assert {p.role for p in people.values()} == {"respondent"}
    assert {p.origin for p in people.values()} == {f"sample:{sample.id}"}


# ------------------------------------------------------------------- reuse


def _existing_people(conn: sqlite3.Connection, n: int, *, segment: str, mode: str = "none") -> None:
    store = PersonaStore(conn)
    for i in range(n):
        store.save(
            make_persona(
                f"per_{segment}_{i}",
                f"Old {segment} {i}",
                status="sample",
                role="respondent",
                origin="sample:smp_old",
                segment_id=segment,
                profile=make_profile(
                    f"Old {segment} {i}",
                    occupation={"title": f"Job {segment} {i}", "description": "d"},
                    hobbies=[f"hobby{segment}{i} pastime", f"other{segment}{i} thing"],
                ),
                calibration={"mode": mode, "passed": True},
            )
        )


def test_calibration_mode_reads_both_record_shapes() -> None:
    assert (
        sample_mod.calibration_mode(make_persona(calibration={"mode": "light", "passed": True}))
        == "light"
    )
    assert (
        sample_mod.calibration_mode(make_persona(calibration={"adherence": 0.9, "passed": True}))
        == "full"
    )
    assert sample_mod.calibration_mode(make_persona(calibration={"passed": True})) == "none"
    assert (
        sample_mod.calibration_mode(make_persona(calibration={"mode": "light", "passed": False}))
        is None
    )
    assert sample_mod.calibration_mode(make_persona(calibration={})) is None


def test_reusable_people_match_brief_status_and_calibration(conn: sqlite3.Connection) -> None:
    _project_db(conn, segments=2)
    _existing_people(conn, 3, segment="seg_0", mode="none")
    _existing_people(conn, 2, segment="seg_1", mode="light")
    store = PersonaStore(conn)
    store.save(make_persona("per_other", "Other brief", status="sample", segment_id="seg_zz"))
    store.save(make_persona("per_rej", "Rejected", status="rejected", segment_id="seg_0"))
    store.save(
        make_persona(
            "per_panel",
            "Panel",
            status="active",
            segment_id="seg_0",
            calibration={"adherence": 0.9, "consistency": 0.8, "passed": True},
        )
    )
    everyone = sample_mod.reusable_people(conn, brief_id="brf_1")
    assert {p.id for p in everyone} == {
        "per_seg_0_0",
        "per_seg_0_1",
        "per_seg_0_2",
        "per_seg_1_0",
        "per_seg_1_1",
        "per_panel",
    }
    light = sample_mod.reusable_people(conn, brief_id="brf_1", calibration="light")
    assert {p.id for p in light} == {"per_seg_1_0", "per_seg_1_1", "per_panel"}
    full = sample_mod.reusable_people(conn, brief_id="brf_1", calibration="full")
    assert [p.id for p in full] == ["per_panel"]
    assert sample_mod.reusable_people(conn, brief_id="brf_1", exclude=["per_panel"]) != everyone


def test_pick_reuse_fills_quotas_with_chosen_people_first() -> None:
    people = [
        make_persona(f"per_{i}", f"P{i}", segment_id="seg_0", created_at=f"2026-01-0{i + 1}")
        for i in range(4)
    ] + [make_persona("per_b", "B", segment_id="seg_1")]
    segs = _segments(3)
    taken = sample_mod.pick_reuse(
        people, [(segs[0], 2), (segs[1], 5), (segs[2], 1)], preferred=["per_3"]
    )
    assert [p.id for p in taken] == ["per_3", "per_0", "per_b"]


def test_duplicates_of_flags_same_job_or_shared_hobbies() -> None:
    existing = [
        make_persona(
            "per_old",
            "Old",
            profile=make_profile(
                "Old",
                occupation={"title": "Barista", "description": ""},
                hobbies=["roller skating", "jazz records"],
            ),
        )
    ]
    same_job = make_persona(
        "per_a",
        "A",
        profile=make_profile(
            "A", occupation={"title": "Barista", "description": ""}, hobbies=["golf"]
        ),
    )
    same_hobby = make_persona(
        "per_b",
        "B",
        profile=make_profile(
            "B",
            occupation={"title": "Nurse", "description": ""},
            hobbies=["roller skating", "jazz"],
        ),
    )
    fresh = make_persona(
        "per_c",
        "C",
        profile=make_profile(
            "C", occupation={"title": "Pilot", "description": ""}, hobbies=["sailing", "chess"]
        ),
    )
    found = sample_mod.duplicates_of(existing, [same_job, same_hobby, fresh])
    assert found["per_a"].startswith("same job as Old")
    assert found["per_b"].startswith("shares pastimes with Old")
    assert "per_c" not in found


def test_plan_reuse_counts_people_and_shortfall(conn: sqlite3.Connection) -> None:
    _project_db(conn, segments=2)
    _existing_people(conn, 10, segment="seg_0")
    none = sample_mod.plan_reuse(conn, Sample(id="s", label="", size=30))
    assert none == {"mode": "none", "reused": 0, "to_generate": 30, "people": []}
    prefer = sample_mod.plan_reuse(
        conn, Sample(id="s", label="", size=30, meta={"reuse": "prefer"})
    )
    assert (prefer["reused"], prefer["to_generate"], prefer["compatible"]) == (10, 20, 10)
    only = sample_mod.plan_reuse(conn, Sample(id="s", label="", size=30, meta={"reuse": "only"}))
    assert (only["reused"], only["to_generate"]) == (10, 0)
    with pytest.raises(ValueError, match="reuse"):
        sample_mod.plan_reuse(conn, Sample(id="s", label="", size=30, meta={"reuse": "maybe"}))
    estimate = estimate_sample(30, "none", Config(project_dir=Path(".")), reused=prefer["reused"])
    assert estimate["personas_generated"] == 20
    assert estimate["reused"] == 10


def test_build_sample_prefer_reuses_and_generates_the_shortfall(
    conn: sqlite3.Connection, fake_llm: FakeLLM, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AGORA_MAX_WORKERS", "1")
    _project_db(conn, segments=2)
    _existing_people(conn, 15, segment="seg_0")  # seg_0 is fully covered
    _existing_people(conn, 5, segment="seg_1")  # seg_1 needs 10 more
    counter = iter(range(1000))
    for n in (6, 4):  # 10 for seg_1, batches of 6 and 4
        fake_llm.push(_batch([f"Person {next(counter)}" for _ in range(n)]))
    sample = SampleStore(conn).create("Mixed", 30, meta={"reuse": "prefer"})
    lines: list[str] = []

    built = build_sample(fake_llm, conn, sample, progress=lines.append)

    assert built.status == "ready"
    assert len(built.persona_ids) == 30
    assert built.meta["reused"] == 20 and built.meta["generated"] == 10
    assert len(fake_llm.calls) == 2
    assert any("Reusing 20 of 20" in line for line in lines)
    people = PersonaStore(conn).get_many(built.persona_ids)
    # Reused people keep their own origin; new people are stamped with this sample.
    assert sum(1 for p in people.values() if p.origin == "sample:smp_old") == 20
    assert sum(1 for p in people.values() if p.origin == f"sample:{built.id}") == 10
    assert all(p.segment_id == "seg_1" for p in people.values() if p.origin == f"sample:{built.id}")


def test_build_sample_only_mode_never_calls_the_model(
    conn: sqlite3.Connection, fake_llm: FakeLLM, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AGORA_MAX_WORKERS", "1")
    _project_db(conn, segments=2)
    _existing_people(conn, 16, segment="seg_0")
    _existing_people(conn, 16, segment="seg_1")
    sample = SampleStore(conn).create("Existing only", 30, meta={"reuse": "only"})
    built = build_sample(fake_llm, conn, sample)
    assert built.status == "ready" and len(built.persona_ids) == 30
    assert fake_llm.calls == []
    assert built.meta["generated"] == 0

    short = SampleStore(conn).create(
        "Too few", 40, meta={"reuse": "only", "reuse_ids": ["per_seg_0_3"]}
    )
    built = build_sample(fake_llm, conn, short)
    assert built.status == "ready"  # 32 compatible people still clear the minimum
    assert len(built.persona_ids) == 32
    assert "per_seg_0_3" in built.persona_ids
    assert fake_llm.calls == []


def test_build_sample_rejects_project_wide_duplicates(
    conn: sqlite3.Connection, fake_llm: FakeLLM, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AGORA_MAX_WORKERS", "1")
    _project_db(conn, segments=1)
    PersonaStore(conn).save(
        make_persona(
            "per_old",
            "Old Timer",
            status="active",
            segment_id="seg_0",
            profile=make_profile(
                "Old Timer",
                occupation={"title": "Freelance designer", "description": ""},
                hobbies=["birdwatching"],
            ),
        )
    )

    def fresh(k: int, title: str | None = None) -> dict:
        return make_profile(
            f"Person {k}",
            occupation={"title": title or f"Job {k}", "description": ""},
            # A unique content word per person, so the batch itself is varied.
            hobbies=[chr(97 + k % 26) * 3 + chr(97 + k // 26) * 3],
        )

    # One person in the first batch has Old Timer's job: the project-wide
    # check sets them aside even though the batch itself is varied. The
    # top-up round then asks for one more.
    first = [fresh(0, title="Freelance designer")]
    first += [fresh(k) for k in range(1, 6)]
    fake_llm.push(json.dumps(first))
    for start_at in (6, 12, 18, 24):
        fake_llm.push(json.dumps([fresh(k) for k in range(start_at, start_at + 6)]))
    fake_llm.push(json.dumps([fresh(30)]))
    sample = SampleStore(conn).create("Deduped", 30)
    lines: list[str] = []
    built = build_sample(fake_llm, conn, sample, progress=lines.append)
    assert built.status == "ready"
    assert len(built.persona_ids) == 30
    assert built.meta["duplicates"] == 1
    assert built.meta["rejected"] == 1
    assert built.meta["topup_rounds"] == 1
    assert len(fake_llm.calls) == 6
    assert any("look like someone already here" in line for line in lines)
    rejected = PersonaStore(conn).list("rejected")
    assert len(rejected) == 1
    assert rejected[0].calibration["duplicate_of"].startswith("same job as Old Timer")


def test_sample_estimate_route_reports_reuse(tmp_path: Path) -> None:
    project = tmp_path / "proj"
    project.mkdir()
    client = TestClient(create_app(project, workspace=tmp_path / "ws"))
    conn = connect(Config.load(project).db_path)
    _project_db(conn, segments=2)
    _existing_people(conn, 12, segment="seg_0")
    conn.close()
    plain = client.get("/api/samples/estimate", params={"size": 30}).json()
    assert plain["reused"] == 0 and plain["reuse"]["mode"] == "none"
    prefer = client.get("/api/samples/estimate", params={"size": 30, "reuse": "prefer"}).json()
    assert prefer["reused"] == 12 and prefer["personas_generated"] == 18
    only = client.get("/api/samples/estimate", params={"size": 30, "reuse": "only"}).json()
    assert only["calls"] == 0 and only["reused"] == 12
    assert client.get("/api/samples/estimate", params={"size": 30, "reuse": "x"}).status_code == 400
    created = client.post(
        "/api/samples",
        json={"size": 30, "reuse": "prefer", "persona_ids": ["per_seg_0_1", "per_seg_0_1"]},
    ).json()
    assert created["sample"]["meta"] == {"reuse": "prefer", "reuse_ids": ["per_seg_0_1"]}
    assert client.post("/api/samples", json={"size": 30, "reuse": "x"}).status_code == 400
