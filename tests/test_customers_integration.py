"""End-to-end checks across the Customers hub and experiments, with the fake model only.

The thread through these tests: respondents built for an experiment stay
outside the interactive panel until promoted, and nothing done afterwards
(editing the audience, reworking a profile, promoting a person) changes what
a finished run says.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import agora.server as server
from agora.config import Config
from agora.llm.base import FakeLLM
from agora.pipeline.experiment import run_experiment
from agora.pipeline.experiment_report import finalize
from agora.pipeline.objectives import build_experiment
from agora.pipeline.sample import plan_reuse
from agora.server import create_app
from agora.store.db import connect
from agora.store.experiments import ExperimentPersonaStore, ExperimentStore
from agora.store.personas import PersonaStore
from agora.store.research import BriefStore, SegmentStore
from agora.store.samples import SampleStore
from agora.types import Brief, Sample, Segment
from conftest import make_persona


def _answer(rating: int, click: bool) -> str:
    return json.dumps({"answers": {"rating": rating, "click": click}, "reason": "because"})


def _project(tmp_path: Path) -> tuple[Path, sqlite3.Connection]:
    project = tmp_path / "proj"
    project.mkdir()
    conn = connect(Config.load(project).db_path)
    brief = BriefStore(conn).save(Brief(id="brf_1", company="Acme", markdown="# Acme"))
    SegmentStore(conn).save_many(
        [
            Segment(id="seg_0", brief_id=brief.id, name="Busy", description="", jtbd=""),
            Segment(id="seg_1", brief_id=brief.id, name="Students", description="", jtbd=""),
        ]
    )
    store = PersonaStore(conn)
    store.save(make_persona("per_panel", "Ada Panel", status="active", segment_id="seg_0"))
    sample = SampleStore(conn).create("Spring", 30, meta={"brief_id": brief.id})
    for i in range(30):
        store.save(
            make_persona(
                f"per_r{i}",
                f"Resp {i}",
                status="sample",
                role="respondent",
                origin=f"sample:{sample.id}",
                segment_id=f"seg_{i % 2}",
                calibration={"mode": "none", "passed": True},
            )
        )
    sample.persona_ids = [f"per_r{i}" for i in range(30)]
    sample.status = "ready"
    SampleStore(conn).save(sample)
    return project, conn


def _run(
    conn: sqlite3.Connection, project: Path, sample_id: str, name: str = "Hook test", size: int = 30
):
    experiment = build_experiment(
        name=name,
        objective="clicks",
        design={"variants": [{"name": "Plain", "text": "a"}, {"name": "Bold", "text": "b"}]},
        audience={"source": "sample", "sample_id": sample_id, "size": size},
    )
    ExperimentStore(conn).create(experiment)
    llm = FakeLLM()
    for i in range(size):
        llm.push(_answer(2, False))
        llm.push(_answer(4, i % 4 != 0))
    done = run_experiment(llm, conn, experiment, project_dir=project)
    finalize(done, conn, config=Config.load(project)) if False else None  # noqa: B018
    return done


def test_respondents_wait_outside_the_panel_until_promoted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project, conn = _project(tmp_path)
    conn.close()
    client = TestClient(create_app(project, workspace=tmp_path / "ws"))
    monkeypatch.setattr(server, "build_llm", lambda config, conn: FakeLLM(["Sure."]))

    # The square and the panels only ever see the panel member.
    active = client.get("/api/personas", params={"status": "active"}).json()
    assert [p["id"] for p in active] == ["per_panel"]
    assert client.get("/api/personas/per_r0").json()["in_panel"] is False

    # Interviews, calls and round tables refuse an unpromoted respondent.
    chat = client.post("/api/personas/per_r0/chat", json={"message": "hi", "turns": []})
    assert chat.status_code == 409
    assert "interactive panel" in chat.json()["detail"]
    call = client.post("/api/personas/per_r0/call", json={"message": "hi", "turns": []})
    assert call.status_code == 409
    table = client.post(
        "/api/panel/table", json={"prompt": "Would you switch?", "persona_ids": ["per_r0"]}
    )
    assert table.status_code == 409
    rejected = client.post("/api/personas/per_r0/chat", json={"message": "hi", "turns": []})
    assert rejected.status_code == 409

    # Promotion opens the door, and the person now sits in the square too.
    promoted = client.post("/api/customers/per_r0/panel", json={"panel": True}).json()
    assert promoted["in_panel"] is True
    assert (
        client.post("/api/personas/per_r0/chat", json={"message": "hi", "turns": []}).status_code
        == 200
    )
    assert {p["id"] for p in client.get("/api/personas", params={"status": "active"}).json()} == {
        "per_panel",
        "per_r0",
    }
    # Stepping back out closes it again.
    client.post("/api/customers/per_r0/panel", json={"panel": False})
    assert (
        client.post("/api/personas/per_r0/chat", json={"message": "hi", "turns": []}).status_code
        == 409
    )


def test_edits_after_a_run_never_change_its_results(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AGORA_MAX_WORKERS", "1")
    project, conn = _project(tmp_path)
    sample_id = SampleStore(conn).list()[0].id
    done = _run(conn, project, sample_id)
    assert done.status == "complete"
    conn.close()
    client = TestClient(create_app(project, workspace=tmp_path / "ws"))

    def analysis() -> dict:
        res = client.post(f"/api/experiments/{done.id}/analyse", json={})
        assert res.status_code == 200
        return res.json()

    before = analysis()
    frozen_before = client.get(f"/api/experiments/{done.id}/audience").json()
    assert frozen_before["frozen"] is True
    assert len(frozen_before["people"]) == 30

    # 1. Edit the audience the run came from: drop half the people, rename it.
    edited = client.put(
        f"/api/audiences/{sample_id}",
        json={
            "label": "Spring, trimmed",
            "description": "",
            "persona_ids": [f"per_r{i}" for i in range(15)],
        },
    )
    assert edited.status_code == 200 and edited.json()["count"] == 15
    # 2. Rework a respondent's profile and promote another to the panel.
    conn = connect(Config.load(project).db_path)
    store = PersonaStore(conn)
    person = store.get("per_r3")
    assert person is not None
    person.profile = {
        **person.profile,
        "age": 71,
        "occupation": {"title": "Retired", "description": ""},
    }
    person.name = "Someone Else"
    store.save(person)
    conn.close()
    client.post("/api/customers/per_r5/panel", json={"panel": True})
    # 3. Delete a different, unrelated audience to be sure deletes are scoped.
    other = client.post(
        "/api/audiences", json={"label": "Other", "description": "", "persona_ids": ["per_r1"]}
    ).json()
    assert client.delete(f"/api/audiences/{other['id']}").status_code == 200

    after = analysis()
    for key in (
        "primary",
        "hypothesis_result",
        "decision",
        "metrics",
        "ranking",
        "respondents",
        "execution",
    ):
        assert after[key] == before[key], key
    frozen_after = client.get(f"/api/experiments/{done.id}/audience").json()
    # Only the audience's display name is read live (it was renamed above);
    # every frozen field is unchanged.
    strip = lambda payload: {  # noqa: E731
        **payload,
        "people": [{k: v for k, v in r.items() if k != "origin_label"} for r in payload["people"]],
    }
    assert strip(frozen_after) == strip(frozen_before)
    row = next(r for r in after["respondents"] if r.get("persona_id", r.get("id")) == "per_r3")
    assert row["name"] == "Resp 3" and row["age"] == 34  # the frozen copy, not the rework
    # The live record did change, and the person's history still points at the run.
    assert client.get("/api/personas/per_r3").json()["name"] == "Someone Else"
    history = client.get("/api/customers/per_r3/history").json()
    assert [e["kind"] for e in history["events"]] == ["experiment"]
    assert history["events"][0]["id"] == done.id
    assert len(history["events"][0]["answers"]) == 2
    # Nothing in the explorer payload for a person carries their past answers,
    # so no prompt built from a persona record can see them either.
    row = client.get("/api/customers", params={"q": "Resp 4"}).json()["items"][0]
    assert "answers" not in row and "responses" not in row


def test_saved_audience_feeds_an_experiment_and_reuse_plans_from_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AGORA_MAX_WORKERS", "1")
    project, conn = _project(tmp_path)
    conn.close()
    client = TestClient(create_app(project, workspace=tmp_path / "ws"))
    # A saved audience assembled by hand from existing respondents and the panel member.
    ids = [f"per_r{i}" for i in range(30)] + ["per_panel"]
    saved = client.post(
        "/api/audiences", json={"label": "Everyone so far", "description": "", "persona_ids": ids}
    ).json()
    assert saved["kind"] == "saved" and saved["count"] == 31 and saved["status"] == "ready"
    # The wizard's estimate sees it as a sample an experiment can use.
    assert any(
        s["sample_id"] == saved["id"]
        for s in client.get("/api/samples/compatible", params={"size": 30}).json()
    )

    conn = connect(Config.load(project).db_path)
    done = _run(conn, project, saved["id"], name="Saved-set run", size=31)
    assert done.status == "complete"
    assert done.execution["audience"]["kind"] == "saved"
    assert done.execution["audience"]["label"] == "Everyone so far"
    frozen = ExperimentPersonaStore(conn).list(done.id)
    assert len(frozen) == 31
    # Reused people keep their origin in the snapshot; the panel member is marked panel.
    assert {p.role for p in frozen} == {"respondent", "panel"}
    # A new sample that prefers reuse would draw on these same people without a call.
    plan = plan_reuse(conn, Sample(id="s", label="", size=30, meta={"reuse": "prefer"}))
    assert plan["reused"] == 30 and plan["to_generate"] == 0
    only = client.get("/api/samples/estimate", params={"size": 30, "reuse": "only"}).json()
    assert only["calls"] == 0 and only["reused"] == 30
    conn.close()
    # The saved set is still editable after the run and the run keeps its copy.
    trimmed = client.put(
        f"/api/audiences/{saved['id']}",
        json={"label": "Everyone so far", "description": "", "persona_ids": ids[:10]},
    ).json()
    assert trimmed["count"] == 10
    assert len(client.get(f"/api/experiments/{done.id}/audience").json()["people"]) == 31
