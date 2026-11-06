"""The creator budget plan: tiers with jobs, Champi-style lines, worked out in code."""

from __future__ import annotations

from fastapi.testclient import TestClient

from agora.pipeline.collab_plan import plan_budget
from agora.server import create_app


def test_default_plan_is_three_mid_eight_micro_twenty_five_nano() -> None:
    plan = plan_budget(None)
    assert plan["default"] is True
    counts = {line["tier"]: line["count"] for line in plan["lines"] if line["tier"]}
    assert counts == {"mid": 3, "micro": 8, "nano": 25}
    fees = 3 * 2 * 8000 + 8 * 2 * 1500 + 25 * 250
    assert plan["creator_fees"] == fees
    assert plan["total"] == round(fees * 1.15 * 1.10)
    assert all(line["job"] for line in plan["lines"] if line["tier"])
    assert "not an A/B test" in plan["note"]


def test_budget_is_split_across_tiers_that_fit_it() -> None:
    small = plan_budget(3000)
    assert {line["tier"] for line in small["lines"] if line["tier"]} == {"nano"}
    assert small["total"] <= 3000
    big = plan_budget(135_000)
    tiers = {line["tier"]: line["count"] for line in big["lines"] if line["tier"]}
    assert set(tiers) == {"mid", "micro", "nano"} and tiers["nano"] <= 30
    # Money past the creator caps goes to a paid boost, and the total matches the budget.
    assert any(line["line"] == "Paid boost" for line in big["lines"])
    assert abs(big["total"] - 135_000) <= 1
    assert plan_budget(300_000)["lines"][0]["tier"] == "macro"


def test_plan_endpoint(tmp_path) -> None:  # noqa: ANN001
    client = TestClient(create_app(tmp_path / "p"))
    assert client.get("/api/collabs/plan").json()["default"] is True
    body = client.get("/api/collabs/plan", params={"budget": 50000}).json()
    assert body["budget"] == 50000 and body["lines"]
    assert client.get("/api/collabs/plan", params={"budget": -5}).status_code == 400
