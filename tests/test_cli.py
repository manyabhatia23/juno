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
from agora.store.deliverables import DeliverableStore
from agora.store.evidence import EvidenceStore
from agora.store.insights import ReportStore, ThemeStore
from agora.store.personas import PersonaStore
from agora.store.research import BriefStore
from agora.store.social_pulse import SocialPulseStore
from agora.store.studies import StudyStore, TranscriptStore
from agora.types import Brief, Deliverable, Evidence, Persona, SocialPulse, Study, Theme
from conftest import make_profile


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
        [json.dumps(segments), json.dumps([make_profile("Dana Reyes"), make_profile("Omar")])],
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


def test_personas_generate_calibrates_concurrently(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Calibration runs on the default parallel pool; both personas persist active.

    Two personas are generated with calibration and the default worker count
    (``AGORA_MAX_WORKERS`` is intentionally left unset), so their eight-call
    calibration sequences interleave across worker threads. Every calibration
    response is a single uniform JSON object that satisfies each consumer
    regardless of pop order (probe-list coercion, the adherence/consistency
    judge, and the sycophancy judge), so the assertion is order-independent:
    both expected personas persist as ``active``. This proves the parallel path
    works without relying on FIFO call order.
    """
    project = tmp_path / "proj"
    _init(project)
    _set_llm(monkeypatch, ["# Market Brief\n\nText."])
    assert cli.main(["brief", "--company", "Acme", "-p", str(project)]) == 0

    segments = [
        {"name": "Solo", "description": "One-person shops.", "jtbd": "Bill clients."},
        {"name": "Agency", "description": "Small teams.", "jtbd": "Coordinate."},
    ]
    # A single uniform calibration response satisfies every consumer, so the two
    # personas' eight-call sequences may interleave in any order and still both
    # pass. Eight calls per persona times two personas is sixteen responses.
    calibration_response = json.dumps(
        {"adherence": 0.9, "consistency": 0.9, "notes": "ok", "objected": True}
    )
    responses = [
        json.dumps(segments),
        json.dumps([make_profile("Dana Reyes"), make_profile("Omar")]),
        *([calibration_response] * 16),
    ]
    _set_llm(monkeypatch, responses)

    exit_code = cli.main(["personas", "generate", "-n", "2", "-p", str(project)])
    assert exit_code == 0

    conn = connect(Config.load(project).db_path)
    try:
        personas = PersonaStore(conn).list()
    finally:
        conn.close()
    assert {persona.name for persona in personas} == {"Dana Reyes", "Omar"}
    assert all(persona.status == "active" for persona in personas)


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
        profile=make_profile("Dana Reyes"),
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
            json.dumps(["How sensitive are buyers to price?", "Would buyers switch tools?"]),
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
        "title": "Price is the deciding factor",
        "governing_thought": "Buyers gate the purchase on price.",
        "executive_summary": "Pricing is the dominant concern.",
        "pillars": [
            {
                "label": "Pricing",
                "governing_line": "Price drives the decision.",
                "theme_numbers": [1],
            }
        ],
        "theme_narratives": {"Price": "They balk at the price."},
        "recommendations": ["Validate the price point."],
    }
    _set_llm(
        monkeypatch,
        [
            json.dumps(coding),
            json.dumps(merge),
            json.dumps([{"theme_index": 0, "question_ids": [0]}]),
            json.dumps(writer),
        ],
    )

    assert cli.main(["study", "report", study.id, "--runs", "1", "-p", str(project)]) == 0

    report_file = project / "reports" / f"{study.id}.md"
    assert report_file.exists()
    markdown = report_file.read_text(encoding="utf-8")
    assert "price is too high" in markdown
    assert "(Dana Reyes, T1)" in markdown


def test_study_report_rerun_replaces_themes_and_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Re-running ``study report`` replaces themes and report; coverage never accumulates."""
    project = tmp_path / "proj"
    _init(project)
    config = Config.load(project)
    conn = connect(config.db_path)
    PersonaStore(conn).save(
        Persona(
            id="per_cli", name="Dana Reyes", profile=make_profile("Dana Reyes"), status="active"
        )
    )
    conn.close()

    questions = tmp_path / "guide.txt"
    questions.write_text("What about pricing?\n", encoding="utf-8")
    # study run: derive one research question, then answer + probe-next.
    _set_llm(
        monkeypatch,
        [
            json.dumps(["What drives willingness to pay?"]),
            "The price is too high for me.",
            json.dumps({"action": "next", "question": None}),
        ],
    )
    assert (
        cli.main(
            ["study", "run", "--goal", "Pricing", "--questions", str(questions), "-p", str(project)]
        )
        == 0
    )

    conn = connect(config.db_path)
    try:
        study = StudyStore(conn).list()[-1]
        transcript_id = TranscriptStore(conn).list_by_study(study.id)[0].id
    finally:
        conn.close()

    def _report_script(label: str, title: str) -> list[str]:
        quote = {"transcript_id": transcript_id, "turn_idx": 1, "text": "price is too high"}
        coding = [{"label": label, "description": "cost", "quotes": [quote]}]
        merge = [
            {
                "label": label,
                "description": "Respondents balk at the price.",
                "source": [{"run": 0}],
                "quotes": [quote],
            }
        ]
        writer = {
            "title": title,
            "governing_thought": "Buyers gate the purchase on price.",
            "executive_summary": "Pricing dominates.",
            "pillars": [
                {"label": "Pricing", "governing_line": "Price drives it.", "theme_numbers": [1]}
            ],
            "theme_narratives": {label: "They balk at the price."},
            "recommendations": [],
        }
        return [
            json.dumps(coding),
            json.dumps(merge),
            json.dumps([{"theme_index": 0, "question_ids": [0]}]),
            json.dumps(writer),
        ]

    _set_llm(monkeypatch, _report_script("Price sensitivity", "First headline"))
    assert cli.main(["study", "report", study.id, "--runs", "1", "-p", str(project)]) == 0
    _set_llm(monkeypatch, _report_script("Cost anxiety", "Second headline"))
    assert cli.main(["study", "report", study.id, "--runs", "1", "-p", str(project)]) == 0

    conn = connect(config.db_path)
    try:
        themes = ThemeStore(conn).list_by_study(study.id)
        latest = ReportStore(conn).latest_for_study(study.id)
        reloaded = StudyStore(conn).get(study.id)
    finally:
        conn.close()

    # Themes were replaced, not accumulated: exactly one, from the latest run.
    assert len(themes) == 1
    assert themes[0].label == "Cost anxiety"
    # The latest report reflects the second run, deterministically.
    assert latest is not None
    assert "Second headline" in latest.markdown
    # Mapping status persisted as complete for the re-run.
    assert reloaded is not None
    assert reloaded.meta.get("question_mapping") == "complete"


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


def _seed_deliverable_context(project: Path, *, with_theme: bool = True) -> Config:
    """Seed a project with a brief and one active persona, optionally a theme.

    Parameters
    ----------
    project : Path
        Project directory, already initialized via ``agora init``.
    with_theme : bool, optional
        When ``True`` (the default) also seed one theme; set ``False`` to
        exercise the missing-themes ``MissingContextError`` path.

    Returns
    -------
    Config
        The loaded project config, for opening further connections.
    """
    config = Config.load(project)
    conn = connect(config.db_path)
    try:
        BriefStore(conn).save(
            Brief(id="brf_test", company="Acme", markdown="# Market Brief\n\nPricing pressure.")
        )
        persona = Persona(
            id="per_del", name="Dana Reyes", profile=make_profile("Dana Reyes"), status="active"
        )
        PersonaStore(conn).save(persona)
        if with_theme:
            theme = Theme(
                id="thm_del",
                study_id="stu_del",
                label="Price sensitivity",
                description="Users balk at the price.",
                quotes=[
                    {
                        "persona_id": "per_del",
                        "transcript_id": "tra_del",
                        "turn_idx": 0,
                        "text": "too expensive",
                    }
                ],
                support=1,
                agreement=1.0,
            )
            ThemeStore(conn).save_many([theme])
    finally:
        conn.close()
    return config


def test_deliverable_generate_no_gate_writes_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``deliverable generate --no-gate`` writes markdown and persists the record."""
    project = tmp_path / "proj"
    _init(project)
    config = _seed_deliverable_context(project)
    _set_llm(
        monkeypatch, [json.dumps({"markdown": "# Positioning\n\nGrounded in Price sensitivity."})]
    )

    exit_code = cli.main(
        [
            "deliverable",
            "generate",
            "positioning",
            "--product",
            "Acme",
            "--no-gate",
            "-p",
            str(project),
        ]
    )

    assert exit_code == 0

    conn = connect(config.db_path)
    try:
        deliverables = DeliverableStore(conn).list()
    finally:
        conn.close()
    assert len(deliverables) == 1
    deliverable = deliverables[0]
    assert deliverable.kind == "positioning"
    assert deliverable.gate == {}

    out_path = project / "deliverables" / f"positioning_{deliverable.id}.md"
    assert out_path.exists()
    assert "Grounded in Price sensitivity" in out_path.read_text(encoding="utf-8")


def test_deliverable_generate_gated_prints_verdict(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """``deliverable generate`` without ``--no-gate`` runs the gate and prints its verdict."""
    project = tmp_path / "proj"
    _init(project)
    _seed_deliverable_context(project)

    writer = {"markdown": "# Positioning\n\nGrounded in Price sensitivity."}
    gate = {
        "dimensions": {
            "grounding": {
                "score": 85,
                "note": "traces to themes",
                "veto": False,
                "veto_reason": "",
            },
            "specificity": {
                "score": 80,
                "note": "specific enough",
                "veto": False,
                "veto_reason": "",
            },
            "differentiation_truth": {
                "score": 90,
                "note": "no unsupported claims",
                "veto": False,
                "veto_reason": "",
            },
            "actionability": {"score": 75, "note": "actionable", "veto": False, "veto_reason": ""},
            "internal_consistency": {
                "score": 88,
                "note": "consistent",
                "veto": False,
                "veto_reason": "",
            },
        }
    }
    _set_llm(monkeypatch, [json.dumps(writer), json.dumps(gate)])

    exit_code = cli.main(["deliverable", "generate", "positioning", "-p", str(project)])

    assert exit_code == 0
    out = capsys.readouterr().out
    assert "Artifact quality: PASS" in out
    assert "Decision readiness:" in out

    config = Config.load(project)
    conn = connect(config.db_path)
    try:
        deliverable = DeliverableStore(conn).list()[0]
    finally:
        conn.close()
    assert deliverable.gate["verdict"] == "PASS"
    assert deliverable.gate["vetoes"] == []


def test_deliverable_generate_no_brief_exits_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """``deliverable generate`` on a project with no brief exits 1 with a message."""
    project = tmp_path / "proj"
    _init(project)
    _set_llm(monkeypatch, [])

    exit_code = cli.main(["deliverable", "generate", "positioning", "-p", str(project)])

    assert exit_code == 1
    err = capsys.readouterr().err
    assert err.startswith("error:")
    assert "no brief" in err.lower()


def test_deliverable_generate_missing_themes_exits_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A ``MissingContextError`` (no themes for positioning) surfaces as a CLI error."""
    project = tmp_path / "proj"
    _init(project)
    _seed_deliverable_context(project, with_theme=False)
    _set_llm(monkeypatch, [])

    exit_code = cli.main(
        ["deliverable", "generate", "positioning", "--no-gate", "-p", str(project)]
    )

    assert exit_code == 1
    err = capsys.readouterr().err
    assert err.startswith("error:")
    assert "missing context" in err.lower()


def test_deliverable_list_and_show_roundtrip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """``deliverable list`` and ``deliverable show`` round-trip a saved deliverable."""
    project = tmp_path / "proj"
    _init(project)
    _seed_deliverable_context(project)
    _set_llm(
        monkeypatch, [json.dumps({"markdown": "# Positioning\n\nGrounded in Price sensitivity."})]
    )
    assert (
        cli.main(["deliverable", "generate", "positioning", "--no-gate", "-p", str(project)]) == 0
    )
    capsys.readouterr()

    config = Config.load(project)
    conn = connect(config.db_path)
    try:
        deliverable_id = DeliverableStore(conn).list()[0].id
    finally:
        conn.close()

    assert cli.main(["deliverable", "list", "-p", str(project)]) == 0
    list_out = capsys.readouterr().out
    assert deliverable_id in list_out
    assert "positioning" in list_out

    assert cli.main(["deliverable", "show", deliverable_id, "-p", str(project)]) == 0
    show_out = capsys.readouterr().out
    assert "Grounded in Price sensitivity" in show_out


def test_deliverable_generate_normalizes_hyphenated_kind(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``deliverable generate context-pack`` normalizes to the ``context_pack`` kind."""
    project = tmp_path / "proj"
    _init(project)
    config = _seed_deliverable_context(project)
    _set_llm(monkeypatch, [json.dumps({"markdown": "# Context Pack\n\nFull profile."})])

    exit_code = cli.main(
        ["deliverable", "generate", "context-pack", "--no-gate", "-p", str(project)]
    )

    assert exit_code == 0
    conn = connect(config.db_path)
    try:
        deliverable = DeliverableStore(conn).list()[0]
    finally:
        conn.close()
    assert deliverable.kind == "context_pack"
    out_path = project / "deliverables" / f"context_pack_{deliverable.id}.md"
    assert out_path.exists()


def test_test_copy_happy_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """``test copy`` panel-tests an artifact and writes the resulting report."""
    project = tmp_path / "proj"
    _init(project)
    config = Config.load(project)
    conn = connect(config.db_path)
    try:
        persona = Persona(
            id="per_panel", name="Riley Chen", profile=make_profile("Riley Chen"), status="active"
        )
        PersonaStore(conn).save(persona)
    finally:
        conn.close()

    artifact = tmp_path / "copy.md"
    artifact.write_text("# New Landing Page\n\nTry our thing today.\n", encoding="utf-8")

    # Five fixed reaction-question answers (max-probes=0, so no probe-decision calls),
    # then an empty coding pass (no themes survive the verbatim guard, so the merge
    # call is skipped), then the report writer call.
    responses = [
        "It looks clean and professional.",
        "It's saying the product solves my problem quickly.",
        "Believable, though I doubt the speed claim without proof.",
        "My biggest objection is price.",
        "I'd sign up, but no free trial would stop me.",
        "[]",
        json.dumps(
            {
                "title": "Copy resonates but proof gaps stall signups",
                "governing_thought": "The copy works once the speed claim carries proof.",
                "executive_summary": "Reactions were mixed but mostly positive.",
                "pillars": [],
                "theme_narratives": {},
                "recommendations": ["Add proof for the speed claim."],
            }
        ),
    ]
    _set_llm(monkeypatch, responses)

    exit_code = cli.main(
        [
            "test",
            "copy",
            "--file",
            str(artifact),
            "--runs",
            "1",
            "--max-probes",
            "0",
            "-p",
            str(project),
        ]
    )

    assert exit_code == 0

    conn = connect(config.db_path)
    try:
        study = StudyStore(conn).list()[-1]
    finally:
        conn.close()

    report_file = project / "reports" / f"{study.id}.md"
    assert report_file.exists()


def test_test_copy_missing_file_exits_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """``test copy`` on a missing artifact file exits 1 with a message."""
    project = tmp_path / "proj"
    _init(project)
    config = Config.load(project)
    conn = connect(config.db_path)
    try:
        persona = Persona(
            id="per_panel", name="Riley Chen", profile=make_profile("Riley Chen"), status="active"
        )
        PersonaStore(conn).save(persona)
    finally:
        conn.close()
    _set_llm(monkeypatch, [])

    exit_code = cli.main(
        ["test", "copy", "--file", str(tmp_path / "missing.md"), "-p", str(project)]
    )

    assert exit_code == 1
    assert capsys.readouterr().err.startswith("error:")


def test_llm_error_exits_one_without_traceback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """F4: an LLMError from a pipeline call exits 1 with 'error:' and no traceback."""
    project = tmp_path / "proj"
    _init(project)
    _set_llm(monkeypatch, ["# Market Brief\n\nText."])
    assert cli.main(["brief", "--company", "Acme", "-p", str(project)]) == 0

    # discover_segments parses JSON via complete_json; unparseable text raises LLMError.
    _set_llm(monkeypatch, ["not json at all, no braces here"])

    exit_code = cli.main(
        ["personas", "generate", "-n", "1", "--skip-calibration", "-p", str(project)]
    )

    assert exit_code == 1
    captured = capsys.readouterr()
    assert captured.err.startswith("error:")
    assert "Traceback" not in captured.err
    assert "Traceback" not in captured.out


def _marketing_gate(score: int = 85, vetoes: Sequence[tuple[str, str]] = ()) -> dict:
    """Build a marketing-profile gate response with optional per-dimension vetoes."""
    dimensions = {
        name: {"score": score, "note": "", "veto": False, "veto_reason": ""}
        for name in (
            "grounding",
            "specificity",
            "differentiation_truth",
            "actionability",
            "internal_consistency",
        )
    }
    for dimension, reason in vetoes:
        dimensions[dimension]["veto"] = True
        dimensions[dimension]["veto_reason"] = reason
    return {"dimensions": dimensions}


def _set_shared_llm(monkeypatch: pytest.MonkeyPatch, responses: Sequence[str]) -> FakeLLM:
    """Point ``build_llm`` at a single shared FakeLLM whose queue spans stages."""
    fake = FakeLLM(list(responses))
    monkeypatch.setattr(cli, "build_llm", lambda config, conn: fake)
    return fake


def test_deliverable_export_includes_gate_header(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A PASS export carries a one-line badge at top and a full appendix at the end."""
    project = tmp_path / "proj"
    _init(project)
    _seed_deliverable_context(project)

    writer = {"markdown": "# Positioning\n\nGrounded in Price sensitivity."}
    _set_llm(monkeypatch, [json.dumps(writer), json.dumps(_marketing_gate(85))])

    assert cli.main(["deliverable", "generate", "positioning", "-p", str(project)]) == 0

    config = Config.load(project)
    conn = connect(config.db_path)
    try:
        deliverable = DeliverableStore(conn).list()[0]
    finally:
        conn.close()

    out_path = project / "deliverables" / f"positioning_{deliverable.id}.md"
    text = out_path.read_text(encoding="utf-8")
    assert text.startswith("> Decision readiness: HYPOTHESIS ONLY. Artifact quality: PASS 85")
    assert "Full scorecard in the appendix." in text.splitlines()[0]
    assert "## Quality gate appendix" in text
    assert text.index("Grounded in Price sensitivity") < text.index("## Quality gate appendix")
    assert text.index("## Quality gate appendix") < text.index("> **Quality gate**")
    assert "> Decision readiness: HYPOTHESIS ONLY" in text
    assert "> Artifact quality: PASS (composite 85)" in text
    assert "brf_test" in text
    assert "> Themes: 1" in text
    assert "Grounded in Price sensitivity" in text


def test_deliverable_export_warn_badge_with_appendix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A WARN export gets the badge-plus-appendix split, never the old top header."""
    project = tmp_path / "proj"
    _init(project)
    _seed_deliverable_context(project)

    dimensions = {
        "grounding": {"score": 90, "note": "", "veto": False, "veto_reason": ""},
        "specificity": {"score": 85, "note": "", "veto": False, "veto_reason": ""},
        "differentiation_truth": {"score": 80, "note": "", "veto": False, "veto_reason": ""},
        "actionability": {"score": 75, "note": "", "veto": False, "veto_reason": ""},
        "internal_consistency": {"score": 55, "note": "", "veto": False, "veto_reason": ""},
    }
    writer = {"markdown": "# Positioning\n\nAnswer first, then support."}
    _set_llm(monkeypatch, [json.dumps(writer), json.dumps({"dimensions": dimensions})])

    assert cli.main(["deliverable", "generate", "positioning", "-p", str(project)]) == 0

    config = Config.load(project)
    conn = connect(config.db_path)
    try:
        deliverable = DeliverableStore(conn).list()[0]
    finally:
        conn.close()

    out_path = project / "deliverables" / f"positioning_{deliverable.id}.md"
    text = out_path.read_text(encoding="utf-8")
    first_line = text.splitlines()[0]
    assert first_line == (
        "> Decision readiness: HYPOTHESIS ONLY. Artifact quality: WARN 77 "
        "(lowest: internal_consistency 55). Full scorecard in the appendix."
    )
    assert "## Quality gate appendix" in text
    assert text.index("Answer first, then support.") < text.index("## Quality gate appendix")
    assert text.index("## Quality gate appendix") < text.index("> **Quality gate**")
    assert "> Artifact quality: WARN (composite 77)" in text


def test_deliverable_block_verdict_naming_and_force(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A BLOCK verdict exports as .BLOCKED.md unless --force restores the name."""
    project = tmp_path / "proj"
    _init(project)
    _seed_deliverable_context(project)
    config = Config.load(project)

    vetoes = [("grounding", "unsupported claim"), ("actionability", "not actionable")]
    writer = {"markdown": "# Positioning\n\nWeak draft."}

    _set_llm(monkeypatch, [json.dumps(writer), json.dumps(_marketing_gate(70, vetoes))])
    assert cli.main(["deliverable", "generate", "positioning", "-p", str(project)]) == 0

    conn = connect(config.db_path)
    try:
        first = DeliverableStore(conn).list()[0]
    finally:
        conn.close()
    blocked = project / "deliverables" / f"positioning_{first.id}.BLOCKED.md"
    normal = project / "deliverables" / f"positioning_{first.id}.md"
    assert blocked.exists()
    assert not normal.exists()
    assert "> Artifact quality: BLOCK" in blocked.read_text(encoding="utf-8")

    _set_llm(monkeypatch, [json.dumps(writer), json.dumps(_marketing_gate(70, vetoes))])
    assert cli.main(["deliverable", "generate", "positioning", "--force", "-p", str(project)]) == 0

    conn = connect(config.db_path)
    try:
        second = next(item for item in DeliverableStore(conn).list() if item.id != first.id)
    finally:
        conn.close()
    forced = project / "deliverables" / f"positioning_{second.id}.md"
    assert forced.exists()
    assert not (project / "deliverables" / f"positioning_{second.id}.BLOCKED.md").exists()
    assert "> Artifact quality: BLOCK" in forced.read_text(encoding="utf-8")


def test_deliverable_messaging_without_active_personas(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``messaging`` needs no personas, so it succeeds with zero active personas."""
    project = tmp_path / "proj"
    _init(project)
    config = Config.load(project)
    conn = connect(config.db_path)
    try:
        BriefStore(conn).save(Brief(id="brf_msg", company="Acme", markdown="# Brief\n\nText."))
        ThemeStore(conn).save_many(
            [
                Theme(
                    id="thm_msg",
                    study_id="stu_msg",
                    label="Price",
                    description="cost",
                    quotes=[
                        {
                            "persona_id": "p",
                            "transcript_id": "t",
                            "turn_idx": 0,
                            "text": "too expensive",
                        }
                    ],
                    support=1,
                    agreement=1.0,
                )
            ]
        )
    finally:
        conn.close()

    _set_llm(monkeypatch, [json.dumps({"markdown": "# Messaging\n\nBased on the Price theme."})])

    exit_code = cli.main(["deliverable", "generate", "messaging", "--no-gate", "-p", str(project)])

    assert exit_code == 0
    conn = connect(config.db_path)
    try:
        deliverables = DeliverableStore(conn).list()
    finally:
        conn.close()
    assert len(deliverables) == 1
    assert deliverables[0].kind == "messaging"


def test_deliverable_revise_records_revision_of(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``deliverable revise`` records revision_of and fences the revision input."""
    project = tmp_path / "proj"
    _init(project)
    config = _seed_deliverable_context(project)

    conn = connect(config.db_path)
    try:
        DeliverableStore(conn).save(
            Deliverable(
                id="del_prior",
                kind="positioning",
                markdown="# Prior positioning\n\nWeak draft.",
                gate={
                    "verdict": "WARN",
                    "composite": 65,
                    "dimensions": {},
                    "vetoes": [{"dimension": "grounding", "reason": "thin support"}],
                },
                meta={"brief_id": "brf_test"},
            )
        )
        ThemeStore(conn).save_many(
            [
                Theme(
                    id="thm_panel",
                    study_id="stu_panel",
                    label="Clarity wins",
                    description="buyers want clarity",
                    quotes=[
                        {
                            "persona_id": "per_del",
                            "transcript_id": "tra_del",
                            "turn_idx": 0,
                            "text": "too expensive",
                        }
                    ],
                    support=1,
                    agreement=1.0,
                )
            ]
        )
    finally:
        conn.close()

    writer = {"markdown": "# Revised positioning\n\nStronger and clearer."}
    fake = _set_shared_llm(monkeypatch, [json.dumps(writer), json.dumps(_marketing_gate(88))])

    exit_code = cli.main(
        ["deliverable", "revise", "del_prior", "--study", "stu_panel", "-p", str(project)]
    )
    assert exit_code == 0

    writer_prompt = fake.calls[0]["prompt"]
    assert "REVISION_INPUT" in writer_prompt
    assert "# Prior positioning" in writer_prompt
    assert "Clarity wins" in writer_prompt
    assert "thin support" in writer_prompt

    conn = connect(config.db_path)
    try:
        revised = [d for d in DeliverableStore(conn).list() if d.id != "del_prior"][0]
    finally:
        conn.close()
    assert revised.kind == "positioning"
    assert revised.meta["revision_of"] == "del_prior"


def test_brief_deep_calls_run_deep_brief_with_seed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """``brief --deep`` seeds from the latest brief and calls ``run_deep_brief``.

    The deep brief is saved under a NEW id with ``meta['seed_id']`` pointing
    back at the seed; the seed row is left untouched.
    """
    project = tmp_path / "proj"
    _init(project)
    config = Config.load(project)
    conn = connect(config.db_path)
    try:
        BriefStore(conn).save(
            Brief(id="brf_seed", company="Acme", markdown="# Seed brief\n\nShallow text.")
        )
    finally:
        conn.close()

    captured: dict = {}

    def fake_deep(
        llm,
        evidence_store,
        seed_brief,
        *,
        n_perspectives: int = 3,
        max_turns: int = 3,
        turn_top_k: int = 5,
        section_top_k: int = 5,
        dedupe: bool = False,
    ) -> Brief:
        captured["seed_id"] = seed_brief.id
        captured["n_perspectives"] = n_perspectives
        captured["max_turns"] = max_turns
        captured["dedupe"] = dedupe
        return Brief(
            id="brf_deep",
            company=seed_brief.company,
            markdown="# Deep brief\n\nExpanded.",
            meta={
                "mode": "deep",
                "seed_id": seed_brief.id,
                "perspectives": ["a", "b"],
                "conversations": [1, 2],
                "sections": ["s1", "s2", "s3"],
                "citations": [{"index": 1}, {"index": 2}, {"index": 3}, {"index": 4}],
            },
        )

    monkeypatch.setattr(cli, "run_deep_brief", fake_deep)
    monkeypatch.setattr(cli, "build_llm", lambda config, conn: FakeLLM([]))

    exit_code = cli.main(
        [
            "brief",
            "--company",
            "Acme",
            "--deep",
            "--perspectives",
            "2",
            "--turns",
            "1",
            "--dedupe",
            "-p",
            str(project),
        ]
    )

    assert exit_code == 0
    assert captured["seed_id"] == "brf_seed"
    assert captured["n_perspectives"] == 2
    assert captured["max_turns"] == 1
    assert captured["dedupe"] is True

    out = capsys.readouterr().out
    assert "Deep brief brf_deep (seed brf_seed)" in out
    assert "Perspectives: 2" in out
    assert "Sections: 3" in out
    assert "Sources: 4" in out

    conn = connect(config.db_path)
    try:
        deep_row = BriefStore(conn).get("brf_deep")
        seed_row = BriefStore(conn).get("brf_seed")
    finally:
        conn.close()
    assert deep_row is not None
    assert deep_row.markdown == "# Deep brief\n\nExpanded."
    assert seed_row is not None
    assert seed_row.markdown == "# Seed brief\n\nShallow text."


def test_brief_deep_insufficient_evidence_reuses_matching_seed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """``brief --deep`` on a too-small corpus falls back to the matching seed brief.

    No second shallow generation happens: the existing same-company seed is
    printed and remains the only brief.
    """
    project = tmp_path / "proj"
    _init(project)
    config = Config.load(project)
    conn = connect(config.db_path)
    try:
        BriefStore(conn).save(
            Brief(id="brf_seed", company="Acme", markdown="# Seed brief\n\nShallow text.")
        )
    finally:
        conn.close()

    def fake_deep(llm, evidence_store, seed_brief, **kwargs) -> Brief:
        raise cli.InsufficientEvidenceError(count=2)

    monkeypatch.setattr(cli, "run_deep_brief", fake_deep)
    llm = _set_shared_llm(monkeypatch, ["# Shallow brief\n\nFallback text."])

    exit_code = cli.main(["brief", "--company", "Acme", "--deep", "-p", str(project)])

    assert exit_code == 0
    out = capsys.readouterr().out
    assert (
        "evidence corpus too small for deep mode (2 rows, minimum 5); "
        "using the shallow seed brief instead" in out
    )
    assert "Shallow text." in out

    conn = connect(config.db_path)
    try:
        briefs = BriefStore(conn).list()
    finally:
        conn.close()
    assert [brief.id for brief in briefs] == ["brf_seed"]
    assert llm.calls == []


def test_brief_deep_insufficient_evidence_fresh_seed_saved_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A fresh seed generated for deep mode is saved and returned, not regenerated."""
    project = tmp_path / "proj"
    _init(project)

    def fake_deep(llm, evidence_store, seed_brief, **kwargs) -> Brief:
        raise cli.InsufficientEvidenceError(count=0)

    monkeypatch.setattr(cli, "run_deep_brief", fake_deep)
    llm = _set_shared_llm(monkeypatch, ["# Market Brief\n\nSeed body."])

    exit_code = cli.main(["brief", "--company", "Downy", "--deep", "-p", str(project)])

    assert exit_code == 0
    out = capsys.readouterr().out
    assert "using the shallow seed brief instead" in out
    assert "Seed body." in out

    config = Config.load(project)
    conn = connect(config.db_path)
    try:
        briefs = BriefStore(conn).list()
    finally:
        conn.close()
    assert len(briefs) == 1
    assert briefs[0].company == "Downy"
    assert len(llm.calls) == 1


def test_ingest_reddit_wires_connector(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """``ingest reddit`` passes flags and the .env credentials, and stores the evidence."""
    project = tmp_path / "proj"
    _init(project)
    assert cli.main(["ingest", "reddit", "--query", "pricing", "-p", str(project)]) == 1
    assert "REDDIT_CLIENT_ID and REDDIT_CLIENT_SECRET" in capsys.readouterr().err

    monkeypatch.setenv("REDDIT_CLIENT_ID", "rid")
    monkeypatch.setenv("REDDIT_CLIENT_SECRET", "rsecret")
    seen: dict = {}

    def fake_reddit(query: str, **kwargs):  # noqa: ANN003
        seen.update(query=query, **kwargs)
        return [
            Evidence(id="ev_r1", source_type="reddit", text="Reddit post about pricing."),
            Evidence(id="ev_r2", source_type="reddit_comment", text="Too expensive for me."),
        ]

    monkeypatch.setattr(cli, "search_reddit_with_comments", fake_reddit)

    exit_code = cli.main(
        ["ingest", "reddit", "--query", "pricing", "--subreddit", "SaaS", "-p", str(project)]
    )

    assert exit_code == 0
    assert seen == {
        "query": "pricing",
        "client_id": "rid",
        "client_secret": "rsecret",
        "subreddit": "SaaS",
        "limit": 30,
        "comments": 10,
    }
    assert "Reddit: 1 post(s) and 1 comment(s); 2 new" in capsys.readouterr().out

    config = Config.load(project)
    conn = connect(config.db_path)
    try:
        assert EvidenceStore(conn).count() == 2
    finally:
        conn.close()


def test_ingest_github_maps_repos_kind(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """``ingest github --kind repos`` maps to the connector's 'repositories' kind."""
    project = tmp_path / "proj"
    _init(project)

    seen: dict = {}

    def fake_github(query: str, *, kind: str = "issues", limit: int = 30):
        seen["query"] = query
        seen["kind"] = kind
        seen["limit"] = limit
        return [Evidence(id="ev_g1", source_type="github", text="Issue about a bug.")]

    monkeypatch.setattr(cli, "search_github", fake_github)

    exit_code = cli.main(
        [
            "ingest",
            "github",
            "--query",
            "bug",
            "--kind",
            "repos",
            "--limit",
            "7",
            "-p",
            str(project),
        ]
    )

    assert exit_code == 0
    assert seen == {"query": "bug", "kind": "repositories", "limit": 7}
    assert "1 new evidence item" in capsys.readouterr().out

    config = Config.load(project)
    conn = connect(config.db_path)
    try:
        assert EvidenceStore(conn).count() == 1
    finally:
        conn.close()


def test_run_executes_all_stages(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """``run`` drives brief, personas, study, report, and memo end to end."""
    project = tmp_path / "proj"
    _init(project)

    # Deterministic transcript id so the coding quote resolves against the run.
    monkeypatch.setattr("agora.pipeline.interview.new_id", lambda prefix: f"{prefix}_run1")

    questions = tmp_path / "guide.txt"
    questions.write_text("What about pricing?\n", encoding="utf-8")

    quote = {"transcript_id": "tra_run1", "turn_idx": 1, "text": "price is too high"}
    responses = [
        "# Market Brief\n\nAcme sells widgets.",
        json.dumps([{"name": "SMBs", "description": "small businesses", "jtbd": "grow fast"}]),
        json.dumps([make_profile("Panelist")]),
        json.dumps(["Are buyers sensitive to price?"]),
        "The price is too high for me.",
        json.dumps([{"label": "Price", "description": "cost concern", "quotes": [quote]}]),
        json.dumps(
            [
                {
                    "label": "Price",
                    "description": "Buyers balk at price.",
                    "source": [{"run": 0}],
                    "quotes": [quote],
                }
            ]
        ),
        json.dumps([{"theme_index": 0, "question_ids": [0]}]),
        json.dumps(
            {
                "title": "Price dominates",
                "governing_thought": "Price gates adoption.",
                "executive_summary": "Buyers balk at price.",
                "pillars": [
                    {
                        "label": "Pricing",
                        "governing_line": "Price gates adoption.",
                        "theme_numbers": [1],
                    }
                ],
                "theme_narratives": {"1": "They balk at the price."},
                "recommendations": ["Validate the price point."],
            }
        ),
        json.dumps(
            {
                "markdown": (
                    "# Governing Thought\n\nAct on pricing now.\n\n"
                    "## Recommendation and Next Steps\n\nPublish a clear pricing page."
                ),
                "assumptions": [],
            }
        ),
        json.dumps(
            {
                "dimensions": {
                    name: {"score": 82, "note": "", "veto": False, "veto_reason": ""}
                    for name in (
                        "answer_first",
                        "mece_structure",
                        "quantification_coverage",
                        "so_what_discipline",
                        "assumption_transparency",
                        "grounding",
                        "internal_consistency",
                    )
                }
            }
        ),
    ]
    _set_shared_llm(monkeypatch, responses)

    exit_code = cli.main(
        [
            "run",
            "--company",
            "Acme",
            "--questions",
            str(questions),
            "-n",
            "1",
            "--skip-calibration",
            "--runs",
            "1",
            "--max-probes",
            "0",
            "-p",
            str(project),
        ]
    )

    assert exit_code == 0
    out = capsys.readouterr().out

    config = Config.load(project)
    conn = connect(config.db_path)
    try:
        study = StudyStore(conn).list()[-1]
        deliverable = DeliverableStore(conn).latest("exec_memo")
    finally:
        conn.close()
    assert deliverable is not None

    report_path = project / "reports" / f"{study.id}.md"
    deliverable_path = project / "deliverables" / f"exec_memo_{deliverable.id}.md"
    assert report_path.exists()
    assert deliverable_path.exists()
    assert str(report_path) in out
    assert str(deliverable_path) in out


def test_run_panel_excludes_preexisting_personas(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``run`` enrolls only the personas it synthesized, never earlier ones.

    A pre-existing active persona from an earlier brief must not be
    interviewed by a new full run (that would contaminate the panel and
    silently ignore ``-n``).
    """
    project = tmp_path / "proj"
    _init(project)
    config = Config.load(project)
    conn = connect(config.db_path)
    PersonaStore(conn).save(
        Persona(
            id="per_old",
            name="Old Panelist",
            profile=make_profile("Old Panelist"),
            status="active",
        )
    )
    conn.close()

    monkeypatch.setattr("agora.pipeline.interview.new_id", lambda prefix: f"{prefix}_run1")
    questions = tmp_path / "guide.txt"
    questions.write_text("What about pricing?\n", encoding="utf-8")

    quote = {"transcript_id": "tra_run1", "turn_idx": 1, "text": "price is too high"}
    responses = [
        "# Market Brief\n\nAcme sells widgets.",
        json.dumps([{"name": "SMBs", "description": "small businesses", "jtbd": "grow fast"}]),
        json.dumps([make_profile("Panelist")]),
        json.dumps(["Are buyers sensitive to price?"]),
        "The price is too high for me.",
        json.dumps([{"label": "Price", "description": "cost concern", "quotes": [quote]}]),
        json.dumps(
            [
                {
                    "label": "Price",
                    "description": "Buyers balk at price.",
                    "source": [{"run": 0}],
                    "quotes": [quote],
                }
            ]
        ),
        json.dumps([{"theme_index": 0, "question_ids": [0]}]),
        json.dumps(
            {
                "title": "Price dominates",
                "governing_thought": "Price gates adoption.",
                "executive_summary": "Buyers balk at price.",
                "pillars": [
                    {
                        "label": "Pricing",
                        "governing_line": "Price gates adoption.",
                        "theme_numbers": [1],
                    }
                ],
                "theme_narratives": {"1": "They balk at the price."},
                "recommendations": ["Validate the price point."],
            }
        ),
        json.dumps(
            {
                "markdown": (
                    "# Governing Thought\n\nAct on pricing now.\n\n"
                    "## Recommendation and Next Steps\n\nPublish a clear pricing page."
                ),
                "assumptions": [],
            }
        ),
        json.dumps(
            {
                "dimensions": {
                    name: {"score": 82, "note": "", "veto": False, "veto_reason": ""}
                    for name in (
                        "answer_first",
                        "mece_structure",
                        "quantification_coverage",
                        "so_what_discipline",
                        "assumption_transparency",
                        "grounding",
                        "internal_consistency",
                    )
                }
            }
        ),
    ]
    _set_shared_llm(monkeypatch, responses)

    exit_code = cli.main(
        [
            "run",
            "--company",
            "Acme",
            "--questions",
            str(questions),
            "-n",
            "1",
            "--skip-calibration",
            "--runs",
            "1",
            "--max-probes",
            "0",
            "-p",
            str(project),
        ]
    )

    assert exit_code == 0
    conn = connect(config.db_path)
    try:
        study = StudyStore(conn).list()[-1]
        transcripts = TranscriptStore(conn).list_by_study(study.id)
    finally:
        conn.close()
    assert len(study.persona_ids) == 1
    assert "per_old" not in study.persona_ids
    assert len(transcripts) == 1
    assert transcripts[0].persona_id != "per_old"


def test_brief_deep_mismatched_seed_generates_fresh(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``brief --deep --company X`` never deepens another company's latest brief."""
    project = tmp_path / "proj"
    _init(project)
    config = Config.load(project)
    conn = connect(config.db_path)
    try:
        BriefStore(conn).save(
            Brief(id="brf_qh", company="QuickHearth", markdown="# QuickHearth brief")
        )
    finally:
        conn.close()

    captured: dict = {}

    def fake_deep(llm, evidence_store, seed_brief, **kwargs) -> Brief:
        captured["seed"] = seed_brief
        return Brief(
            id="brf_deep",
            company=seed_brief.company,
            markdown="# Deep brief",
            meta={"seed_id": seed_brief.id},
        )

    monkeypatch.setattr(cli, "run_deep_brief", fake_deep)
    llm = _set_shared_llm(monkeypatch, ["# Market Brief\n\nDowny seed."])

    exit_code = cli.main(["brief", "--company", "Downy", "--deep", "-p", str(project)])

    assert exit_code == 0
    assert captured["seed"].company == "Downy"
    assert captured["seed"].id != "brf_qh"
    assert len(llm.calls) == 1


def _fake_social_pulse(
    *, query: str = "acme widgets", total_deduped: int = 42, directional: bool = False
) -> SocialPulse:
    """Build a fully-formed, unpersisted SocialPulse for monkeypatched pipeline calls."""
    return SocialPulse(
        id="sop_test",
        query=query,
        markdown=f"# Social Pulse: {query}\n\nTotal mentions: {total_deduped}.",
        stats={
            "total_mentions_deduped": total_deduped,
            "total_mentions_all_sources": total_deduped,
            "cross_source_duplicates_removed": 0,
            "directional": directional,
            "window_days": 30,
        },
        window_days=30,
    )


def test_social_pulse_happy_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """``social pulse`` runs the pipeline, persists a db row, and exports markdown."""
    project = tmp_path / "proj"
    _init(project)

    captured: dict = {}

    def fake_run_social_pulse(llm, evidence_store, query, **kwargs):
        captured["query"] = query
        captured["llm_is_none"] = llm is None
        captured["kwargs"] = kwargs
        return _fake_social_pulse(query=query, total_deduped=17, directional=True)

    monkeypatch.setattr(cli, "run_social_pulse", fake_run_social_pulse)
    _set_llm(monkeypatch, [])

    exit_code = cli.main(["social", "pulse", "--query", "acme widgets", "-p", str(project)])

    assert exit_code == 0
    assert captured["query"] == "acme widgets"
    assert captured["llm_is_none"] is False
    assert captured["kwargs"]["sources"] == list(cli.DEFAULT_SOURCES)

    out = capsys.readouterr().out
    assert "17 deduped mention" in out
    assert "DIRECTIONAL" in out

    config = Config.load(project)
    conn = connect(config.db_path)
    try:
        pulses = SocialPulseStore(conn).list()
    finally:
        conn.close()
    assert len(pulses) == 1
    assert pulses[0].query == "acme widgets"

    out_path = project / "social_pulse" / f"{pulses[0].id}.md"
    assert out_path.exists()
    assert str(out_path) in out


def test_social_pulse_skips_named_sources_without_keys(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Naming reddit/youtube without keys skips them with a notice; the run continues."""
    project = tmp_path / "proj"
    _init(project)
    captured: dict = {}

    def fake_run_social_pulse(llm, evidence_store, query, **kwargs):
        captured.update(kwargs)
        return _fake_social_pulse(query=query, total_deduped=3, directional=True)

    monkeypatch.setattr(cli, "run_social_pulse", fake_run_social_pulse)
    _set_llm(monkeypatch, [])
    argv = ["social", "pulse", "--query", "acme", "-p", str(project), "--no-digest"]

    assert cli.main([*argv, "--sources", "hackernews,reddit,youtube"]) == 0
    out = capsys.readouterr().out
    assert "Skipping reddit: REDDIT_CLIENT_ID and REDDIT_CLIENT_SECRET not set" in out
    assert "Skipping youtube: YOUTUBE_API_KEY not set" in out
    assert captured["sources"] == ["hackernews"]

    assert cli.main([*argv, "--sources", "reddit"]) == 1
    assert "no sources left to search" in capsys.readouterr().err


def test_social_pulse_adds_keyed_sources_to_the_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    project = tmp_path / "proj"
    _init(project)
    monkeypatch.setenv("YOUTUBE_API_KEY", "ykey")
    captured: dict = {}

    def fake_run_social_pulse(llm, evidence_store, query, **kwargs):
        captured.update(kwargs)
        return _fake_social_pulse(query=query, total_deduped=3, directional=True)

    monkeypatch.setattr(cli, "run_social_pulse", fake_run_social_pulse)
    argv = ["social", "pulse", "--query", "acme", "-p", str(project), "--no-digest"]
    assert cli.main(argv) == 0
    assert "Adding youtube automatically (keys found)." in capsys.readouterr().out
    assert captured["youtube_api_key"] == "ykey"
    assert captured["reddit_client_id"] is None


def test_social_pulse_no_digest_skips_llm(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """``--no-digest`` never builds an LLM and passes ``skip_digest=True`` through."""
    project = tmp_path / "proj"
    _init(project)

    captured: dict = {}

    def fake_run_social_pulse(llm, evidence_store, query, **kwargs):
        captured["llm"] = llm
        captured["skip_digest"] = kwargs["skip_digest"]
        return _fake_social_pulse(query=query)

    monkeypatch.setattr(cli, "run_social_pulse", fake_run_social_pulse)

    def fail_build_llm(config, conn):
        raise AssertionError("build_llm should not be called with --no-digest")

    monkeypatch.setattr(cli, "build_llm", fail_build_llm)

    exit_code = cli.main(
        ["social", "pulse", "--query", "acme widgets", "--no-digest", "-p", str(project)]
    )

    assert exit_code == 0
    assert captured["llm"] is None
    assert captured["skip_digest"] is True


def test_social_list_prints_saved_pulses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """``social list`` prints every saved pulse's id, query, window, and mention total."""
    project = tmp_path / "proj"
    _init(project)

    config = Config.load(project)
    conn = connect(config.db_path)
    try:
        SocialPulseStore(conn).save(_fake_social_pulse(query="acme widgets", total_deduped=17))
    finally:
        conn.close()

    exit_code = cli.main(["social", "list", "-p", str(project)])

    assert exit_code == 0
    out = capsys.readouterr().out
    assert "sop_test" in out
    assert "acme widgets" in out
    assert "17" in out


def test_social_no_subcommand_exits_one(capsys: pytest.CaptureFixture[str]) -> None:
    """Bare ``agora social`` with no subcommand exits 1 via the shared guard."""
    assert cli.main(["social"]) == 1


def _seed_prior_study(
    project: Path,
    *,
    research_questions: Sequence[str],
    answered_indices: Sequence[int],
    mapping: str = "complete",
) -> None:
    """Seed a prior study with mapped themes and a persisted mapping status."""
    config = Config.load(project)
    conn = connect(config.db_path)
    try:
        PersonaStore(conn).save(
            Persona(
                id="per_cli",
                name="Dana Reyes",
                profile=make_profile("Dana Reyes"),
                status="active",
            )
        )
        prior = Study(
            id="stu_prior",
            kind="interview",
            goal="Pricing",
            guide=["What about pricing?"],
            persona_ids=["per_cli"],
            research_questions=list(research_questions),
        )
        StudyStore(conn).create(prior)
        themes = [
            Theme(
                id=f"thm_{index}",
                study_id="stu_prior",
                label=f"Theme {index}",
                description="grounded finding",
                quotes=[],
                support=1,
                agreement=1.0,
                research_question_ids=[index],
            )
            for index in answered_indices
        ]
        if themes:
            ThemeStore(conn).save_many(themes)
        StudyStore(conn).set_meta("stu_prior", {"question_mapping": mapping})
    finally:
        conn.close()


def test_study_followup_carries_unanswered_forward(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """``study followup`` builds a new study from the unanswered research questions."""
    project = tmp_path / "proj"
    _init(project)
    _seed_prior_study(
        project,
        research_questions=["Are buyers price sensitive?", "Do buyers want integrations?"],
        answered_indices=[0],
    )

    # Follow-up first derives an open-ended interview question for the single
    # unanswered research question, then interviews the persona over it.
    _set_llm(
        monkeypatch,
        [
            json.dumps(
                [{"rq_index": 0, "question": "Walk me through how integrations fit your workflow."}]
            ),
            "We really need integrations.",
            json.dumps({"action": "next", "question": None}),
        ],
    )
    assert cli.main(["study", "followup", "stu_prior", "-p", str(project)]) == 0

    config = Config.load(project)
    conn = connect(config.db_path)
    try:
        followups = [study for study in StudyStore(conn).list() if study.id != "stu_prior"]
    finally:
        conn.close()
    assert len(followups) == 1
    followup = followups[0]
    # The unanswered research question is carried forward as an objective ...
    assert followup.research_questions == ["Do buyers want integrations?"]
    # ... but the guide asks a derived, open-ended prompt, never the raw question.
    assert followup.guide == ["Walk me through how integrations fit your workflow."]
    assert followup.guide != followup.research_questions
    assert followup.meta.get("followup_of") == "stu_prior"
    # Lineage: the child question maps to prior index 1 (the unanswered one).
    assert followup.meta.get("parent_research_question_indices") == [1]
    assert followup.meta.get("guide_question_map") == [0]
    assert followup.meta.get("guide_design_status") == "derived"
    assert "carried forward 1 unanswered question(s)" in capsys.readouterr().out


def test_study_followup_errors_when_nothing_to_follow_up(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A study whose every question drew a finding cannot be followed up."""
    project = tmp_path / "proj"
    _init(project)
    _seed_prior_study(
        project,
        research_questions=["Are buyers price sensitive?"],
        answered_indices=[0],
    )

    assert cli.main(["study", "followup", "stu_prior", "-p", str(project)]) == 1
    assert "nothing to follow up" in capsys.readouterr().err.lower()


def test_study_followup_refuses_when_mapping_unavailable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """An unavailable mapping is refused, never treated as a full evidence gap."""
    project = tmp_path / "proj"
    _init(project)
    _seed_prior_study(
        project,
        research_questions=["Are buyers price sensitive?", "Do buyers want integrations?"],
        answered_indices=[],
        mapping="unavailable",
    )

    assert cli.main(["study", "followup", "stu_prior", "-p", str(project)]) == 1
    err = capsys.readouterr().err.lower()
    assert "question mapping unavailable" in err
    assert "re-run" in err


def test_study_followup_fails_closed_when_guide_not_derived(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """If the open-ended guide cannot be derived, follow-up fails closed and creates nothing."""
    project = tmp_path / "proj"
    _init(project)
    _seed_prior_study(
        project,
        research_questions=["Are buyers price sensitive?", "Do buyers want integrations?"],
        answered_indices=[0],
    )
    # Guide derivation returns unusable output: never fall back to raw questions.
    _set_llm(monkeypatch, ["not a json guide at all"])

    assert cli.main(["study", "followup", "stu_prior", "-p", str(project)]) == 1
    assert "non-leading follow-up guide" in capsys.readouterr().err.lower()

    config = Config.load(project)
    conn = connect(config.db_path)
    try:
        assert [study.id for study in StudyStore(conn).list()] == ["stu_prior"]
    finally:
        conn.close()


@pytest.mark.parametrize(
    ("count", "expected"),
    [
        (0, "No panel signal"),
        (1, "Single panelist"),
        (2, "Moderate"),
        (3, "Broad"),
        (5, "Broad"),
    ],
)
def test_panel_stats_support_ceiling(count: int, expected: str) -> None:
    """The panel-stats ceiling maps panel size to readiness support tiers, not confidence."""
    personas = [
        Persona(id=f"p{i}", name=f"P{i}", profile=make_profile(f"P{i}")) for i in range(count)
    ]
    stats = cli._panel_stats(personas)
    assert stats["max_support_label"] == expected
    assert "max_confidence_label" not in stats


def test_icp_prompt_uses_support_tiers_not_confidence() -> None:
    """The ICP rubric uses the four synthetic-panel support tiers, never High/Medium/Low."""
    from agora.prompting import UNTRUSTED_RULES, render_prompt

    text = render_prompt(
        "deliverable_icp",
        untrusted_rules=UNTRUSTED_RULES,
        brief="B",
        personas="P",
        themes="T",
        evidence="E",
        product_name="X",
    )
    for tier in ("Single", "Narrow", "Moderate", "Broad"):
        assert tier in text
    assert "confidence label" not in text
    assert "- High:" not in text
    assert "- Medium:" not in text
    assert "- Low:" not in text


def test_collect_evidence_resolves_brief_citations(conn) -> None:
    """Kinds that do not require evidence still receive the rows their brief cites.

    This keeps writer, lint, and gate able to resolve and trust-tag brief-carried
    [E:] citations instead of running with an empty evidence block.
    """
    store = EvidenceStore(conn)
    store.add(
        [
            Evidence(id="ev_a", source_type="upload", text="alpha note"),
            Evidence(id="ev_b", source_type="upload", text="beta note"),
        ]
    )
    brief = Brief(
        id="brf_1",
        company="Acme",
        markdown="Market grows [E:ev_a], churn is high [E:ev_b], again [E:ev_a].",
    )

    rows = cli._collect_evidence(conn, "gtm", None, 12, brief=brief)
    assert [row.id for row in rows] == ["ev_a", "ev_b"]

    unknown_only = Brief(id="brf_2", company="Acme", markdown="Claim [E:ev_missing].")
    assert cli._collect_evidence(conn, "gtm", None, 12, brief=unknown_only) == []

    assert cli._collect_evidence(conn, "gtm", None, 12) == []

    # Deep-brief shape: no inline tags, provenance in meta['evidence_ids'].
    deep = Brief(
        id="brf_3",
        company="Acme",
        markdown="Narrative without inline tags.",
        meta={"evidence_ids": ["ev_b", "ev_a", "ev_missing"]},
    )
    deep_rows = cli._collect_evidence(conn, "gtm", None, 12, brief=deep)
    assert [row.id for row in deep_rows] == ["ev_b", "ev_a"]

    # Defensive citations shape, deduped against inline tags in stable order.
    mixed = Brief(
        id="brf_4",
        company="Acme",
        markdown="Inline [E:ev_a].",
        meta={"citations": [{"evidence_id": "ev_a"}, {"evidence_id": "ev_b"}]},
    )
    mixed_rows = cli._collect_evidence(conn, "gtm", None, 12, brief=mixed)
    assert [row.id for row in mixed_rows] == ["ev_a", "ev_b"]


def test_collect_evidence_recent_fill_scoped_by_flag(conn) -> None:
    """``allow_recent_fill=False`` scopes evidence-required kinds to brief-cited rows.

    This is the run-pipeline guard against cross-brief bleed: a brief that cites
    nothing must not pull unrelated project-wide rows into an evidence-required
    deliverable (``market_sizing``). Standalone generation (fill on) still tops
    up with recent rows. A non-evidence kind (``exec_memo``) is unaffected by
    the flag: it is scoped to brief-cited rows either way, so a hypothesis-only
    brief already yields nothing.
    """
    store = EvidenceStore(conn)
    store.add(
        [
            Evidence(id="ev_other1", source_type="upload", text="unrelated one"),
            Evidence(id="ev_other2", source_type="upload", text="unrelated two"),
        ]
    )
    # A hypothesis-only brief for a different company: cites nothing.
    brief = Brief(id="brf_hyp", company="Downy", markdown="# Market Brief\nAll hypotheses.")

    # market_sizing requires evidence. With fill off, the brief cites nothing,
    # so no unrelated rows are pulled.
    scoped = cli._collect_evidence(
        conn, "market_sizing", None, 12, brief=brief, allow_recent_fill=False
    )
    assert scoped == []

    # With fill on (standalone default), recent rows top up the empty citation set.
    filled = cli._collect_evidence(
        conn, "market_sizing", None, 12, brief=brief, allow_recent_fill=True
    )
    assert {row.id for row in filled} == {"ev_other1", "ev_other2"}

    # exec_memo does not require evidence: it is brief-cited only regardless of
    # the flag, so a hypothesis-only brief yields nothing even with fill on.
    assert cli._collect_evidence(conn, "exec_memo", None, 12, brief=brief) == []
