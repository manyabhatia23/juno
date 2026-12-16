"""Tests for the experiment and sample routes in :mod:`agora.experiments_api`."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agora.config import Config
from agora.server import create_app
from agora.store.db import connect
from agora.store.experiments import ResponseStore, response_rows
from agora.store.samples import SampleStore


@pytest.fixture()
def client(tmp_path: Path) -> TestClient:
    project = tmp_path / "proj"
    project.mkdir()
    return TestClient(create_app(project, workspace=tmp_path / "ws"))


def _body(**overrides: object) -> dict:
    body = {
        "name": "Hook test",
        "objective": "clicks",
        "design": {"variants": [{"name": "Plain", "text": "a"}, {"name": "Bold", "text": "b"}]},
    }
    body.update(overrides)
    return body


def test_catalogue_lists_objectives_and_limits(client: TestClient) -> None:
    data = client.get("/api/experiments/catalogue").json()
    keys = [o["key"] for o in data["objectives"]]
    assert keys == [
        "clicks",
        "views",
        "impressions",
        "interactions",
        "conversions",
        "profitability",
    ]
    assert data["min_respondents"] == 30
    assert data["sample_presets"] == [30, 50]
    assert "rating" in data["measures"]
    assert data["designs"] == ["paired", "independent"]
    impressions = next(o for o in data["objectives"] if o["key"] == "impressions")
    assert impressions["caveat"]


def test_create_get_list_update_delete_round_trip(client: TestClient) -> None:
    created = client.post("/api/experiments", json=_body()).json()
    assert created["status"] == "draft"
    assert created["problems"] == []
    assert created["design"]["variants"][0]["letter"] == "A"
    experiment_id = created["id"]

    listed = client.get("/api/experiments").json()
    assert [e["id"] for e in listed] == [experiment_id]
    assert "result" not in listed[0]

    detail = client.get(f"/api/experiments/{experiment_id}").json()
    assert detail["result"] == {}
    assert detail["markdown"] == ""

    updated = client.put(
        f"/api/experiments/{experiment_id}",
        json=_body(name="Renamed", hypothesis={"alpha": 0.01, "threshold": 0.1}),
    ).json()
    assert updated["name"] == "Renamed"
    assert updated["hypothesis"]["alpha"] == 0.01
    assert updated["id"] == experiment_id

    assert client.delete(f"/api/experiments/{experiment_id}").json() == {"deleted": experiment_id}
    assert client.get(f"/api/experiments/{experiment_id}").status_code == 404
    assert client.delete(f"/api/experiments/{experiment_id}").status_code == 404


def test_drafts_keep_problems_instead_of_failing(client: TestClient) -> None:
    created = client.post("/api/experiments", json={"name": "", "objective": "clicks"}).json()
    assert created["id"].startswith("exp_")
    assert any("name" in p for p in created["problems"])
    assert any("variants" in p for p in created["problems"])


def test_update_is_refused_once_the_plan_is_frozen(client: TestClient, tmp_path: Path) -> None:
    created = client.post("/api/experiments", json=_body()).json()
    conn = connect(Config.load(tmp_path / "proj").db_path)
    try:
        from agora.store.experiments import ExperimentStore

        store = ExperimentStore(conn)
        experiment = store.get(created["id"])
        experiment.status = "running"
        store.save(experiment)
    finally:
        conn.close()
    response = client.put(
        f"/api/experiments/{created['id']}", json=_body(hypothesis={"alpha": 0.2})
    )
    assert response.status_code == 409
    assert "cannot change" in response.json()["detail"]
    # A rename alone is still fine.
    renamed = client.put(f"/api/experiments/{created['id']}", json=_body(name="Later"))
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "Later"
    assert renamed.json()["status"] == "running"


def test_responses_and_samples_are_listed(client: TestClient, tmp_path: Path) -> None:
    created = client.post("/api/experiments", json=_body()).json()
    conn = connect(Config.load(tmp_path / "proj").db_path)
    try:
        ResponseStore(conn).add(
            [
                response_rows(
                    created["id"],
                    "per_1",
                    "A",
                    session=0,
                    repeat=0,
                    measures={"rating": 4},
                    reason="r",
                )
            ]
        )
        sample = SampleStore(conn).create("Shoppers", 30)
    finally:
        conn.close()
    rows = client.get(f"/api/experiments/{created['id']}/responses").json()
    assert rows[0]["persona_id"] == "per_1"
    assert rows[0]["measures"] == {"rating": 4}
    assert client.get("/api/experiments/exp_nope/responses").status_code == 404

    samples = client.get("/api/samples").json()
    assert samples[0]["id"] == sample.id
    assert samples[0]["count"] == 0
    assert client.get(f"/api/samples/{sample.id}").json()["label"] == "Shoppers"
    assert client.get("/api/samples/smp_nope").status_code == 404
