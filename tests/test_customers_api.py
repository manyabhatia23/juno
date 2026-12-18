"""Tests for the Customers hub: aggregates, explorer query, history, panel moves, audiences."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient

from agora.config import Config
from agora.pipeline import audience
from agora.pipeline.objectives import build_experiment
from agora.server import create_app
from agora.store.db import connect
from agora.store.experiments import (
    ExperimentPersonaStore,
    ExperimentStore,
    ResponseStore,
    response_rows,
)
from agora.store.panels import PanelStore
from agora.store.personas import PersonaStore
from agora.store.research import BriefStore, SegmentStore
from agora.store.samples import SampleStore
from agora.types import Brief, Segment
from conftest import make_persona, make_profile


def _seed(conn: sqlite3.Connection) -> dict[str, str]:
    brief = BriefStore(conn).save(Brief(id="brf_1", company="Acme", markdown="# Acme"))
    SegmentStore(conn).save_many(
        [
            Segment(
                id="seg_0",
                brief_id=brief.id,
                name="Busy professionals",
                description="d",
                jtbd="j",
                share=0.6,
            ),
            Segment(id="seg_1", brief_id=brief.id, name="Students", description="d", jtbd="j"),
        ]
    )
    store = PersonaStore(conn)
    store.save(
        make_persona(
            "per_panel",
            "Ada Panel",
            status="active",
            segment_id="seg_0",
            profile=make_profile(
                "Ada Panel",
                age=41,
                income="$120,000 a year",
                residence="Seattle, Washington, USA",
                education="Master of Science",
                decision_style="Methodical, reads every review for weeks.",
                buying_behavior="Compares prices and waits for a sale; thrifty.",
            ),
            calibration={"mode": "full", "passed": True},
        )
    )
    store.save(
        make_persona(
            "per_draft",
            "Bo Draft",
            status="draft",
            segment_id="seg_1",
            profile=make_profile("Bo Draft", age=22, income="$30k", residence="Austin, Texas, USA"),
        )
    )
    sample = SampleStore(conn).create("Spring audience", 30)
    for i in range(30):
        store.save(
            make_persona(
                f"per_r{i}",
                f"Resp {i}",
                status="sample",
                role="respondent",
                origin=f"sample:{sample.id}",
                segment_id=f"seg_{i % 2}",
                profile=make_profile(
                    f"Resp {i}",
                    age=20 + i,
                    income=f"${40 + i},000 a year",
                    residence=f"City {i % 3}, State, USA",
                    buying_behavior="Impulsive, buys fast, does not compare."
                    if i % 2
                    else "Deal hunter on a budget, waits for discounts, compares prices.",
                ),
            )
        )
    store.save(make_persona("per_bad", "Rej", status="rejected"))
    sample.persona_ids = [f"per_r{i}" for i in range(30)]
    sample.status = "ready"
    SampleStore(conn).save(sample)
    # One run experiment with a frozen snapshot and responses for per_r0.
    experiment = build_experiment(
        name="Hook test",
        objective="clicks",
        design={"variants": [{"name": "Plain", "text": "a"}, {"name": "Bold", "text": "b"}]},
        audience={"source": "sample", "sample_id": sample.id, "size": 30},
    )
    experiment.status = "complete"
    experiment.execution = {
        "started_at": "2026-12-16T10:00:00Z",
        "audience": {"sample_id": sample.id},
    }
    ExperimentStore(conn).create(experiment)
    ExperimentPersonaStore(conn).freeze(experiment.id, [store.get(f"per_r{i}") for i in range(30)])  # type: ignore[misc]
    ResponseStore(conn).add(
        [
            response_rows(
                experiment.id,
                "per_r0",
                "A",
                session=0,
                repeat=0,
                measures={"click": 0.0, "rating": 2.0},
                reason="meh",
            ),
            response_rows(
                experiment.id,
                "per_r0",
                "B",
                session=1,
                repeat=0,
                measures={"click": 1.0, "rating": 4.0},
                reason="yes",
            ),
        ]
    )
    PanelStore(conn).create(
        kind="table", prompt="Would you switch?", persona_ids=["per_panel"], result={}
    )
    return {"sample": sample.id, "experiment": experiment.id}


def test_segment_profile_aggregates_demographics_and_buying(conn: sqlite3.Connection) -> None:
    _seed(conn)
    members = [
        p for p in PersonaStore(conn).list() if p.segment_id == "seg_0" and p.status != "rejected"
    ]
    profile = audience.segment_profile(members, total=32)
    assert profile["size"] == 16
    assert profile["composition"]["share"] == 0.5
    assert "not a market share" in profile["composition"]["note"]
    age = profile["demographics"]["age"]
    assert age["n"] == 16 and age["min"] == 20 and age["max"] == 48
    assert sum(b["count"] for b in age["bands"]) == 16
    assert profile["demographics"]["income"]["median"] is not None
    assert profile["demographics"]["regions"][0]["label"] == "USA"
    assert profile["demographics"]["education"][0]["label"] in ("Master's", "Other")
    price = profile["buying"]["price_sensitivity"]
    assert price["high"] >= 8  # the deal hunters
    assert price["low"] + price["medium"] + price["high"] == 16
    assert any(s["label"] == "Deal-driven" for s in profile["buying"]["decision_styles"])
    assert profile["psychographics"]["traits"]
    motivation_labels = {label for label, _ in audience.MOTIVATION_CATEGORIES}
    assert all(m["label"] in motivation_labels for m in profile["psychographics"]["motivations"])
    trigger_labels = {label for label, _ in audience.TRIGGER_CATEGORIES}
    assert all(t["label"] in trigger_labels for t in profile["buying"]["triggers"])
    assert profile["media"]["channels"]
    assert profile["calibration"]["passed"] == 1
    assert profile["coverage"]["age"] == 16


def test_parsers_handle_odd_inputs() -> None:
    assert audience.income_midpoint("$48,000–$55,000 a year") == 51500.0
    assert audience.income_midpoint("about 30k") == 30000.0
    assert audience.income_midpoint("$4,000 a month") == 48000.0
    assert audience.income_midpoint("prefers not to say") is None
    assert audience.income_midpoint(None) is None
    assert audience.age_band(17) == "Under 18" and audience.age_band(34) == "25 to 34"
    assert audience.age_band("old") is None
    assert audience.residence_region("Atlanta, Georgia, USA") == "USA"
    assert audience.residence_region("") is None
    assert audience.occupation_title({"occupation": {"title": "Nurse"}}) == "Nurse"
    assert audience.occupation_title({"occupation": "Nurse"}) == "Nurse"
    assert (
        audience.price_sensitivity({"buying_behavior": "Impulsive, splurges on premium gear"})
        == "low"
    )
    assert (
        audience.price_sensitivity(
            {"buying_behavior": "On a budget, hunts for deals and discounts"}
        )
        == "high"
    )
    assert audience.price_sensitivity({}) == "medium"
    assert audience.origin_label("sample:smp_1", {"smp_1": "Spring"}) == "Audience sample: Spring"
    assert audience.origin_label("") == "Built from the research"


def test_query_people_filters_sorts_and_pages(conn: sqlite3.Connection) -> None:
    ids = _seed(conn)
    everyone = audience.query_people(conn, limit=10)
    assert everyone["total"] == 32  # rejected left out by default
    assert len(everyone["items"]) == 10
    assert {f["key"] for f in everyone["facets"]["segments"]} == {"seg_0", "seg_1"}
    assert everyone["facets"]["in_panel"] == 1
    assert everyone["facets"]["took_part"] == 31  # 30 in the experiment, Ada at the round table
    respondents = audience.query_people(conn, roles=["respondent"], sort="age")
    assert respondents["total"] == 30
    assert respondents["items"][0]["age"] == 20
    assert respondents["items"][0]["origin_label"] == "Audience sample: Spring audience"
    assert respondents["items"][0]["participation"]["experiments"] == 1
    assert respondents["items"][0]["participation"]["audiences"] == 1
    assert audience.query_people(conn, q="ada")["items"][0]["id"] == "per_panel"
    assert audience.query_people(conn, segment_ids=["seg_1"])["total"] == 16
    assert audience.query_people(conn, age_bands=["18 to 24"])["total"] == 6
    assert audience.query_people(conn, price=["high"])["total"] >= 8
    assert audience.query_people(conn, calibration="passed")["total"] == 1
    assert audience.query_people(conn, took_part="none")["total"] == 1  # Bo
    assert audience.query_people(conn, statuses=["rejected"])["total"] == 1
    page2 = audience.query_people(conn, sort="name", limit=10, offset=30)
    assert len(page2["items"]) == 2
    assert ids["experiment"]


def test_archetypes_persist_profiles_and_count_experiments(conn: sqlite3.Connection) -> None:
    ids = _seed(conn)
    rows = audience.archetypes(conn)
    assert [r["name"] for r in rows] == ["Busy professionals", "Students"]
    busy = rows[0]
    assert busy["size"] == 16 and busy["in_panel"] == 1 and busy["respondents"] == 15
    assert busy["share"] == 0.6
    assert busy["experiments"] == [ids["experiment"]]
    assert busy["profile"]["size"] == 16
    stored = SegmentStore(conn).get("seg_0")
    assert stored is not None and stored.profile["size"] == 16


def test_history_lists_everything_a_person_did(conn: sqlite3.Connection) -> None:
    ids = _seed(conn)
    story = audience.history(conn, "per_r0")
    kinds = [e["kind"] for e in story["events"]]
    assert kinds == ["experiment"]
    event = story["events"][0]
    assert event["title"] == "Hook test"
    assert event["link"] == f"/vera/experiments/{ids['experiment']}"
    assert [a["variant"] for a in event["answers"]] == ["A", "B"]
    assert event["answers"][1]["value"] == 1.0
    assert event["answers"][1]["reason"] == "yes"
    assert story["audiences"][0]["label"] == "Spring audience"
    assert "never included" in story["note"]
    ada = audience.history(conn, "per_panel")
    assert [e["kind"] for e in ada["events"]] == ["panel"]


def test_customer_routes(tmp_path: Path) -> None:
    project = tmp_path / "proj"
    project.mkdir()
    client = TestClient(create_app(project, workspace=tmp_path / "ws"))
    conn = connect(Config.load(project).db_path)
    ids = _seed(conn)
    conn.close()

    page = client.get(
        "/api/customers", params={"role": "respondent", "limit": 5, "sort": "age"}
    ).json()
    assert page["total"] == 30 and len(page["items"]) == 5
    assert client.get("/api/customers", params={"sort": "bogus"}).status_code == 400
    archetypes = client.get("/api/customers/archetypes").json()
    assert archetypes[0]["name"] == "Busy professionals"
    assert client.get("/api/customers/per_r0/history").json()["events"][0]["kind"] == "experiment"
    assert client.get("/api/customers/per_nope/history").status_code == 404

    # Promote a respondent to the panel, then take them out again.
    promoted = client.post("/api/customers/per_r0/panel", json={"panel": True}).json()
    assert promoted == {"id": "per_r0", "status": "active", "role": "respondent", "in_panel": True}
    assert client.get("/api/personas", params={"status": "active"}).json()[0]["id"] in (
        "per_panel",
        "per_r0",
    )
    demoted = client.post("/api/customers/per_r0/panel", json={"panel": False}).json()
    assert demoted["status"] == "sample"
    assert client.post("/api/customers/per_panel/panel", json={"panel": False}).status_code == 409
    assert client.post("/api/customers/per_bad/panel", json={"panel": True}).status_code == 409
    # The frozen snapshot did not change with the promotion.
    conn = connect(Config.load(project).db_path)
    frozen = {p.id: p for p in ExperimentPersonaStore(conn).list(ids["experiment"])}
    conn.close()
    assert frozen["per_r0"].version == 1

    # Audiences: list, create, edit, duplicate, delete.
    listed = client.get("/api/audiences").json()
    assert listed[0]["kind"] == "sample" and listed[0]["used_by"][0]["id"] == ids["experiment"]
    assert listed[0]["used_by"][0]["snapshot"] is True
    created = client.post(
        "/api/audiences",
        json={
            "label": "Deal hunters",
            "description": "Budget first",
            "persona_ids": ["per_r0", "per_r2", "per_r0", "per_missing"],
        },
    ).json()
    assert created["kind"] == "saved" and created["persona_ids"] == ["per_r0", "per_r2"]
    assert created["status"] == "ready" and created["editable"] is True
    assert client.post("/api/audiences", json={"persona_ids": ["per_bad"]}).status_code == 400
    edited = client.put(
        f"/api/audiences/{created['id']}",
        json={
            "label": "Deal hunters v2",
            "description": "",
            "persona_ids": ["per_r0", "per_r2", "per_r4"],
        },
    ).json()
    assert edited["label"] == "Deal hunters v2" and edited["count"] == 3
    copy = client.post(f"/api/audiences/{created['id']}/duplicate").json()
    assert copy["label"] == "Deal hunters v2 (copy)" and copy["persona_ids"] == [
        "per_r0",
        "per_r2",
        "per_r4",
    ]
    assert client.delete(f"/api/audiences/{copy['id']}").json() == {"deleted": copy["id"]}
    assert client.delete(f"/api/audiences/{copy['id']}").status_code == 404
    assert client.put("/api/audiences/smp_nope", json={}).status_code == 404

    # A draft experiment pointing at an audience blocks its deletion.
    conn = connect(Config.load(project).db_path)
    draft = build_experiment(
        name="Draft", objective="clicks", audience={"source": "sample", "sample_id": created["id"]}
    )
    ExperimentStore(conn).create(draft)
    conn.close()
    assert client.delete(f"/api/audiences/{created['id']}").status_code == 409

    snapshot = client.get(f"/api/experiments/{ids['experiment']}/audience").json()
    assert snapshot["frozen"] is True and len(snapshot["people"]) == 30
    assert snapshot["audience"]["sample_id"] == ids["sample"]
    assert client.get("/api/experiments/exp_nope/audience").status_code == 404


def test_categories_read_behaviour_from_profile_words() -> None:
    assert audience.categorise(
        "She waits for reviews and asks her roommate before buying", audience.TRIGGER_CATEGORIES
    ) == ["Reviews and proof", "Friends and creators"]
    assert audience.categorise("", audience.BARRIER_CATEGORIES) == []
    assert "Price and value doubts" in audience.categorise(
        "She thinks the brand is overpriced", audience.BARRIER_CATEGORIES
    )


def test_query_people_can_keep_only_an_audience(conn: sqlite3.Connection) -> None:
    ids = _seed(conn)
    page = audience.query_people(
        conn, audience_id=ids["sample"], statuses=["active", "draft", "sample"]
    )
    sample = next(s for s in SampleStore(conn).list() if s.id == ids["sample"])
    assert page["total"] == len(sample.persona_ids)
    assert {row["id"] for row in page["items"]} <= set(sample.persona_ids)
    assert audience.query_people(conn, audience_id="smp_missing")["total"] == 0
