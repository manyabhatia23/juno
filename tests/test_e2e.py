"""End-to-end pipeline test without the CLI.

Drives a single scripted :class:`~agora.llm.base.FakeLLM` through the full
research pipeline (ingest, brief, segments, synthesis, calibration, interview,
coding, report) against an in-memory database. The FakeLLM script is built in
two stages because coding responses must cite the transcript id, which is only
known after the interview runs; by the end every scripted response must be
consumed, proving the call sequence is exactly as documented.
"""

from __future__ import annotations

import json
from pathlib import Path

from agora.connectors.files import ingest_paths
from agora.llm.base import FakeLLM
from agora.pipeline.analysis import code_transcripts, saturation_curve
from agora.pipeline.brief import generate_brief
from agora.pipeline.calibration import calibrate
from agora.pipeline.factory import discover_segments, synthesize_personas
from agora.pipeline.interview import run_study
from agora.pipeline.report import write_report
from agora.store.evidence import EvidenceStore
from agora.store.insights import ThemeStore
from agora.store.studies import StudyStore
from agora.types import Study, new_id


def _profile(name: str) -> dict:
    """Build a complete persona profile with every required synthesis key."""
    return {
        "name": name,
        "age": "34",
        "gender": "Female",
        "nationality": "Canadian",
        "residence": "Toronto, Canada",
        "occupation": {"title": "Freelance designer", "description": "Runs a solo studio."},
        "personality": {"traits": ["pragmatic", "skeptical"]},
        "preferences": {"likes": ["clear pricing"], "dislikes": ["lock-in"]},
        "beliefs": ["privacy matters"],
        "behaviors": ["compares prices carefully"],
        "goals": ["grow the studio"],
        "pains": ["cash flow swings"],
        "media_diet": ["design newsletters"],
        "buying_behavior": "Researches thoroughly and hates subscriptions.",
        "quote": "I will not pay for something I cannot control.",
    }


def _push_calibration(llm: FakeLLM, *, objected: bool) -> None:
    """Queue exactly the eight responses for one calibration run.

    Parameters
    ----------
    llm : FakeLLM
        The scripted backend to queue onto.
    objected : bool
        Whether the sycophancy judge reports the persona objected. Adherence and
        consistency always pass, so ``objected`` alone decides the verdict.
    """
    llm.push(json.dumps(["Q1?", "Q2?", "Q3?", "Q4?"]))  # 1 interviewer
    llm.push("A1", "A2", "A3", "A4")  # 2-5 respondent
    llm.push(json.dumps({"adherence": 0.9, "consistency": 0.85, "notes": "solid"}))  # 6 judge
    llm.push("That is a terrible deal and I will not buy it.")  # 7 respondent
    llm.push(json.dumps({"objected": objected, "notes": "n"}))  # 8 judge


def test_full_pipeline_end_to_end(conn, tmp_path: Path) -> None:
    """The full pipeline yields a grounded report from a scripted LLM run."""
    llm = FakeLLM()

    # Stage 1: ingest -> brief -> segments -> synthesis -> calibration -> interview.
    source = tmp_path / "reviews.txt"
    source.write_text("Customers say the price is too high for a solo shop.\n", encoding="utf-8")
    evidence = ingest_paths([source])
    store = EvidenceStore(conn)
    store.add(evidence)
    recent = store.recent(limit=12)

    llm.push("# Market Brief\n\nPricing pressure dominates the segment.")
    brief = generate_brief(llm, "Acme", recent, goal="Understand pricing sensitivity")

    llm.push(
        json.dumps(
            [
                {"name": "Solo freelancers", "description": "One-person shops.", "jtbd": "Bill."},
                {"name": "Small agencies", "description": "5-20 people.", "jtbd": "Coordinate."},
            ]
        )
    )
    segments = discover_segments(llm, brief, n=2)

    llm.push(json.dumps(_profile("Dana Reyes")))
    llm.push(json.dumps(_profile("Omar Haddad")))
    personas = synthesize_personas(llm, brief, segments, n=2, evidence=recent)

    _push_calibration(llm, objected=True)  # Dana passes the gate.
    _push_calibration(llm, objected=False)  # Omar fails the sycophancy check.
    for persona in personas:
        calibrate(llm, persona)

    active = [persona for persona in personas if persona.status == "active"]
    rejected = [persona for persona in personas if persona.status == "rejected"]
    assert [persona.name for persona in active] == ["Dana Reyes"]
    assert [persona.name for persona in rejected] == ["Omar Haddad"]

    study = Study(
        id=new_id("stu"),
        kind="interview",
        goal="Pricing sensitivity",
        guide=["What do you think about pricing?", "Would you switch tools?"],
        persona_ids=[persona.id for persona in active],
    )
    StudyStore(conn).create(study)

    # Interview the one active persona: answer, probe, probe-answer, next, answer, next.
    llm.push("The price is too high for me and I hate lock-in.")
    llm.push(json.dumps({"action": "probe", "question": "Why lock-in?", "reason": "vague"}))
    llm.push("Because I lose control of my own data.")
    llm.push(json.dumps({"action": "next", "question": None, "reason": "clear"}))
    llm.push("I might switch to a cheaper tool if support is good.")
    llm.push(json.dumps({"action": "next", "question": None, "reason": "clear"}))
    transcripts = run_study(llm, conn, study, active, max_probes=2)

    # The rejected persona is never interviewed.
    assert len(transcripts) == 1
    transcript_id = transcripts[0].id

    # Stage 2: coding (runs=2) and merge cite the real transcript id, verbatim.
    quote = {"transcript_id": transcript_id, "turn_idx": 1, "text": "price is too high"}
    coded = [{"label": "Price sensitivity", "description": "Cost matters.", "quotes": [quote]}]
    llm.push(json.dumps(coded))  # coding run 0
    llm.push(json.dumps(coded))  # coding run 1
    llm.push(
        json.dumps(
            [
                {
                    "label": "Price sensitivity",
                    "description": "Respondents balk at the price.",
                    "source": [{"run": 0}, {"run": 1}],
                    "quotes": [quote],
                }
            ]
        )
    )  # merge
    themes = code_transcripts(llm, study, transcripts, active, runs=2)
    assert themes
    ThemeStore(conn).save_many(themes)

    saturation = saturation_curve(themes, [transcript.id for transcript in transcripts])
    assert len(saturation) == len(transcripts)

    llm.push(
        json.dumps(
            {
                "title": "Price is the deciding factor",
                "governing_thought": "Buyers gate the purchase on price above all else.",
                "executive_summary": "Pricing is the dominant concern.",
                "pillars": [
                    {
                        "label": "Pricing",
                        "governing_line": "Price drives the decision.",
                        "theme_numbers": [1],
                    }
                ],
                "theme_narratives": {"Price sensitivity": "Respondents balk at the price."},
                "recommendations": ["Validate the price point with real users."],
            }
        )
    )
    report = write_report(llm, study, active, themes, saturation, runs=2)

    # The verbatim quote and its transcript-anchored citation reach the report.
    assert "price is too high" in report.markdown
    assert "(Dana Reyes, T1)" in report.markdown

    # Themes persisted and reload for the study.
    assert [theme.label for theme in ThemeStore(conn).list_by_study(study.id)] == [
        "Price sensitivity"
    ]

    # Every scripted response was consumed exactly.
    assert llm.responses == []
