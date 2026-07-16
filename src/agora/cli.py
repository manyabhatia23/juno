"""Command line interface for Agora.

A single ``argparse`` tree wiring the evidence, research, interview, and
analysis pipelines to real store and pipeline modules. Every subcommand takes a
project directory via ``-p/--project`` (default ``./agora_project``); the
project holds ``agora.db`` and an optional ``agora.json`` override file.

Expected user errors (a missing project, an unknown id, an empty persona bank,
an unreadable file) are reported as a short message on stderr with exit code 1,
never a traceback. The single seam every LLM-backed command uses is
:func:`build_llm`, which tests monkeypatch to inject a scripted fake.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

import requests

from agora.config import Config
from agora.connectors.files import ingest_paths
from agora.connectors.hackernews import search_hn
from agora.llm import ClaudeCLI, LLMError
from agora.llm.base import LLM
from agora.pipeline.analysis import code_transcripts, saturation_curve
from agora.pipeline.brief import MAX_BRIEF_EVIDENCE, generate_brief
from agora.pipeline.calibration import calibrate
from agora.pipeline.deliverables import (
    KINDS,
    MissingContextError,
    generate_deliverable,
    panel_test,
)
from agora.pipeline.factory import discover_segments, synthesize_personas
from agora.pipeline.gates import run_gate
from agora.pipeline.interview import chat_turn, run_study
from agora.pipeline.report import write_report
from agora.store.db import connect
from agora.store.deliverables import DeliverableStore
from agora.store.evidence import EvidenceStore
from agora.store.insights import ReportStore, ThemeStore
from agora.store.personas import PersonaStore
from agora.store.research import BriefStore, SegmentStore
from agora.store.studies import StudyStore, TranscriptStore
from agora.types import Study, new_id

DEFAULT_PROJECT = "./agora_project"
MAX_PERSONA_RECENT_EVIDENCE = 12


class CliError(Exception):
    """An expected, user-facing failure reported without a traceback."""


def build_llm(config: Config, conn: sqlite3.Connection) -> LLM:
    """Build the LLM backend used by every command.

    This is the single seam tests monkeypatch to inject a scripted fake, so
    every command that needs completions MUST route through it.

    Parameters
    ----------
    config : Config
        Resolved project configuration.
    conn : sqlite3.Connection
        Open project database connection, used for the read-through cache.

    Returns
    -------
    LLM
        A :class:`~agora.llm.claude.ClaudeCLI` bound to the project.
    """
    return ClaudeCLI(config, conn)


def _open(project_dir: str) -> tuple[Config, sqlite3.Connection]:
    """Load config and open the database for an existing project.

    Parameters
    ----------
    project_dir : str
        Project directory path.

    Returns
    -------
    tuple of (Config, sqlite3.Connection)
        The resolved config and an open connection with the schema applied.

    Raises
    ------
    CliError
        If the project directory does not exist.
    """
    project = Path(project_dir).expanduser()
    if not project.exists():
        raise CliError(f"project not found: {project} (run 'agora init' first)")
    config = Config.load(project)
    conn = connect(config.db_path)
    return config, conn


def _segment_names(conn: sqlite3.Connection) -> dict[str, str]:
    """Build a mapping of segment id to segment name across every brief.

    Parameters
    ----------
    conn : sqlite3.Connection
        Open project database connection.

    Returns
    -------
    dict of str to str
        Segment id keyed to its display name.
    """
    names: dict[str, str] = {}
    brief_store = BriefStore(conn)
    segment_store = SegmentStore(conn)
    for brief in brief_store.list():
        for segment in segment_store.list_by_brief(brief.id):
            names[segment.id] = segment.name
    return names


def _persona_line(persona, segment_names: dict[str, str]) -> str:
    """Render a one-line persona summary for list-style output.

    Parameters
    ----------
    persona : Persona
        The persona to render.
    segment_names : dict of str to str
        Segment id to name mapping for the segment column.

    Returns
    -------
    str
        A single formatted line with id, name, segment, status, and, when a
        calibration record is present, adherence and consistency scores.
    """
    segment = segment_names.get(persona.segment_id or "", "-")
    line = f"{persona.id}  {persona.name}  [{segment}]  {persona.status}"
    calibration = persona.calibration or {}
    if "adherence" in calibration or "consistency" in calibration:
        adherence = calibration.get("adherence")
        consistency = calibration.get("consistency")
        line += f"  adherence={adherence} consistency={consistency}"
    return line


def _read_questions(path: str) -> list[str]:
    """Read a discussion guide file, one non-empty line per question.

    Parameters
    ----------
    path : str
        Path to a text file of questions.

    Returns
    -------
    list of str
        The stripped, non-empty lines in file order.

    Raises
    ------
    CliError
        If the file cannot be read.
    """
    try:
        text = Path(path).expanduser().read_text(encoding="utf-8")
    except OSError as error:
        raise CliError(f"cannot read questions file {path}: {error}") from error
    return [line.strip() for line in text.splitlines() if line.strip()]


def _resolve_personas(store: PersonaStore, spec: str):
    """Resolve the personas enrolled in a study from a selection spec.

    Parameters
    ----------
    store : PersonaStore
        The persona store to query.
    spec : str
        Either ``"active"`` (all active personas) or a comma-separated list of
        persona ids.

    Returns
    -------
    list of Persona
        The resolved personas.

    Raises
    ------
    CliError
        If no active personas exist, or a named persona id is unknown.
    """
    if spec == "active":
        personas = store.list(status="active")
        if not personas:
            raise CliError("no active personas found (generate and calibrate personas first)")
        return personas
    ids = [part.strip() for part in spec.split(",") if part.strip()]
    personas = []
    for persona_id in ids:
        persona = store.get(persona_id)
        if persona is None:
            raise CliError(f"persona not found: {persona_id}")
        personas.append(persona)
    if not personas:
        raise CliError("no personas selected")
    return personas


# --------------------------------------------------------------------------- #
# Command handlers
# --------------------------------------------------------------------------- #
def _cmd_init(args: argparse.Namespace) -> int:
    """Create the project directory, write config, and materialize the schema."""
    project = Path(args.project).expanduser()
    project.mkdir(parents=True, exist_ok=True)
    config = Config.load(project)
    config.save()
    conn = connect(config.db_path)
    conn.close()
    print(f"Initialized Agora project at {project}")
    return 0


def _cmd_ingest_file(args: argparse.Namespace) -> int:
    """Ingest local files as evidence and report inserted and total counts."""
    _, conn = _open(args.project)
    try:
        items = ingest_paths(args.paths)
    except (OSError, ValueError) as error:
        raise CliError(f"failed to ingest files: {error}") from error
    store = EvidenceStore(conn)
    inserted = store.add(items)
    total = store.count()
    print(f"Ingested {inserted} new evidence item(s) from {len(items)} parsed; {total} total.")
    return 0


def _cmd_ingest_hn(args: argparse.Namespace) -> int:
    """Search Hacker News for evidence and report inserted and total counts."""
    _, conn = _open(args.project)
    try:
        items = search_hn(args.query, limit=args.limit, kind=args.kind)
    except requests.RequestException as error:
        raise CliError(f"Hacker News request failed: {error}") from error
    store = EvidenceStore(conn)
    inserted = store.add(items)
    total = store.count()
    print(f"Ingested {inserted} new evidence item(s) from {len(items)} hits; {total} total.")
    return 0


def _cmd_brief(args: argparse.Namespace) -> int:
    """Generate and persist a market brief, then print its id and markdown."""
    config, conn = _open(args.project)
    evidence_store = EvidenceStore(conn)
    query = args.evidence_query or args.company
    evidence = evidence_store.search(query, limit=args.evidence_limit)
    llm = build_llm(config, conn)
    brief = generate_brief(llm, args.company, evidence, goal=args.goal)
    BriefStore(conn).save(brief)
    print(f"Brief {brief.id} for {brief.company}")
    print()
    print(brief.markdown)
    return 0


def _cmd_personas_generate(args: argparse.Namespace) -> int:
    """Discover segments (if needed), synthesize personas, and optionally calibrate."""
    if args.n <= 0:
        raise CliError("-n must be a positive integer")
    config, conn = _open(args.project)
    brief_store = BriefStore(conn)
    brief = brief_store.latest()
    if brief is None:
        raise CliError("no brief found (run 'agora brief' first)")

    llm = build_llm(config, conn)
    segment_store = SegmentStore(conn)
    segments = segment_store.list_by_brief(brief.id)
    if not segments:
        segments = discover_segments(llm, brief, n=args.segments)
        segment_store.save_many(segments)

    evidence = EvidenceStore(conn).recent(limit=MAX_PERSONA_RECENT_EVIDENCE)
    personas = synthesize_personas(llm, brief, segments, n=args.n, evidence=evidence)

    persona_store = PersonaStore(conn)
    segment_names = {segment.id: segment.name for segment in segments}
    for persona in personas:
        if not args.skip_calibration:
            calibrate(llm, persona)
        persona_store.save(persona)
        print(_persona_line(persona, segment_names))
    return 0


def _cmd_personas_list(args: argparse.Namespace) -> int:
    """List personas, optionally filtered by lifecycle status."""
    _, conn = _open(args.project)
    personas = PersonaStore(conn).list(status=args.status)
    if not personas:
        print("No personas found.")
        return 0
    segment_names = _segment_names(conn)
    for persona in personas:
        print(_persona_line(persona, segment_names))
    return 0


def _cmd_personas_show(args: argparse.Namespace) -> int:
    """Pretty-print a persona's profile, provenance, and calibration."""
    _, conn = _open(args.project)
    persona = PersonaStore(conn).get(args.persona_id)
    if persona is None:
        raise CliError(f"persona not found: {args.persona_id}")
    segment_names = _segment_names(conn)
    print(f"{persona.id}  {persona.name}  (status: {persona.status}, v{persona.version})")
    if persona.segment_id:
        print(f"Segment: {segment_names.get(persona.segment_id, persona.segment_id)}")
    print("\nProfile:")
    print(json.dumps(persona.profile, indent=2, ensure_ascii=False))
    if persona.provenance:
        print("\nProvenance: " + ", ".join(persona.provenance))
    if persona.calibration:
        print("\nCalibration:")
        print(json.dumps(persona.calibration, indent=2, ensure_ascii=False))
    return 0


def _cmd_chat(args: argparse.Namespace) -> int:
    """Run an interactive, non-persisted chat with a persona."""
    config, conn = _open(args.project)
    persona = PersonaStore(conn).get(args.persona_id)
    if persona is None:
        raise CliError(f"persona not found: {args.persona_id}")
    llm = build_llm(config, conn)
    print(f"Chatting with {persona.name}. Type 'exit' or 'quit' to end.")
    turns: list[dict] = []
    while True:
        try:
            message = input("> ")
        except EOFError:
            print()
            break
        stripped = message.strip()
        if stripped.lower() in {"exit", "quit"}:
            break
        if not stripped:
            continue
        reply, turns = chat_turn(llm, persona, turns, message)
        print(f"{persona.name}: {reply}")
    return 0


def _cmd_study_run(args: argparse.Namespace) -> int:
    """Create a study, interview the enrolled personas, and print turn counts."""
    config, conn = _open(args.project)
    questions = _read_questions(args.questions)
    if not questions:
        raise CliError(f"no questions found in {args.questions}")
    personas = _resolve_personas(PersonaStore(conn), args.personas)

    study = Study(
        id=new_id("stu"),
        kind=args.kind,
        goal=args.goal,
        guide=questions,
        persona_ids=[persona.id for persona in personas],
    )
    StudyStore(conn).create(study)

    llm = build_llm(config, conn)
    transcripts = run_study(llm, conn, study, personas, max_probes=args.max_probes)

    names = {persona.id: persona.name for persona in personas}
    print(f"Study {study.id}: {len(transcripts)} transcript(s)")
    for transcript in transcripts:
        name = names.get(transcript.persona_id, transcript.persona_id)
        print(f"  {transcript.id}  {name}  {len(transcript.turns)} turn(s)")
    return 0


def _cmd_study_report(args: argparse.Namespace) -> int:
    """Code transcripts, write the report, persist it, and save the markdown file."""
    config, conn = _open(args.project)
    study = StudyStore(conn).get(args.study_id)
    if study is None:
        raise CliError(f"study not found: {args.study_id}")

    transcripts = TranscriptStore(conn).list_by_study(study.id)
    if not transcripts:
        raise CliError(f"no transcripts for study {study.id}")

    persona_store = PersonaStore(conn)
    personas = [
        persona
        for persona in (persona_store.get(pid) for pid in study.persona_ids)
        if persona is not None
    ]

    llm = build_llm(config, conn)
    themes = code_transcripts(llm, study, transcripts, personas, runs=args.runs)
    saturation = saturation_curve(themes, [transcript.id for transcript in transcripts])
    report = write_report(
        llm, study, personas, themes, saturation, segment_names=_segment_names(conn)
    )

    ThemeStore(conn).save_many(themes)
    ReportStore(conn).save(report)

    reports_dir = Path(config.project_dir) / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    out_path = reports_dir / f"{study.id}.md"
    out_path.write_text(report.markdown, encoding="utf-8")

    print(f"Report written to {out_path}")
    print(f"Themes: {len(themes)}")
    return 0


def _cmd_status(args: argparse.Namespace) -> int:
    """Print counts across every store in the project."""
    config, conn = _open(args.project)
    evidence = EvidenceStore(conn).count()
    briefs = len(BriefStore(conn).list())
    personas = PersonaStore(conn).list()
    by_status = Counter(persona.status for persona in personas)
    studies = len(StudyStore(conn).list())
    transcripts = conn.execute("SELECT COUNT(*) AS n FROM transcripts").fetchone()["n"]
    themes = conn.execute("SELECT COUNT(*) AS n FROM themes").fetchone()["n"]
    reports = conn.execute("SELECT COUNT(*) AS n FROM reports").fetchone()["n"]

    status_summary = ", ".join(f"{name}={count}" for name, count in sorted(by_status.items()))
    print(f"Project:     {config.project_dir}")
    print(f"Evidence:    {evidence}")
    print(f"Briefs:      {briefs}")
    print(f"Personas:    {len(personas)}" + (f" ({status_summary})" if status_summary else ""))
    print(f"Studies:     {studies}")
    print(f"Transcripts: {int(transcripts)}")
    print(f"Themes:      {int(themes)}")
    print(f"Reports:     {int(reports)}")
    return 0


def _cmd_deliverable_generate(args: argparse.Namespace) -> int:
    """Generate a deliverable, optionally gate it, and persist it to disk."""
    kind = args.kind.replace("-", "_")
    config, conn = _open(args.project)
    brief = BriefStore(conn).latest()
    if brief is None:
        raise CliError("no brief found (run 'agora brief' first)")

    theme_store = ThemeStore(conn)
    if args.study_ids:
        themes = []
        for study_id in args.study_ids:
            themes.extend(theme_store.list_by_study(study_id))
    else:
        themes = theme_store.list_all()

    personas = _resolve_personas(PersonaStore(conn), args.personas)
    llm = build_llm(config, conn)
    try:
        deliverable = generate_deliverable(
            llm, kind, brief, personas, themes, product_name=args.product
        )
    except MissingContextError as error:
        raise CliError(f"missing context: {', '.join(error.missing)}") from error

    verdict: dict | None = None
    if not args.no_gate:
        verdict = run_gate(llm, deliverable, themes, personas)
        deliverable.gate = verdict

    DeliverableStore(conn).save(deliverable)

    out_dir = Path(config.project_dir) / "deliverables"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{kind}_{deliverable.id}.md"
    out_path.write_text(deliverable.markdown, encoding="utf-8")

    print(f"Deliverable {deliverable.id} ({kind}) written to {out_path}")
    if verdict is not None:
        print(f"Gate: composite={verdict['composite']} verdict={verdict['verdict']}")
        for veto in verdict.get("vetoes", []):
            print(f"  veto: {veto}")
    return 0


def _cmd_deliverable_list(args: argparse.Namespace) -> int:
    """List every saved deliverable with its kind, creation time, and verdict."""
    _, conn = _open(args.project)
    deliverables = DeliverableStore(conn).list()
    if not deliverables:
        print("No deliverables found.")
        return 0
    for deliverable in deliverables:
        verdict = deliverable.gate.get("verdict") if deliverable.gate else None
        line = f"{deliverable.id}  {deliverable.kind}  {deliverable.created_at}"
        if verdict:
            line += f"  {verdict}"
        print(line)
    return 0


def _cmd_deliverable_show(args: argparse.Namespace) -> int:
    """Print a deliverable's markdown, then its gate verdict if one exists."""
    _, conn = _open(args.project)
    deliverable = DeliverableStore(conn).get(args.deliverable_id)
    if deliverable is None:
        raise CliError(f"deliverable not found: {args.deliverable_id}")
    print(deliverable.markdown)
    if deliverable.gate:
        print()
        print(json.dumps(deliverable.gate, indent=2, ensure_ascii=False))
    return 0


def _cmd_test_copy(args: argparse.Namespace) -> int:
    """Panel-test a copy artifact against personas and save the report."""
    config, conn = _open(args.project)
    try:
        artifact_markdown = Path(args.file).expanduser().read_text(encoding="utf-8")
    except OSError as error:
        raise CliError(f"cannot read file {args.file}: {error}") from error

    personas = _resolve_personas(PersonaStore(conn), args.personas)
    llm = build_llm(config, conn)
    study, themes, report = panel_test(
        llm,
        conn,
        artifact_markdown,
        personas,
        goal=args.goal,
        runs=args.runs,
        max_probes=args.max_probes,
    )

    reports_dir = Path(config.project_dir) / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    out_path = reports_dir / f"{study.id}.md"
    out_path.write_text(report.markdown, encoding="utf-8")

    print(f"Study {study.id}: {len(themes)} theme(s)")
    print(f"Report written to {out_path}")
    return 0


# --------------------------------------------------------------------------- #
# Parser construction
# --------------------------------------------------------------------------- #
def _require_subcommand(parser: argparse.ArgumentParser):
    """Build a handler that prints help and fails when a subcommand is missing."""

    def _run(_args: argparse.Namespace) -> int:
        parser.print_help(sys.stderr)
        return 1

    return _run


def build_parser() -> argparse.ArgumentParser:
    """Construct the full argparse command tree.

    Returns
    -------
    argparse.ArgumentParser
        The configured parser; every leaf sets ``func`` to its handler.
    """
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "-p",
        "--project",
        default=DEFAULT_PROJECT,
        help="project directory (default: %(default)s)",
    )

    parser = argparse.ArgumentParser(prog="agora", description="Agent-based market research.")
    parser.set_defaults(func=_require_subcommand(parser))
    commands = parser.add_subparsers(dest="command")

    # init
    init_parser = commands.add_parser("init", parents=[common], help="create a new project")
    init_parser.set_defaults(func=_cmd_init)

    # ingest
    ingest_parser = commands.add_parser("ingest", help="ingest evidence")
    ingest_parser.set_defaults(func=_require_subcommand(ingest_parser))
    ingest_sub = ingest_parser.add_subparsers(dest="ingest_command")

    ingest_file = ingest_sub.add_parser("file", parents=[common], help="ingest local files")
    ingest_file.add_argument("paths", nargs="+", help="file paths to ingest")
    ingest_file.set_defaults(func=_cmd_ingest_file)

    ingest_hn = ingest_sub.add_parser("hn", parents=[common], help="ingest Hacker News search")
    ingest_hn.add_argument("--query", required=True, help="search query")
    ingest_hn.add_argument("--limit", type=int, default=30, help="max hits (default: %(default)s)")
    ingest_hn.add_argument(
        "--kind",
        choices=["story", "comment", "all"],
        default="all",
        help="hit kind (default: %(default)s)",
    )
    ingest_hn.set_defaults(func=_cmd_ingest_hn)

    # brief
    brief_parser = commands.add_parser("brief", parents=[common], help="generate a market brief")
    brief_parser.add_argument("--company", required=True, help="company name or description")
    brief_parser.add_argument("--goal", default=None, help="optional research goal")
    brief_parser.add_argument(
        "--evidence-query",
        default=None,
        help="evidence search query (defaults to the company name)",
    )
    brief_parser.add_argument(
        "--evidence-limit",
        type=int,
        default=MAX_BRIEF_EVIDENCE,
        help="max evidence items to ground the brief (default: %(default)s)",
    )
    brief_parser.set_defaults(func=_cmd_brief)

    # personas
    personas_parser = commands.add_parser("personas", help="work with personas")
    personas_parser.set_defaults(func=_require_subcommand(personas_parser))
    personas_sub = personas_parser.add_subparsers(dest="personas_command")

    personas_generate = personas_sub.add_parser(
        "generate", parents=[common], help="synthesize personas from the latest brief"
    )
    personas_generate.add_argument(
        "-n", type=int, required=True, dest="n", help="number of personas to synthesize"
    )
    personas_generate.add_argument(
        "--segments", type=int, default=4, help="segments to discover (default: %(default)s)"
    )
    personas_generate.add_argument(
        "--skip-calibration", action="store_true", help="skip the calibration gate"
    )
    personas_generate.set_defaults(func=_cmd_personas_generate)

    personas_list = personas_sub.add_parser("list", parents=[common], help="list personas")
    personas_list.add_argument("--status", default=None, help="filter by status")
    personas_list.set_defaults(func=_cmd_personas_list)

    personas_show = personas_sub.add_parser(
        "show", parents=[common], help="show one persona in detail"
    )
    personas_show.add_argument("persona_id", help="persona id")
    personas_show.set_defaults(func=_cmd_personas_show)

    # chat
    chat_parser = commands.add_parser("chat", parents=[common], help="chat with a persona")
    chat_parser.add_argument("persona_id", help="persona id")
    chat_parser.set_defaults(func=_cmd_chat)

    # study
    study_parser = commands.add_parser("study", help="run studies and reports")
    study_parser.set_defaults(func=_require_subcommand(study_parser))
    study_sub = study_parser.add_subparsers(dest="study_command")

    study_run = study_sub.add_parser("run", parents=[common], help="run a study")
    study_run.add_argument("--goal", required=True, help="research goal")
    study_run.add_argument("--questions", required=True, help="questions file, one per line")
    study_run.add_argument(
        "--personas",
        default="active",
        help="'active' or a comma-separated list of persona ids (default: active)",
    )
    study_run.add_argument(
        "--max-probes",
        type=int,
        default=2,
        dest="max_probes",
        help="max follow-up probes per question (default: %(default)s)",
    )
    study_run.add_argument(
        "--kind",
        choices=["interview", "focus_group", "survey"],
        default="interview",
        help="study kind (default: %(default)s)",
    )
    study_run.set_defaults(func=_cmd_study_run)

    study_report = study_sub.add_parser(
        "report", parents=[common], help="code transcripts and write the report"
    )
    study_report.add_argument("study_id", help="study id")
    study_report.add_argument(
        "--runs", type=int, default=3, help="independent coding runs (default: %(default)s)"
    )
    study_report.set_defaults(func=_cmd_study_report)

    # status
    status_parser = commands.add_parser("status", parents=[common], help="show project counts")
    status_parser.set_defaults(func=_cmd_status)

    # deliverable
    deliverable_parser = commands.add_parser(
        "deliverable", help="generate and manage marketing deliverables"
    )
    deliverable_parser.set_defaults(func=_require_subcommand(deliverable_parser))
    deliverable_sub = deliverable_parser.add_subparsers(dest="deliverable_command")

    deliverable_generate = deliverable_sub.add_parser(
        "generate", parents=[common], help="generate a deliverable from the latest brief"
    )
    deliverable_generate.add_argument(
        "kind", choices=[kind.replace("_", "-") for kind in KINDS], help="deliverable kind"
    )
    deliverable_generate.add_argument(
        "--study",
        action="append",
        dest="study_ids",
        default=None,
        help="study id to source themes from (repeatable; default: every theme)",
    )
    deliverable_generate.add_argument("--product", default=None, help="product name")
    deliverable_generate.add_argument(
        "--no-gate", action="store_true", dest="no_gate", help="skip the quality gate"
    )
    deliverable_generate.add_argument(
        "--personas",
        default="active",
        help="'active' or a comma-separated list of persona ids (default: active)",
    )
    deliverable_generate.set_defaults(func=_cmd_deliverable_generate)

    deliverable_list = deliverable_sub.add_parser(
        "list", parents=[common], help="list saved deliverables"
    )
    deliverable_list.set_defaults(func=_cmd_deliverable_list)

    deliverable_show = deliverable_sub.add_parser(
        "show", parents=[common], help="show one deliverable in detail"
    )
    deliverable_show.add_argument("deliverable_id", help="deliverable id")
    deliverable_show.set_defaults(func=_cmd_deliverable_show)

    # test
    test_parser = commands.add_parser("test", help="panel-test copy and artifacts")
    test_parser.set_defaults(func=_require_subcommand(test_parser))
    test_sub = test_parser.add_subparsers(dest="test_command")

    test_copy = test_sub.add_parser(
        "copy", parents=[common], help="panel-test a copy/artifact file against personas"
    )
    test_copy.add_argument("--file", required=True, help="path to the markdown artifact to test")
    test_copy.add_argument(
        "--personas",
        default="active",
        help="'active' or a comma-separated list of persona ids (default: active)",
    )
    test_copy.add_argument(
        "--runs", type=int, default=2, help="independent coding runs (default: %(default)s)"
    )
    test_copy.add_argument(
        "--max-probes",
        type=int,
        default=1,
        dest="max_probes",
        help="max follow-up probes per question (default: %(default)s)",
    )
    test_copy.add_argument("--goal", default="Reaction test", help="panel-test goal")
    test_copy.set_defaults(func=_cmd_test_copy)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point for the ``agora`` console script.

    Parameters
    ----------
    argv : Sequence of str or None, optional
        Argument vector; defaults to ``sys.argv[1:]`` when ``None``.

    Returns
    -------
    int
        Process exit code: ``0`` on success, ``1`` on an expected failure, ``130``
        on interrupt.
    """
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except KeyboardInterrupt:
        return 130
    except (CliError, LLMError, sqlite3.Error, OSError, RuntimeError, KeyError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
