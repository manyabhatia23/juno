"""Research-grounded marketing deliverables and a persona panel-test loop.

This module turns Agora's research objects (a cited brief, calibrated personas,
and coded themes) into downstream marketing artifacts, and loops a drafted
artifact back through the persona panel for a simulated reaction test.

``generate_deliverable`` runs a context-loading gate first: it refuses to draft
an artifact until the inputs that artifact depends on are present, raising
:class:`MissingContextError` with the list of missing input names. Each
deliverable is produced by exactly one LLM call (``role="writer"``) against the
kind's prompt template, with every untrusted interpolation (the brief, theme
quotes, and persona profiles) wrapped by :func:`agora.prompting.fence_data` and
paired with the standing untrusted-content instruction. The research
limitations disclaimer is appended in code so the model can never drop it.

``panel_test`` builds a fixed five-question reaction guide (with the artifact
fenced inside the first question), runs it through the interview and analysis
pipeline, and persists the resulting study, themes, and report.

The context-loading-gate idea is a reimplementation (no copied text) of the
pre-flight input check common to marketing-skill libraries; prompt content is
adapted with attribution inside each template file.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence

from agora.llm.base import LLM
from agora.pipeline.analysis import code_transcripts, saturation_curve
from agora.pipeline.interview import run_study
from agora.pipeline.report import LIMITATIONS_MD, write_report
from agora.prompting import UNTRUSTED_RULES, fence_data, render_prompt
from agora.store.insights import ReportStore, ThemeStore
from agora.store.studies import StudyStore
from agora.types import Brief, Deliverable, Persona, Report, Study, Theme, new_id

KINDS: tuple[str, ...] = ("positioning", "messaging", "icp", "gtm", "context_pack")

# Which research inputs each deliverable kind requires before it can be drafted.
_REQUIRED_CONTEXT: dict[str, tuple[str, ...]] = {
    "positioning": ("brief", "personas", "themes"),
    "messaging": ("brief", "themes"),
    "icp": ("brief", "personas"),
    "gtm": ("brief",),
    "context_pack": ("brief", "personas", "themes"),
}

_MAX_QUOTES_PER_THEME = 3


class MissingContextError(ValueError):
    """Raised when a deliverable is requested without its required inputs.

    Parameters
    ----------
    missing : list[str]
        Names of the required inputs that were absent, in the fixed order
        ``brief``, ``personas``, ``themes``, e.g. ``["brief", "themes"]``.
    """

    def __init__(self, missing: list[str]) -> None:
        self.missing = missing
        super().__init__(f"missing required context: {', '.join(missing)}")


def _persona_digest(persona: Persona) -> str:
    """Render a compact one-block digest of a persona profile.

    Parameters
    ----------
    persona : Persona
        The persona to summarize.

    Returns
    -------
    str
        A short readable digest naming the persona and, when present in the
        profile, role, age, goals, frustrations, values, vocabulary, and
        behaviors (each list truncated to the first three items).
    """
    profile = persona.profile
    lines = [f"Persona: {persona.name}"]
    occupation = profile.get("occupation")
    if isinstance(occupation, dict):
        title = str(occupation.get("title", "")).strip()
    else:
        title = str(occupation or "").strip()
    if title:
        lines.append(f"Role: {title}")
    age = profile.get("age")
    if age:
        lines.append(f"Age: {age}")
    for key in ("goals", "frustrations", "values", "vocabulary", "behaviors"):
        value = profile.get(key)
        if isinstance(value, (list, tuple)) and value:
            items = "; ".join(str(item) for item in value[:3])
            lines.append(f"{key.title()}: {items}")
        elif isinstance(value, str) and value.strip():
            lines.append(f"{key.title()}: {value.strip()}")
    return "\n".join(lines)


def render_personas(personas: Sequence[Persona]) -> str:
    """Render personas as compact profile digests for a prompt.

    Parameters
    ----------
    personas : Sequence[Persona]
        Personas to render.

    Returns
    -------
    str
        One digest block per persona, or a placeholder when none are given.
    """
    if not personas:
        return "No personas were provided."
    return "\n\n".join(_persona_digest(persona) for persona in personas)


def render_themes(themes: Sequence[Theme], personas: Sequence[Persona]) -> str:
    """Render themes with agreement, support, and up to three verbatim quotes.

    Parameters
    ----------
    themes : Sequence[Theme]
        Coded themes to render.
    personas : Sequence[Persona]
        Personas used to resolve each quote's persona name.

    Returns
    -------
    str
        One block per theme (label, agreement, support, description, and up to
        three cited quotes), or a placeholder when no themes are given.
    """
    if not themes:
        return "No themes were provided."
    persona_names = {persona.id: persona.name for persona in personas}
    blocks: list[str] = []
    for theme in themes:
        lines = [
            f"Theme: {theme.label}",
            f"Agreement: {theme.agreement:.0%}; Support: {theme.support} persona(s)",
        ]
        if theme.description:
            lines.append(f"Description: {theme.description}")
        for quote in theme.quotes[:_MAX_QUOTES_PER_THEME]:
            text = str(quote.get("text", "")).strip()
            if not text:
                continue
            persona_id = quote.get("persona_id", "")
            name = persona_names.get(persona_id, persona_id or "unknown")
            lines.append(f'- "{text}" ({name})')
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def generate_deliverable(
    llm: LLM,
    kind: str,
    brief: Brief | None,
    personas: Sequence[Persona],
    themes: Sequence[Theme],
    *,
    product_name: str | None = None,
) -> Deliverable:
    """Draft one research-grounded marketing deliverable in a single LLM call.

    A context-loading gate runs first and raises :class:`MissingContextError`
    (before any LLM call) when a required input for ``kind`` is absent. On
    success, exactly one ``role="writer"`` call renders the kind's template with
    the fenced brief, themes, and personas plus the standing untrusted-content
    rules, and the research limitations disclaimer is appended in code.

    Parameters
    ----------
    llm : LLM
        Completion backend; the writing call uses ``role="writer"``.
    kind : str
        One of :data:`KINDS`.
    brief : Brief or None
        The cited market brief; required for every kind.
    personas : Sequence[Persona]
        Calibrated personas; required for ``positioning``, ``icp``, and
        ``context_pack``.
    themes : Sequence[Theme]
        Coded themes; required for ``positioning``, ``messaging``, and
        ``context_pack``.
    product_name : str or None, optional
        Product name for the templates; falls back to the brief's company.

    Returns
    -------
    Deliverable
        The drafted deliverable, with an empty gate and provenance recorded in
        ``meta`` (brief id, persona ids, theme ids, product name).

    Raises
    ------
    ValueError
        If ``kind`` is not one of :data:`KINDS`.
    MissingContextError
        If a required input for ``kind`` is missing.
    """
    if kind not in KINDS:
        raise ValueError(f"unknown deliverable kind {kind!r}; expected one of {KINDS}")

    available = {
        "brief": brief is not None,
        "personas": bool(personas),
        "themes": bool(themes),
    }
    missing = [name for name in _REQUIRED_CONTEXT[kind] if not available[name]]
    if missing:
        raise MissingContextError(missing)

    if brief is None:  # pragma: no cover - guaranteed present by the gate above
        raise MissingContextError(["brief"])
    resolved_name = product_name or brief.company

    prompt = render_prompt(
        f"deliverable_{kind}",
        untrusted_rules=UNTRUSTED_RULES,
        brief=fence_data(brief.markdown, "BRIEF"),
        themes=fence_data(render_themes(themes, personas), "THEMES"),
        personas=fence_data(render_personas(personas), "PERSONAS"),
        product_name=resolved_name,
    )
    written = llm.complete_json(prompt, role="writer", required_keys=("markdown",))
    markdown = ""
    if isinstance(written, dict):
        markdown = str(written.get("markdown", "")).strip()
    markdown = f"{markdown}\n\n{LIMITATIONS_MD.strip()}\n"

    return Deliverable(
        id=new_id("del"),
        kind=kind,
        markdown=markdown,
        study_id=None,
        gate={},
        meta={
            "brief_id": brief.id,
            "persona_ids": [persona.id for persona in personas],
            "theme_ids": [theme.id for theme in themes],
            "product_name": resolved_name,
        },
    )


def panel_test(
    llm: LLM,
    conn: sqlite3.Connection,
    artifact_markdown: str,
    personas: Sequence[Persona],
    *,
    goal: str = "Reaction test",
    runs: int = 2,
    max_probes: int = 1,
) -> tuple[Study, list[Theme], Report]:
    """Loop a drafted artifact back through the persona panel for a reaction test.

    A fixed five-question reaction guide is built from ``panel_test_guide.md``
    (first impression; clarity in the persona's own words; believability and
    specific doubts; strongest objection; would-you-act and what would stop
    them), with the artifact fenced inside the first question. The guide is run
    as an interview study across ``personas``; the transcripts are coded into
    themes, a saturation curve is computed, a report is written, and the study,
    themes, and report are persisted.

    Parameters
    ----------
    llm : LLM
        Completion backend passed through interview, coding, and report stages.
    conn : sqlite3.Connection
        Open connection with the Agora schema applied.
    artifact_markdown : str
        The marketing artifact under test; fenced inside the first question.
    personas : Sequence[Persona]
        The panel of calibrated personas to react to the artifact.
    goal : str, optional
        Study goal, by default ``"Reaction test"``.
    runs : int, optional
        Independent coding passes for theme extraction, by default ``2``.
    max_probes : int, optional
        Maximum moderator probes per question, by default ``1``.

    Returns
    -------
    tuple[Study, list[Theme], Report]
        The persisted study, the coded themes, and the written report.
    """
    rendered = render_prompt(
        "panel_test_guide",
        untrusted_rules=UNTRUSTED_RULES,
        artifact=fence_data(artifact_markdown, "ARTIFACT"),
    )
    guide = [part.strip() for part in rendered.split("[[Q]]")[1:] if part.strip()]

    study = Study(
        id=new_id("stu"),
        kind="interview",
        goal=goal,
        guide=guide,
        persona_ids=[persona.id for persona in personas],
        meta={"panel_test": True},
    )
    StudyStore(conn).create(study)

    transcripts = run_study(llm, conn, study, personas, max_probes=max_probes)
    themes = code_transcripts(llm, study, transcripts, personas, runs=runs)
    saturation = saturation_curve(themes, [transcript.id for transcript in transcripts])
    report = write_report(llm, study, personas, themes, saturation)

    ThemeStore(conn).save_many(themes)
    ReportStore(conn).save(report)
    return study, themes, report
