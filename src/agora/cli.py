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
import os
import re
import sqlite3
import sys
from collections import Counter
from collections.abc import Callable, Sequence
from datetime import date
from pathlib import Path

import requests

from agora.config import Config, env_file_candidates
from agora.connectors.files import ingest_paths
from agora.connectors.github import search_github
from agora.connectors.hackernews import search_hn
from agora.connectors.instagram import fetch_own_media
from agora.connectors.reddit import search_reddit_with_comments
from agora.connectors.web import search_web, web_search_requirements_error
from agora.connectors.youtube import search_youtube_with_comments
from agora.images import brand_portfolio
from agora.llm import LLMError, backend_name, make_llm
from agora.llm.base import LLM
from agora.moments import moments_line, moments_query
from agora.parallel import parallel_map
from agora.pipeline.ab_test import MAX_VARIANTS, MIN_VARIANTS, ab_test, render_ab_report
from agora.pipeline.analysis import (
    code_transcripts,
    derive_followup_guide,
    derive_research_questions,
    map_themes_to_questions,
    saturation_curve,
)
from agora.pipeline.brief import MAX_BRIEF_EVIDENCE, BriefFormatError, generate_brief
from agora.pipeline.calibration import calibrate
from agora.pipeline.creative import (
    MAX_CONCEPTS,
    concept_variant_text,
    generate_concepts,
    pick_phrases,
)
from agora.pipeline.deep_brief import InsufficientEvidenceError, run_deep_brief
from agora.pipeline.deliverables import (
    _REQUIRED_CONTEXT,
    KINDS,
    MissingContextError,
    generate_deliverable,
    panel_test,
)
from agora.pipeline.factory import discover_segments, synthesize_personas
from agora.pipeline.gates import run_gate
from agora.pipeline.interview import chat_reply, run_study
from agora.pipeline.language_bank import SENTIMENTS, extract_language
from agora.pipeline.objectives import CALIBRATION_MODES, MIN_RESPONDENTS
from agora.pipeline.panel import MAX_ROUNDS, reaction_wall, round_table
from agora.pipeline.persona_render import render_consumer_sections
from agora.pipeline.posts import remember_hints
from agora.pipeline.readiness import format_theme_reliability
from agora.pipeline.report import write_report
from agora.pipeline.social_pulse import DEFAULT_SOURCES, run_social_pulse
from agora.pipeline.storyline import build_storyline
from agora.pipeline.validate import run_validation
from agora.sources.check import check_sources
from agora.sources.citations import cited_evidence_ids, render_sources
from agora.sources.keys import (
    SOURCE_KEYS,
    instagram_credentials,
    missing_vars,
    reddit_credentials,
    source_key_status,
    youtube_api_key,
)
from agora.sources.quality import (
    apply_quality_policy,
    domain_of,
    format_tier_mix,
    render_tiers,
    tier_counts,
)
from agora.sources.summary import evidence_summary, persona_evidence_summary
from agora.store.ab_tests import ABTestStore
from agora.store.chats import ChatStore, reply_evidence_ids
from agora.store.concepts import ConceptStore
from agora.store.db import connect
from agora.store.deliverables import DeliverableStore
from agora.store.evidence import EvidenceStore
from agora.store.insights import ReportStore, ThemeStore
from agora.store.language import LanguageStore
from agora.store.panels import PanelStore
from agora.store.personas import PersonaStore
from agora.store.research import BriefStore, SegmentStore
from agora.store.samples import SampleStore
from agora.store.social_pulse import SocialPulseStore
from agora.store.studies import StudyStore, TranscriptStore
from agora.types import Brief, Deliverable, Evidence, Persona, Study, Theme, new_id

DEFAULT_PROJECT = "./agora_project"
MAX_PERSONA_RECENT_EVIDENCE = 12
DEFAULT_DELIVERABLE_EVIDENCE = 30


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
        The configured backend: an Anthropic API client when
        ``ANTHROPIC_API_KEY`` is set and the ``anthropic`` package is
        installed, otherwise a :class:`~agora.llm.claude.ClaudeCLI` bound to
        the project.
    """
    return make_llm(config, conn)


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
            raise CliError(
                "no active personas found. Create them first with "
                "'agora personas generate -p PROJECT -n 5'"
            )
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


def _render_gate_header(deliverable: Deliverable) -> str:
    """Render the quality-gate verdict as a markdown blockquote header.

    Parameters
    ----------
    deliverable : Deliverable
        The gated deliverable; its ``gate`` and ``meta`` supply the header.

    Returns
    -------
    str
        A blockquote block reporting the verdict, composite, per-dimension
        scores, veto reasons, generation time, and grounding provenance.
    """
    gate = deliverable.gate or {}
    meta = deliverable.meta or {}
    readiness = gate.get("decision_readiness", "UNGATED")
    lines = [
        "> **Quality gate**",
        f"> Decision readiness: {readiness}",
        f"> Artifact quality: {gate.get('verdict', 'UNGATED')} "
        f"(composite {gate.get('composite', 'n/a')})",
    ]
    dr_reasons = gate.get("decision_readiness_reasons")
    if isinstance(dr_reasons, list) and dr_reasons:
        for reason in dr_reasons:
            lines.append(f"> - readiness: {reason}")
    dimensions = gate.get("dimensions")
    if isinstance(dimensions, dict):
        for name, entry in dimensions.items():
            score = entry.get("score") if isinstance(entry, dict) else entry
            lines.append(f"> - {name}: {score}")
    vetoes = gate.get("vetoes")
    if isinstance(vetoes, list):
        for veto in vetoes:
            if isinstance(veto, dict):
                lines.append(f"> veto ({veto.get('dimension', '')}): {veto.get('reason', '')}")
            else:
                lines.append(f"> veto: {veto}")
    lines.append(f"> Generated at: {deliverable.created_at}")
    lines.append(f"> Brief: {meta.get('brief_id', '-')}")
    persona_ids = meta.get("persona_ids") or []
    lines.append(f"> Personas: {', '.join(persona_ids) if persona_ids else '-'}")
    theme_ids = meta.get("theme_ids") or []
    lines.append(f"> Themes: {len(theme_ids)}")
    revision_of = meta.get("revision_of")
    if revision_of:
        lines.append(f"> Revision of: {revision_of}")
    return "\n".join(lines)


def _render_gate_badge(deliverable: Deliverable) -> str:
    """Render a one-line quality-gate badge for a PASS or WARN export.

    Parameters
    ----------
    deliverable : Deliverable
        The gated deliverable; its ``gate`` supplies the verdict, composite,
        and lowest-scoring dimension.

    Returns
    -------
    str
        ``"> Quality gate: <VERDICT> <composite> (lowest: <dim> <score>). Full
        scorecard in the appendix."``; the lowest-dimension clause is omitted
        when no numeric dimension score is available.
    """
    gate = deliverable.gate or {}
    readiness = gate.get("decision_readiness", "UNGATED")
    verdict = gate.get("verdict", "UNGATED")
    composite = gate.get("composite", "n/a")
    dimensions = gate.get("dimensions")
    lowest_name: str | None = None
    lowest_score: float | None = None
    if isinstance(dimensions, dict):
        for name, entry in dimensions.items():
            score = entry.get("score") if isinstance(entry, dict) else entry
            if isinstance(score, (int, float)) and (lowest_score is None or score < lowest_score):
                lowest_name, lowest_score = name, score
    detail = f" (lowest: {lowest_name} {lowest_score})" if lowest_name is not None else ""
    return (
        f"> Decision readiness: {readiness}. Artifact quality: {verdict} {composite}{detail}. "
        "Full scorecard in the appendix."
    )


def _print_gate_summary(verdict: dict) -> None:
    """Print the decision-readiness-led gate summary shared by generate and revise.

    Parameters
    ----------
    verdict : dict
        A gate result from :func:`agora.pipeline.gates.run_gate`.
    """
    print(
        f"Decision readiness: {verdict.get('decision_readiness', 'UNGATED')} | "
        f"Artifact quality: {verdict['verdict']} (composite {verdict['composite']})"
    )
    for reason in verdict.get("decision_readiness_reasons", []):
        print(f"  readiness: {reason}")
    for veto in verdict.get("vetoes", []):
        print(f"  veto: {veto}")


def _panel_stats(personas: Sequence[Persona]) -> dict[str, object]:
    """Build the panel-stats note payload the deliverable prompts consume.

    Parameters
    ----------
    personas : Sequence[Persona]
        Personas grounding the deliverable.

    Returns
    -------
    dict of str to object
        Keys ``n_personas``, ``coding_runs``, and ``max_support_label``; the
        synthetic-panel support breadth is capped at Narrow below three personas.
    """
    count = len(personas)
    if count <= 0:
        max_support = "No panel signal"
    elif count == 1:
        max_support = "Single panelist"
    elif count == 2:
        max_support = "Moderate"
    else:
        max_support = "Broad"
    return {
        "n_personas": count,
        "coding_runs": "unknown",
        "max_support_label": max_support,
    }


def _export_is_blocked(deliverable: Deliverable) -> bool:
    """Return True when a deliverable must not export under a production name.

    Blocked when the gate BLOCKs the artifact quality, or when decision
    readiness is ``NOT USABLE`` (a strong-prose artifact that still fails a
    non-compensatory grounding or quantification floor, or carries an open
    veto). Either condition routes the export to a ``.BLOCKED.md`` workfile
    unless ``--force`` is passed.

    Parameters
    ----------
    deliverable : Deliverable
        The gated deliverable.

    Returns
    -------
    bool
        True when the export should be treated as blocked.
    """
    gate = deliverable.gate or {}
    return gate.get("verdict") == "BLOCK" or gate.get("decision_readiness") == "NOT USABLE"


def _deliverable_filename(kind: str, deliverable: Deliverable, *, force: bool) -> str:
    """Compute the export filename, flagging blocked exports unless forced.

    Parameters
    ----------
    kind : str
        Deliverable kind, used as the filename prefix.
    deliverable : Deliverable
        The deliverable whose gate verdict and decision readiness drive the suffix.
    force : bool
        When ``True``, a blocked export still uses the normal name.

    Returns
    -------
    str
        ``<kind>_<id>.md`` normally, or ``<kind>_<id>.BLOCKED.md`` for an
        unforced blocked export (BLOCK verdict or NOT USABLE readiness).
    """
    if _export_is_blocked(deliverable) and not force:
        return f"{kind}_{deliverable.id}.BLOCKED.md"
    return f"{kind}_{deliverable.id}.md"


def _export_deliverable(
    config: Config, deliverable: Deliverable, kind: str, *, force: bool
) -> Path:
    """Write a deliverable to disk with its gate verdict rendered above it.

    A blocked export (BLOCK verdict or NOT USABLE readiness) keeps the full
    scorecard header at the top, since a ``.BLOCKED.md`` file is a workfile
    whose reader needs the readiness reasons and vetoes first. An otherwise
    exportable artifact gets a single decision-readiness badge line at the top
    and the full scorecard moved to a trailing ``## Quality gate appendix``
    section, so an answer-first artifact does not open with QA telemetry.

    Parameters
    ----------
    config : Config
        Resolved project configuration (supplies the project directory).
    deliverable : Deliverable
        The deliverable to export.
    kind : str
        Deliverable kind, used for the filename.
    force : bool
        Whether to export a blocked deliverable under the normal name.

    Returns
    -------
    Path
        The path the deliverable markdown was written to.
    """
    out_dir = Path(config.project_dir) / "deliverables"
    out_dir.mkdir(parents=True, exist_ok=True)
    body = deliverable.markdown
    if deliverable.gate:
        if _export_is_blocked(deliverable):
            body = f"{_render_gate_header(deliverable)}\n\n{body}"
        else:
            badge = _render_gate_badge(deliverable)
            appendix = _render_gate_header(deliverable)
            body = f"{badge}\n\n{body}\n\n## Quality gate appendix\n\n{appendix}"
    out_path = out_dir / _deliverable_filename(kind, deliverable, force=force)
    out_path.write_text(body, encoding="utf-8")
    return out_path


def _collect_themes(conn: sqlite3.Connection, study_ids: Sequence[str] | None) -> list[Theme]:
    """Collect themes from the named studies, or every theme when none given.

    Parameters
    ----------
    conn : sqlite3.Connection
        Open project database connection.
    study_ids : Sequence of str or None
        Study ids to source themes from; ``None`` collects every theme.

    Returns
    -------
    list of Theme
        The collected themes.
    """
    theme_store = ThemeStore(conn)
    if study_ids:
        themes: list[Theme] = []
        for study_id in study_ids:
            themes.extend(theme_store.list_by_study(study_id))
        return themes
    return theme_store.list_all()


_EVIDENCE_TAG_RE = re.compile(r"\[E:([A-Za-z0-9_]+)\]")


def _scoped_evidence(
    store: EvidenceStore,
    brief: Brief | None,
    limit: int,
    *,
    allow_recent_fill: bool,
) -> list:
    """Resolve brief-cited evidence, optionally topped up with recent rows.

    Brief-cited rows lead (highest-relevance grounding, in stable document
    order). When ``allow_recent_fill`` is set, the most recent store rows fill
    the remaining budget; when it is not, only brief-cited rows are returned.
    Disabling the fill scopes grounding strictly to the brief, so a run can
    never pull evidence belonging to a different brief or company that happens
    to share the project database.

    Parameters
    ----------
    store : EvidenceStore
        Evidence store to resolve against.
    brief : Brief or None
        The brief whose cited rows lead; ``None`` contributes no cited rows.
    limit : int
        Maximum evidence items to return.
    allow_recent_fill : bool
        When True, top up with recent rows; when False, return cited only.

    Returns
    -------
    list of Evidence
        The resolved evidence, possibly empty.
    """
    rows = list(_brief_cited_evidence(store, brief)[:limit])
    if not allow_recent_fill:
        return rows
    seen = {row.id for row in rows}
    for row in store.recent(limit=limit):
        if len(rows) >= limit:
            break
        if row.id not in seen:
            rows.append(row)
            seen.add(row.id)
    return rows


def _collect_evidence(
    conn: sqlite3.Connection,
    kind: str,
    evidence_query: str | None,
    evidence_limit: int,
    brief: Brief | None = None,
    *,
    allow_recent_fill: bool = True,
) -> list:
    """Resolve grounding evidence for a deliverable kind.

    An explicit ``evidence_query`` searches the evidence store. Kinds that
    require evidence get their brief-cited rows first, then (when
    ``allow_recent_fill`` is set) the most recent store rows fill the
    remaining budget. Every other kind gets exactly the evidence rows its
    brief cites (``[E:<id>]`` tags resolved against the store), so a writer
    that restates brief-carried citations always has the underlying rows in
    scope and the lint and gate can resolve, trust-tag, and score those
    citations instead of silently passing them.

    ``allow_recent_fill`` is disabled by the full-run pipeline so a run grounds
    strictly on its own brief, never on another company's rows that share the
    project database; standalone ``deliverable generate`` leaves it enabled.

    Parameters
    ----------
    conn : sqlite3.Connection
        Open project database connection.
    kind : str
        Deliverable kind, checked against :data:`_REQUIRED_CONTEXT`.
    evidence_query : str or None
        Optional evidence search query.
    evidence_limit : int
        Maximum evidence items to include.
    brief : Brief or None, optional
        The brief grounding the deliverable; its cited evidence ids are
        resolved for every kind.
    allow_recent_fill : bool, optional
        When True (default), evidence-required kinds top up with recent rows;
        when False, they are scoped strictly to brief-cited rows.

    Returns
    -------
    list of Evidence
        The resolved evidence, possibly empty.
    """
    store = EvidenceStore(conn)
    if evidence_query:
        return store.search(evidence_query, limit=evidence_limit)
    if "evidence" in _REQUIRED_CONTEXT.get(kind, ()):
        return _scoped_evidence(store, brief, evidence_limit, allow_recent_fill=allow_recent_fill)
    return _brief_cited_evidence(store, brief)[:evidence_limit]


def _brief_cited_evidence(store: EvidenceStore, brief: Brief | None) -> list:
    """Resolve every evidence row a brief cites, in stable document order.

    Unions every provenance shape a brief can carry: inline ``[E:<id>]``
    markdown tags (document order), the deep-brief ``meta['evidence_ids']``
    list, and defensively any ``meta['citations'][*]['evidence_id']`` entries.

    Parameters
    ----------
    store : EvidenceStore
        Evidence store to resolve ids against.
    brief : Brief or None
        The brief whose citations are resolved; ``None`` yields an empty list.

    Returns
    -------
    list of Evidence
        Resolved rows, deduplicated, unknown ids skipped.
    """
    if brief is None:
        return []
    cited_ids = dict.fromkeys(_EVIDENCE_TAG_RE.findall(brief.markdown))
    meta = brief.meta or {}
    for ev_id in meta.get("evidence_ids") or []:
        if isinstance(ev_id, str):
            cited_ids.setdefault(ev_id)
    for citation in meta.get("citations") or []:
        if isinstance(citation, dict) and isinstance(citation.get("evidence_id"), str):
            cited_ids.setdefault(citation["evidence_id"])
    return [row for ev_id in cited_ids if (row := store.get(ev_id)) is not None]


def _extract_recommendations(markdown: str) -> str:
    """Return the text under a report's Recommendations heading, if present.

    Parameters
    ----------
    markdown : str
        A study report's markdown.

    Returns
    -------
    str
        The recommendations section body, or an empty string when absent.
    """
    captured: list[str] = []
    capturing = False
    for line in markdown.splitlines():
        stripped = line.strip()
        if stripped.lower().startswith("## recommendation"):
            capturing = True
            continue
        if capturing and stripped.startswith("## "):
            break
        if capturing:
            captured.append(line)
    return "\n".join(captured).strip()


def _recommendations_feed(conn: sqlite3.Connection, themes: Sequence[Theme]) -> str:
    """Concatenate the recommendations of the latest report per themed study.

    Parameters
    ----------
    conn : sqlite3.Connection
        Open project database connection.
    themes : Sequence of Theme
        Themes whose studies are checked for a latest report.

    Returns
    -------
    str
        The concatenated recommendation sections, or an empty string.
    """
    study_ids = sorted({theme.study_id for theme in themes if theme.study_id})
    report_store = ReportStore(conn)
    parts: list[str] = []
    for study_id in study_ids:
        report = report_store.latest_for_study(study_id)
        if report is None:
            continue
        recommendations = _extract_recommendations(report.markdown)
        if recommendations:
            parts.append(recommendations)
    return "\n\n".join(parts)


def _render_theme_summary(themes: Sequence[Theme]) -> str:
    """Render a compact one-line-per-theme summary for revision context.

    Parameters
    ----------
    themes : Sequence of Theme
        Panel-study themes to summarize.

    Returns
    -------
    str
        A bulleted summary, or a placeholder when no themes are present.
    """
    if not themes:
        return "No themes were available from the panel study."
    lines = [
        f"- {theme.label}: {theme.description} "
        f"({format_theme_reliability(theme.agreement)}, breadth {theme.support} persona(s))"
        for theme in themes
    ]
    return "\n".join(lines)


def _render_vetoes(vetoes: Sequence[object]) -> str:
    """Render prior gate veto reasons for revision context.

    Parameters
    ----------
    vetoes : Sequence of object
        Veto records from a prior gate verdict.

    Returns
    -------
    str
        A bulleted list of veto reasons, or a placeholder when none exist.
    """
    if not vetoes:
        return "No prior gate vetoes were recorded."
    lines: list[str] = []
    for veto in vetoes:
        if isinstance(veto, dict):
            lines.append(f"- {veto.get('dimension', '')}: {veto.get('reason', '')}")
        else:
            lines.append(f"- {veto}")
    return "\n".join(lines)


def _resolve_deliverable_personas(conn: sqlite3.Connection, kind: str, spec: str) -> list:
    """Resolve personas for a kind, requiring active ones only when needed.

    Parameters
    ----------
    conn : sqlite3.Connection
        Open project database connection.
    kind : str
        Deliverable kind, checked against :data:`_REQUIRED_CONTEXT`.
    spec : str
        Persona selection spec (``"active"`` or a comma-separated id list).

    Returns
    -------
    list of Persona
        Resolved personas; empty when the kind does not require personas and
        none are active.
    """
    store = PersonaStore(conn)
    if "personas" in _REQUIRED_CONTEXT.get(kind, ()):
        return _resolve_personas(store, spec)
    return store.list(status="active")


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


def _ingest_reddit(
    conn: sqlite3.Connection,
    query: str,
    limit: int,
    comments: int,
    *,
    subreddit: str | None = None,
) -> int:
    """Search Reddit (posts plus top comments), store results, return rows inserted."""
    credentials = reddit_credentials()
    if credentials is None:
        raise CliError(_missing_keys_message("reddit"))
    client_id, client_secret = credentials
    try:
        items = search_reddit_with_comments(
            query,
            client_id=client_id,
            client_secret=client_secret,
            subreddit=subreddit,
            limit=limit,
            comments=comments,
        )
    except requests.RequestException as error:
        raise CliError(f"Reddit request failed: {error}") from error
    store = EvidenceStore(conn)
    inserted = store.add(items)
    posts = sum(1 for item in items if item.source_type == "reddit")
    print(
        f"Reddit: {posts} post(s) and {len(items) - posts} comment(s); "
        f"{inserted} new. {store.count()} evidence item(s) in the project."
    )
    return inserted


def _cmd_ingest_reddit(args: argparse.Namespace) -> int:
    """Search Reddit for posts and their top comments."""
    if args.limit < 1 or args.comments < 0:
        raise CliError("--limit must be at least 1 and --comments at least 0")
    _, conn = _open(args.project)
    _ingest_reddit(conn, args.query, args.limit, args.comments, subreddit=args.subreddit)
    return 0


def _missing_keys_message(name: str) -> str:
    """Plain message naming the missing env vars for a source and how to get them."""
    source = next(item for item in SOURCE_KEYS if item.name == name)
    return (
        f"{source.label} needs {' and '.join(source.env_vars)} in a .env file in the agora "
        f"folder or the project folder. How to get it: {source.how_to}. "
        "Check with 'agora doctor'."
    )


def _ingest_youtube(conn: sqlite3.Connection, query: str, limit: int, comments: int) -> int:
    """Search YouTube (videos plus top comments), store results, return rows inserted."""
    api_key = youtube_api_key()
    if api_key is None:
        raise CliError(_missing_keys_message("youtube"))
    try:
        items = search_youtube_with_comments(query, api_key=api_key, limit=limit, comments=comments)
    except requests.RequestException as error:
        raise CliError(f"YouTube request failed: {error}") from error
    store = EvidenceStore(conn)
    inserted = store.add(items)
    videos = sum(1 for item in items if item.source_type == "youtube")
    print(
        f"YouTube: {videos} video(s) and {len(items) - videos} comment(s); "
        f"{inserted} new. {store.count()} evidence item(s) in the project."
    )
    return inserted


def _cmd_ingest_youtube(args: argparse.Namespace) -> int:
    """Ingest YouTube videos matching a query plus their top comments."""
    if args.limit < 1 or args.comments < 0:
        raise CliError("--limit must be at least 1 and --comments at least 0")
    _, conn = _open(args.project)
    _ingest_youtube(conn, args.query, args.limit, args.comments)
    return 0


def _cmd_ingest_instagram(args: argparse.Namespace) -> int:
    """Ingest the connected Instagram account's own posts, comments and insights."""
    if not args.mine:
        raise CliError(
            "Agora reads only your own Instagram account; run with --mine. "
            "It never reads hashtags or other users."
        )
    if args.limit < 1 or args.comments < 0:
        raise CliError("--limit must be at least 1 and --comments at least 0")
    credentials = instagram_credentials()
    if credentials is None:
        raise CliError(_missing_keys_message("instagram"))
    _, conn = _open(args.project)
    try:
        items = fetch_own_media(
            *credentials, limit=args.limit, comments=args.comments, insights=args.insights
        )
    except requests.RequestException as error:
        raise CliError(f"Instagram request failed: {error}") from error
    store = EvidenceStore(conn)
    inserted = store.add(items)
    posts = sum(1 for item in items if item.source_type == "instagram_post")
    print(
        f"Instagram (your account): {posts} post(s) and {len(items) - posts} comment(s)"
        f"{' with insights' if args.insights else ''}; {inserted} new. "
        f"{store.count()} evidence item(s) in the project."
    )
    return 0


def _cmd_ingest_github(args: argparse.Namespace) -> int:
    """Search GitHub for evidence and report inserted and total counts."""
    _, conn = _open(args.project)
    kind = "repositories" if args.kind == "repos" else args.kind
    try:
        items = search_github(args.query, kind=kind, limit=args.limit)
    except requests.RequestException as error:
        raise CliError(f"GitHub request failed: {error}") from error
    store = EvidenceStore(conn)
    inserted = store.add(items)
    total = store.count()
    print(f"Ingested {inserted} new evidence item(s) from {len(items)} hits; {total} total.")
    return 0


def _ingest_web(
    config: Config,
    conn: sqlite3.Connection,
    query: str,
    limit: int,
    *,
    brand: str | None = None,
) -> int:
    """Run the web search connector and store results, returning rows inserted.

    Results pass through :func:`apply_quality_policy` first: ``low`` sites are
    dropped and reference sites kept only as a last resort; every drop is
    printed so the user sees what was left out and why.

    Raises
    ------
    CliError
        If the API key or ``anthropic`` package is missing, or the search fails.
    """
    problem = web_search_requirements_error()
    if problem:
        raise CliError(problem)
    try:
        found = search_web(query, limit=limit, model=config.api_model_for("analyst"))
    except RuntimeError as error:
        raise CliError(f"{error}. Check your internet connection and API key.") from error
    items, dropped = apply_quality_policy(found, brand=brand)
    store = EvidenceStore(conn)
    inserted = store.add(items)
    print(
        f"Web search found {len(found)} cited source(s); kept {len(items)}, {inserted} new. "
        f"{store.count()} evidence item(s) in the project."
    )
    for item, reason in dropped:
        print(f"  dropped {domain_of(item.url) or item.url}: {reason}")
    last_resort = [item for item in items if item.meta.get("last_resort")]
    if last_resort:
        print(
            f"  kept {len(last_resort)} reference source(s) as a last resort "
            "(fewer than 3 other sources found)"
        )
    if items:
        print(f"  source quality: {format_tier_mix(tier_counts(items))}")
    return inserted


def _cmd_ingest_web(args: argparse.Namespace) -> int:
    """Search the web through the Anthropic web search tool and store evidence."""
    if args.limit < 1:
        raise CliError("--limit must be a positive integer")
    config, conn = _open(args.project)
    _ingest_web(config, conn, args.query, args.limit, brand=args.company)
    return 0


def _generate_brief_or_cli_error(llm, company: str, evidence, *, goal: str | None) -> Brief:
    """Call :func:`generate_brief`, converting a format failure to a CliError."""
    try:
        return generate_brief(llm, company, evidence, goal=goal)
    except BriefFormatError as error:
        raise CliError(str(error)) from error


def _run_brief_stage(args: argparse.Namespace) -> Brief:
    """Generate, persist, and print a market brief, returning the saved Brief.

    With ``--deep`` the brief is upgraded through the STORM-style multi-stage
    pipeline: a shallow seed brief (the latest one when it matches the
    requested company or no company is given, otherwise a freshly generated
    one) is expanded via perspective-guided research conversations
    and per-section drafting, and a stage summary is printed. When the
    evidence corpus is too small for deep mode, ``run_deep_brief`` raises
    :class:`~agora.pipeline.deep_brief.InsufficientEvidenceError`; that is
    caught, a notice is printed, and the shallow seed brief itself (freshly
    generated or the reused latest) is saved, printed, and returned instead.

    Returns
    -------
    Brief
        The brief that was saved (deep when deep mode succeeded, else shallow).
    """
    config, conn = _open(args.project)
    evidence_store = EvidenceStore(conn)
    llm = build_llm(config, conn)

    if getattr(args, "deep", False):
        # Reuse the latest brief as the seed only when it is for the requested
        # company (or no company was given). A different-company latest brief
        # must not be deepened in its place: that would silently research the
        # wrong company. Generate a fresh seed for the requested company.
        seed = BriefStore(conn).latest()
        if seed is not None and args.company and seed.company != args.company:
            seed = None
        if seed is None:
            if not args.company:
                raise CliError(
                    "no existing brief to deepen; pass --company to generate a seed brief"
                )
            query = args.evidence_query or args.company
            evidence = evidence_store.search(query, limit=args.evidence_limit)
            seed = _generate_brief_or_cli_error(llm, args.company, evidence, goal=args.goal)
        try:
            brief = run_deep_brief(
                llm,
                evidence_store,
                seed,
                n_perspectives=args.perspectives,
                max_turns=args.turns,
                dedupe=args.dedupe,
            )
        except InsufficientEvidenceError as error:
            print(
                f"evidence corpus too small for deep mode ({error.count} rows, minimum 5); "
                "using the shallow seed brief instead"
            )
            BriefStore(conn).save(seed)
            print(f"Brief {seed.id} for {seed.company}")
            if not getattr(args, "quiet", False):
                print()
                print(seed.markdown)
            return seed
        else:
            BriefStore(conn).save(brief)
            meta = brief.meta or {}
            sources = meta.get("citations")
            if sources is None:
                sources = meta.get("sources") or []
            print(f"Deep brief {brief.id} (seed {meta.get('seed_id', seed.id)})")
            print(
                f"Perspectives: {len(meta.get('perspectives') or [])}  "
                f"Conversations: {len(meta.get('conversations') or [])}  "
                f"Sections: {len(meta.get('sections') or [])}  "
                f"Sources: {len(sources)}"
            )
            if not getattr(args, "quiet", False):
                print()
                print(brief.markdown)
            return brief

    if not args.company:
        raise CliError("--company is required (it may be omitted only with --deep)")
    query = args.evidence_query or args.company
    evidence = evidence_store.search(query, limit=args.evidence_limit)
    brief = _generate_brief_or_cli_error(llm, args.company, evidence, goal=args.goal)
    BriefStore(conn).save(brief)
    print(f"Brief {brief.id} for {brief.company}")
    if not getattr(args, "quiet", False):
        print()
        print(brief.markdown)
    return brief


def _cmd_brief(args: argparse.Namespace) -> int:
    """Generate and persist a market brief; see :func:`_run_brief_stage`."""
    _run_brief_stage(args)
    return 0


def _resolve_brief(conn: sqlite3.Connection, brief_id: str | None) -> Brief:
    """Return the brief with ``brief_id``, or the latest brief when it is None.

    Parameters
    ----------
    conn : sqlite3.Connection
        Open project database connection.
    brief_id : str or None
        Explicit brief to load; ``None`` selects the most recent brief.

    Raises
    ------
    CliError
        If the requested brief does not exist, or no brief exists at all.
    """
    store = BriefStore(conn)
    if brief_id:
        brief = store.get(brief_id)
        if brief is None:
            raise CliError(f"brief not found: {brief_id}")
        return brief
    brief = store.latest()
    if brief is None:
        raise CliError("no brief found (run 'agora brief' first)")
    return brief


def _run_personas_stage(args: argparse.Namespace) -> list[Persona]:
    """Discover segments, synthesize and optionally calibrate personas.

    Returns
    -------
    list of Persona
        The personas saved by this call, in synthesis order, with their
        post-calibration statuses (``active``/``rejected``, or ``draft`` when
        ``--skip-calibration`` is set).
    """
    if args.n <= 0:
        raise CliError("-n must be a positive integer")
    config, conn = _open(args.project)
    brief = _resolve_brief(conn, getattr(args, "brief_id", None))

    llm = build_llm(config, conn)
    segment_store = SegmentStore(conn)
    segments = segment_store.list_by_brief(brief.id)
    if not segments:
        segments = discover_segments(llm, brief, n=args.segments)
        segment_store.save_many(segments)

    evidence = _scoped_evidence(
        EvidenceStore(conn),
        brief,
        MAX_PERSONA_RECENT_EVIDENCE,
        allow_recent_fill=getattr(args, "allow_recent_fill", True),
    )
    personas = synthesize_personas(
        llm, brief, segments, n=args.n, evidence=evidence, angle=getattr(args, "angle", None)
    )

    persona_store = PersonaStore(conn)
    segment_names = {segment.id: segment.name for segment in segments}
    if not args.skip_calibration:
        # Calibration is 8 serial LLM calls per persona and every persona is
        # independent, so run them concurrently. calibrate mutates and returns
        # its persona; parallel_map preserves input order.
        personas = parallel_map(lambda persona: calibrate(llm, persona), personas)
    replacing = getattr(args, "replace", False) and any(p.status == "active" for p in personas)
    previous = persona_store.list(status="active") if replacing else []
    for persona in personas:
        persona_store.save(persona)
        print(_persona_line(persona, segment_names))
    # --replace: the new set takes over the square only once one of them passed.
    for old in previous:
        old.status = "retired"
        persona_store.save(old)
    if previous:
        print(f"Retired {len(previous)} earlier persona(s).")
    return personas


# Below this many evidence rows, or with a single source type, personas rest
# on too little to be trusted; personas generate says so before it runs.
THIN_EVIDENCE_ROWS = 20


def _thin_evidence_warning(conn: sqlite3.Connection, project: str) -> str | None:
    """Return a one-paragraph warning when the evidence is thin, else ``None``.

    Names what is thin (row count, single source type) and suggests one command:
    the first keyed social source not yet used, then web search, then uploads.
    """
    store = EvidenceStore(conn)
    total = store.count()
    summary = evidence_summary(store.recent(total) if total else [])
    types = set(summary["by_type"])
    problems: list[str] = []
    if total < THIN_EVIDENCE_ROWS:
        problems.append(f"only {total} evidence item(s) (fewer than {THIN_EVIDENCE_ROWS})")
    if len(types) == 1:
        problems.append(f"all of one kind ({summary['built_from']})")
    if not problems:
        return None
    query = _latest_company(conn) or "<brand>"
    if reddit_credentials() is not None and "reddit" not in types:
        fix = f'agora ingest reddit -p {project} --query "{query}"'
    elif youtube_api_key() is not None and "youtube" not in types:
        fix = f'agora ingest youtube -p {project} --query "{query}"'
    elif web_search_requirements_error() is None and "web" not in types:
        fix = f'agora ingest web -p {project} --query "{query} reviews customers"'
    else:
        fix = f"agora ingest file -p {project} <client exports> (see docs/WHAT_TO_UPLOAD.md)"
    return (
        f"Warning: the evidence is thin: {'; '.join(problems)}. Personas built on this "
        f"may echo one narrow viewpoint. To widen it, try:\n  {fix}"
    )


def _cmd_personas_generate(args: argparse.Namespace) -> int:
    """Generate and persist personas; see :func:`_run_personas_stage`.

    Prints a thin-evidence warning first (see :func:`_thin_evidence_warning`);
    the run still goes ahead.
    """
    _, conn = _open(args.project)
    warning = _thin_evidence_warning(conn, args.project)
    if warning:
        print(warning)
    _run_personas_stage(args)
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
    sources = persona_evidence_summary(conn, persona, brand=_latest_company(conn))
    print(f"Built from: {sources['built_from']}")
    print(f"Source quality: {sources['tier_mix']}")
    consumer = render_consumer_sections(persona.profile)
    if consumer:
        print("\nConsumer profile:\n")
        print("\n\n".join(consumer))
    print("\nFull profile:")
    print(json.dumps(persona.profile, indent=2, ensure_ascii=False))
    if persona.provenance:
        print("\nProvenance: " + ", ".join(persona.provenance))
    if persona.calibration:
        print("\nCalibration:")
        print(json.dumps(persona.calibration, indent=2, ensure_ascii=False))
    return 0


def _wrap(text: str, indent: str = "    ", width: int = 88) -> str:
    """Wrap text for terminal output under an indent."""
    import textwrap

    return (
        textwrap.fill(text, width=width, initial_indent=indent, subsequent_indent=indent) or indent
    )


def _cmd_panel_table(args: argparse.Namespace) -> int:
    """Run a round-table discussion across personas and save it."""
    if not args.prompt.strip():
        raise CliError('give the panel something to discuss with --prompt "..."')
    config, conn = _open(args.project)
    personas = _resolve_personas(PersonaStore(conn), args.personas)
    llm = build_llm(config, conn)
    print(f"Round table with {len(personas)} persona(s), {args.rounds} round(s) ...")
    try:
        transcript = round_table(llm, personas, args.prompt, rounds=args.rounds)
    except ValueError as error:
        raise CliError(str(error)) from error
    panel = PanelStore(conn).create(
        "table", args.prompt, [p.id for p in personas], transcript, {"rounds": args.rounds}
    )
    print(f"Moderator: {args.prompt}")
    current_round = 0
    for turn in transcript:
        if args.rounds > 1 and turn["round"] != current_round:
            current_round = turn["round"]
            print(f"\n--- Round {current_round} ---")
        print(f"\n{turn['persona_name']}:")
        print(_wrap(turn["text"]))
    print(f"\nSaved as panel {panel.id}.")
    return 0


def _cmd_panel_wall(args: argparse.Namespace) -> int:
    """Collect one independent reaction per persona to a concept and save it."""
    if not args.concept.strip():
        raise CliError('give the panel a concept to react to with --concept "..."')
    config, conn = _open(args.project)
    personas = _resolve_personas(PersonaStore(conn), args.personas)
    llm = build_llm(config, conn)
    print(f"Showing the concept to {len(personas)} persona(s) ...")
    try:
        wall = reaction_wall(llm, personas, args.concept)
    except ValueError as error:
        raise CliError(str(error)) from error
    panel = PanelStore(conn).create("wall", args.concept, [p.id for p in personas], wall)
    for item in wall["reactions"]:
        print(f"\n{item['persona_name']}")
        if "error" in item:
            print(f"    (no usable answer: {item['error']})")
            continue
        print(_wrap(f"Reaction: {item['reaction']}"))
        print(_wrap(f"Objection: {item['objection']}"))
        print(f"    Would share: {'yes' if item['would_share'] else 'no'}")
    summary = wall["summary"]
    print()
    if summary["responded"]:
        print(
            f"Would share: {summary['would_share']} of {summary['responded']} "
            f"({summary['share_rate']:.0%})."
        )
    else:
        print("No persona gave a usable answer.")
    if summary["failed"]:
        print(f"{summary['failed']} persona(s) gave unreadable answers and are not counted.")
    print("This is a synthetic panel: treat it as a hypothesis, not a forecast.")
    print(f"Saved as panel {panel.id}.")
    return 0


def _read_variant_file(path: str) -> list[str]:
    """Read variants from a file: one variant per blank-line-separated block."""
    try:
        text = Path(path).expanduser().read_text(encoding="utf-8")
    except OSError as error:
        raise CliError(f"cannot read variants file {path}: {error}") from error
    blocks = re.split(r"\n\s*\n", text.replace("\r\n", "\n"))
    return [block.strip() for block in blocks if block.strip()]


def _parse_quota(text: str) -> dict[str, object]:
    """Parse ``name=share`` into a quota dict; a bare name gets share 1."""
    name, _, share = text.partition("=")
    name = name.strip()
    if not name:
        raise CliError(f"bad --segment value {text!r}; use NAME or NAME=SHARE")
    try:
        value = float(share) if share.strip() else 1.0
    except ValueError as error:
        raise CliError(f"bad share in --segment {text!r}") from error
    return {"name": name, "share": value}


def _cmd_experiment_sample(args: argparse.Namespace) -> int:
    """Build (or finish building) an audience sample of synthetic respondents."""
    from agora.pipeline.sample import build_sample, estimate_sample, plan_reuse

    config, conn = _open(args.project)
    store = SampleStore(conn)
    if args.sample_id:
        sample = store.get(args.sample_id)
        if sample is None:
            raise CliError(f"sample not found: {args.sample_id}")
    else:
        if args.size < MIN_RESPONDENTS:
            raise CliError(f"--size must be at least {MIN_RESPONDENTS}")
        sample = store.create(
            args.label or f"Sample of {args.size}",
            args.size,
            segments=[_parse_quota(q) for q in (args.segments or [])],
            calibration=args.calibration,
            angle=args.angle,
            meta={"reuse": args.reuse},
        )
    brief = _resolve_brief(conn, None)
    plan = plan_reuse(conn, sample, brief=brief)
    estimate = estimate_sample(
        sample.size,
        sample.calibration,
        config,
        need_segments=not SegmentStore(conn).list_by_brief(brief.id),
        reused=plan["reused"],
    )
    usd = "unknown" if estimate["usd"] is None else f"${estimate['usd']:.2f}"
    reuse_note = f" Reusing {plan['reused']} existing people." if plan["reused"] else ""
    print(
        f"Building sample {sample.id}: {sample.size} respondents, calibration "
        f"{sample.calibration}.{reuse_note} About {estimate['calls']} model calls, roughly "
        f"{usd} at list prices as of {estimate['as_of']}."
    )
    llm = build_llm(config, conn)
    evidence = _scoped_evidence(
        EvidenceStore(conn), brief, MAX_PERSONA_RECENT_EVIDENCE, allow_recent_fill=True
    )
    try:
        sample = build_sample(llm, conn, sample, brief=brief, evidence=evidence, progress=print)
    except (ValueError, LLMError) as error:
        raise CliError(str(error)) from error
    return 0 if sample.status == "ready" else 1


def _cmd_experiment_run(args: argparse.Namespace) -> int:
    """Run a draft experiment: every respondent judges every variant in isolation."""
    from agora.pipeline.experiment import estimate_run, respondent_ids, run_experiment
    from agora.store.experiments import ExperimentStore

    config, conn = _open(args.project)
    experiment = ExperimentStore(conn).get(args.experiment_id)
    if experiment is None:
        raise CliError(f"experiment not found: {args.experiment_id}")
    llm = build_llm(config, conn)
    try:
        count = len(respondent_ids(conn, experiment))
    except ValueError as error:
        raise CliError(str(error)) from error
    from agora.llm.base import supports_vision

    estimate = estimate_run(experiment, count, config, vision=supports_vision(llm))
    usd = "unknown" if estimate["usd"] is None else f"${estimate['usd']:.2f}"
    print(
        f"Running experiment {experiment.id}: {count} respondents, {estimate['calls']} "
        f"sessions, roughly {usd} at list prices as of {estimate['as_of']}."
    )
    try:
        experiment = run_experiment(
            llm, conn, experiment, project_dir=config.project_dir, config=config, progress=print
        )
    except (ValueError, LLMError) as error:
        raise CliError(str(error)) from error
    if experiment.status == "complete":
        from agora.pipeline.experiment_report import finalize

        finalize(conn, experiment, config=config)
        decision = experiment.result.get("decision") or {}
        print(f"Analysis saved. {decision.get('reason', '')}".strip())
    return 0 if experiment.status == "complete" else 1


def _cmd_abtest(args: argparse.Namespace) -> int:
    """Test 2 to 5 message variants against the persona panel (Vera)."""
    config, conn = _open(args.project)
    variants = list(args.variants or [])
    if args.file:
        variants.extend(_read_variant_file(args.file))
    concept_store = ConceptStore(conn)
    for concept_id in args.concepts or []:
        concept = concept_store.get(concept_id)
        if concept is None:
            raise CliError(
                f"concept not found: {concept_id} (run 'agora concepts list' to see ids)"
            )
        variants.append(concept_variant_text(concept))
    if not MIN_VARIANTS <= len(variants) <= MAX_VARIANTS:
        raise CliError(
            f"give between {MIN_VARIANTS} and {MAX_VARIANTS} variants, for example: "
            'agora abtest -p PROJECT --variant "First idea" --variant "Second idea" '
            f"(you gave {len(variants)})"
        )
    personas = _resolve_personas(PersonaStore(conn), args.personas)
    llm = build_llm(config, conn)
    print(f"Asking {len(personas)} persona(s) to rate {len(variants)} variants ...")
    try:
        result = ab_test(llm, personas, variants, label=args.label)
    except ValueError as error:
        raise CliError(str(error)) from error
    markdown = render_ab_report(result)
    test = ABTestStore(conn).create(result, markdown)
    out_dir = Path(config.project_dir) / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"abtest_{test.id}.md"
    out_path.write_text(markdown, encoding="utf-8")

    print()
    for row in result["results"]:
        rank = f"#{row['rank']}" if row["rank"] is not None else "unranked"
        mean = "n/a" if row["mean"] is None else f"{row['mean']:.2f}"
        print(f"{rank:<9} Variant {row['letter']}  average {mean} of 5")
        print(_wrap(_short_variant(row["text"]), indent="          "))
        if row["alienates"]:
            print(f"          Turns off: {', '.join(row['alienates'])}")
    readiness = result["readiness"]
    print()
    print(f"Decision-readiness: {readiness['label']}. {readiness['cap_reason']}")
    print(
        "This ranks the variants against each other for a synthetic panel; "
        "it does not predict real-world results."
    )
    print(f"Full report (objections per variant): {out_path}")
    print(f"Saved as test {test.id}.")
    return 0


def _short_variant(text: str, limit: int = 80) -> str:
    """One-line preview of a variant for terminal output."""
    flat = " ".join(text.split())
    return flat if len(flat) <= limit else flat[: limit - 3].rstrip() + "..."


DEFAULT_LANGUAGE_EVIDENCE = 40


def _latest_segments(conn: sqlite3.Connection) -> list:
    """Segments of the newest brief that has any (persona generation makes them)."""
    segment_store = SegmentStore(conn)
    for brief in sorted(BriefStore(conn).list(), key=lambda b: b.created_at, reverse=True):
        segments = segment_store.list_by_brief(brief.id)
        if segments:
            return segments
    return []


def _cmd_language_build(args: argparse.Namespace) -> int:
    """Mine verbatim consumer phrases from evidence into the language bank."""
    config, conn = _open(args.project)
    store = EvidenceStore(conn)
    evidence = store.recent(limit=args.limit)
    if args.source:
        evidence = [row for row in evidence if row.source_type == args.source]
    if not evidence:
        raise CliError(
            "no evidence to mine. Add reviews or posts with 'agora ingest file' or "
            "'agora ingest web' first."
        )
    segments = _latest_segments(conn)
    llm = build_llm(config, conn)
    print(f"Reading {len(evidence)} evidence item(s) for consumer phrases ...")
    phrases, failed = extract_language(llm, evidence, segments)
    added = LanguageStore(conn).add_many(phrases)
    print(
        f"Kept {len(phrases)} verbatim phrase(s) ({added} new). "
        f"Language bank now holds {LanguageStore(conn).count()}."
    )
    if failed:
        print(f"{failed} batch(es) returned unreadable answers and were skipped.")
    if not segments:
        print(
            "No segments yet, so phrases are not tagged to a segment. Run "
            "'agora personas generate' first to get segment tags."
        )
    print("See them with 'agora language list'.")
    return 0


def _cmd_language_list(args: argparse.Namespace) -> int:
    """Print the language bank, optionally filtered by sentiment or segment."""
    _, conn = _open(args.project)
    phrases = LanguageStore(conn).list(
        sentiment=args.sentiment, segment=args.segment, limit=args.limit
    )
    if not phrases:
        print(
            "The language bank is empty (or nothing matches). Build it with 'agora language build'."
        )
        return 0
    for phrase in phrases:
        segment = phrase["segment_name"] or "no segment"
        print(f"{phrase['id']}  [{phrase['sentiment']}, {segment}]")
        print(f'    "{phrase["text"]}"  (from {phrase["evidence_id"]})')
    print(f"\n{len(phrases)} phrase(s).")
    return 0


def _print_concept(concept: dict, phrases_by_id: dict[str, dict]) -> None:
    """Print one concept readably."""
    print(f"{concept['id']}  [{concept['format']}]")
    print(_wrap(f"Hook: {concept['hook']}"))
    print(_wrap(f"Caption: {concept['caption']}"))
    if concept.get("visual"):
        print(_wrap(f"Visual: {concept['visual']}"))
    for phrase_id in concept.get("phrase_ids", []):
        phrase = phrases_by_id.get(phrase_id)
        if phrase:
            print(_wrap(f'Uses consumer phrase: "{phrase["text"]}"'))


def _cmd_concepts_generate(args: argparse.Namespace) -> int:
    """Draft Instagram concepts for one persona from the latest brief (Nora)."""
    if not 1 <= args.n <= MAX_CONCEPTS:
        raise CliError(f"-n must be between 1 and {MAX_CONCEPTS}")
    config, conn = _open(args.project)
    persona = PersonaStore(conn).get(args.persona)
    if persona is None:
        raise CliError(
            f"persona not found: {args.persona} (run 'agora personas list' to see persona ids)"
        )
    brief = _resolve_brief(conn, None)
    bank = LanguageStore(conn).list()
    offered = pick_phrases(bank, persona)
    llm = build_llm(config, conn)
    print(f"Writing {args.n} concept(s) for {persona.name} ...")
    concepts = generate_concepts(llm, persona, brief, offered, n=args.n)
    if not concepts:
        raise CliError("the writer returned no usable concepts; try again")
    saved = ConceptStore(conn).save_many(persona.id, brief.id, concepts)
    remember_hints(config.project_dir, saved, concepts)
    phrases_by_id = {p["id"]: p for p in offered}
    for concept in saved:
        print()
        _print_concept(concept, phrases_by_id)
    print()
    if not bank:
        print(
            "Tip: build a language bank first ('agora language build') so concepts can "
            "reuse real consumer phrases."
        )
    ids = " ".join(f"--concept {c['id']}" for c in saved[:3])
    print(f"Test them with: agora abtest -p {args.project} {ids}")
    return 0


def _cmd_concepts_list(args: argparse.Namespace) -> int:
    """List saved concepts, optionally for one persona."""
    _, conn = _open(args.project)
    concepts = ConceptStore(conn).list(args.persona)
    if not concepts:
        print("No concepts yet. Create some with 'agora concepts generate --persona ID'.")
        return 0
    phrases_by_id = {p["id"]: p for p in LanguageStore(conn).list()}
    for concept in concepts:
        _print_concept(concept, phrases_by_id)
        print()
    print(f"{len(concepts)} concept(s).")
    return 0


_RESUME_PREVIEW_TURNS = 4
_BASED_ON_SHOWN = 5


def _cmd_chat(args: argparse.Namespace) -> int:
    """Chat with a persona, resuming the last saved conversation unless --fresh.

    Every exchange is saved to the ``chats`` table as it happens, so closing the
    terminal never loses a conversation.
    """
    config, conn = _open(args.project)
    persona = PersonaStore(conn).get(args.persona_id)
    if persona is None:
        raise CliError(
            f"persona not found: {args.persona_id} (run 'agora personas list' to see persona ids)"
        )
    chats = ChatStore(conn)
    chat_id = None if args.fresh else chats.latest_chat_id(persona.id)
    turns: list[dict] = []
    if chat_id is not None:
        turns = chats.turns(chat_id)
        print(f"Resuming your last conversation with {persona.name} ({len(turns)} messages).")
        print("(Start over with --fresh.)")
        for turn in turns[-_RESUME_PREVIEW_TURNS:]:
            speaker = persona.name if turn["role"] == "persona" else "You"
            print(f"  {speaker}: {turn['text']}")
    else:
        chat_id = chats.new_chat_id()
        print(f"Starting a new conversation with {persona.name}.")
    print("Type a message and press Enter. Type 'exit' or 'quit' to end.")
    llm = build_llm(config, conn)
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
        reply, turns, basis = chat_reply(llm, persona, turns, message)
        evidence_ids = reply_evidence_ids(conn, basis)
        chats.append(chat_id, persona.id, "moderator", message)
        chats.append(chat_id, persona.id, "persona", reply, evidence_ids)
        print(f"{persona.name}: {reply}")
        if evidence_ids:
            shown = ", ".join(evidence_ids[:_BASED_ON_SHOWN])
            extra = len(evidence_ids) - _BASED_ON_SHOWN
            print(f"  (based on evidence: {shown}{f' +{extra} more' if extra > 0 else ''})")
    return 0


def _run_study_stage(args: argparse.Namespace) -> Study:
    """Create a study, interview the enrolled personas, and print turn counts.

    Returns
    -------
    Study
        The study that was created and run.
    """
    config, conn = _open(args.project)
    questions = _read_questions(args.questions)
    if not questions:
        raise CliError(f"no questions found in {args.questions}")
    personas = _resolve_personas(PersonaStore(conn), args.personas)

    llm = build_llm(config, conn)
    rq_path = getattr(args, "research_questions", None)
    if rq_path:
        research_questions = _read_questions(rq_path)
        if not research_questions:
            raise CliError(f"no research questions found in {rq_path}")
    else:
        research_questions = derive_research_questions(llm, args.goal, questions)

    study = Study(
        id=new_id("stu"),
        kind=args.kind,
        goal=args.goal,
        guide=questions,
        persona_ids=[persona.id for persona in personas],
        research_questions=research_questions,
    )
    StudyStore(conn).create(study)

    transcripts = run_study(llm, conn, study, personas, max_probes=args.max_probes)

    names = {persona.id: persona.name for persona in personas}
    print(f"Study {study.id}: {len(transcripts)} transcript(s)")
    print(f"  Research questions: {len(research_questions)}")
    for transcript in transcripts:
        name = names.get(transcript.persona_id, transcript.persona_id)
        print(f"  {transcript.id}  {name}  {len(transcript.turns)} turn(s)")
    return study


def _cmd_study_run(args: argparse.Namespace) -> int:
    """Create and run a study; see :func:`_run_study_stage`."""
    _run_study_stage(args)
    return 0


def _cmd_study_report(args: argparse.Namespace) -> int:
    """Code transcripts, map research questions, write the report, and save it."""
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

    mapping_complete = False
    if study.research_questions:
        mapping_complete = map_themes_to_questions(llm, study.research_questions, themes)

    saturation = saturation_curve(themes, [transcript.id for transcript in transcripts])
    report = write_report(
        llm,
        study,
        personas,
        themes,
        saturation,
        segment_names=_segment_names(conn),
        runs=args.runs,
        transcripts=transcripts,
        mapping_complete=mapping_complete,
    )

    # Persist the re-coded themes, mapping status, and report in one transaction.
    # The report is fully built above, so every LLM and cache write has already
    # committed; nothing inside this block calls the model. A re-run therefore
    # never leaves new coverage beside a stale report or a half-written theme set:
    # `with conn` commits on success and rolls back on any error.
    with conn:
        ThemeStore(conn).replace_for_study(study.id, themes, commit=False)
        if study.research_questions:
            StudyStore(conn).set_meta(
                study.id,
                {
                    **study.meta,
                    "question_mapping": "complete" if mapping_complete else "unavailable",
                },
                commit=False,
            )
        ReportStore(conn).save(report, commit=False)

    reports_dir = Path(config.project_dir) / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    out_path = reports_dir / f"{study.id}.md"
    out_path.write_text(report.markdown, encoding="utf-8")

    print(f"Report written to {out_path}")
    print(f"Themes: {len(themes)}")
    return 0


def _cmd_study_followup(args: argparse.Namespace) -> int:
    """Run a follow-up study on a prior study's unanswered research questions."""
    config, conn = _open(args.project)
    prior = StudyStore(conn).get(args.study_id)
    if prior is None:
        raise CliError(f"study not found: {args.study_id}")
    if not prior.research_questions:
        raise CliError(f"study {prior.id} has no research questions to follow up")

    mapping_status = (prior.meta or {}).get("question_mapping", "unavailable")
    if mapping_status != "complete":
        raise CliError(
            f"question mapping unavailable for {prior.id}; "
            "re-run `agora study report` before following up"
        )

    themes = ThemeStore(conn).list_by_study(prior.id)
    answered: set[int] = set()
    for theme in themes:
        for index in theme.research_question_ids:
            if 0 <= index < len(prior.research_questions):
                answered.add(index)
    unanswered: list[str] = []
    parent_indices: list[int] = []
    for index, question in enumerate(prior.research_questions):
        if index not in answered:
            unanswered.append(question)
            parent_indices.append(index)
    if not unanswered:
        raise CliError(
            f"nothing to follow up: every research question in {prior.id} "
            "already drew at least one synthetic finding"
        )

    personas = _resolve_personas(PersonaStore(conn), args.personas)
    llm = build_llm(config, conn)

    # Research questions are analytical objectives, not participant prompts. Derive
    # an open-ended, non-leading interview guide from them, and fail closed rather
    # than asking raw analytical questions verbatim when derivation does not cover
    # every unanswered question.
    guide_entries, fully_derived = derive_followup_guide(llm, prior.goal, unanswered)
    if not fully_derived:
        raise CliError(
            f"could not derive a non-leading follow-up guide for {prior.id}; re-run "
            "before interviewing (raw analytical research questions are not valid "
            "participant prompts)"
        )
    guide = [question for question, _ in guide_entries]
    guide_question_map = [rq_index for _, rq_index in guide_entries]

    followup = Study(
        id=new_id("stu"),
        kind=args.kind,
        goal=prior.goal,
        guide=guide,
        persona_ids=[persona.id for persona in personas],
        research_questions=list(unanswered),
        meta={
            "followup_of": prior.id,
            "parent_research_question_indices": parent_indices,
            "guide_question_map": guide_question_map,
            "guide_design_status": "derived",
        },
    )
    StudyStore(conn).create(followup)

    transcripts = run_study(llm, conn, followup, personas, max_probes=args.max_probes)

    names = {persona.id: persona.name for persona in personas}
    print(
        f"Follow-up study {followup.id}: carried forward {len(unanswered)} unanswered "
        f"question(s) from {prior.id}"
    )
    print(f"  {len(transcripts)} transcript(s)")
    for transcript in transcripts:
        name = names.get(transcript.persona_id, transcript.persona_id)
        print(f"  {transcript.id}  {name}  {len(transcript.turns)} turn(s)")
    return 0


_DOCTOR_ROLES = ("respondent", "moderator", "analyst", "writer")


def _anthropic_installed() -> bool:
    """Return True if the ``anthropic`` package can be imported."""
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return False
    return True


def _print_source_keys() -> None:
    """Print found / missing for each optional social source; never a key value."""
    print("Social sources (optional):")
    for source, missing in source_key_status():
        names = " + ".join(source.env_vars)
        if not missing:
            print(f"  {source.label:<9} found ({names}; not shown)")
        else:
            print(f"  {source.label:<9} missing {', '.join(missing)}")
            print(f"            how to get it: {source.how_to}")
    print("  Bluesky, Mastodon and Hacker News need no keys.")


def _print_source_checks() -> None:
    """Run the opt-in live source checks and print ok / failed / skipped."""
    print("")
    print("Live source checks (one tiny request each; no Anthropic credits):")
    for result in check_sources():
        detail = f": {result.detail}" if result.detail else ""
        print(f"  {result.source:<9} {result.status}{detail}")


def _cmd_doctor(args: argparse.Namespace) -> int:
    """Print a plain-language health check of the LLM setup; never prints a key.

    Works whether or not the project exists yet, and makes no LLM call.
    """
    import shutil

    project = Path(args.project).expanduser()
    key_in_shell = bool(os.environ.get("ANTHROPIC_API_KEY"))
    config = Config.load(project)
    key_found = bool(os.environ.get("ANTHROPIC_API_KEY"))
    env_files = [path for path in env_file_candidates(project) if path.is_file()]
    installed = _anthropic_installed()
    backend = backend_name()

    print("Agora doctor")
    print("")
    if project.exists():
        print(f"Project folder:     {project} (found)")
    else:
        print(f"Project folder:     {project} (not created yet; 'agora init' or")
        print("                    'agora foundation' will create it)")
    if key_found:
        where = "terminal environment" if key_in_shell else "a .env file"
        print(f"Anthropic API key:  found (from {where}; not shown)")
    else:
        print("Anthropic API key:  not found")
    if env_files:
        print("Settings files:     " + ", ".join(str(path) for path in env_files))
    print(f"anthropic package:  {'installed' if installed else 'not installed'}")
    print("")
    if backend == "anthropic-api":
        print("LLM backend:        Anthropic API (uses your API credits)")
        print("")
        print("Model per role:")
        for role in _DOCTOR_ROLES:
            print(f"  {role:<11} {config.api_model_for(role)}")
    else:
        claude_path = shutil.which(config.claude_bin)
        print("LLM backend:        Claude Code CLI (uses your Claude subscription)")
        print(
            f"Claude CLI:         {claude_path or 'NOT FOUND on PATH'}"
            + ("" if claude_path else " (install Claude Code, or add an API key)")
        )
        print("")
        print("Model per role:")
        for role in _DOCTOR_ROLES:
            print(f"  {role:<11} {config.model_for(role)}")
    print("")
    _print_source_keys()
    if getattr(args, "check_sources", False):
        _print_source_checks()
    print("")
    if backend == "claude-cli" and key_found and not installed:
        print("Next step: the key is set but the anthropic package is missing. Run:")
        print('  pip install "agora[api]"')
    elif backend == "claude-cli" and not key_found:
        print("To use API credits instead: put ANTHROPIC_API_KEY=sk-ant-... in a file")
        print("named .env in the agora folder or the project folder.")
    else:
        print("All set.")
    return 0


def _cmd_sources_tiers(args: argparse.Namespace) -> int:
    """Print the editable domain lists behind each source quality tier."""
    print(render_tiers())
    return 0


def _latest_company(conn: sqlite3.Connection) -> str | None:
    """Company of the newest brief, so the brand's own site grades as official."""
    latest = BriefStore(conn).latest()
    return latest.company if latest is not None else None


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
    summary = evidence_summary(EvidenceStore(conn).recent(evidence), brand=_latest_company(conn))
    print(f"Project:     {config.project_dir}")
    print(f"Evidence:    {evidence}")
    if evidence:
        print(f"  sources:   {summary['built_from']}")
        print(f"  quality:   {summary['tier_mix']}")
    print(f"Briefs:      {briefs}")
    print(f"Personas:    {len(personas)}" + (f" ({status_summary})" if status_summary else ""))
    print(f"Studies:     {studies}")
    print(f"Transcripts: {int(transcripts)}")
    print(f"Themes:      {int(themes)}")
    print(f"Reports:     {int(reports)}")
    return 0


def _run_deliverable_stage(args: argparse.Namespace) -> tuple[Deliverable, Path]:
    """Generate a deliverable, optionally gate it, and persist it to disk.

    Personas, themes, and evidence are resolved only when the deliverable kind
    requires them. When a latest report exists for a themed study, its
    recommendations are fed forward. The gate verdict is rendered into a header
    at the top of the exported markdown; a BLOCK verdict exports under a
    ``.BLOCKED.md`` name unless ``--force`` is passed.

    Returns
    -------
    tuple of (Deliverable, Path)
        The saved deliverable and the path it was exported to.
    """
    kind = args.kind.replace("-", "_")
    config, conn = _open(args.project)
    brief = _resolve_brief(conn, getattr(args, "brief_id", None))
    required_context = getattr(args, "required_context", None)

    themes: list[Theme] = []
    if required_context is not None:
        # Desk-research mode (agora foundation): use whatever themes and
        # active personas exist, but require neither.
        themes = _collect_themes(conn, args.study_ids)
        personas = PersonaStore(conn).list(status="active")
    else:
        if "themes" in _REQUIRED_CONTEXT.get(kind, ()):
            themes = _collect_themes(conn, args.study_ids)
        personas = _resolve_deliverable_personas(conn, kind, args.personas)
    evidence = _collect_evidence(
        conn,
        kind,
        args.evidence_query,
        args.evidence_limit,
        brief=brief,
        allow_recent_fill=getattr(args, "allow_recent_fill", True),
    )

    recommendations_feed = _recommendations_feed(conn, themes)
    panel_stats = _panel_stats(personas)

    llm = build_llm(config, conn)
    try:
        deliverable = generate_deliverable(
            llm,
            kind,
            brief,
            personas,
            themes,
            evidence,
            product_name=args.product,
            recommendations_feed=recommendations_feed,
            panel_stats=panel_stats,
            required_context=required_context,
        )
    except MissingContextError as error:
        raise CliError(f"missing context: {', '.join(error.missing)}") from error

    verdict: dict | None = None
    if not args.no_gate:
        verdict = run_gate(llm, deliverable, themes, personas, brief=brief, evidence=evidence)
        deliverable.gate = verdict

    DeliverableStore(conn).save(deliverable)
    out_path = _export_deliverable(config, deliverable, kind, force=args.force)

    print(f"Deliverable {deliverable.id} ({kind}) written to {out_path}")
    if verdict is not None:
        _print_gate_summary(verdict)
    return deliverable, out_path


def _cmd_deliverable_generate(args: argparse.Namespace) -> int:
    """Generate and persist a deliverable; see :func:`_run_deliverable_stage`."""
    _run_deliverable_stage(args)
    return 0


def _cmd_deliverable_revise(args: argparse.Namespace) -> int:
    """Revise a prior deliverable against a panel study and prior gate vetoes.

    Loads the prior deliverable, the named panel study's themes, and the prior
    gate vetoes, then regenerates the same kind with a fenced revision payload.
    The result is saved as a new deliverable recording ``revision_of`` in its
    meta, then gated and exported like ``generate``.
    """
    config, conn = _open(args.project)
    prior = DeliverableStore(conn).get(args.deliverable_id)
    if prior is None:
        raise CliError(f"deliverable not found: {args.deliverable_id}")

    brief = BriefStore(conn).latest()
    if brief is None:
        raise CliError("no brief found (run 'agora brief' first)")

    kind = prior.kind
    themes = ThemeStore(conn).list_by_study(args.study)
    personas = _resolve_deliverable_personas(conn, kind, "active")
    evidence = _collect_evidence(conn, kind, None, DEFAULT_DELIVERABLE_EVIDENCE, brief=brief)

    prior_vetoes = (prior.gate or {}).get("vetoes", [])
    revision = {
        "prior_markdown": prior.markdown,
        "panel_themes": _render_theme_summary(themes),
        "gate_vetoes": _render_vetoes(prior_vetoes),
    }
    recommendations_feed = _recommendations_feed(conn, themes)
    panel_stats = _panel_stats(personas)

    llm = build_llm(config, conn)
    try:
        deliverable = generate_deliverable(
            llm,
            kind,
            brief,
            personas,
            themes,
            evidence,
            product_name=args.product,
            revision=revision,
            recommendations_feed=recommendations_feed,
            panel_stats=panel_stats,
        )
    except MissingContextError as error:
        raise CliError(f"missing context: {', '.join(error.missing)}") from error

    deliverable.meta["revision_of"] = prior.id

    verdict: dict | None = None
    if not args.no_gate:
        verdict = run_gate(llm, deliverable, themes, personas, brief=brief, evidence=evidence)
        deliverable.gate = verdict

    DeliverableStore(conn).save(deliverable)
    out_path = _export_deliverable(config, deliverable, kind, force=args.force)

    print(f"Deliverable {deliverable.id} ({kind}) revised from {prior.id}; written to {out_path}")
    if verdict is not None:
        _print_gate_summary(verdict)
    return 0


def _cmd_deliverable_list(args: argparse.Namespace) -> int:
    """List every saved deliverable with kind, creation time, readiness, and verdict."""
    _, conn = _open(args.project)
    deliverables = DeliverableStore(conn).list()
    if not deliverables:
        print("No deliverables found.")
        return 0
    for deliverable in deliverables:
        gate = deliverable.gate or {}
        line = f"{deliverable.id}  {deliverable.kind}  {deliverable.created_at}"
        readiness = gate.get("decision_readiness")
        if readiness:
            line += f"  readiness={readiness}"
        verdict = gate.get("verdict")
        if verdict:
            line += f"  quality={verdict}"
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


def _cmd_run(args: argparse.Namespace) -> int:
    """Run the full pipeline end to end: brief, personas, study, report, memo.

    Reuses the stage helpers behind the individual commands so behavior stays
    identical to running each step by hand, and threads each stage's return
    value (the brief, the synthesized personas, the study, the memo) into the
    next stage. Nothing is re-read via ``latest()``, so concurrent runs or
    pre-existing rows in the project can never leak into this run's panel,
    grounding, or output paths.
    """
    project = args.project

    print("[1/5] Generating brief ...")
    brief = _run_brief_stage(
        argparse.Namespace(
            project=project,
            company=args.company,
            goal=None,
            evidence_query=None,
            evidence_limit=MAX_BRIEF_EVIDENCE,
            deep=args.deep,
            perspectives=3,
            turns=3,
            dedupe=False,
        )
    )

    print("[2/5] Synthesizing personas ...")
    synthesized = _run_personas_stage(
        argparse.Namespace(
            project=project,
            n=args.n,
            segments=4,
            skip_calibration=args.skip_calibration,
            brief_id=brief.id,
            allow_recent_fill=False,
        )
    )
    # Enroll only the personas this run synthesized. Pre-existing personas
    # belong to earlier briefs; interviewing them would contaminate the study
    # panel (and silently ignore -n). Calibration promotes draft ->
    # active/rejected; with --skip-calibration personas stay draft, so drafts
    # are enrollable only on that path. Rejected personas never enroll.
    allowed = {"active", "draft"} if args.skip_calibration else {"active"}
    panel = [persona for persona in synthesized if persona.status in allowed]
    if not panel:
        raise CliError(
            "all synthesized personas were rejected during calibration; "
            "nothing to enroll (try a richer company description or a larger -n)"
        )
    persona_spec = ",".join(persona.id for persona in panel)

    print("[3/5] Running study ...")
    study = _run_study_stage(
        argparse.Namespace(
            project=project,
            goal=f"{args.company} market research",
            questions=args.questions,
            personas=persona_spec,
            max_probes=args.max_probes,
            kind="interview",
            research_questions=getattr(args, "research_questions", None),
        )
    )

    print("[4/5] Writing report ...")
    rc = _cmd_study_report(argparse.Namespace(project=project, study_id=study.id, runs=args.runs))
    if rc:
        return rc
    config = Config.load(project)
    report_path = Path(config.project_dir) / "reports" / f"{study.id}.md"

    print("[5/5] Generating executive memo ...")
    _, deliverable_path = _run_deliverable_stage(
        argparse.Namespace(
            project=project,
            kind="exec_memo",
            study_ids=[study.id],
            product=None,
            no_gate=False,
            personas=persona_spec,
            evidence_query=None,
            evidence_limit=DEFAULT_DELIVERABLE_EVIDENCE,
            force=False,
            brief_id=brief.id,
            allow_recent_fill=False,
        )
    )

    print(f"Report:      {report_path}")
    print(f"Deliverable: {deliverable_path}")
    return 0


FOUNDATION_FRAMEWORKS: tuple[tuple[str, str], ...] = (
    ("swot", "SWOT analysis"),
    ("pestle", "PESTLE analysis"),
    ("brand_audit", "Brand audit"),
    ("competitive_landscape", "Competitive landscape"),
    ("porter", "Five forces"),
    ("perceptual_map", "Perceptual map"),
    ("ansoff", "Ansoff growth matrix"),
    ("bcg", "BCG matrix"),
)
FOUNDATION_FILENAME = "Campaign_Foundation.md"
_SOURCE_ID_RE = re.compile(r"\(id: ([A-Za-z0-9_]+)\)")
_FENCE_LINE_RE = re.compile(r"^\s*(```|~~~)")
_HEADING_RE = re.compile(r"^(#{1,6})(\s)")


def _demote_headings(markdown: str, levels: int) -> str:
    """Push every markdown heading down ``levels`` levels (capped at h6).

    Lines inside fenced code blocks (for example mermaid charts) are left alone.
    """
    out: list[str] = []
    in_fence = False
    for line in markdown.splitlines():
        if _FENCE_LINE_RE.match(line):
            in_fence = not in_fence
        elif not in_fence:
            match = _HEADING_RE.match(line)
            if match:
                depth = min(6, len(match.group(1)) + levels)
                line = "#" * depth + line[len(match.group(1)) :]
        out.append(line)
    return "\n".join(out)


def _anchor(title: str) -> str:
    """GitHub-style anchor slug for a heading."""
    slug = re.sub(r"[^a-z0-9 -]", "", title.lower()).strip()
    return re.sub(r"\s+", "-", slug)


def _render_foundation(
    company: str,
    goal: str,
    brief: Brief,
    parts: Sequence[tuple[str, Deliverable | None, str]],
    *,
    lookup: Callable[[str], Evidence | None] | None = None,
) -> str:
    """Stitch the brief and framework deliverables into one document.

    The document ends with one combined ``## Sources`` list of every evidence
    row cited anywhere in it (inline ``[E:<id>]`` tags and the brief's numbered
    sources, which name their ids), resolved through ``lookup``.

    Parameters
    ----------
    company, goal : str
        Shown in the document header.
    brief : Brief
        The (deep or shallow) brief; becomes section 1.
    parts : sequence of (title, Deliverable or None, note)
        One entry per framework; ``None`` marks a framework that failed, with
        ``note`` saying why.

    Returns
    -------
    str
        The full Campaign Foundation markdown with a table of contents.
    """
    sections: list[tuple[str, str]] = [("Market brief", brief.markdown)]
    for title, deliverable, note in parts:
        if deliverable is None:
            sections.append((title, f"_Not generated: {note}_"))
            continue
        body = deliverable.markdown
        gate = deliverable.gate or {}
        if gate:
            body = (
                f"> Quality gate: {gate.get('verdict', 'n/a')} {gate.get('composite', '')}. "
                f"Full scorecard in `{note}`.\n\n{body}"
            )
        sections.append((title, body))

    numbered = [(f"{index}. {title}", body) for index, (title, body) in enumerate(sections, 1)]
    lines = [
        f"# Campaign Foundation: {company}",
        "",
        f"**Goal:** {goal}",
        "",
        f"Generated {brief.created_at[:10]} by Agora from brief `{brief.id}`. Every "
        "`[E:<id>]` tag points to a stored evidence item; `agora` can show any of them.",
        "",
        "## Contents",
        "",
    ]
    lines += [f"- [{heading}](#{_anchor(heading)})" for heading, _ in numbered]
    for heading, body in numbered:
        lines += ["", f"## {heading}", "", _demote_headings(body.strip(), 2)]
    lines += [
        "",
        "## Next steps",
        "",
        "- Upload primary data (surveys, interviews, decks) with `agora ingest file`.",
        "- Build the consumer panel with `agora personas generate`.",
    ]
    if lookup is not None:
        text = "\n".join(lines)
        ids = dict.fromkeys([*cited_evidence_ids(text), *_SOURCE_ID_RE.findall(text)])
        cited = [(None, item) for item in map(lookup, ids) if item is not None]
        lines += ["", render_sources(cited, brand=company)]
    return "\n".join(lines) + "\n"


# Smaller than a standalone ingest so foundation stays quick; run the ingest
# commands directly for more.
_FOUNDATION_SOCIAL_POSTS = 10
_FOUNDATION_SOCIAL_COMMENTS = 10


def _foundation_social(conn: sqlite3.Connection, query: str) -> None:
    """Run Reddit and YouTube ingest when their keys are set; never fail foundation.

    Each source either runs (and reports its counts), is skipped with the
    missing key named, or fails with its error printed; foundation continues
    in every case.
    """
    ran: list[str] = []
    skipped: list[str] = []
    runners = (
        ("Reddit", reddit_credentials() is not None, _ingest_reddit),
        ("YouTube", youtube_api_key() is not None, _ingest_youtube),
    )
    for label, configured, runner in runners:
        if not configured:
            skipped.append(label)
            continue
        print(f"  {label} ...")
        try:
            runner(conn, query, _FOUNDATION_SOCIAL_POSTS, _FOUNDATION_SOCIAL_COMMENTS)
            ran.append(label)
        except CliError as error:
            print(f"  {label} failed, continuing: {error}")
    print(
        "  Social sources: ran "
        + (", ".join(ran) or "none")
        + "; skipped for missing keys "
        + (", ".join(skipped) or "none")
        + ("" if not skipped else " (see 'agora doctor')")
    )


def foundation_queries(
    company: str, kind: str = "company", maker: str | None = None, market: str | None = None
) -> list[str]:
    """The research angles the foundation searches, one web search each.

    A product ("Big Mac", "Diet Coke") gets product angles: reviews, rivals,
    price and features, how it is marketed, who buys it and what goes wrong.
    """
    where = f" in {market}" if market else ""
    if kind == "product":
        by = f" {maker}" if maker else ""
        return [
            q + where
            for q in [
                f"{company} reviews what people love and hate",
                f"{company} vs competitors alternatives comparison",
                f"{company} price features ingredients specifications",
                f"{company}{by} marketing campaign advertising launch",
                f"{company} who buys it target audience sales",
                f"{company} problems complaints recalls controversy",
            ]
        ]
    return [
        q + where
        for q in [
            f"{company} annual report results strategy market share",
            f"{company} customer reviews complaints what customers love",
            f"{company} competitors comparison market position",
            f"{company} marketing campaigns advertising social media influencers",
            f"{company} consumer trends demographics who buys",
            f"{company} news controversy brand perception",
            f"{company} recent collaborations partnerships limited edition drops",
            # So PESTLE and five forces have real material for every line.
            f"{company} regulation government policy tariffs lawsuits",
            f"{company} sustainability environment technology investment",
            f"{company} suppliers costs new entrants substitutes industry",
            moments_query(company, market),
        ]
    ]


def _cmd_foundation(args: argparse.Namespace) -> int:
    """Desk research in one command: web search, brief, four frameworks, one doc.

    Steps: create the project if needed; run ``ingest web`` when an API key is
    present; build a deep brief (falling back to shallow below 5 evidence rows);
    draft SWOT, PESTLE, brand audit, and competitive landscape from the brief and
    evidence alone; and stitch them into ``deliverables/Campaign_Foundation.md``.
    A framework that fails is noted in the document and the run continues.
    """
    project = Path(args.project).expanduser()
    if not project.exists():
        _cmd_init(argparse.Namespace(project=str(project)))
    config, conn = _open(str(project))

    print("[1/4] Web research ...")
    if getattr(args, "skip_search", False) and EvidenceStore(conn).count():
        print(f"  Using the {EvidenceStore(conn).count()} sources already gathered.")
    elif web_search_requirements_error() is None:
        # One search finds a handful of pages, mostly about the latest earnings.
        # Several angled searches give a rounded base: finances, customers,
        # competitors, marketing, culture and the market itself.
        if args.query:
            queries = [args.query]
        else:
            subject = brand_portfolio(args.company)
            kind = subject.get("kind") or "company"
            if kind == "product":
                print(
                    f"  {args.company} is a product"
                    + (f" by {subject['maker']}" if subject.get("maker") else "")
                    + "; researching it as a product."
                )
            focus = getattr(args, "focus", None)
            queries = foundation_queries(
                f"{args.company} {focus}" if focus else args.company,
                kind,
                subject.get("maker"),
                getattr(args, "market", None),
            )
        for query in queries:
            print(f"  searching: {query}")
            try:
                _ingest_web(config, conn, query, args.limit, brand=args.company)
            except CliError as error:
                print(f"  Web search failed for this angle, continuing: {error}")
    else:
        print(
            "  Skipping web search: no ANTHROPIC_API_KEY found (see 'agora doctor'). "
            "Using evidence already in the project."
        )
    _foundation_social(conn, args.query or args.company)
    evidence_count = EvidenceStore(conn).count()
    if evidence_count == 0:
        raise CliError(
            "the project has no evidence to research from. Add files with "
            "'agora ingest file -p PROJECT your-file.pdf' (or add an API key so web "
            "search can run), then run 'agora foundation' again."
        )
    print(f"  {evidence_count} evidence item(s) available.")

    print("[2/4] Writing the market brief (this can take a few minutes) ...")
    brief = _run_brief_stage(
        argparse.Namespace(
            project=str(project),
            company=args.company,
            goal=args.goal,
            evidence_query=None,
            evidence_limit=MAX_BRIEF_EVIDENCE,
            deep=True,
            perspectives=3,
            turns=3,
            dedupe=True,
            quiet=True,
        )
    )

    print("[3/4] Drafting frameworks ...")
    parts: list[tuple[str, Deliverable | None, str]] = []
    for kind, title in FOUNDATION_FRAMEWORKS:
        print(f"  {title} ...")
        try:
            deliverable, path = _run_deliverable_stage(
                argparse.Namespace(
                    project=str(project),
                    kind=kind,
                    study_ids=None,
                    product=args.company,
                    no_gate=args.no_gate,
                    personas="active",
                    evidence_query=None,
                    evidence_limit=DEFAULT_DELIVERABLE_EVIDENCE,
                    force=False,
                    brief_id=brief.id,
                    required_context=("brief", "evidence"),
                )
            )
        except (CliError, LLMError) as error:
            print(f"  {title} could not be generated: {error}")
            parts.append((title, None, str(error)))
            continue
        parts.append((title, deliverable, path.name))

    print("[4/4] Assembling the Campaign Foundation ...")
    out_dir = Path(config.project_dir) / "deliverables"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / FOUNDATION_FILENAME
    out_path.write_text(
        _render_foundation(args.company, args.goal, brief, parts, lookup=EvidenceStore(conn).get),
        encoding="utf-8",
    )
    made = sum(1 for _, deliverable, _ in parts if deliverable is not None)
    print(f"  {made} of {len(parts)} frameworks generated. Document: {out_path}")
    if args.personas > 0:
        print(f"[5/5] Building {args.personas} customer personas from the evidence ...")
        try:
            saved = _run_personas_stage(
                argparse.Namespace(
                    project=str(project),
                    n=args.personas,
                    segments=min(3, args.personas),
                    skip_calibration=False,
                    angle=_persona_angle(args),
                )
            )
            active = sum(1 for persona in saved if persona.status == "active")
            print(f"  {active} of {len(saved)} personas passed calibration.")
        except (CliError, LLMError) as error:
            print(f"  Personas could not be built: {error}")
    print("Writing the presentation storyline ...")
    try:
        _storyline(
            config,
            conn,
            args.company,
            getattr(args, "market", None),
            getattr(args, "horizon", None),
            getattr(args, "focus", None),
        )
    except Exception as error:  # noqa: BLE001 - the foundation stands without it
        print(f"  The storyline could not be written: {error}")
    print()
    print(
        "Foundation written. Upload primary data with `agora ingest file` "
        "or continue with `agora personas generate`."
    )
    return 0


def _persona_angle(args: argparse.Namespace) -> str | None:
    """Who the personas should be: the market, the category, the coming dates."""
    market = getattr(args, "market", None)
    focus = getattr(args, "focus", None)
    parts = []
    if market:
        parts.append(f"customers in {market}: live, shop and earn there")
    if focus:
        parts.append(f"people who buy {focus}")
    if getattr(args, "horizon", None) == "immediate":
        parts.append(
            "what they are planning around the coming dates "
            f"({moments_line(market)}): gifts, gatherings, budgets, time off"
        )
    return "; ".join(parts) or None


def _storyline(
    config: Config,
    conn: sqlite3.Connection,
    company: str,
    market: str | None = None,
    horizon: str | None = None,
    focus: str | None = None,
) -> Deliverable:
    """Plan the deck, search for the facts it needs, write and check the slides."""
    search = None
    if web_search_requirements_error() is None:

        def search(question: str, domains: list[str] | None) -> list[Evidence]:
            found = search_web(
                question,
                limit=6,
                model=config.api_model_for("analyst"),
                allowed_domains=domains,
                question=True,
            )
            kept, _ = apply_quality_policy(found, brand=company)
            return kept

    else:
        print("  No API key for web search: writing from the evidence already stored.")
    return build_storyline(
        build_llm(config, conn), conn, company, search, market=market, horizon=horizon, focus=focus
    )


def _cmd_map_research(args: argparse.Namespace) -> int:
    """Look for real evidence behind the positioning map, then redraw it."""
    config, conn = _open(args.project)
    brief = BriefStore(conn).latest()
    latest = DeliverableStore(conn).latest("perceptual_map")
    if brief is None or latest is None:
        raise CliError("no positioning map yet: run 'agora foundation' first")
    company = brief.company.split(":")[0].strip()
    where = f" in {args.market}" if args.market else ""
    charts = (latest.meta or {}).get("chart_data") or {}
    points = (charts.get("perceptual_map") or {}).get("points") or []
    brands = [str(p.get("label")) for p in points if p.get("label")]
    queries = [
        f"{company} category consumer survey brand perception results {date.today().year}{where}",
        *[f"{brand} prices brand image who buys it compared to rivals{where}" for brand in brands],
    ]
    for query in queries:
        print(f"  searching: {query}")
        try:
            _ingest_web(config, conn, query, 6, brand=company)
        except CliError as error:
            print(f"  Web search failed, continuing: {error}")
    print("Redrawing the map ...")
    _run_deliverable_stage(
        argparse.Namespace(
            project=args.project,
            kind="perceptual_map",
            study_ids=None,
            product=company,
            no_gate=True,
            personas="active",
            # Rows that name these brands, so the map is drawn from what was just found.
            evidence_query=f"{' '.join(brands)} survey price prices",
            evidence_limit=50,
            force=True,
            brief_id=brief.id,
            required_context=("brief", "evidence"),
        )
    )
    print("Map redrawn.")
    return 0


def _cmd_storyline(args: argparse.Namespace) -> int:
    """Write (or rewrite) the client presentation as an argued storyline."""
    config, conn = _open(args.project)
    company = args.company
    if not company:
        brief = BriefStore(conn).latest()
        if brief is None:
            raise CliError("no brief yet: run 'agora foundation' first")
        company = brief.company.split(":")[0].strip()
    deliverable = _storyline(config, conn, company, args.market, args.horizon, args.focus)
    print(f"Storyline {deliverable.id}: {len(deliverable.meta['slides'])} slides.")
    return 0


def _cmd_social_pulse(args: argparse.Namespace) -> int:
    """Fetch, aggregate, and digest social mentions for a query.

    Credentials for Reddit (``REDDIT_CLIENT_ID``/``REDDIT_CLIENT_SECRET``),
    YouTube (``YOUTUBE_API_KEY``), and Bluesky's authenticated fallback
    (``BLUESKY_HANDLE``/``BLUESKY_APP_PASSWORD``) are read from the process
    environment. Reddit and YouTube join the run automatically when their
    keys are set; naming either in ``--sources`` without its keys prints a
    skip notice naming the missing variables and the run continues with the
    other sources. ``--no-digest`` skips building an LLM entirely, so the run
    makes zero LLM calls.
    """
    config, conn = _open(args.project)
    evidence_store = EvidenceStore(conn)

    sources = [part.strip() for part in args.sources.split(",") if part.strip()]
    credentials = reddit_credentials()
    reddit_client_id, reddit_client_secret = credentials or (None, None)
    youtube_key = youtube_api_key()
    bluesky_handle = os.environ.get("BLUESKY_HANDLE")
    bluesky_app_password = os.environ.get("BLUESKY_APP_PASSWORD")

    for name, configured in (("reddit", credentials is not None), ("youtube", bool(youtube_key))):
        if name in sources and not configured:
            sources.remove(name)
            missing = " and ".join(
                missing_vars(next(item for item in SOURCE_KEYS if item.name == name))
            )
            print(f"Skipping {name}: {missing} not set (see 'agora doctor').")
    if not sources:
        raise CliError(
            "no sources left to search; add hackernews, bluesky or mastodon to --sources"
        )
    auto = [
        name
        for name, configured in (("reddit", credentials), ("youtube", youtube_key))
        if configured and name not in sources
    ]
    if auto:
        print(f"Adding {', '.join(auto)} automatically (keys found).")

    llm = None if args.no_digest else build_llm(config, conn)

    pulse = run_social_pulse(
        llm,
        evidence_store,
        args.query,
        days=args.days,
        compare=args.compare,
        subreddit=args.subreddit,
        mastodon_hashtag=args.mastodon_hashtag,
        mastodon_instance=args.mastodon_instance,
        sources=sources,
        per_source_limit=args.limit,
        reddit_client_id=reddit_client_id,
        reddit_client_secret=reddit_client_secret,
        youtube_api_key=youtube_key,
        bluesky_handle=bluesky_handle,
        bluesky_app_password=bluesky_app_password,
        skip_digest=args.no_digest,
    )
    SocialPulseStore(conn).save(pulse)

    out_dir = Path(config.project_dir) / "social_pulse"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{pulse.id}.md"
    out_path.write_text(pulse.markdown, encoding="utf-8")

    total = pulse.stats.get("total_mentions_deduped", "n/a")
    directional = bool(pulse.stats.get("directional", False))
    flag = "DIRECTIONAL" if directional else "standard"
    print(f"Social pulse {pulse.id} for '{pulse.query}': {total} deduped mention(s) ({flag})")
    print(f"Written to {out_path}")
    return 0


def _cmd_social_list(args: argparse.Namespace) -> int:
    """List every saved social pulse with its id, query, window, and mention total."""
    _, conn = _open(args.project)
    pulses = SocialPulseStore(conn).list()
    if not pulses:
        print("No social pulses found.")
        return 0
    for pulse in pulses:
        total = pulse.stats.get("total_mentions_deduped", "n/a")
        print(f"{pulse.id}  {pulse.query}  {pulse.window_days}d  {total}")
    return 0


def _cmd_validate(args: argparse.Namespace) -> int:
    """Validate the active persona panel against a real numeric sample.

    Elicits scaled answers from every active persona, averages internal draws
    per persona (so the effective sample size is the DISTINCT persona count),
    compares that distribution against the real CSV, and prints a power-aware
    verdict alongside the sample sizes, effect size, and p-values. A small-n
    non-rejection is reported as "insufficient power", never as validation.
    """
    if args.scale_min >= args.scale_max:
        raise CliError("--scale-min must be strictly less than --scale-max")
    if args.draws <= 0:
        raise CliError("--draws must be a positive integer")

    config, conn = _open(args.project)
    llm = build_llm(config, conn)
    try:
        validation = run_validation(
            llm,
            conn,
            args.question,
            args.scale_min,
            args.scale_max,
            args.real_csv,
            draws=args.draws,
            project_id=str(config.project_dir),
        )
    except (ValueError, FileNotFoundError) as error:
        raise CliError(str(error)) from error

    meta = validation.meta or {}
    means = meta.get("means", {})
    stability = meta.get("response_stability", {})
    print(f"Validation {validation.id} for: {validation.question}")
    print(f"  Verdict: {str(meta.get('verdict', 'unknown')).upper()}")
    print(
        f"  Simulated personas (n): {validation.n_simulated}    "
        f"Real responses (n): {validation.n_real}"
    )
    print(
        f"  Means: simulated={means.get('simulated', float('nan')):.2f}  "
        f"real={means.get('real', float('nan')):.2f}"
    )
    print(f"  Effect size (Cohen's d): {meta.get('effect_size', 0.0):.2f}")
    print(f"  t-test:  t={validation.t_stat:.3f}  p={validation.t_pvalue:.3f}")
    print(f"  KS test: D={validation.ks_stat:.3f}  p={validation.ks_pvalue:.3f}")
    print(
        "  Response stability (mean within-persona std): "
        f"{stability.get('mean_within_persona_std', 0.0):.3f}"
    )
    print(f"  Interpretation: {meta.get('interpretation', '')}")
    return 0


def _cmd_ui(args: argparse.Namespace) -> int:
    """Serve the local web dashboard over the project.

    The FastAPI app and uvicorn server are imported lazily so the ``ui`` extra
    is only required when this command is actually run.
    """
    project = Path(args.project).expanduser()
    if not project.exists():
        raise CliError(f"project not found: {project} (run 'agora init' first)")
    try:
        import uvicorn

        from agora.server import create_app
    except ImportError as error:
        raise CliError(
            'the web UI needs extra packages; install them with pip install "agora[ui]"'
        ) from error

    app = create_app(
        project, auto_prime=not args.no_prime, workspace=args.workspace, remember_active=True
    )
    print(f"Serving Agora UI at http://{args.host}:{args.port} (project: {project})")
    if not args.no_prime:
        print("Priming a calibrated persona pool in the background ...")
    uvicorn.run(app, host=args.host, port=args.port)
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

    parser = argparse.ArgumentParser(prog="juno", description="Juno: an AI marketing team for brand research.")
    parser.set_defaults(func=_require_subcommand(parser))
    commands = parser.add_subparsers(dest="command")

    # doctor
    doctor_parser = commands.add_parser(
        "doctor", parents=[common], help="check which AI backend and models will be used"
    )
    doctor_parser.add_argument(
        "--check-sources",
        action="store_true",
        help="make one tiny live request per configured social source and report "
        "ok / failed (uses the network; costs no Anthropic credits)",
    )
    doctor_parser.set_defaults(func=_cmd_doctor)

    # sources
    sources_parser = commands.add_parser("sources", help="source quality settings")
    sources_parser.set_defaults(func=_require_subcommand(sources_parser))
    sources_sub = sources_parser.add_subparsers(dest="sources_command")
    sources_tiers = sources_sub.add_parser(
        "tiers", help="print the domain list for each source quality tier"
    )
    sources_tiers.set_defaults(func=_cmd_sources_tiers)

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

    ingest_reddit = ingest_sub.add_parser("reddit", parents=[common], help="ingest a Reddit search")
    ingest_reddit.add_argument("--query", required=True, help="search query")
    ingest_reddit.add_argument("--subreddit", default=None, help="restrict to a subreddit")
    ingest_reddit.add_argument(
        "--limit", type=int, default=30, help="max posts (default: %(default)s)"
    )
    ingest_reddit.add_argument(
        "--comments",
        type=int,
        default=10,
        help="top-level comments per post (default: %(default)s)",
    )
    ingest_reddit.set_defaults(func=_cmd_ingest_reddit)

    ingest_youtube = ingest_sub.add_parser(
        "youtube", parents=[common], help="ingest YouTube videos and their top comments"
    )
    ingest_youtube.add_argument("--query", required=True, help="search query")
    ingest_youtube.add_argument(
        "--limit", type=int, default=10, help="max videos (default: %(default)s)"
    )
    ingest_youtube.add_argument(
        "--comments", type=int, default=20, help="top comments per video (default: %(default)s)"
    )
    ingest_youtube.set_defaults(func=_cmd_ingest_youtube)

    ingest_instagram = ingest_sub.add_parser(
        "instagram",
        parents=[common],
        help="ingest your own Instagram Professional account (posts, comments, insights)",
    )
    ingest_instagram.add_argument(
        "--mine",
        action="store_true",
        help="read the account connected in .env (the only mode: never hashtags or other users)",
    )
    ingest_instagram.add_argument(
        "--limit", type=int, default=25, help="latest posts to read (default: %(default)s)"
    )
    ingest_instagram.add_argument(
        "--comments", type=int, default=20, help="comments per post (default: %(default)s)"
    )
    ingest_instagram.add_argument(
        "--insights", action="store_true", help="add reach, saves and shares per post"
    )
    ingest_instagram.set_defaults(func=_cmd_ingest_instagram)

    ingest_github = ingest_sub.add_parser("github", parents=[common], help="ingest a GitHub search")
    ingest_github.add_argument("--query", required=True, help="search query")
    ingest_github.add_argument(
        "--kind",
        choices=["issues", "repos"],
        default="issues",
        help="search kind (default: %(default)s)",
    )
    ingest_github.add_argument(
        "--limit", type=int, default=30, help="max hits (default: %(default)s)"
    )
    ingest_github.set_defaults(func=_cmd_ingest_github)

    ingest_web = ingest_sub.add_parser(
        "web", parents=[common], help="ingest web search results (needs ANTHROPIC_API_KEY)"
    )
    ingest_web.add_argument("--query", required=True, help="search query")
    ingest_web.add_argument(
        "--company", default=None, help="brand name, so its own site is graded official"
    )
    ingest_web.add_argument(
        "--limit", type=int, default=10, help="max sources (default: %(default)s)"
    )
    ingest_web.set_defaults(func=_cmd_ingest_web)

    # brief
    brief_parser = commands.add_parser("brief", parents=[common], help="generate a market brief")
    brief_parser.add_argument(
        "--company",
        default=None,
        help="company name or description (optional with --deep when a brief already exists)",
    )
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
    brief_parser.add_argument(
        "--deep", action="store_true", help="run the multi-stage deep-brief pipeline"
    )
    brief_parser.add_argument(
        "--perspectives",
        type=int,
        default=3,
        help="research perspectives for a deep brief (default: %(default)s)",
    )
    brief_parser.add_argument(
        "--turns",
        type=int,
        default=3,
        help="conversation turns per perspective for a deep brief (default: %(default)s)",
    )
    brief_parser.add_argument(
        "--dedupe",
        action="store_true",
        help="run a whole-document dedupe pass on a deep brief",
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
    personas_generate.add_argument(
        "--angle", default=None, help="a focus to build the personas around"
    )
    personas_generate.add_argument(
        "--replace",
        action="store_true",
        help="retire the current active personas once a new one passes calibration",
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
    chat_parser = commands.add_parser(
        "chat", parents=[common], help="chat with a persona (resumes the last conversation)"
    )
    chat_parser.add_argument(
        "--fresh", action="store_true", help="start a new conversation instead of resuming"
    )
    chat_parser.add_argument("persona_id", help="persona id")
    chat_parser.set_defaults(func=_cmd_chat)

    # panel
    panel_parser = commands.add_parser("panel", help="put several personas in a room together")
    panel_parser.set_defaults(func=_require_subcommand(panel_parser))
    panel_sub = panel_parser.add_subparsers(dest="panel_command")

    panel_table = panel_sub.add_parser(
        "table", parents=[common], help="round-table discussion: personas answer in turn"
    )
    panel_table.add_argument("--prompt", required=True, help="the question to discuss")
    panel_table.add_argument(
        "--rounds",
        type=int,
        default=1,
        choices=range(1, MAX_ROUNDS + 1),
        metavar=f"1-{MAX_ROUNDS}",
        help="passes around the table (default: %(default)s)",
    )
    panel_table.add_argument(
        "--personas", default="active", help="'active' or comma-separated persona ids"
    )
    panel_table.set_defaults(func=_cmd_panel_table)

    panel_wall = panel_sub.add_parser(
        "wall", parents=[common], help="reaction wall: each persona reacts to one concept"
    )
    panel_wall.add_argument("--concept", required=True, help="the caption or concept to test")
    panel_wall.add_argument(
        "--personas", default="active", help="'active' or comma-separated persona ids"
    )
    panel_wall.set_defaults(func=_cmd_panel_wall)

    # language bank (Nora)
    language_parser = commands.add_parser(
        "language", help="language bank: verbatim consumer phrases"
    )
    language_parser.set_defaults(func=_require_subcommand(language_parser))
    language_sub = language_parser.add_subparsers(dest="language_command")
    language_build = language_sub.add_parser(
        "build", parents=[common], help="mine verbatim phrases from evidence"
    )
    language_build.add_argument(
        "--limit",
        type=int,
        default=DEFAULT_LANGUAGE_EVIDENCE,
        help="most recent evidence items to read (default: %(default)s)",
    )
    language_build.add_argument(
        "--source", default=None, help="only this evidence source (e.g. web, upload, reddit)"
    )
    language_build.set_defaults(func=_cmd_language_build)
    language_list = language_sub.add_parser("list", parents=[common], help="show the language bank")
    language_list.add_argument("--sentiment", choices=[*SENTIMENTS, "unlabelled"], default=None)
    language_list.add_argument("--segment", default=None, help="segment name or id")
    language_list.add_argument("--limit", type=int, default=None, help="max phrases to show")
    language_list.set_defaults(func=_cmd_language_list)

    # concepts (Nora)
    concepts_parser = commands.add_parser("concepts", help="Instagram campaign concepts")
    concepts_parser.set_defaults(func=_require_subcommand(concepts_parser))
    concepts_sub = concepts_parser.add_subparsers(dest="concepts_command")
    concepts_generate = concepts_sub.add_parser(
        "generate", parents=[common], help="draft concepts aimed at one persona"
    )
    concepts_generate.add_argument("--persona", required=True, help="target persona id")
    concepts_generate.add_argument(
        "-n", type=int, default=5, help="number of concepts (default: %(default)s)"
    )
    concepts_generate.set_defaults(func=_cmd_concepts_generate)
    concepts_list = concepts_sub.add_parser("list", parents=[common], help="list saved concepts")
    concepts_list.add_argument("--persona", default=None, help="only this persona's concepts")
    concepts_list.set_defaults(func=_cmd_concepts_list)

    # abtest (Vera)
    abtest_parser = commands.add_parser(
        "abtest", parents=[common], help="rank 2 to 5 message variants with the persona panel"
    )
    abtest_parser.add_argument(
        "--variant",
        action="append",
        dest="variants",
        default=None,
        help="a variant to test (repeat for each, 2 to 5 in total)",
    )
    abtest_parser.add_argument(
        "--file", default=None, help="file with one variant per blank-line-separated block"
    )
    abtest_parser.add_argument(
        "--concept",
        action="append",
        dest="concepts",
        default=None,
        help="a saved concept id to test (hook plus caption); repeatable",
    )
    abtest_parser.add_argument("--label", default="A/B test", help="a name for this test")
    abtest_parser.add_argument(
        "--personas", default="active", help="'active' or comma-separated persona ids"
    )
    abtest_parser.set_defaults(func=_cmd_abtest)

    # experiment
    experiment_parser = commands.add_parser("experiment", help="Vera's experiments")
    experiment_parser.set_defaults(func=_require_subcommand(experiment_parser))
    experiment_sub = experiment_parser.add_subparsers(dest="experiment_command")
    experiment_sample = experiment_sub.add_parser(
        "sample", parents=[common], help="build an audience sample of synthetic respondents"
    )
    experiment_sample.add_argument(
        "--sample-id", default=None, help="finish building a sample row created by the app"
    )
    experiment_sample.add_argument("--label", default=None, help="a name for the sample")
    experiment_sample.add_argument(
        "--size",
        type=int,
        default=MIN_RESPONDENTS,
        help=f"respondents to build (default and minimum: {MIN_RESPONDENTS})",
    )
    experiment_sample.add_argument(
        "--calibration",
        choices=CALIBRATION_MODES,
        default="none",
        help="gate to run on each respondent (default: none)",
    )
    experiment_sample.add_argument(
        "--segment",
        action="append",
        dest="segments",
        default=None,
        help="segment quota as NAME or NAME=SHARE (repeatable; default: even split)",
    )
    experiment_sample.add_argument(
        "--angle", default=None, help="a focus to build the respondents around"
    )
    experiment_sample.add_argument(
        "--reuse",
        choices=("none", "prefer", "only"),
        default="none",
        help="fill from compatible people already in the project: none (default), "
        "prefer (generate only the shortfall) or only (generate nobody)",
    )
    experiment_sample.set_defaults(func=_cmd_experiment_sample)
    experiment_run = experiment_sub.add_parser(
        "run", parents=[common], help="run a draft experiment (uses AI credits)"
    )
    experiment_run.add_argument("--experiment-id", required=True, help="the experiment to run")
    experiment_run.set_defaults(func=_cmd_experiment_run)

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
    study_run.add_argument(
        "--research-questions",
        dest="research_questions",
        default=None,
        help="research questions file, one per line (default: derive from goal and guide)",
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
    study_followup = study_sub.add_parser(
        "followup",
        parents=[common],
        help="follow up a study's unanswered research questions with a new study",
    )
    study_followup.add_argument("study_id", help="prior study id")
    study_followup.add_argument(
        "--personas",
        default="active",
        help="'active' or a comma-separated list of persona ids (default: active)",
    )
    study_followup.add_argument(
        "--max-probes",
        type=int,
        default=2,
        dest="max_probes",
        help="max follow-up probes per question (default: %(default)s)",
    )
    study_followup.add_argument(
        "--kind",
        choices=["interview", "focus_group", "survey"],
        default="interview",
        help="study kind (default: %(default)s)",
    )
    study_followup.set_defaults(func=_cmd_study_followup)

    # status
    status_parser = commands.add_parser("status", parents=[common], help="show project counts")
    status_parser.set_defaults(func=_cmd_status)

    # deliverable
    storyline_parser = commands.add_parser(
        "storyline",
        help="write the client presentation as an argued storyline (plans, searches, writes)",
    )
    storyline_parser.add_argument("-p", "--project", default=DEFAULT_PROJECT)
    storyline_parser.add_argument("--company", default=None, help="defaults to the brief's")
    storyline_parser.add_argument("--market", default=None, help="the market the plan is for")
    storyline_parser.add_argument(
        "--horizon",
        choices=("immediate", "overarching"),
        default=None,
        help="an immediate 90-day plan tied to coming dates, or an overarching one",
    )
    storyline_parser.add_argument(
        "--focus", default=None, help="one product category to market instead of the whole company"
    )
    storyline_parser.set_defaults(func=_cmd_storyline)

    map_parser = commands.add_parser(
        "map-research", help="find evidence behind the positioning map, then redraw it"
    )
    map_parser.add_argument("-p", "--project", default=DEFAULT_PROJECT)
    map_parser.add_argument("--market", default=None, help="the market to look in")
    map_parser.set_defaults(func=_cmd_map_research)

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
    deliverable_generate.add_argument(
        "--evidence-query", default=None, help="evidence search query for grounding"
    )
    deliverable_generate.add_argument(
        "--evidence-limit",
        type=int,
        default=DEFAULT_DELIVERABLE_EVIDENCE,
        help="max evidence items to ground the deliverable (default: %(default)s)",
    )
    deliverable_generate.add_argument(
        "--force",
        action="store_true",
        help="export a BLOCK verdict under the normal filename",
    )
    deliverable_generate.set_defaults(func=_cmd_deliverable_generate)

    deliverable_revise = deliverable_sub.add_parser(
        "revise", parents=[common], help="revise a prior deliverable against a panel study"
    )
    deliverable_revise.add_argument("deliverable_id", help="prior deliverable id")
    deliverable_revise.add_argument(
        "--study", required=True, help="panel study id to source revision themes from"
    )
    deliverable_revise.add_argument("--product", default=None, help="product name")
    deliverable_revise.add_argument(
        "--no-gate", action="store_true", dest="no_gate", help="skip the quality gate"
    )
    deliverable_revise.add_argument(
        "--force",
        action="store_true",
        help="export a BLOCK verdict under the normal filename",
    )
    deliverable_revise.set_defaults(func=_cmd_deliverable_revise)

    deliverable_list = deliverable_sub.add_parser(
        "list", parents=[common], help="list saved deliverables"
    )
    deliverable_list.set_defaults(func=_cmd_deliverable_list)

    deliverable_show = deliverable_sub.add_parser(
        "show", parents=[common], help="show one deliverable in detail"
    )
    deliverable_show.add_argument("deliverable_id", help="deliverable id")
    deliverable_show.set_defaults(func=_cmd_deliverable_show)

    # social
    social_parser = commands.add_parser("social", help="social listening and pulse reports")
    social_parser.set_defaults(func=_require_subcommand(social_parser))
    social_sub = social_parser.add_subparsers(dest="social_command")

    social_pulse = social_sub.add_parser(
        "pulse", parents=[common], help="fetch and digest social mentions for a query"
    )
    social_pulse.add_argument("--query", required=True, help="search query")
    social_pulse.add_argument(
        "--days", type=int, default=30, help="window size in days (default: %(default)s)"
    )
    social_pulse.add_argument(
        "--compare", default=None, help="a second query to compute share of voice against"
    )
    social_pulse.add_argument("--subreddit", default=None, help="restrict Reddit to a subreddit")
    social_pulse.add_argument(
        "--mastodon-hashtag",
        dest="mastodon_hashtag",
        default=None,
        help="Mastodon hashtag to track (zero-auth path)",
    )
    social_pulse.add_argument(
        "--mastodon-instance",
        dest="mastodon_instance",
        default="mastodon.social",
        help="Mastodon instance host (default: %(default)s)",
    )
    social_pulse.add_argument(
        "--sources",
        default=",".join(DEFAULT_SOURCES),
        help="comma-separated source list (default: %(default)s, plus reddit and youtube "
        "when their keys are set; a named source without its keys is skipped)",
    )
    social_pulse.add_argument(
        "--limit", type=int, default=100, help="max mentions per source (default: %(default)s)"
    )
    social_pulse.add_argument(
        "--no-digest",
        action="store_true",
        dest="no_digest",
        help="skip the LLM sentiment/theme digest (zero LLM calls)",
    )
    social_pulse.set_defaults(func=_cmd_social_pulse)

    social_list = social_sub.add_parser("list", parents=[common], help="list saved social pulses")
    social_list.set_defaults(func=_cmd_social_list)

    # validate
    validate_parser = commands.add_parser(
        "validate",
        parents=[common],
        help="empirically validate the persona panel against a real numeric sample",
    )
    validate_parser.add_argument(
        "--question", required=True, help="scaled question to pose, e.g. 'Rate meal-kit appeal'"
    )
    validate_parser.add_argument(
        "--scale-min", type=int, required=True, help="inclusive lower bound of the response scale"
    )
    validate_parser.add_argument(
        "--scale-max", type=int, required=True, help="inclusive upper bound of the response scale"
    )
    validate_parser.add_argument(
        "--real-csv", required=True, help="path to a CSV of real responses (first column numeric)"
    )
    validate_parser.add_argument(
        "--draws",
        type=int,
        default=5,
        help="internal draws per persona, averaged for stability (default: %(default)s)",
    )
    validate_parser.set_defaults(func=_cmd_validate)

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

    # run
    run_parser = commands.add_parser(
        "run", parents=[common], help="run the full pipeline end to end"
    )
    run_parser.add_argument("--company", required=True, help="company name or description")
    run_parser.add_argument("--questions", required=True, help="questions file, one per line")
    run_parser.add_argument(
        "-n", type=int, default=4, dest="n", help="personas to synthesize (default: %(default)s)"
    )
    run_parser.add_argument(
        "--deep", action="store_true", help="use the deep-brief pipeline for the brief stage"
    )
    run_parser.add_argument(
        "--skip-calibration", action="store_true", help="skip the persona calibration gate"
    )
    run_parser.add_argument(
        "--runs", type=int, default=3, help="independent coding runs (default: %(default)s)"
    )
    run_parser.add_argument(
        "--max-probes",
        type=int,
        default=2,
        dest="max_probes",
        help="max follow-up probes per question (default: %(default)s)",
    )
    run_parser.add_argument(
        "--research-questions",
        dest="research_questions",
        default=None,
        help="research questions file, one per line (default: derive from company goal)",
    )
    run_parser.set_defaults(func=_cmd_run)

    # foundation
    foundation_parser = commands.add_parser(
        "foundation",
        parents=[common],
        help="research a brand: web search, brief, SWOT, PESTLE, brand audit, competitors",
    )
    foundation_parser.add_argument("--company", required=True, help="brand or company name")
    foundation_parser.add_argument("--goal", required=True, help="campaign or research goal")
    foundation_parser.add_argument(
        "--query",
        default=None,
        help="search query for web, Reddit and YouTube (default: built from the company "
        "name for web, the company name itself for Reddit and YouTube)",
    )
    foundation_parser.add_argument(
        "--skip-search",
        action="store_true",
        help="use the sources already gathered instead of searching again",
    )
    foundation_parser.add_argument(
        "--horizon",
        choices=("immediate", "overarching"),
        default=None,
        help="an immediate 90-day plan tied to coming dates, or an overarching one",
    )
    foundation_parser.add_argument(
        "--focus", default=None, help="one product category to market instead of the whole company"
    )
    foundation_parser.add_argument(
        "--market",
        default=None,
        help="the market to study, e.g. 'United States' (default: Juno decides)",
    )
    foundation_parser.add_argument(
        "--limit",
        type=int,
        default=8,
        help="max web sources per research angle; six angles run (default: %(default)s)",
    )
    foundation_parser.add_argument(
        "--no-gate", action="store_true", dest="no_gate", help="skip the quality gate"
    )
    foundation_parser.add_argument(
        "--personas",
        type=int,
        default=0,
        help="also build this many customer personas at the end (default: none)",
    )
    foundation_parser.set_defaults(func=_cmd_foundation)

    # ui
    ui_parser = commands.add_parser("ui", parents=[common], help="serve the local web dashboard")
    ui_parser.add_argument("--host", default="127.0.0.1", help="bind host (default: %(default)s)")
    ui_parser.add_argument(
        "--port", type=int, default=8787, help="bind port (default: %(default)s)"
    )
    ui_parser.add_argument(
        "--no-prime",
        action="store_true",
        help="do not auto-generate a calibrated persona pool in the background",
    )
    ui_parser.add_argument(
        "--workspace",
        default=None,
        help="folder for companies started from the UI (default: ~/juno-projects)",
    )
    ui_parser.set_defaults(func=_cmd_ui)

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
    except Exception as error:  # noqa: BLE001 - last resort: never show a traceback
        if os.environ.get("AGORA_DEBUG"):
            raise
        print(
            f"error: something unexpected went wrong ({type(error).__name__}: {error}). "
            "Nothing was lost; try the command again, and if it repeats, run it with "
            "AGORA_DEBUG=1 in front to see the technical details.",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
