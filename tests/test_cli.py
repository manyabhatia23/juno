"""Tests for the argparse command line interface in :mod:`agora.cli`.

Every LLM-backed command routes through ``agora.cli.build_llm``; these tests
monkeypatch that seam to inject a scripted :class:`~agora.llm.base.FakeLLM`, so
no command ever touches the Claude CLI. Projects live under ``tmp_path`` and
each command is driven through the public ``main`` entry point.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

import pytest

import agora.cli as cli
from agora.config import Config
from agora.llm.base import FakeLLM
from agora.store.db import connect
from agora.store.personas import PersonaStore
from agora.store.research import BriefStore
from agora.store.studies import StudyStore, TranscriptStore
from agora.types import Persona


def _profile(name: str) -> dict:
    """Build a complete persona profile with every required synthesis key."""
    return {
        "name": name,
        "age": 34,
        "gender": "Female",
        "nationality": "Canadian",
        "residence": "Toronto, Canada",
        "occupation": {"title": "Freelance designer", "description": "Runs a solo studio."},
        "personality": {"traits": ["pragmatic", "skeptical"]},
        "preferences": {"likes": ["clear pricing"], "dislikes": ["lock-in"]},
        "beliefs": ["privacy matters"],
        "behaviors": ["compares prices"],
        "goals": ["grow the studio"],
        "pains": ["cash flow swings"],
        "media_diet": ["design newsletters"],
        "buying_behavior": "Researches thoroughly.",
        "quote": "I will not pay for something I cannot control.",
    }


def _set_llm(monkeypatch: pytest.MonkeyPatch, responses: Sequence[str]) -> None:
    """Point ``agora.cli.build_llm`` at a fresh FakeLLM with scripted responses."""
    monkeypatch.setattr(cli, "build_llm", lambda config, conn: FakeLLM(list(responses)))


def _init(project: Path) -> None:
    """Create a project directory via the CLI."""
    assert cli.main(["init", "-p", str(project)]) == 0


def test_init_creates_dir_db_and_config(tmp_path: Path) -> None:
    """``init`` creates the project directory, config file, and database."""
    project = tmp_path / "proj"

    assert cli.main(["init", "-p", str(project)]) == 0

    assert project.is_dir()
    assert (project / "agora.json").exists()
    assert (project / "agora.db").exists()


def test_ingest_file_reports_counts(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """``ingest file`` inserts evidence and reports inserted and total counts."""
    project = tmp_path / "proj"
    _init(project)
    source = tmp_path / "review.txt"
    source.write_text("The price is too high for solo users.\n", encoding="utf-8")

    assert cli.main(["ingest", "file", str(source), "-p", str(project)]) == 0

    out = capsys.readouterr().out
    assert "Ingested 1 new evidence item(s)" in out
    assert "1 total" in out

    conn = connect(Config.load(project).db_path)
    try:
        assert conn.execute("SELECT COUNT(*) AS n FROM evidence").fetchone()["n"] == 1
    finally:
        conn.close()


def test_brief_persists_and_prints_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """``brief`` generates a brief, persists it, and prints its id and markdown."""
    project = tmp_path / "proj"
    _init(project)
    _set_llm(monkeypatch, ["# Market Brief\n\nPricing pressure is high."])

    assert cli.main(["brief", "--company", "Acme", "-p", str(project)]) == 0

    conn = connect(Config.load(project).db_path)
    try:
        latest = BriefStore(conn).latest()
    finally:
        conn.close()
    assert latest is not None
    assert latest.company == "Acme"

    out = capsys.readouterr().out
    assert latest.id in out
    assert "Pricing pressure is high." in out


def test_brief_with_no_company_evidence_still_works(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A brief on an empty evidence base succeeds; the LLM still runs once."""
    project = tmp_path / "proj"
    _init(project)
    _set_llm(monkeypatch, ["# Market Brief\n\nNo evidence, all hypotheses."])

    assert cli.main(["brief", "--company", "Nascent Co", "-p", str(project)]) == 0

    conn = connect(Config.load(project).db_path)
    try:
        assert BriefStore(conn).latest() is not None
    finally:
        conn.close()


def test_personas_generate_skip_calibration_persists_drafts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``personas generate --skip-calibration`` persists draft personas."""
    project = tmp_path / "proj"
    _init(project)
    _set_llm(monkeypatch, ["# Market Brief\n\nText."])
    assert cli.main(["brief", "--company", "Acme", "-p", str(project)]) == 0

    segments = [
        {"name": "Solo", "description": "One-person shops.", "jtbd": "Bill clients."},
        {"name": "Agency", "description": "Small teams.", "jtbd": "Coordinate."},
    ]
    _set_llm(
        monkeypatch,
        [json.dumps(segments), json.dumps(_profile("Dana Reyes")), json.dumps(_profile("Omar"))],
    )

    exit_code = cli.main(
        ["personas", "generate", "-n", "2", "--skip-calibration", "-p", str(project)]
    )
    assert exit_code == 0

    conn = connect(Config.load(project).db_path)
    try:
        personas = PersonaStore(conn).list()
    finally:
        conn.close()
    assert len(personas) == 2
    assert all(persona.status == "draft" for persona in personas)
    assert all(persona.calibration == {} for persona in personas)


def test_personas_generate_without_brief_exits_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """``personas generate`` on a project with no brief exits 1 with a message."""
    project = tmp_path / "proj"
    _init(project)
    _set_llm(monkeypatch, [])

    exit_code = cli.main(
        ["personas", "generate", "-n", "2", "--skip-calibration", "-p", str(project)]
    )

    assert exit_code == 1
    assert "no brief" in capsys.readouterr().err.lower()


def test_study_run_and_report_end_to_end(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A study runs and reports end to end at the CLI level with a scripted LLM."""
    project = tmp_path / "proj"
    _init(project)

    # Seed one active persona directly so the default 'active' selection resolves.
    config = Config.load(project)
    conn = connect(config.db_path)
    persona = Persona(
        id="per_cli",
        name="Dana Reyes",
        profile=_profile("Dana Reyes"),
        status="active",
    )
    PersonaStore(conn).save(persona)
    conn.close()

    questions = tmp_path / "guide.txt"
    questions.write_text("What about pricing?\nWould you switch?\n", encoding="utf-8")

    # Interview: answer, probe-decision (next), answer, probe-decision (next).
    _set_llm(
        monkeypatch,
        [
            "The price is too high for me.",
            json.dumps({"action": "next", "question": None}),
            "I might switch to a cheaper tool.",
            json.dumps({"action": "next", "question": None}),
        ],
    )
    assert (
        cli.main(
            [
                "study",
                "run",
                "--goal",
                "Pricing sensitivity",
                "--questions",
                str(questions),
                "-p",
                str(project),
            ]
        )
        == 0
    )

    conn = connect(config.db_path)
    try:
        study = StudyStore(conn).list()[-1]
        transcript_id = TranscriptStore(conn).list_by_study(study.id)[0].id
    finally:
        conn.close()

    # One coding run plus a merge, then the writer JSON. Quotes cite the real
    # transcript id and are verbatim substrings of the persona's first answer.
    quote = {"transcript_id": transcript_id, "turn_idx": 1, "text": "price is too high"}
    coding = [{"label": "Price", "description": "cost", "quotes": [quote]}]
    merge = [
        {
            "label": "Price",
            "description": "Respondents balk at the price.",
            "source": [{"run": 0}],
            "quotes": [quote],
        }
    ]
    writer = {
        "executive_summary": "Pricing is the dominant concern.",
        "theme_narratives": {"Price": "They balk at the price."},
        "recommendations": ["Validate the price point."],
    }
    _set_llm(monkeypatch, [json.dumps(coding), json.dumps(merge), json.dumps(writer)])

    assert cli.main(["study", "report", study.id, "--runs", "1", "-p", str(project)]) == 0

    report_file = project / "reports" / f"{study.id}.md"
    assert report_file.exists()
    markdown = report_file.read_text(encoding="utf-8")
    assert "price is too high" in markdown
    assert "(Dana Reyes, T1)" in markdown


def test_study_run_without_active_personas_exits_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """``study run`` defaulting to active personas exits 1 when none are active."""
    project = tmp_path / "proj"
    _init(project)
    questions = tmp_path / "guide.txt"
    questions.write_text("What about pricing?\n", encoding="utf-8")
    _set_llm(monkeypatch, [])

    exit_code = cli.main(
        ["study", "run", "--goal", "Pricing", "--questions", str(questions), "-p", str(project)]
    )

    assert exit_code == 1
    assert "no active personas" in capsys.readouterr().err.lower()
