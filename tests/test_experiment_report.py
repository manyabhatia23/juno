"""Tests for the analysis and report: registered view, exploratory labels, profit, export."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import agora.cli as cli
from agora.config import Config
from agora.llm.base import FakeLLM
from agora.pipeline.experiment_report import (
    TRADITIONAL_DEFAULTS,
    analyse,
    finalize,
    render_experiment_report,
)
from agora.pipeline.objectives import build_experiment
from agora.server import create_app
from agora.store.db import connect
from agora.store.experiments import ExperimentStore, ResponseStore, response_rows
from agora.store.personas import PersonaStore
from agora.store.samples import SampleStore
from conftest import make_persona


def _seed(conn: sqlite3.Connection, *, n: int = 30, kind: str = "paired", lift: float = 1.0):
    """A finished two-variant experiment where B beats A on rating and click."""
    personas = PersonaStore(conn)
    ids = []
    for i in range(n):
        persona = make_persona(
            f"per_{i}", f"Person {i}", status="sample", segment_id=f"seg_{i % 2}"
        )
        personas.save(persona)
        ids.append(persona.id)
    sample = SampleStore(conn).create("Sample", n)
    sample.persona_ids = ids
    sample.status = "ready"
    SampleStore(conn).save(sample)
    experiment = build_experiment(
        name="Hook test",
        objective="clicks",
        hypothesis={"threshold": 0.5, "values": {"click": 2.0}},
        design={
            "kind": kind,
            "variants": [
                {"name": "Plain", "text": "Plain copy", "cost_per_mille": 10},
                {"name": "Bold", "text": "Bold copy", "cost_per_mille": 40},
            ],
        },
        audience={"source": "sample", "sample_id": sample.id, "size": n},
    )
    ExperimentStore(conn).create(experiment)
    rows = []
    assignment = {}
    for i, pid in enumerate(ids):
        letters = ["A", "B"] if kind == "paired" else [["A", "B"][i % 2]]
        assignment[pid] = letters
        for session, letter in enumerate(letters):
            base = 2 + (i % 3)
            rating = base if letter == "A" else min(5, base + lift)
            click = 1.0 if (letter == "B" and i % 4 != 0) or (letter == "A" and i % 4 == 0) else 0.0
            rows.append(
                response_rows(
                    experiment.id,
                    pid,
                    letter,
                    session=session,
                    repeat=0,
                    measures={"rating": float(rating), "click": click, "attention": 1.0},
                    reason=f"{letter} felt {'bold' if letter == 'B' else 'plain'}",
                )
            )
    ResponseStore(conn).add(rows)
    experiment.status = "complete"
    experiment.execution = {
        "respondents": n,
        "calls_planned": len(rows),
        "calls_failed": 0,
        "vision": False,
        "vision_note": None,
        "assignment": assignment,
    }
    ExperimentStore(conn).save(experiment)
    return experiment


def test_registered_view_is_not_exploratory_and_keeps_the_plan(
    conn: sqlite3.Connection, tmp_path: Path
) -> None:
    experiment = _seed(conn)
    config = Config(project_dir=tmp_path)
    analysis = analyse(conn, experiment, config=config)

    assert analysis["exploratory"] is False
    assert analysis["exploratory_reasons"] == []
    assert analysis["plan"]["primary_metric"] == "click"
    assert analysis["plan"]["alpha"] == 0.05
    assert analysis["plan"]["threshold"] == 0.5
    assert analysis["primary"] == "click"
    assert analysis["respondents_total"] == analysis["respondents_in_view"] == 30
    assert set(analysis["metrics"]) == {"rating", "click", "attention"}
    click = analysis["metrics"]["click"]
    assert click["primary"] is True
    assert click["comparison"]["selection"]["pairwise"] == "mcnemar"
    assert click["comparison"]["decision"]["highest"] == "B"
    assert analysis["decision"]["status"] in {
        "supported",
        "partial",
        "inconclusive",
        "no_difference",
    }
    assert analysis["hypothesis_result"]["p_value"] is not None
    assert "p = " in analysis["hypothesis_result"]["statement"]
    # Distributions: yes/no counts for click, 1..5 for rating.
    assert [d["label"] for d in click["distribution"]["A"]] == ["No", "Yes"]
    assert sum(d["count"] for d in click["distribution"]["B"]) == 30
    assert len(analysis["metrics"]["rating"]["distribution"]["A"]) == 5
    # Segment heatmap has both segments and both variants.
    segments = analysis["metrics"]["click"]["by_segment"]
    assert {s["segment_id"] for s in segments} == {"seg_0", "seg_1"}
    assert all(set(s["cells"]) == {"A", "B"} for s in segments)
    # Drill-down rows carry reasons per variant.
    first = analysis["respondents"][0]
    assert first["order"] == ["A", "B"]
    assert first["variants"]["B"]["reasons"] == ["B felt bold"]
    assert first["variants"]["A"]["measures"]["rating"] == [2.0]
    # Simulated and not validated, always.
    assert analysis["validation"]["validated"] is False
    assert "synthetic" in analysis["simulation_note"]


def test_filters_make_the_view_exploratory_and_keep_pairing(conn: sqlite3.Connection) -> None:
    experiment = _seed(conn)
    analysis = analyse(conn, experiment, segment_ids=["seg_0"], metric="rating", alpha=0.1)
    assert analysis["exploratory"] is True
    reasons = " ".join(analysis["exploratory_reasons"])
    assert "segments" in reasons and "rating" in reasons and "alpha" in reasons
    assert analysis["respondents_in_view"] == 15
    assert analysis["respondents_total"] == 30
    rating = analysis["metrics"]["rating"]["comparison"]
    assert rating["selection"]["pairwise"] == "paired_t"
    # Pairing kept: the paired test uses the 15 respondents who answered both.
    assert rating["pairwise"][0]["n"] == 15
    assert analysis["view"]["alpha"] == 0.1
    assert analysis["plan"]["alpha"] == 0.05  # the plan itself never changes

    by_persona = analyse(
        conn, experiment, persona_ids=[f"per_{i}" for i in range(30) if i % 3 == 0]
    )
    assert by_persona["respondents_in_view"] == 10
    assert "respondents" in " ".join(by_persona["exploratory_reasons"])

    with pytest.raises(ValueError, match="at least two"):
        analyse(conn, experiment, variants=["A"])
    with pytest.raises(ValueError, match="not measured"):
        analyse(conn, experiment, metric="purchase_intent")


def test_independent_design_uses_independent_tests(conn: sqlite3.Connection) -> None:
    experiment = _seed(conn, n=40, kind="independent")
    analysis = analyse(conn, experiment)
    click = analysis["metrics"]["click"]["comparison"]
    assert click["selection"]["pairwise"] == "two_proportion_z"
    assert analysis["metrics"]["rating"]["comparison"]["selection"]["pairwise"] == "welch_t"
    assert analysis["respondents"][0]["order"] in (["A"], ["B"])
    assert len(analysis["respondents"][0]["variants"]) == 1


def test_profitability_ranks_by_net_value_and_cost_benefit_uses_assumptions(
    conn: sqlite3.Connection, tmp_path: Path
) -> None:
    experiment = _seed(conn)
    config = Config(project_dir=tmp_path)
    analysis = analyse(conn, experiment, config=config)
    profit = analysis["profitability"]
    assert profit["valued_measures"] == ["click"]
    rows = {r["letter"]: r for r in profit["variants"]}
    # B clicks for 22 of 30 (x $2 x 1000 = 1466.67 gross, minus $40); A for 8 of 30.
    assert rows["B"]["gross_per_mille"] == pytest.approx(22 / 30 * 2000)
    assert rows["B"]["net_per_mille"] == pytest.approx(22 / 30 * 2000 - 40)
    assert rows["A"]["net_per_mille"] == pytest.approx(8 / 30 * 2000 - 10)
    assert rows["B"]["ci"][0] < rows["B"]["net_per_mille"] < rows["B"]["ci"][1]
    assert profit["best"] == "B"
    assert [r["rank"] for r in profit["variants"]] == [1, 2]
    assert analysis["ranking"] == {"by": "click", "label": "Would click", "order": ["B", "A"]}

    cb = analysis["cost_benefit"]
    assert cb["juno"]["usd"] is not None and cb["juno"]["usd"] > 0
    assert [line["item"] for line in cb["juno"]["lines"]] == [
        "Running the experiment",
        "Building the audience sample",
    ]
    assert cb["traditional"]["respondents"] == 200  # paired: one panel
    assert cb["traditional"]["panel_only_usd"] == pytest.approx(200 * 7.35)
    assert cb["traditional"]["assumptions"] == TRADITIONAL_DEFAULTS
    assert any(src["url"] for src in cb["traditional"]["sources"])

    custom = analyse(
        conn,
        experiment,
        config=config,
        assumptions={
            "cost_per_complete_usd": 10,
            "respondents_per_variant": 100,
            "bogus": 5,
            "fielding_days": -1,
        },
    )["cost_benefit"]["traditional"]
    assert custom["respondents"] == 100
    assert custom["panel_only_usd"] == pytest.approx(1000.0)
    assert custom["fielding_days"] == TRADITIONAL_DEFAULTS["fielding_days"]  # negative ignored
    assert "bogus" not in custom["assumptions"]
    # Profitability objective ranks by net value instead.
    experiment.objective = "profitability"
    assert analyse(conn, experiment)["ranking"]["by"] == "net_per_mille"
    # No values entered: no profitability section.
    experiment.hypothesis["values"] = {}
    assert analyse(conn, experiment)["profitability"] is None


def test_no_difference_is_reported_honestly(conn: sqlite3.Connection) -> None:
    experiment = _seed(conn, lift=0.0)
    analysis = analyse(conn, experiment, metric="rating")
    rating = analysis["metrics"]["rating"]["comparison"]
    assert rating["decision"]["status"] in {"no_difference", "inconclusive"}
    assert rating["decision"]["winner"] is None
    assert analysis["hypothesis_result"]["reject_null"] is False


def test_report_renders_and_finalize_stores_it(conn: sqlite3.Connection, tmp_path: Path) -> None:
    experiment = _seed(conn)
    config = Config(project_dir=tmp_path)
    done = finalize(conn, experiment, config=config)
    assert done.result["primary"] == "click"
    markdown = done.markdown
    assert markdown.startswith("# Hook test")
    for heading in (
        "## Hypotheses",
        "## Results",
        "## Statistical test",
        "## Profitability",
        "## Cost and time compared with traditional research",
        "## Simulated, not validated",
    ):
        assert heading in markdown
    assert "| 1 | B: Bold |" in markdown
    assert "Exploratory view" not in markdown
    assert "McNemar" in markdown
    stored = ExperimentStore(conn).get(experiment.id)
    assert stored.markdown == markdown
    assert stored.result["decision"] == done.result["decision"]

    exploratory = render_experiment_report(analyse(conn, experiment, segment_ids=["seg_1"]))
    assert "**Exploratory view.**" in exploratory
    assert "15 synthetic respondents of 30" in exploratory


def test_cli_run_finalizes_the_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    import json

    monkeypatch.setenv("AGORA_MAX_WORKERS", "1")
    project = tmp_path / "proj"
    assert cli.main(["init", "-p", str(project)]) == 0
    conn = connect(project / "agora.db")
    experiment = _seed(conn)
    ResponseStore(conn).delete_for(experiment.id)
    experiment.status = "draft"
    experiment.execution = None
    ExperimentStore(conn).save(experiment)
    conn.close()
    answers = [
        json.dumps({"answers": {"rating": 4, "click": True, "attention": True}, "reason": "ok"})
    ] * 60
    monkeypatch.setattr(cli, "build_llm", lambda config, conn: FakeLLM(answers))

    assert (
        cli.main(["experiment", "run", "-p", str(project), "--experiment-id", experiment.id]) == 0
    )
    assert "Analysis saved." in capsys.readouterr().out
    conn = connect(project / "agora.db")
    stored = ExperimentStore(conn).get(experiment.id)
    conn.close()
    assert stored.status == "complete"
    assert stored.markdown.startswith("# Hook test")
    assert stored.result["exploratory"] is False


def test_analyse_and_export_routes(tmp_path: Path) -> None:
    project = tmp_path / "proj"
    project.mkdir()
    client = TestClient(create_app(project, workspace=tmp_path / "ws"))
    conn = connect(Config.load(project).db_path)
    experiment = _seed(conn)
    draft = build_experiment(name="Draft", objective="clicks")
    ExperimentStore(conn).create(draft)
    conn.close()

    full = client.post(f"/api/experiments/{experiment.id}/analyse", json={})
    assert full.status_code == 200
    assert full.json()["exploratory"] is False
    assert full.json()["cost_benefit"]["juno"]["usd"] is not None

    filtered = client.post(
        f"/api/experiments/{experiment.id}/analyse",
        json={"segment_ids": ["seg_0"], "assumptions": {"cost_per_complete_usd": 12}},
    ).json()
    assert filtered["exploratory"] is True
    assert filtered["respondents_in_view"] == 15
    assert filtered["cost_benefit"]["traditional"]["assumptions"]["cost_per_complete_usd"] == 12

    assert (
        client.post(
            f"/api/experiments/{experiment.id}/analyse", json={"variants": ["A"]}
        ).status_code
        == 400
    )
    assert client.post(f"/api/experiments/{draft.id}/analyse", json={}).status_code == 409
    assert client.post("/api/experiments/exp_nope/analyse", json={}).status_code == 404
    assert client.get("/api/experiments/catalogue").json()["assumptions"] == TRADITIONAL_DEFAULTS

    assert (
        client.get(f"/api/export/experiments/{experiment.id}.docx").status_code == 409
    )  # no report yet
    conn = connect(Config.load(project).db_path)
    finalize(conn, ExperimentStore(conn).get(experiment.id))
    conn.close()
    exported = client.get(f"/api/export/experiments/{experiment.id}.docx")
    assert exported.status_code == 200
    assert exported.headers["content-type"].startswith("application/vnd.openxmlformats")
    assert exported.content[:2] == b"PK"
    assert client.get("/api/export/experiments/exp_nope.docx").status_code == 404
