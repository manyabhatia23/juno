"""The sample experiment: a worked example served from a fixture, never stored."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agora.pipeline.sample_experiment import reset_sample
from agora.server import create_app


@pytest.fixture()
def client(tmp_path: Path) -> TestClient:
    reset_sample()
    project = tmp_path / "proj"
    project.mkdir()
    return TestClient(create_app(project, workspace=tmp_path / "ws"))


def test_sample_is_a_complete_experiment_with_a_result(client: TestClient) -> None:
    data = client.get("/api/experiments/sample").json()
    assert data["id"] == "sample"
    assert data["status"] == "complete"
    assert data["meta"]["sample"] == "rhode-gift-set-hook"
    assert data["problems"] == []
    result = data["result"]
    assert sorted(result["variants"]) == ["A", "B", "C"]
    assert result["respondents_total"] == 30
    primary = result["metrics"][result["primary"]]
    assert primary["comparison"]["decision"]["highest"] == "B"
    segments = {s["segment"] for s in primary["by_segment"]}
    assert "Sephora prestige skincare browsers" in segments
    assert result["profitability"] is not None
    assert data["markdown"].startswith("#")


def test_sample_filters_run_through_the_same_engine(client: TestClient) -> None:
    registered = client.get("/api/experiments/sample").json()["result"]
    segment = registered["metrics"][registered["primary"]]["by_segment"][0]["segment_id"]
    filtered = client.post(
        "/api/experiments/sample/analyse", json={"segment_ids": [segment], "alpha": 0.1}
    ).json()
    assert filtered["exploratory"] is True
    assert filtered["respondents_in_view"] < registered["respondents_total"]
    assert filtered["plan"]["alpha"] == registered["plan"]["alpha"]
    bad = client.post("/api/experiments/sample/analyse", json={"variants": ["A"]})
    assert bad.status_code == 400


def test_sample_never_touches_the_project(client: TestClient) -> None:
    client.get("/api/experiments/sample")
    client.post("/api/experiments/sample/analyse", json={})
    assert client.get("/api/experiments").json() == []
    assert client.get("/api/customers?limit=5").json()["total"] == 0
    assert client.get("/api/deliverables").json() == []
