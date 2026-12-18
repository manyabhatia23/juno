"""FastAPI REST server exposing the Agora pipeline over its SQLite stores.

The server is a thin read-mostly layer over the same stores and pipeline
helpers the CLI uses. One SQLite connection is opened per request (the stores
are not safe to share across threads) via a FastAPI dependency that closes the
connection when the request finishes. Long-running pipeline commands are not
executed inline; they are spawned as background subprocesses tracked by a
module-level :class:`JobRegistry` so the HTTP request returns immediately.

When a built frontend bundle exists under ``ui/dist`` (relative to the package
or the current working directory) it is served at ``/`` with a single-page-app
fallback so client-side routes resolve to ``index.html``.
"""

from __future__ import annotations

import contextlib
import io
import logging
import os
import sqlite3
import subprocess
import sys
import threading
import time
from collections import Counter, deque
from collections.abc import Iterator
from pathlib import Path
from typing import Annotated, Any

import requests
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from agora.brand import (
    BrandFetchError,
    brand_pair,
    candidate_sites,
    fetch_brand,
    icon_brand,
    neutral_accent,
    readable_on_white,
)
from agora.brand import _get as _site_get
from agora.config import Config
from agora.connectors.web import search_web, web_search_requirements_error
from agora.customers_api import register_customer_routes
from agora.experiments_api import register_experiment_routes
from agora.images import (
    OFFICIAL_VERSION,
    brand_portfolio,
    hunt_brand_images,
    logo_colours,
    logo_ink,
    product_palette,
    wordmark_in_page,
)
from agora.llm.base import LLM
from agora.persona_api import register_persona_routes
from agora.pipeline.ab_test import ab_test, render_ab_report
from agora.pipeline.ask import ask_juno
from agora.pipeline.collabs import add_small_creators, draft_collabs, load_collabs
from agora.pipeline.deck import build_deck, product_lines, render_docx, render_pptx
from agora.pipeline.interview import chat_reply
from agora.pipeline.panel import reaction_wall, round_table
from agora.pipeline.persona_report import draft_report, load_report, persona_transcripts
from agora.pipeline.readiness import readiness_label, readiness_tier
from agora.pipeline.storyline import find_facts
from agora.posts_api import register_post_routes
from agora.sources.quality import apply_quality_policy
from agora.sources.summary import persona_evidence_summary
from agora.sources_api import register_source_routes
from agora.store.ab_tests import ABTest, ABTestStore
from agora.store.chats import ChatStore, reply_evidence_ids
from agora.store.concepts import ConceptStore
from agora.store.db import connect
from agora.store.deliverables import DeliverableStore
from agora.store.evidence import EvidenceStore
from agora.store.insights import ReportStore, ThemeStore
from agora.store.language import LanguageStore
from agora.store.panels import Panel, PanelStore
from agora.store.personas import PersonaStore, interactive_block
from agora.store.research import BriefStore, SegmentStore
from agora.store.social_pulse import SocialPulseStore
from agora.store.studies import StudyStore, TranscriptStore
from agora.store.validations import ValidationStore
from agora.types import Persona, new_id, utcnow
from agora.voice_api import register_voice_routes

logger = logging.getLogger(__name__)


# Job argv validation: policy allowlist + dry-parse against the real CLI parser.
# Parity with the argparse tree is by construction (the same build_parser the
# console script uses), so the Run form can never drift out of sync with the
# validator again. Policy rules on top: only job-safe command shapes, no
# -p/--project injection (the server owns the project), and no parent-directory
# traversal in path-valued flags.
_ALLOWED_JOB_PREFIXES: tuple[tuple[str, ...], ...] = (
    ("run",),
    ("brief",),
    ("personas", "generate"),
    ("personas", "list"),
    ("study", "run"),
    ("study", "report"),
    ("study", "followup"),
    ("deliverable", "generate"),
    ("deliverable", "revise"),
    ("deliverable", "list"),
    ("social", "pulse"),
    ("social", "list"),
    ("ingest", "hn"),
    ("ingest", "reddit"),
    ("ingest", "github"),
    ("test", "copy"),
    ("language", "build"),
    ("concepts", "generate"),
    ("foundation",),
    ("experiment", "sample"),
    ("experiment", "run"),
)

_PATH_VALUED_FLAGS = {"--questions", "--research-questions", "--file"}


def _validate_argv_schema(argv: list[str]) -> tuple[bool, str]:
    """Validate a job argv with server policy plus a dry-parse of the real CLI.

    Policy first: the command shape must be an allowed background-job prefix,
    the project flag must not be injected (the server appends it), and any
    path-valued flag must not traverse parent directories. Then the argv is
    dry-parsed with :func:`agora.cli.build_parser`, so anything the console
    script would reject is rejected here with no drift between the two.

    Parameters
    ----------
    argv : list of str
        The argument vector to validate, without the project flag.

    Returns
    -------
    tuple of (bool, str)
        ``(is_valid, error_message)``; the message is empty when valid.
    """
    if not argv:
        return False, "argv must not be empty"

    if not any(tuple(argv[: len(prefix)]) == prefix for prefix in _ALLOWED_JOB_PREFIXES):
        allowed = ", ".join(" ".join(prefix) for prefix in _ALLOWED_JOB_PREFIXES)
        return False, f"command not allowed as a background job; allowed: {allowed}"

    for index, token in enumerate(argv):
        if token == "-p" or token == "--project" or token.startswith("--project="):
            return False, "the -p/--project flag is injected by the server"
        if "\x00" in token or "\n" in token:
            return False, "argv tokens must not contain control characters"
        if index > 0 and argv[index - 1] in _PATH_VALUED_FLAGS:
            parts = token.replace("\\", "/").split("/")
            if ".." in parts:
                return False, "path values must not traverse parent directories"

    from agora.cli import build_parser

    parser = build_parser()
    sink = io.StringIO()
    try:
        with contextlib.redirect_stderr(sink):
            parser.parse_args(argv)
    except SystemExit:
        detail = sink.getvalue().strip().splitlines()
        return False, detail[-1] if detail else "argv rejected by the CLI parser"
    return True, ""


CORS_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]

MAX_JOB_OUTPUT_LINES = 200

# Upper bound on retained job records; oldest completed jobs are evicted first
# so the in-memory registry cannot grow without bound.
MAX_JOBS = 100

# Background persona priming: proactively synthesize and calibrate a pool of
# chat-ready ("active") personas so an interviewer always has a well-calibrated
# persona to talk to, without opening the Personas tab or launching generation
# by hand. Level-triggered and idempotent: top the pool up toward PRIME_TARGET
# active personas, never generating beyond PRIME_MAX_TOTAL personas total so a
# strict calibration gate can never trigger unbounded (costly) generation.
PRIME_TARGET = max(1, int(os.environ.get("AGORA_PRIME_TARGET", "4")))
PRIME_MAX_TOTAL = max(
    PRIME_TARGET, int(os.environ.get("AGORA_PRIME_MAX_TOTAL", str(PRIME_TARGET * 3)))
)

# Serializes the check-and-launch so two callers cannot both spawn a round.
_PRIME_LOCK = threading.Lock()

# Abort the background primer after this many consecutive rounds that either
# fail outright or fail to grow the pool. A persistent ``personas generate``
# failure (bad auth, missing ``claude`` CLI, a calibration gate that always
# rejects) would otherwise leave the pool below target so every round reports
# ``needed`` and spawns yet another doomed subprocess, up to PRIME_MAX_TOTAL of
# them on a single ``agora ui`` start.
PRIME_MAX_CONSECUTIVE_FAILURES = 2

# Base seconds for the exponential backoff between failed priming rounds
# (2s, 4s, ...), so a flapping backend is not hammered.
PRIME_BACKOFF_BASE_S = 2.0

# Set by the primer thread when it gives up on a persistent failure or crashes
# with an unexpected exception. The read-only status endpoint surfaces this so
# the UI can stop polling instead of waiting forever for a pool that will
# never become ready.
_prime_failed: bool = False
_prime_error: str | None = None


def build_llm(config: Config, conn: sqlite3.Connection) -> LLM:
    """Build the LLM backend used by request handlers that need completions.

    This is the single seam tests monkeypatch to inject a scripted fake, so
    every handler that needs completions MUST route through it. The Claude CLI
    adapter is imported lazily so importing the server never forces the LLM
    dependency chain to load.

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
    from agora.llm import make_llm

    return make_llm(config, conn)


def get_conn(request: Request) -> Iterator[sqlite3.Connection]:
    """Yield a per-request SQLite connection, closing it when the request ends.

    The project configuration is read from ``request.app.state.config`` so this
    dependency can live at module scope (required for annotation resolution
    under ``from __future__ import annotations``) while still binding to the
    per-application project directory.

    Parameters
    ----------
    request : Request
        The active request, used to reach the app's bound config.

    Yields
    ------
    sqlite3.Connection
        An open connection with the schema applied.
    """
    config: Config = request.app.state.config
    conn = connect(config.db_path)
    try:
        yield conn
    finally:
        conn.close()


ConnDep = Annotated[sqlite3.Connection, Depends(get_conn)]


class JobRegistry:
    """Thread-safe registry of background pipeline subprocesses.

    Each job runs ``python -m agora <argv> -p <project>`` in a subprocess whose
    merged stdout/stderr is streamed by a reader thread into a bounded tail
    buffer. Job records are plain dicts matching the REST contract exactly.
    """

    def __init__(self) -> None:
        """Initialize an empty registry guarded by a lock."""
        self._jobs: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

    def create(self, argv: list[str], project_dir: Path) -> dict[str, Any]:
        """Register a job and start its subprocess in a daemon thread.

        Parameters
        ----------
        argv : list of str
            The validated agora argument vector (without the project flag).
        project_dir : Path
            Project directory injected as ``-p <project_dir>``.

        Returns
        -------
        dict
            A snapshot of the newly created job record.
        """
        job_id = new_id("job")
        record: dict[str, Any] = {
            "id": job_id,
            "argv": list(argv),
            "status": "running",
            "returncode": None,
            "output_tail": "",
            "started_at": utcnow(),
            "finished_at": None,
        }
        with self._lock:
            self._jobs[job_id] = record
            self._evict_locked()
        thread = threading.Thread(
            target=self._run,
            args=(job_id, list(argv), project_dir),
            daemon=True,
        )
        thread.start()
        return self.get(job_id)  # type: ignore[return-value]

    def _evict_locked(self) -> None:
        """Evict oldest finished jobs so at most ``MAX_JOBS`` are retained.

        The caller MUST hold ``self._lock``. Running jobs are never evicted;
        only completed or failed records are dropped, oldest first (insertion
        order). If the cap cannot be met without dropping running jobs, the
        registry is left slightly over the cap rather than losing live state.
        """
        while len(self._jobs) > MAX_JOBS:
            evicted = False
            for job_id, record in self._jobs.items():
                if record["status"] != "running":
                    del self._jobs[job_id]
                    evicted = True
                    break
            if not evicted:
                break

    def _run(self, job_id: str, argv: list[str], project_dir: Path) -> None:
        """Run the subprocess, streaming output into the job's tail buffer."""
        # -u: unbuffered stdout, so per-stage progress prints reach the tail
        # buffer live instead of sitting in the child's block buffer until exit.
        command = [sys.executable, "-u", "-m", "agora", *argv, "-p", str(project_dir)]
        tail: deque[str] = deque(maxlen=MAX_JOB_OUTPUT_LINES)
        try:
            process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )
        except OSError as error:
            self._update(
                job_id,
                status="failed",
                returncode=-1,
                output_tail=str(error),
                finished_at=utcnow(),
            )
            return

        assert process.stdout is not None
        for line in process.stdout:
            tail.append(line.rstrip("\n"))
            self._update(job_id, output_tail="\n".join(tail))
        process.wait()
        returncode = process.returncode
        self._update(
            job_id,
            status="completed" if returncode == 0 else "failed",
            returncode=returncode,
            output_tail="\n".join(tail),
            finished_at=utcnow(),
        )

    def _update(self, job_id: str, **fields: Any) -> None:
        """Atomically merge ``fields`` into a stored job record."""
        with self._lock:
            record = self._jobs.get(job_id)
            if record is not None:
                record.update(fields)

    def get(self, job_id: str) -> dict[str, Any] | None:
        """Return a snapshot of one job record, or ``None`` if unknown."""
        with self._lock:
            record = self._jobs.get(job_id)
            return dict(record) if record is not None else None

    def list(self) -> list[dict[str, Any]]:
        """Return snapshots of every job, newest first."""
        with self._lock:
            return [dict(record) for record in reversed(self._jobs.values())]


# Module-level singleton so jobs survive across requests and app instances.
JOBS = JobRegistry()


def _running_prime_job(jobs: list[dict[str, Any]]) -> str | None:
    """Return the id of a running ``personas generate`` job, or ``None``.

    A prime round is just a ``personas generate`` job, so a user-launched
    generation from the Run screen counts too and blocks a duplicate round.
    """
    for job in jobs:
        argv = list(job.get("argv") or [])
        if job.get("status") == "running" and argv[:2] == ["personas", "generate"]:
            return str(job.get("id"))
    return None


def _prime_status(personas: list[Persona], jobs: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute the persona-priming state from the pool and running jobs.

    Parameters
    ----------
    personas : list of Persona
        Every persona in the project, any lifecycle status.
    jobs : list of dict
        Snapshot of the job registry, used to detect an in-flight round.

    Returns
    -------
    dict
        ``state`` is one of ``ready`` (>= target active personas), ``priming``
        (a generate job is running), ``capped`` (hit the total cap before
        reaching target), ``failed`` (the background primer gave up or crashed;
        an ``error`` string rides along and the UI should stop polling), or
        ``needed`` (a top-up round should run). The ``no_brief`` state is
        layered on by callers holding a connection, since a pool cannot be
        synthesized before a brief exists. Counts and the running ``job_id``
        ride along for the UI.
    """
    # Audience samples for experiments are not part of the chat-ready pool.
    personas = [persona for persona in personas if persona.status != "sample"]
    counts = Counter(persona.status for persona in personas)
    active = counts.get("active", 0)
    total = len(personas)
    job_id = _running_prime_job(jobs)
    if _prime_failed:
        state = "failed"
    elif active >= PRIME_TARGET:
        state = "ready"
    elif job_id is not None:
        state = "priming"
    elif total >= PRIME_MAX_TOTAL:
        state = "capped"
    else:
        state = "needed"
    status: dict[str, Any] = {
        "state": state,
        "active": active,
        "draft": counts.get("draft", 0),
        "rejected": counts.get("rejected", 0),
        "total": total,
        "target": PRIME_TARGET,
        "max_total": PRIME_MAX_TOTAL,
        "job_id": job_id,
    }
    if _prime_failed:
        status["error"] = _prime_error
    return status


def _launch_prime(config: Config, jobs: JobRegistry | None = None) -> dict[str, Any]:
    """Launch a background top-up round if the pool needs one (idempotent).

    Opens its own short-lived connection so it is safe to call from request
    handlers and from the background primer thread alike, and holds
    :data:`_PRIME_LOCK` across the check-and-launch so two callers cannot both
    spawn a round. Returns the same shape as :func:`_prime_status`.
    """
    registry = jobs if jobs is not None else JOBS
    with _PRIME_LOCK:
        conn = connect(config.db_path)
        try:
            personas = PersonaStore(conn).list()
            has_brief = BriefStore(conn).latest() is not None
        finally:
            conn.close()
        status = _prime_status(personas, registry.list())
        if not has_brief:
            status["state"] = "no_brief"
            return status
        if status["state"] != "needed":
            return status
        shortfall = min(PRIME_TARGET - status["active"], PRIME_MAX_TOTAL - status["total"])
        if shortfall < 1:
            return status
        record = registry.create(["personas", "generate", "-n", str(shortfall)], config.project_dir)
        status["state"] = "priming"
        status["job_id"] = record["id"]
        return status


def _prime_loop(
    config: Config,
    jobs: JobRegistry | None = None,
    *,
    poll_s: float = 1.0,
    backoff_base_s: float = PRIME_BACKOFF_BASE_S,
) -> None:
    """Top the persona pool up to target in the background until ready or capped.

    Runs at most ``PRIME_MAX_TOTAL`` rounds (each successful round adds at least
    one persona) so it always terminates, and waits for each generate job to
    finish before re-evaluating so rounds never overlap. This is the
    authoritative driver: it reaches a ready pool with no browser open. The UI
    only observes.

    A round that finishes ``failed`` or fails to grow the pool is counted; after
    :data:`PRIME_MAX_CONSECUTIVE_FAILURES` such rounds the loop logs the last
    job's output tail and aborts, so a persistent failure cannot spawn a runaway
    series of doomed subprocesses. The whole body runs under a guard so an
    unexpected exception is logged and surfaced rather than silently killing the
    daemon thread; either terminal condition sets the module-level
    :data:`_prime_failed` flag and :data:`_prime_error` string that
    :func:`_prime_status` reports to the UI.

    Parameters
    ----------
    config : Config
        Resolved project configuration.
    jobs : JobRegistry, optional
        Job registry to drive; defaults to the module singleton.
    poll_s : float, optional
        Seconds between polls while waiting for a round's job to finish.
    backoff_base_s : float, optional
        Base seconds for the exponential backoff between failed rounds.
    """
    global _prime_failed, _prime_error
    _prime_failed = False
    _prime_error = None
    registry = jobs if jobs is not None else JOBS
    consecutive_failures = 0
    try:
        for _ in range(PRIME_MAX_TOTAL + 1):
            status = _launch_prime(config, registry)
            if status["state"] in {"ready", "capped", "no_brief"}:
                return
            job_id = status.get("job_id")
            if status["state"] != "priming" or not job_id:
                return
            pre_total = int(status.get("total", 0))
            record = registry.get(job_id)
            while record is not None and record.get("status") == "running":
                time.sleep(poll_s)
                record = registry.get(job_id)
            conn = connect(config.db_path)
            try:
                post_total = len(PersonaStore(conn).list())
            finally:
                conn.close()
            failed = record is None or record.get("status") == "failed"
            grew = post_total > pre_total
            if not failed and grew:
                consecutive_failures = 0
                continue
            consecutive_failures += 1
            if consecutive_failures >= PRIME_MAX_CONSECUTIVE_FAILURES:
                tail = (record.get("output_tail") if record else "") or ""
                logger.error(
                    "persona priming aborted after %d consecutive failed rounds; "
                    "last job output:\n%s",
                    consecutive_failures,
                    tail,
                )
                _prime_failed = True
                _prime_error = tail or "persona priming failed"
                return
            time.sleep(backoff_base_s * (2 ** (consecutive_failures - 1)))
    except Exception as error:  # noqa: BLE001 - daemon thread guard
        logger.exception("persona priming thread crashed")
        _prime_failed = True
        _prime_error = str(error)


class ChatRequest(BaseModel):
    """Request body for the persona chat endpoint.

    ``chat_id`` continues a saved conversation (its stored turns replace
    ``turns``); without it a new saved conversation starts from ``turns``.
    """

    message: str
    turns: list[dict[str, Any]] = []
    chat_id: str | None = None


class PanelTableRequest(BaseModel):
    """Request body for a round-table panel."""

    prompt: str
    persona_ids: list[str] = []
    rounds: int = 1


class PanelWallRequest(BaseModel):
    """Request body for a reaction-wall panel."""

    concept: str
    persona_ids: list[str] = []


def _panel_payload(panel: Panel) -> dict[str, Any]:
    """Serialize a stored panel session for the API."""
    return {
        "id": panel.id,
        "kind": panel.kind,
        "prompt": panel.prompt,
        "persona_ids": panel.persona_ids,
        "result": panel.result,
        "created_at": panel.created_at,
    }


def _panel_personas(conn: sqlite3.Connection, persona_ids: list[str]) -> list[Persona]:
    """Resolve panel personas: the named ids, or every active persona."""
    store = PersonaStore(conn)
    if not persona_ids:
        personas = store.list(status="active")
        if not personas:
            raise HTTPException(
                status_code=400, detail="no active personas; generate personas first"
            )
        return personas
    personas = []
    for persona_id in persona_ids:
        persona = store.get(persona_id)
        if persona is None:
            raise HTTPException(status_code=404, detail=f"persona not found: {persona_id}")
        blocked = interactive_block(persona)
        if blocked:
            raise HTTPException(status_code=409, detail=blocked)
        personas.append(persona)
    return personas


class ABTestRequest(BaseModel):
    """Request body for a Vera A/B test."""

    variants: list[str]
    persona_ids: list[str] = []
    label: str = "A/B test"


def _abtest_payload(test: ABTest, *, full: bool = True) -> dict[str, Any]:
    """Serialize a stored A/B test; summaries omit the per-persona result."""
    payload: dict[str, Any] = {
        "id": test.id,
        "label": test.label,
        "variants": test.variants,
        "persona_ids": test.persona_ids,
        "created_at": test.created_at,
    }
    if full:
        payload["result"] = test.result
        payload["markdown"] = test.markdown
    return payload


class JobRequest(BaseModel):
    """Request body for launching a background pipeline job."""

    argv: list[str]


def _resolve_dist_dir() -> Path | None:
    """Return the built frontend directory, or ``None`` when absent.

    The package-relative location (``<repo>/ui/dist``) is preferred, falling
    back to ``<cwd>/ui/dist``. Defined at module level so tests can monkeypatch
    it to point at a temporary bundle.

    Returns
    -------
    Path or None
        The directory containing ``index.html``, or ``None`` if neither
        candidate holds a bundle.
    """
    candidates = [
        Path(__file__).parent.parent.parent / "ui" / "dist",
        Path.cwd() / "ui" / "dist",
    ]
    for candidate in candidates:
        if (candidate / "index.html").is_file():
            return candidate
    return None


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


def _occupation(profile: dict[str, Any]) -> Any:
    """Extract a persona's occupation from a profile dict.

    The synthesis profile stores occupation either as a plain string or as a
    ``{"title", "description"}`` object; this returns the display title.

    Parameters
    ----------
    profile : dict
        The persona profile sheet.

    Returns
    -------
    Any
        The occupation title (str) or ``None`` when absent.
    """
    occupation = profile.get("occupation")
    if isinstance(occupation, dict):
        return occupation.get("title") or occupation.get("name")
    return occupation


def _persona_summary(
    persona: Persona, segment_names: dict[str, str], conn: Any = None
) -> dict[str, Any]:
    """Build the list-view payload for one persona.

    With ``conn``, ``sources`` summarises the evidence behind the persona by
    source type and quality tier (see :mod:`agora.sources.summary`).
    """
    profile = persona.profile or {}
    sources = None
    if conn is not None:
        latest = BriefStore(conn).latest()
        sources = persona_evidence_summary(
            conn, persona, brand=latest.company if latest is not None else None
        )
    return {
        "id": persona.id,
        "name": persona.name,
        "status": persona.status,
        "version": persona.version,
        "segment_name": segment_names.get(persona.segment_id or "") if persona.segment_id else None,
        "occupation": _occupation(profile),
        "age": profile.get("age"),
        "calibration": persona.calibration or {},
        "sources": sources,
        "role": persona.role,
        "origin": persona.origin,
        "kind": persona.kind,
        "in_panel": persona.status == "active",
    }


def _brief_full(brief: Any) -> dict[str, Any]:
    """Build the full-detail payload for one brief."""
    return {
        "id": brief.id,
        "company": display_name(brief.company),
        "markdown": brief.markdown,
        "created_at": brief.created_at,
        "meta": brief.meta or {},
    }


def _newest_first(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Sort mapped list rows newest first by ``created_at`` then ``id``.

    The underlying stores stay ascending for deterministic tests; only the
    HTTP response ordering is reversed here so the UI surfaces the most recent
    record first.

    Parameters
    ----------
    rows : list of dict
        Mapped response rows, each carrying ``created_at`` and ``id`` keys.

    Returns
    -------
    list of dict
        The same rows sorted by ``created_at`` descending, ``id`` descending.
    """
    return sorted(rows, key=lambda row: (row["created_at"], row["id"]), reverse=True)


PPTX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
DOCX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
def _default_workspace() -> Path:
    """Companies started from the UI live under ~/juno-projects. A machine
    that already has the older ~/agora-projects folder keeps using it, so
    nothing moves without the user doing it."""
    new = Path("~/juno-projects").expanduser()
    old = Path("~/agora-projects").expanduser()
    return old if old.is_dir() and not new.exists() else new


DEFAULT_WORKSPACE = _default_workspace()
ACTIVE_FILE = ".active"
DEFAULT_RESEARCH_GOAL = (
    "Understand {company}'s brand, customers and competitors well enough to plan a campaign"
)
_META_FILE = "project.json"


def display_name(name: str) -> str:
    """A company name as typed, title-cased only when it was typed all in lowercase."""
    return name.title() if name == name.lower() else name


def _is_project(path: Path) -> bool:
    """True when ``path`` is an Agora project directory."""
    return path.is_dir() and ((path / "agora.json").is_file() or (path / "agora.db").is_file())


def _slugify(name: str) -> str:
    """Folder name for a company: lowercase letters, digits and dashes."""
    import re

    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60]


def _project_meta(path: Path) -> dict[str, Any]:
    """The UI's notes on a project (company name, start job); empty when absent."""
    import json

    try:
        data = json.loads((path / _META_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_project_meta(path: Path, meta: dict[str, Any]) -> None:
    import json

    (path / _META_FILE).write_text(json.dumps(meta, indent=2), encoding="utf-8")


def _brief_flags(market: str | None, horizon: str | None, focus: str | None) -> list[str]:
    """What the client asked for, as ``agora foundation`` flags."""
    flags = ["--market", market] if market else []
    flags += ["--horizon", horizon] if horizon else []
    flags += ["--focus", focus] if focus else []
    return flags


def _quiet_brand(path: Path, company: str) -> None:
    """Background brand read for a new project; any failure is recorded, not raised."""
    with contextlib.suppress(Exception):
        _learn_brand(path, company)


def _map_brands(path: Path) -> list[str]:
    """The brands on the latest positioning map, for their logos."""
    conn = connect(path / "agora.db")
    try:
        found = DeliverableStore(conn).latest("perceptual_map") or DeliverableStore(conn).latest(
            "competitive_landscape"
        )
    finally:
        conn.close()
    charts = ((found.meta or {}).get("chart_data") or {}) if found else {}
    data = charts.get("perceptual_map") or charts.get("positioning_map") or {}
    return [
        str(p.get("label") or p.get("name"))
        for p in data.get("points") or []
        if isinstance(p, dict) and (p.get("label") or p.get("name"))
    ]


def _hunt_visuals(path: Path, company: str, urls: list[str], hunting: set[str]) -> None:
    """Background picture hunt for the deck; stores whatever was found."""
    try:
        visuals = hunt_brand_images(
            company,
            urls,
            _map_brands(path),
            market=_project_meta(path).get("market"),
            website=(_project_meta(path).get("brand") or {}).get("website"),
        )
    except Exception:  # noqa: BLE001 - a failed hunt just means no pictures
        visuals = {"portfolio": {}, "photos": [], "articles": []}
    finally:
        hunting.discard(str(path))
    # A flaky second hunt never wipes out pictures found before.
    before = _project_meta(path).get("visuals") or {}
    for key in ("portfolio", "photos", "articles", "logos"):
        if not visuals.get(key) and before.get(key):
            visuals[key] = before[key]
    _colour_from_products(path, visuals.get("official") or {})
    _logo_from_site(path, company)
    # Remembered even when the site gave nothing, so it isn't read on every visit.
    visuals["official"] = visuals.get("official") or {"version": OFFICIAL_VERSION}
    _update_project_meta(path, visuals=visuals)


def _logo_from_site(path: Path, company: str) -> None:
    """Swap a favicon for the brand's real wordmark, when its site names one."""
    brand = _project_meta(path).get("brand") or {}
    site = brand.get("website")
    if not site:
        return
    # The shop's short name ("rhode") finds "rhode-footer-logo.png"; so does the company's.
    with contextlib.suppress(BrandFetchError, requests.RequestException):
        page = _site_get(site).text
        for name in (brand.get("name"), company):
            logo = wordmark_in_page(page, str(name or ""), site)
            if logo:
                _update_project_meta(path, brand={**brand, "logo": logo})
                return


def _colour_from_products(path: Path, official: dict[str, Any]) -> None:
    """A brand whose website is all neutrals takes its colours from its products."""
    brand = _project_meta(path).get("brand") or {}
    if brand.get("palette_from") != "site" or not official.get("items"):
        return
    # The two most common product colours, with the room to carry white text.
    pair = brand_pair(product_palette(official["items"]))
    if not pair:
        return
    channels = lambda hex_: [int(hex_[i : i + 2], 16) for i in (1, 3, 5)]  # noqa: E731
    deep = "#{:02x}{:02x}{:02x}".format(*(int(c * 0.82) for c in channels(pair[0])))
    # The second colour sits on the first, so it's lifted to stay readable.
    light = (
        "#{:02x}{:02x}{:02x}".format(*(int(c + (255 - c) * 0.55) for c in channels(pair[1])))
        if len(pair) > 1
        else None
    )
    _update_project_meta(
        path,
        brand={
            **brand,
            "accent": deep,
            "accent_text": readable_on_white(deep),
            "accent2": light,
            "palette_from": "products",
        },
    )


def _update_project_meta(path: Path, **changes: Any) -> dict[str, Any]:
    """Merge ``changes`` into the project's UI notes and save them."""
    meta = {**_project_meta(path), **changes}
    _write_project_meta(path, meta)
    return meta


def _learn_brand(path: Path, company: str, website: str | None = None) -> dict[str, Any]:
    """Read the company's look from its website and remember it on the project."""
    conn = connect(path / "agora.db")
    try:
        urls = [e.url for e in EvidenceStore(conn).recent(200) if e.url]
    finally:
        conn.close()
    sites = [website] if website else candidate_sites(company, urls)
    portfolio = brand_portfolio(company)
    try:
        brand = fetch_brand(sites)
    except BrandFetchError as error:
        # Many big sites refuse to be read. Fall back to the colour of the
        # site's icon, trying the official website Wikidata lists first.
        brand = None
        listed = None if website else portfolio.get("website")
        for site in [s for s in (website or listed, *sites) if s]:
            try:
                brand = icon_brand(site)
                break
            except BrandFetchError:
                continue
        if brand is None:
            _update_project_meta(path, brand={"error": str(error), "website": website})
            raise
    # The official logo's own colours beat a guess from a stylesheet or icon:
    # McDonald's is red and yellow, not just the yellow of its favicon.
    pair = brand_pair(logo_colours(portfolio.get("logo_files") or []))
    # A one-colour logo (Dyson, Nike) is that brand's look; site colours are often
    # just a seasonal banner, which is how Dyson once came out green.
    ink = None if pair else logo_ink(portfolio.get("logo_files") or [])
    if ink:
        pair = [ink]
    if not pair and brand.get("website"):
        # No logo on file: a site dressed in neutrals gets its own quiet colour.
        with contextlib.suppress(BrandFetchError, requests.RequestException):
            quiet = neutral_accent(_site_get(brand["website"]).text)
            if quiet:
                brand = {**brand, "accent": quiet, "accent_text": quiet, "palette_from": "site"}
    if pair:
        brand = {
            **brand,
            "accent": pair[0],
            "accent_text": readable_on_white(pair[0]),
            "accent2": pair[1] if len(pair) > 1 else None,
            "palette_from": "logo",
        }
    _update_project_meta(path, brand=brand)
    return brand


class AskRequest(BaseModel):
    """Body for ``POST /api/ask``: one question for Juno, or for a room's agent."""

    question: str
    room: str | None = None


class BrandRequest(BaseModel):
    """Body for ``POST /api/brand``: an optional website to read instead of guessing."""

    website: str | None = None


class ProjectRequest(BaseModel):
    """Body for ``POST /api/projects``: just a company name (goal optional)."""

    company: str
    goal: str | None = None
    # The market to study ("United States", "Southeast Asia"…); None lets Juno decide.
    market: str | None = None
    # "immediate" (the next 90 days, tied to coming dates) or "overarching".
    horizon: str | None = None
    # One product category to market; None means the whole company.
    focus: str | None = None


class ResearchUpdateRequest(BaseModel):
    """Body for ``POST /api/research/update``: optional changes to what was asked for."""

    market: str | None = None
    horizon: str | None = None
    focus: str | None = None
    # Keep the sources already gathered, e.g. to resume a run that stopped.
    reuse_sources: bool = False


def create_app(
    project_dir: str | Path,
    *,
    auto_prime: bool = False,
    workspace: str | Path | None = None,
    remember_active: bool = False,
) -> FastAPI:
    """Build the FastAPI application bound to a project directory.

    Parameters
    ----------
    project_dir : str or Path
        The Agora project directory holding ``agora.db``.
    auto_prime : bool, optional
        When true, start a background thread that tops the persona pool up to a
        ready pool of calibration-passed personas (see :func:`_prime_loop`).
        Off by default so constructing the app in tests never spawns work; the
        ``agora ui`` command turns it on.
    workspace : str or Path, optional
        Folder where companies started from the UI get their own project
        directories; defaults to ``~/juno-projects``.

    Returns
    -------
    FastAPI
        The configured application implementing the REST contract.
    """
    project_dir = Path(project_dir).expanduser()
    config = Config.load(project_dir)

    app = FastAPI(title="Agora", description="Local dashboard over the Agora pipeline.")
    app.state.config = config
    app.state.workspace = Path(workspace).expanduser() if workspace else DEFAULT_WORKSPACE
    app.state.projects = {project_dir.resolve()}
    # The app itself reopens on the company you were using, not the start project.
    if remember_active:
        with contextlib.suppress(OSError, ValueError):
            last = (app.state.workspace / ACTIVE_FILE).read_text(encoding="utf-8").strip()
            if last and _is_project(app.state.workspace / last):
                app.state.config = Config.load(app.state.workspace / last)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ----------------------------------------------------------------- status
    @app.get("/api/status")
    def status(conn: ConnDep) -> dict[str, Any]:
        """Return counts across every store plus project identity."""
        personas = PersonaStore(conn).list()
        by_status = Counter(persona.status for persona in personas)
        brief = BriefStore(conn).latest()
        return {
            "evidence": EvidenceStore(conn).count(),
            "briefs": len(BriefStore(conn).list()),
            "personas": {
                "active": by_status.get("active", 0),
                "draft": by_status.get("draft", 0),
                "rejected": by_status.get("rejected", 0),
                "sample": by_status.get("sample", 0),
            },
            "studies": len(StudyStore(conn).list()),
            "transcripts": int(
                conn.execute("SELECT COUNT(*) AS n FROM transcripts").fetchone()["n"]
            ),
            "themes": int(conn.execute("SELECT COUNT(*) AS n FROM themes").fetchone()["n"]),
            "reports": int(conn.execute("SELECT COUNT(*) AS n FROM reports").fetchone()["n"]),
            "deliverables": len(DeliverableStore(conn).list()),
            "pulses": len(SocialPulseStore(conn).list()),
            "validation_count": ValidationStore(conn).count(),
            "project": str(app.state.config.project_dir),
            "project_id": app.state.config.project_dir.name,
            "company": display_name(brief.company)
            if brief is not None
            else _project_meta(app.state.config.project_dir).get("company"),
            "auto_prime": auto_prime,
        }

    # ----------------------------------------------------------------- briefs
    @app.get("/api/briefs")
    def briefs(conn: ConnDep) -> list[dict[str, Any]]:
        """List every brief with its mode (from ``meta.mode`` or shallow)."""
        return _newest_first(
            [
                {
                    "id": brief.id,
                    "company": brief.company,
                    "created_at": brief.created_at,
                    "mode": (brief.meta or {}).get("mode", "shallow"),
                }
                for brief in BriefStore(conn).list()
            ]
        )

    @app.get("/api/briefs/latest")
    def brief_latest(conn: ConnDep) -> dict[str, Any]:
        """Return the most recent brief in full, or 404 when none exist."""
        brief = BriefStore(conn).latest()
        if brief is None:
            raise HTTPException(status_code=404, detail="no briefs found")
        return _brief_full(brief)

    @app.get("/api/briefs/{brief_id}")
    def brief_detail(brief_id: str, conn: ConnDep) -> dict[str, Any]:
        """Return one brief in full, or 404 when it is unknown."""
        brief = BriefStore(conn).get(brief_id)
        if brief is None:
            raise HTTPException(status_code=404, detail=f"brief not found: {brief_id}")
        return _brief_full(brief)

    # --------------------------------------------------------------- personas
    @app.get("/api/personas")
    def personas(conn: ConnDep, status: str | None = None) -> list[dict[str, Any]]:
        """List personas, optionally filtered by lifecycle status."""
        segment_names = _segment_names(conn)
        return [
            _persona_summary(persona, segment_names, conn)
            for persona in PersonaStore(conn).list(status=status)
        ]

    # The prime routes MUST precede ``/api/personas/{persona_id}`` so the
    # literal path is not swallowed as a persona id.
    @app.get("/api/personas/prime")
    def persona_prime_status(conn: ConnDep) -> dict[str, Any]:
        """Report the background persona-priming status (read-only)."""
        status = _prime_status(PersonaStore(conn).list(), JOBS.list())
        if BriefStore(conn).latest() is None:
            status["state"] = "no_brief"
        status["auto_prime"] = auto_prime
        return status

    @app.post("/api/personas/prime")
    def persona_prime() -> dict[str, Any]:
        """Nudge a background top-up round toward a ready calibrated pool.

        Idempotent: launches a ``personas generate`` job only when the pool is
        below target and no prime job is already running; otherwise it reports
        the current state without spawning anything.
        """
        status = _launch_prime(app.state.config)
        status["auto_prime"] = auto_prime
        return status

    @app.get("/api/personas/{persona_id}")
    def persona_detail(persona_id: str, conn: ConnDep) -> dict[str, Any]:
        """Return one persona in full, or 404 when it is unknown."""
        persona = PersonaStore(conn).get(persona_id)
        if persona is None:
            raise HTTPException(status_code=404, detail=f"persona not found: {persona_id}")
        payload = _persona_summary(persona, _segment_names(conn), conn)
        payload["profile"] = persona.profile or {}
        payload["provenance"] = persona.provenance or []
        return payload

    @app.get("/api/personas/{persona_id}/chat")
    def persona_chat_latest(persona_id: str, conn: ConnDep) -> dict[str, Any]:
        """Return the persona's most recent saved conversation (empty if none)."""
        if PersonaStore(conn).get(persona_id) is None:
            raise HTTPException(status_code=404, detail=f"persona not found: {persona_id}")
        chats = ChatStore(conn)
        chat_id = chats.latest_chat_id(persona_id)
        return {"chat_id": chat_id, "turns": chats.turns(chat_id) if chat_id else []}

    @app.post("/api/personas/{persona_id}/chat")
    def persona_chat(
        persona_id: str,
        body: ChatRequest,
        conn: ConnDep,
    ) -> dict[str, Any]:
        """Advance a saved chat with a persona by one exchange.

        Returns the reply, the conversation turns, the ``chat_id`` to send back
        on the next message, and ``evidence_ids``: the stored evidence the
        persona was built from plus any valid ids the reply cites, for the UI's
        "based on" line.
        """
        persona = PersonaStore(conn).get(persona_id)
        if persona is None:
            raise HTTPException(status_code=404, detail=f"persona not found: {persona_id}")
        blocked = interactive_block(persona)
        if blocked:
            raise HTTPException(status_code=409, detail=blocked)
        chats = ChatStore(conn)
        if body.chat_id:
            owner = chats.persona_id(body.chat_id)
            if owner is not None and owner != persona_id:
                raise HTTPException(status_code=400, detail="chat belongs to another persona")
            chat_id = body.chat_id
            turns = [{"role": t["role"], "text": t["text"]} for t in chats.turns(chat_id)]
        else:
            chat_id = chats.new_chat_id()
            turns = list(body.turns)
        llm = build_llm(app.state.config, conn)
        reply, turns, basis = chat_reply(llm, persona, turns, body.message)
        evidence_ids = reply_evidence_ids(conn, basis)
        chats.append(chat_id, persona_id, "moderator", body.message)
        chats.append(chat_id, persona_id, "persona", reply, evidence_ids)
        return {"reply": reply, "turns": turns, "chat_id": chat_id, "evidence_ids": evidence_ids}

    # ------------------------------------------------------------------ panel
    @app.get("/api/panel")
    def panels(conn: ConnDep, kind: str | None = None) -> list[dict[str, Any]]:
        """List saved panel sessions, newest first, optionally by kind."""
        return [_panel_payload(panel) for panel in PanelStore(conn).list(kind)]

    @app.get("/api/panel/{panel_id}")
    def panel_detail(panel_id: str, conn: ConnDep) -> dict[str, Any]:
        """Return one saved panel session, or 404."""
        panel = PanelStore(conn).get(panel_id)
        if panel is None:
            raise HTTPException(status_code=404, detail=f"panel not found: {panel_id}")
        return _panel_payload(panel)

    @app.post("/api/panel/table")
    def panel_table(body: PanelTableRequest, conn: ConnDep) -> dict[str, Any]:
        """Run and save a round table; returns the saved session."""
        personas = _panel_personas(conn, body.persona_ids)
        llm = build_llm(app.state.config, conn)
        try:
            transcript = round_table(llm, personas, body.prompt, rounds=body.rounds)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        panel = PanelStore(conn).create(
            "table", body.prompt, [p.id for p in personas], transcript, {"rounds": body.rounds}
        )
        return _panel_payload(panel)

    @app.post("/api/panel/wall")
    def panel_wall(body: PanelWallRequest, conn: ConnDep) -> dict[str, Any]:
        """Run and save a reaction wall; returns the saved session."""
        personas = _panel_personas(conn, body.persona_ids)
        llm = build_llm(app.state.config, conn)
        try:
            wall = reaction_wall(llm, personas, body.concept)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        panel = PanelStore(conn).create("wall", body.concept, [p.id for p in personas], wall)
        return _panel_payload(panel)

    # ---------------------------------------------------------------- abtest
    @app.get("/api/abtest")
    def abtests(conn: ConnDep) -> list[dict[str, Any]]:
        """List saved A/B tests, newest first (summaries)."""
        return [_abtest_payload(test, full=False) for test in ABTestStore(conn).list()]

    @app.get("/api/abtest/{test_id}")
    def abtest_detail(test_id: str, conn: ConnDep) -> dict[str, Any]:
        """Return one saved A/B test with its result and report, or 404."""
        test = ABTestStore(conn).get(test_id)
        if test is None:
            raise HTTPException(status_code=404, detail=f"A/B test not found: {test_id}")
        return _abtest_payload(test)

    @app.post("/api/abtest")
    def abtest_run(body: ABTestRequest, conn: ConnDep) -> dict[str, Any]:
        """Run and save an A/B test across the panel; returns the saved test."""
        personas = _panel_personas(conn, body.persona_ids)
        llm = build_llm(app.state.config, conn)
        try:
            result = ab_test(llm, personas, body.variants, label=body.label or "A/B test")
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        test = ABTestStore(conn).create(result, render_ab_report(result))
        return _abtest_payload(test)

    # --------------------------------------------------------------- language
    @app.get("/api/language")
    def language(conn: ConnDep, sentiment: str | None = None) -> list[dict[str, Any]]:
        """List language-bank phrases (verbatim consumer words), oldest first."""
        return LanguageStore(conn).list(sentiment=sentiment)

    # --------------------------------------------------------------- concepts
    @app.get("/api/concepts")
    def concepts(conn: ConnDep, persona_id: str | None = None) -> list[dict[str, Any]]:
        """List Nora's Instagram concepts newest first, with the target persona's name."""
        names = {persona.id: persona.name for persona in PersonaStore(conn).list()}
        return [
            {**concept, "persona_name": names.get(concept["persona_id"])}
            for concept in ConceptStore(conn).list(persona_id)
        ]

    # ---------------------------------------------------------------- studies
    @app.get("/api/studies")
    def studies(conn: ConnDep) -> list[dict[str, Any]]:
        """List studies with panel size, transcript count, and report flag."""
        report_store = ReportStore(conn)
        transcript_store = TranscriptStore(conn)
        result: list[dict[str, Any]] = []
        for study in StudyStore(conn).list():
            transcripts = transcript_store.list_by_study(study.id)
            result.append(
                {
                    "id": study.id,
                    "kind": study.kind,
                    "goal": study.goal,
                    "status": study.status,
                    "created_at": study.created_at,
                    "persona_count": len(study.persona_ids),
                    "transcript_count": len(transcripts),
                    "has_report": report_store.latest_for_study(study.id) is not None,
                }
            )
        return _newest_first(result)

    @app.get("/api/studies/{study_id}")
    def study_detail(study_id: str, conn: ConnDep) -> dict[str, Any]:
        """Return a study with its transcripts, or 404 when unknown."""
        study = StudyStore(conn).get(study_id)
        if study is None:
            raise HTTPException(status_code=404, detail=f"study not found: {study_id}")
        transcripts = TranscriptStore(conn).list_by_study(study.id)
        persona_store = PersonaStore(conn)
        report_store = ReportStore(conn)
        names: dict[str, str] = {}
        for persona_id in study.persona_ids:
            persona = persona_store.get(persona_id)
            if persona is not None:
                names[persona_id] = persona.name
        study_theme_rows = ThemeStore(conn).list_by_study(study.id)
        coverage: list[dict[str, Any]] = []
        raw_unanswered: list[int] = []
        for index, question in enumerate(study.research_questions):
            mapped = [t for t in study_theme_rows if index in t.research_question_ids]
            coverage.append({"index": index, "question": question, "theme_count": len(mapped)})
            if not mapped:
                raw_unanswered.append(index)
        if not study.research_questions:
            mapping_status = "none"
        else:
            mapping_status = (study.meta or {}).get("question_mapping", "unavailable")
        # Only a completed mapping yields real gaps. When mapping is unavailable the
        # gap list is null (unknown), never a full sweep of every question, so a
        # failed mapping cannot masquerade as "every question is an evidence gap".
        if mapping_status == "complete":
            unanswered: list[int] | None = raw_unanswered
        elif mapping_status == "none":
            unanswered = []
        else:
            unanswered = None
        return {
            "study": {
                "id": study.id,
                "kind": study.kind,
                "goal": study.goal,
                "status": study.status,
                "created_at": study.created_at,
                "guide": study.guide,
                "persona_ids": study.persona_ids,
                "persona_count": len(study.persona_ids),
                "transcript_count": len(transcripts),
                "interviewed_persona_count": len({t.persona_id for t in transcripts}),
                "has_report": report_store.latest_for_study(study.id) is not None,
                "meta": study.meta or {},
                "research_questions": list(study.research_questions),
                "research_question_coverage": coverage,
                "unanswered_research_questions": unanswered,
                "research_question_mapping": mapping_status,
            },
            "transcripts": [
                {
                    "id": transcript.id,
                    "persona_id": transcript.persona_id,
                    "persona_name": names.get(transcript.persona_id, transcript.persona_id),
                    "turns": transcript.turns,
                    "status": transcript.status,
                }
                for transcript in transcripts
            ],
        }

    @app.get("/api/studies/{study_id}/themes")
    def study_themes(study_id: str, conn: ConnDep) -> list[dict[str, Any]]:
        """Return the coded themes for a study, deduped by theme id.

        First occurrence of each theme id wins, guarding the UI against
        duplicate-theme rendering whether the duplication comes from the data
        or the query. Decision-readiness breadth is measured against the
        personas actually interviewed (distinct persona ids in the transcripts),
        never the enrolled roster, so an enrolled-but-not-interviewed persona
        cannot dilute a finding that was universal among the interviewed synthetic personas.
        """
        interviewed = {
            transcript.persona_id for transcript in TranscriptStore(conn).list_by_study(study_id)
        }
        n_personas = len(interviewed)
        result: list[dict[str, Any]] = []
        seen: set[str] = set()
        for theme in ThemeStore(conn).list_by_study(study_id):
            if theme.id in seen:
                continue
            seen.add(theme.id)
            tier = readiness_tier(theme.support, theme.agreement, n_personas)
            result.append(
                {
                    "id": theme.id,
                    "label": theme.label,
                    "description": theme.description,
                    "support": theme.support,
                    "agreement": theme.agreement,
                    "quotes": theme.quotes,
                    "research_question_ids": theme.research_question_ids,
                    "decision_readiness": tier,
                    "decision_readiness_label": readiness_label(tier),
                }
            )
        return result

    @app.get("/api/studies/{study_id}/report")
    def study_report(study_id: str, conn: ConnDep) -> dict[str, Any]:
        """Return the latest report for a study, or 404 when none exists."""
        report = ReportStore(conn).latest_for_study(study_id)
        if report is None:
            raise HTTPException(status_code=404, detail=f"no report for study: {study_id}")
        return {
            "id": report.id,
            "markdown": report.markdown,
            "created_at": report.created_at,
        }

    # ----------------------------------------------------------- deliverables
    @app.get("/api/deliverables")
    def deliverables(conn: ConnDep) -> list[dict[str, Any]]:
        """List deliverables newest first with decision readiness and gate verdict."""
        result: list[dict[str, Any]] = []
        for deliverable in DeliverableStore(conn).list():
            gate = deliverable.gate or {}
            meta = deliverable.meta or {}
            result.append(
                {
                    "id": deliverable.id,
                    "kind": deliverable.kind,
                    "created_at": deliverable.created_at,
                    "verdict": gate.get("verdict"),
                    "composite": gate.get("composite"),
                    "decision_readiness": gate.get("decision_readiness"),
                    "decision_readiness_reasons": gate.get("decision_readiness_reasons") or [],
                    "revision_of": meta.get("revision_of"),
                }
            )
        return _newest_first(result)

    # ------------------------------------------------------------------- deck
    hunting: set[str] = set()

    def _visuals(conn: Any) -> dict[str, Any] | None:
        """Pictures for the deck; the first ask starts a background hunt."""
        path = app.state.config.project_dir
        visuals = _project_meta(path).get("visuals")
        # Older projects never read the brand's own site: read it once (free).
        read = (visuals or {}).get("official") or {}
        stale = visuals is None or read.get("version") != OFFICIAL_VERSION
        if stale and str(path) not in hunting:
            brief = BriefStore(conn).latest()
            if brief is not None:
                hunting.add(str(path))
                company = brief.company.split(":")[0].strip()
                urls = [e.url for e in EvidenceStore(conn).recent(30) if e.url]
                threading.Thread(
                    target=_hunt_visuals, args=(path, company, urls, hunting), daemon=True
                ).start()
        return visuals

    @app.get("/api/deck")
    def deck(conn: ConnDep) -> dict[str, Any]:
        """The latest research as slides with chart data (counted in code)."""
        meta = _project_meta(app.state.config.project_dir)
        visuals = _visuals(conn)
        site_logo = (meta.get("brand") or {}).get("logo")
        if visuals and site_logo and not (visuals.get("portfolio") or {}).get("logo"):
            # Not on Wikidata (newer brands): the logo from its own website.
            portfolio = {**(visuals.get("portfolio") or {}), "logo": site_logo}
            visuals = {**visuals, "portfolio": portfolio}
        data = build_deck(conn, visuals, market=meta.get("market"))
        data["visuals_ready"] = meta.get("visuals") is not None
        return data

    @app.post("/api/deck/visuals")
    def deck_visuals_refresh(conn: ConnDep) -> dict[str, Any]:
        """Hunt for the company's pictures again (no model calls)."""
        path = app.state.config.project_dir
        brief = BriefStore(conn).latest()
        if brief is None:
            raise HTTPException(status_code=404, detail="no research yet")
        if str(path) not in hunting:
            hunting.add(str(path))
            urls = [e.url for e in EvidenceStore(conn).recent(30) if e.url]
            threading.Thread(
                target=_hunt_visuals,
                args=(path, brief.company.split(":")[0].strip(), urls, hunting),
                daemon=True,
            ).start()
        return {"started": True}

    @app.get("/api/export/deck.pptx")
    def deck_pptx(conn: ConnDep) -> Response:
        """Cleo's PowerPoint of the deck, with native editable charts."""
        stored = _project_meta(app.state.config.project_dir)
        data = build_deck(conn, stored.get("visuals"), market=stored.get("market"))
        if not data["slides"]:
            raise HTTPException(status_code=404, detail="no research yet to present")
        name = _slugify(data["company"] or "agora") or "agora"
        brand = _project_meta(app.state.config.project_dir).get("brand") or {}
        return Response(
            render_pptx(data, accent=brand.get("accent_text"), fill=brand.get("accent")),
            media_type=PPTX_MEDIA_TYPE,
            headers={"Content-Disposition": f'attachment; filename="{name}-research.pptx"'},
        )

    @app.get("/api/export/deliverables/{deliverable_id}.docx")
    def deliverable_docx(deliverable_id: str, conn: ConnDep) -> Response:
        """Cleo's Word copy of one deliverable."""
        deliverable = DeliverableStore(conn).get(deliverable_id)
        if deliverable is None:
            raise HTTPException(status_code=404, detail=f"deliverable not found: {deliverable_id}")
        title = deliverable.kind.replace("_", " ").title()
        filename = f"{deliverable.kind}-{deliverable.id}.docx"
        return Response(
            render_docx(title, deliverable.markdown),
            media_type=DOCX_MEDIA_TYPE,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @app.get("/api/export/brief.docx")
    def brief_docx(conn: ConnDep) -> Response:
        """Cleo's Word copy of the latest brief."""
        brief = BriefStore(conn).latest()
        if brief is None:
            raise HTTPException(status_code=404, detail="no briefs found")
        name = _slugify(brief.company.split(":")[0]) or "brief"
        return Response(
            render_docx(f"Market brief: {brief.company}", brief.markdown),
            media_type=DOCX_MEDIA_TYPE,
            headers={"Content-Disposition": f'attachment; filename="{name}-brief.docx"'},
        )

    @app.get("/api/deliverables/{deliverable_id}")
    def deliverable_detail(deliverable_id: str, conn: ConnDep) -> dict[str, Any]:
        """Return one deliverable in full, or 404 when it is unknown."""
        deliverable = DeliverableStore(conn).get(deliverable_id)
        if deliverable is None:
            raise HTTPException(status_code=404, detail=f"deliverable not found: {deliverable_id}")
        gate = deliverable.gate or {}
        meta = deliverable.meta or {}
        return {
            "id": deliverable.id,
            "kind": deliverable.kind,
            "created_at": deliverable.created_at,
            "verdict": gate.get("verdict"),
            "composite": gate.get("composite"),
            "decision_readiness": gate.get("decision_readiness"),
            "decision_readiness_reasons": gate.get("decision_readiness_reasons") or [],
            "revision_of": meta.get("revision_of"),
            "study_id": deliverable.study_id,
            "markdown": deliverable.markdown,
            "gate": gate,
            "meta": meta,
        }

    # ---------------------------------------------------------------- pulses
    @app.get("/api/pulses")
    def pulses(conn: ConnDep) -> list[dict[str, Any]]:
        """List social pulses newest first with relevance and directional flag."""
        result: list[dict[str, Any]] = []
        for pulse in SocialPulseStore(conn).list():
            stats = pulse.stats or {}
            result.append(
                {
                    "id": pulse.id,
                    "query": pulse.query,
                    "window_days": pulse.window_days,
                    "created_at": pulse.created_at,
                    "total_relevant": stats.get("total_mentions_deduped"),
                    "directional": bool(stats.get("directional")),
                }
            )
        return _newest_first(result)

    @app.get("/api/pulses/{pulse_id}")
    def pulse_detail(pulse_id: str, conn: ConnDep) -> dict[str, Any]:
        """Return one social pulse in full, or 404 when it is unknown."""
        pulse = SocialPulseStore(conn).get(pulse_id)
        if pulse is None:
            raise HTTPException(status_code=404, detail=f"pulse not found: {pulse_id}")
        return {
            "id": pulse.id,
            "query": pulse.query,
            "compare_query": pulse.compare_query,
            "window_days": pulse.window_days,
            "created_at": pulse.created_at,
            "stats": pulse.stats or {},
            "markdown": pulse.markdown,
            "evidence_ids": pulse.evidence_ids or [],
            "meta": pulse.meta or {},
        }

    # ------------------------------------------------------------ validations
    @app.get("/api/validations")
    def validations(conn: ConnDep) -> list[dict[str, Any]]:
        """List validations newest first with the honest, power-aware verdict.

        The raw ``same_distribution`` boolean is always accompanied by the
        power-aware ``verdict`` and the effective sample sizes, so a small-n
        non-rejection is never presentable as a bare "match".
        """
        result: list[dict[str, Any]] = []
        for validation in ValidationStore(conn).list():
            meta = validation.meta or {}
            result.append(
                {
                    "id": validation.id,
                    "question": validation.question,
                    "created_at": validation.created_at,
                    "verdict": meta.get("verdict"),
                    "interpretation": meta.get("interpretation"),
                    "same_distribution": validation.same_distribution,
                    "n_simulated": validation.n_simulated,
                    "n_real": validation.n_real,
                    "effect_size": meta.get("effect_size"),
                    "ks_pvalue": validation.ks_pvalue,
                }
            )
        return _newest_first(result)

    @app.get("/api/validations/{validation_id}")
    def validation_detail(validation_id: str, conn: ConnDep) -> dict[str, Any]:
        """Return one validation in full, or 404 when it is unknown."""
        validation = ValidationStore(conn).get(validation_id)
        if validation is None:
            raise HTTPException(status_code=404, detail=f"validation not found: {validation_id}")
        meta = validation.meta or {}
        return {
            "id": validation.id,
            "project_id": validation.project_id,
            "question": validation.question,
            "scale_min": validation.scale_min,
            "scale_max": validation.scale_max,
            "simulated_responses": validation.simulated_responses,
            "real_responses": validation.real_responses,
            "t_stat": validation.t_stat,
            "t_pvalue": validation.t_pvalue,
            "ks_stat": validation.ks_stat,
            "ks_pvalue": validation.ks_pvalue,
            "same_distribution": validation.same_distribution,
            "n_simulated": validation.n_simulated,
            "n_real": validation.n_real,
            "verdict": meta.get("verdict"),
            "interpretation": meta.get("interpretation"),
            "effect_size": meta.get("effect_size"),
            "created_at": validation.created_at,
            "meta": meta,
        }

    # --------------------------------------------------------------- projects
    def _remember_active(path: Path) -> None:
        """Keep the company in use across restarts."""
        if not remember_active:
            return
        with contextlib.suppress(OSError):
            (app.state.workspace / ACTIVE_FILE).write_text(path.name, encoding="utf-8")

    def _known_projects() -> list[Path]:
        """Every project the UI knows: the workspace's projects plus the start one."""
        found = set(app.state.projects)
        root: Path = app.state.workspace
        if root.is_dir():
            found |= {child.resolve() for child in root.iterdir() if _is_project(child)}
        return sorted(found, key=lambda path: path.name.lower())

    def _project_row(path: Path) -> dict[str, Any]:
        active = path.resolve() == app.state.config.project_dir.resolve()
        conn = connect(path / "agora.db")
        try:
            brief = BriefStore(conn).latest()
            evidence = EvidenceStore(conn).count()
            personas = sum(1 for p in PersonaStore(conn).list() if p.status == "active")
        finally:
            conn.close()
        meta = _project_meta(path)
        job = JOBS.get(meta["job_id"]) if meta.get("job_id") else None
        return {
            "id": path.name,
            "company": display_name(
                (brief.company if brief is not None else None) or meta.get("company") or path.name
            ),
            "active": active,
            "evidence": evidence,
            "personas": personas,
            "has_brief": brief is not None,
            "job_id": meta.get("job_id"),
            "job_status": job["status"] if job else None,
            "created_at": meta.get("created_at"),
        }

    def _find_project(project_id: str) -> Path:
        for path in _known_projects():
            if path.name == project_id:
                return path
        raise HTTPException(status_code=404, detail=f"project not found: {project_id}")

    @app.get("/api/projects")
    def projects() -> list[dict[str, Any]]:
        """List every company the UI knows, the active one flagged."""
        # Hidden companies stay on disk and can be brought back from project.json.
        return [
            _project_row(path)
            for path in _known_projects()
            if not _project_meta(path).get("hidden")
            or path.resolve() == app.state.config.project_dir.resolve()
        ]

    @app.post("/api/projects")
    def project_start(body: ProjectRequest) -> dict[str, Any]:
        """Start researching a company: new project, made active, foundation in the background.

        Only the name is needed. A default research goal is used, and the
        research runs as a background job (web search, brief, frameworks).
        Starting a name that already exists switches to it instead.
        """
        company = display_name(" ".join(body.company.split()))
        if not company or len(company) > 120:
            raise HTTPException(status_code=400, detail="company must be 1 to 120 characters")
        slug = _slugify(company)
        if not slug:
            raise HTTPException(status_code=400, detail="company needs letters or numbers")
        for path in _known_projects():
            if path.name == slug:
                app.state.config = Config.load(path)
                _remember_active(path)
                return _project_row(path)
        path = (app.state.workspace / slug).resolve()
        path.mkdir(parents=True, exist_ok=True)
        new_config = Config.load(path)
        new_config.save()
        connect(new_config.db_path).close()
        market = " ".join((body.market or "").split())[:60] or None
        focus = " ".join((body.focus or "").split())[:80] or None
        horizon = body.horizon if body.horizon in ("immediate", "overarching") else None
        goal = body.goal or DEFAULT_RESEARCH_GOAL.format(company=company)
        if focus:
            goal = f"{goal}, focused on {focus}"
        if market:
            goal = f"{goal}, in {market}"
        argv = ["foundation", "--company", company, "--goal", goal, "--personas", "5"]
        argv += _brief_flags(market, horizon, focus)
        record = JOBS.create(argv, path)
        _write_project_meta(
            path,
            {
                "company": company,
                "goal": goal,
                "market": market,
                "horizon": horizon,
                "focus": focus,
                "job_id": record["id"],
                "created_at": utcnow(),
            },
        )
        app.state.projects.add(path)
        app.state.config = new_config
        _remember_active(path)
        # The look can be read while the research runs; failures just leave the default.
        threading.Thread(
            target=_quiet_brand, args=(path, company), daemon=True, name="agora-brand"
        ).start()
        return _project_row(path)

    @app.post("/api/research/update")
    def research_update(body: ResearchUpdateRequest, conn: ConnDep) -> dict[str, Any]:
        """Bring the active project up to the current standard (uses AI credits).

        Searches again, rewrites the frameworks and the storyline. Customers are
        kept when there are enough of them, so their chats and posts still apply.
        """
        path = app.state.config.project_dir
        meta = _project_meta(path)
        brief = BriefStore(conn).latest()
        company = meta.get("company") or (brief.company.split(":")[0].strip() if brief else None)
        if not company:
            raise HTTPException(status_code=404, detail="no research yet to update")
        market = " ".join((body.market or "").split())[:60] or meta.get("market")
        focus = " ".join((body.focus or "").split())[:80] or meta.get("focus")
        horizon = meta.get("horizon")
        if body.horizon in ("immediate", "overarching"):
            horizon = body.horizon
        active = sum(1 for p in PersonaStore(conn).list() if p.status == "active")
        goal = meta.get("goal") or DEFAULT_RESEARCH_GOAL.format(company=company)
        argv = ["foundation", "--company", company, "--goal", goal]
        argv += ["--personas", "0" if active >= 3 else "5", *_brief_flags(market, horizon, focus)]
        if body.reuse_sources:
            argv.append("--skip-search")
        record = JOBS.create(argv, path)
        _update_project_meta(
            path, company=company, market=market, horizon=horizon, focus=focus, job_id=record["id"]
        )
        return _project_row(path)

    @app.post("/api/research/look-up")
    def research_look_up(body: AskRequest, conn: ConnDep) -> dict[str, Any]:
        """Any agent can check a fact on the web: search, keep what's found, then answer."""
        config = app.state.config
        brief = BriefStore(conn).latest()
        company = brief.company.split(":")[0].strip() if brief else ""

        def search(question: str, domains: list[str] | None) -> list[Any]:
            found = search_web(
                question,
                limit=6,
                model=config.api_model_for("analyst"),
                allowed_domains=domains,
                question=True,
            )
            return apply_quality_policy(found, brand=company)[0]

        if web_search_requirements_error() is None:
            find_facts(conn, [{"question": body.question, "domains": []}], search)
        try:
            return ask_juno(build_llm(config, conn), conn, body.question, room=body.room)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    @app.post("/api/map/research")
    def map_research() -> dict[str, Any]:
        """Find evidence behind the positioning map and redraw it (uses AI credits)."""
        path = app.state.config.project_dir
        market = _project_meta(path).get("market")
        argv = ["map-research", *(["--market", market] if market else [])]
        return {"job_id": JOBS.create(argv, path)["id"]}

    @app.get("/api/range-lines")
    def range_lines(company: str) -> dict[str, Any]:
        """A company's product lines, to offer as a focus. Free: no model, no credits."""
        name = " ".join(company.split())[:120]
        if not name:
            return {"lines": []}
        try:
            portfolio = brand_portfolio(name, max_products=30)
        except Exception:  # noqa: BLE001 - suggestions only; typing still works
            return {"lines": []}
        products = [p for p in portfolio.get("products") or [] if p.get("name")]
        return {"lines": [line["name"] for line in product_lines(products)][:10]}

    @app.post("/api/ask")
    def ask(body: AskRequest, conn: ConnDep) -> dict[str, Any]:
        """Juno answers a question about the active company's research, with sources."""
        question = body.question.strip()
        if not question:
            raise HTTPException(status_code=400, detail="ask a question")
        try:
            return ask_juno(build_llm(app.state.config, conn), conn, question, room=body.room)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    @app.get("/api/collabs")
    def collabs() -> dict[str, Any]:
        """Nora's saved creator-collaboration ideas for the active company."""
        return load_collabs(app.state.config.project_dir)

    @app.post("/api/collabs/small")
    def collabs_small(conn: ConnDep) -> dict[str, Any]:
        """Add micro and nano creators, only those web coverage names (uses AI credits)."""
        config = app.state.config
        if web_search_requirements_error() is not None:
            raise HTTPException(status_code=422, detail="needs an API key for web search")

        def search(question: str) -> list[Any]:
            return search_web(
                question, limit=6, model=config.api_model_for("analyst"), question=True
            )

        return add_small_creators(
            build_llm(config, conn),
            conn,
            config.project_dir,
            search,
            _project_meta(config.project_dir).get("market"),
        )

    @app.post("/api/collabs")
    def collabs_draft(conn: ConnDep) -> dict[str, Any]:
        """Draft new creator ideas with Nora (uses the model) and save them."""
        try:
            config = app.state.config
            search = None
            if web_search_requirements_error() is None:

                def search(question: str) -> list[Any]:
                    return search_web(
                        question, limit=5, model=config.api_model_for("analyst"), question=True
                    )

            return draft_collabs(
                build_llm(config, conn),
                conn,
                config.project_dir,
                search,
                _project_meta(config.project_dir).get("market"),
            )
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    @app.get("/api/persona-report")
    def persona_report(conn: ConnDep) -> dict[str, Any]:
        """Cleo's saved report on the persona interviews, plus how many have happened."""
        talked = persona_transcripts(conn)
        return {
            "report": load_report(app.state.config.project_dir),
            "personas_interviewed": len(talked),
            "exchanges": sum(
                1 for turns in talked.values() for t in turns if t["role"] == "persona"
            ),
        }

    @app.post("/api/persona-report")
    def persona_report_draft(conn: ConnDep) -> dict[str, Any]:
        """Write the report from every chat and call so far (uses the model)."""
        try:
            return draft_report(
                build_llm(app.state.config, conn), conn, app.state.config.project_dir
            )
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    @app.get("/api/export/persona-report.docx")
    def persona_report_docx() -> Response:
        """Cleo's Word copy of the persona report."""
        report = load_report(app.state.config.project_dir)
        if report is None:
            raise HTTPException(status_code=404, detail="no persona report yet")
        title = f"Persona interview report: {report['company']}"
        return Response(
            render_docx(title, report["markdown"]),
            media_type=DOCX_MEDIA_TYPE,
            headers={"Content-Disposition": 'attachment; filename="persona-report.docx"'},
        )

    @app.get("/api/brand")
    def brand(conn: ConnDep) -> dict[str, Any]:
        """The active company's look (accent colour, fonts, logo), or {} if not read yet."""
        return _project_meta(app.state.config.project_dir).get("brand") or {}

    @app.post("/api/brand")
    def brand_refresh(body: BrandRequest, conn: ConnDep) -> dict[str, Any]:
        """Read the company's website now (or the one given) and adopt its look."""
        project = app.state.config.project_dir
        latest = BriefStore(conn).latest()
        company = (
            latest.company if latest else _project_meta(project).get("company") or project.name
        )
        website = (body.website or "").strip() or None
        if website and not website.startswith(("http://", "https://")):
            website = f"https://{website}"
        try:
            return _learn_brand(project, company.split(":")[0].strip(), website)
        except BrandFetchError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error

    @app.post("/api/projects/{project_id}/activate")
    def project_activate(project_id: str) -> dict[str, Any]:
        """Make a known project the one every other endpoint reads."""
        path = _find_project(project_id)
        app.state.config = Config.load(path)
        _remember_active(path)
        meta = _project_meta(path)
        # Colours guessed by an older version are read again from the logo (free).
        if (meta.get("brand") or {}).get("palette_from") not in ("logo", "site", "products"):
            db = connect(path / "agora.db")
            try:
                latest = BriefStore(db).latest()
            finally:
                db.close()
            company = latest.company.split(":")[0].strip() if latest else meta.get("company")
            threading.Thread(
                target=_quiet_brand, args=(path, company), daemon=True, name="agora-brand"
            ).start()
        return _project_row(path)

    # ------------------------------------------------------------------ jobs
    @app.post("/api/jobs")
    def create_job(body: JobRequest) -> dict[str, Any]:
        """Validate an argv and launch a background pipeline job."""
        argv = list(body.argv)
        is_valid, error_msg = _validate_argv_schema(argv)
        if not is_valid:
            raise HTTPException(status_code=400, detail=error_msg)
        record = JOBS.create(argv, app.state.config.project_dir)
        return {"id": record["id"], "argv": record["argv"], "status": record["status"]}

    @app.get("/api/jobs")
    def list_jobs() -> list[dict[str, Any]]:
        """Return every job newest first."""
        return JOBS.list()

    @app.get("/api/jobs/{job_id}")
    def job_detail(job_id: str) -> dict[str, Any]:
        """Return one job record, or 404 when it is unknown."""
        record = JOBS.get(job_id)
        if record is None:
            raise HTTPException(status_code=404, detail=f"job not found: {job_id}")
        return record

    register_voice_routes(app)
    register_source_routes(app)
    register_post_routes(app)
    register_persona_routes(app, JOBS)
    register_experiment_routes(app, JOBS)
    register_customer_routes(app)

    # ---------------------------------------------------------- static / SPA
    dist_dir = _resolve_dist_dir()
    if dist_dir is not None:
        assets_dir = dist_dir / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        def spa_fallback(full_path: str) -> FileResponse:
            """Serve a real static file or fall back to ``index.html``.

            The candidate is resolved and confined to ``dist_dir`` so a
            crafted path such as ``//etc/passwd`` or ``../../secret`` can never
            escape the built frontend directory.
            """
            if full_path.startswith("api"):
                raise HTTPException(status_code=404, detail="not found")
            candidate = (dist_dir / full_path).resolve()
            root = dist_dir.resolve()
            if full_path and root in candidate.parents and candidate.is_file():
                return FileResponse(str(candidate))
            # Never cached: it names the current build, so a refresh always gets it.
            return FileResponse(str(root / "index.html"), headers={"Cache-Control": "no-store"})

    if auto_prime:
        threading.Thread(
            target=_prime_loop, args=(config,), daemon=True, name="agora-prime"
        ).start()

    return app
