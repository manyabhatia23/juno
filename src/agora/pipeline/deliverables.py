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

import hashlib
import sqlite3
from collections.abc import Sequence

from agora import provenance
from agora.llm.base import LLM
from agora.pipeline import assumptions
from agora.pipeline.analysis import code_transcripts, saturation_curve
from agora.pipeline.brief import format_evidence_snippets
from agora.pipeline.interview import run_study
from agora.pipeline.readiness import format_theme_reliability
from agora.pipeline.report import LIMITATIONS_MD, write_report
from agora.prompting import UNTRUSTED_RULES, fence_data, render_prompt
from agora.sources.citations import (
    cited_evidence_ids,
    label_consumer_reported,
    render_sources,
    resolver_from,
)
from agora.store.insights import ReportStore, ThemeStore
from agora.store.studies import StudyStore
from agora.types import Brief, Deliverable, Evidence, Persona, Report, Study, Theme, new_id

KINDS: tuple[str, ...] = (
    "positioning",
    "messaging",
    "icp",
    "gtm",
    "context_pack",
    "exec_memo",
    "market_sizing",
    "competitive_landscape",
    "swot",
    "pestle",
    "bcg",
    "perceptual_map",
    "ansoff",
    "brand_audit",
    "porter",
)

# Strategy frameworks drafted from desk research alone (brief plus evidence),
# so they can run before any persona or study exists. Gated on the marketing
# profile; BCG and perceptual map tables are rendered in code from JSON.
FRAMEWORK_KINDS: tuple[str, ...] = (
    "swot",
    "pestle",
    "bcg",
    "perceptual_map",
    "ansoff",
    "brand_audit",
    "porter",
)

FRAMEWORK_LIMITATIONS_MD = """## Limitations

This framework was drafted by an AI model from the brief and the evidence rows it
cites; it is desk research, not primary research. Every evidence tag (an `E:`
id in square brackets) points to a stored evidence row so each claim can be
checked against its source. Claims
marked `[assumption: ...]` and any "Not evidenced" gaps need validation before
they inform a high-stakes decision. Numbers in code-rendered tables are only as
good as the sources cited beside them.
"""

# Which research inputs each deliverable kind requires before it can be drafted.
_REQUIRED_CONTEXT: dict[str, tuple[str, ...]] = {
    "positioning": ("brief", "personas", "themes"),
    "messaging": ("brief", "themes"),
    "icp": ("brief", "personas", "themes"),
    "gtm": ("brief", "personas", "themes"),
    "context_pack": ("brief", "personas", "themes"),
    "exec_memo": ("brief", "personas", "themes"),
    "market_sizing": ("brief", "personas", "themes", "evidence"),
    "competitive_landscape": ("brief", "personas", "themes", "evidence"),
    **{kind: ("brief", "evidence") for kind in FRAMEWORK_KINDS},
}

_REQUIRED_KEYS: dict[str, tuple[str, ...]] = {
    "positioning": ("markdown",),
    "messaging": ("markdown",),
    "icp": ("markdown",),
    "gtm": ("markdown",),
    "context_pack": ("markdown",),
    "exec_memo": ("markdown", "assumptions"),
    "market_sizing": ("markdown", "sizing", "assumptions"),
    "competitive_landscape": (
        "markdown",
        "positioning_map",
        "capabilities",
        "battlecards",
        "assumptions",
    ),
    "swot": ("markdown",),
    "pestle": ("markdown",),
    "bcg": ("markdown", "bcg"),
    "perceptual_map": ("markdown", "perceptual_map"),
    "ansoff": ("markdown",),
    "brand_audit": ("markdown",),
    "porter": ("markdown",),
}

_MAX_QUOTES_PER_THEME = 3
_CHART_KEYS = ("positioning_map", "perceptual_map", "bcg")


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
    """Render themes with coder reliability, breadth, and up to three verbatim quotes.

    Parameters
    ----------
    themes : Sequence[Theme]
        Coded themes to render.
    personas : Sequence[Persona]
        Personas used to resolve each quote's persona name.

    Returns
    -------
    str
        One block per theme (label, coder reliability, synthetic breadth,
        description, and up to three cited quotes), or a placeholder when no
        themes are given.
    """
    if not themes:
        return "No themes were provided."
    persona_names = {persona.id: persona.name for persona in personas}
    blocks: list[str] = []
    for theme in themes:
        reliability = format_theme_reliability(theme.agreement)
        lines = [
            f"Theme: {theme.label}",
            f"{reliability[0].upper()}{reliability[1:]}; Breadth: {theme.support} persona(s)",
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


def render_evidence(evidence: Sequence) -> str:
    """Render evidence as tagged snippets with a trust-tier suffix per line.

    Delegates to :func:`agora.pipeline.brief.format_evidence_snippets`, appending
    a ``| trust: <tier>`` marker to each line via its ``suffix`` hook, and returns
    only the rendered block (not the id list) since deliverables accept evidence
    as optional context.

    Parameters
    ----------
    evidence : Sequence of Evidence
        Evidence items to include.

    Returns
    -------
    str
        The rendered snippet block, or a placeholder when empty.
    """
    block, _ = format_evidence_snippets(
        evidence,
        len(evidence),
        suffix=lambda item: f" | trust: {provenance.evidence_trust(item)}",
    )
    return block


_CONSULTING_KINDS = ("exec_memo", "market_sizing", "competitive_landscape")


def _assemble_structured(
    kind: str, written: dict, markdown: str, *, trust_by_id: dict[str, str] | None = None
) -> str:
    """Append code-rendered structured sections at the fixed skeleton positions.

    Parameters
    ----------
    kind : str
        The deliverable kind.
    written : dict
        The parsed writer JSON output.
    markdown : str
        The narrative markdown extracted from ``written["markdown"]``.

    Returns
    -------
    str
        The markdown with structured sections appended per kind.
    """
    if kind == "exec_memo":
        assumptions_data = written.get("assumptions", [])
        if assumptions_data:
            markdown += "\n\n## Assumptions Ledger\n\n" + assumptions.render_ledger(
                assumptions_data, trust_by_id=trust_by_id
            )
    elif kind == "market_sizing":
        sizing_data = written.get("sizing", {})
        assumptions_data = written.get("assumptions", [])
        if sizing_data:
            markdown += f"\n\n{assumptions.render_sizing(sizing_data)}"
        if assumptions_data:
            markdown += "\n\n## Assumptions Ledger\n\n" + assumptions.render_ledger(
                assumptions_data, trust_by_id=trust_by_id
            )
    elif kind == "competitive_landscape":
        positioning_map = written.get("positioning_map", {})
        capabilities = written.get("capabilities", {})
        battlecards_data = written.get("battlecards", [])
        assumptions_data = written.get("assumptions", [])
        if positioning_map:
            markdown += f"\n\n{assumptions.render_positioning_map(positioning_map)}"
        if capabilities:
            markdown += f"\n\n{assumptions.render_capability_table(capabilities)}"
        if battlecards_data:
            markdown += f"\n\n## Battlecards\n\n{assumptions.render_battlecards(battlecards_data)}"
        if assumptions_data:
            markdown += "\n\n## Assumptions Ledger\n\n" + assumptions.render_ledger(
                assumptions_data, trust_by_id=trust_by_id
            )
    elif kind == "bcg":
        bcg_data = written.get("bcg", {})
        markdown += "\n\n" + assumptions.render_bcg(bcg_data if isinstance(bcg_data, dict) else {})
    elif kind == "perceptual_map":
        map_data = written.get("perceptual_map", {})
        markdown += "\n\n" + assumptions.render_perceptual_map(
            map_data if isinstance(map_data, dict) else {}
        )
    return markdown


def _append_evidence_map(
    markdown: str,
    evidence: Sequence[Evidence],
    themes: Sequence[Theme],
    personas: Sequence[Persona],
) -> str:
    """Append a code-generated Evidence Map resolving every tag actually used.

    Parameters
    ----------
    markdown : str
        The assembled deliverable markdown.
    evidence : Sequence[Evidence]
        Evidence items to resolve ``[E:id]`` tags against.
    themes : Sequence[Theme]
        Themes to resolve ``(theme: LABEL)`` tags against.
    personas : Sequence[Persona]
        Personas to resolve ``(persona: NAME)`` tags against.

    Returns
    -------
    str
        The markdown with an Evidence Map section appended when any tag resolves.
    """
    lines = ["## Evidence Map\n"]
    tags = assumptions.parse_citation_tags(markdown)
    evidence_ids = sorted({t["value"] for t in tags if t["type"] == "evidence"})
    for eid in evidence_ids:
        item = next((e for e in evidence if e.id == eid), None)
        if item:
            title = item.title or "Untitled"
            url = f" ({item.url})" if item.url else ""
            lines.append(f"- [E:{eid}]: {title}{url}")
    theme_labels = sorted({t["value"] for t in tags if t["type"] == "theme"})
    for label in theme_labels:
        theme = next((t for t in themes if t.label == label), None)
        if theme:
            lines.append(f"- (theme: {label}): {theme.description[:80]}...")
    persona_names = sorted({t["value"] for t in tags if t["type"] == "persona"})
    for name in persona_names:
        persona = next((p for p in personas if p.name == name), None)
        if persona:
            lines.append(f"- (persona: {name})")
    if len(lines) > 1:
        markdown += "\n\n" + "\n".join(lines)
    return markdown


def generate_deliverable(
    llm: LLM,
    kind: str,
    brief: Brief | None,
    personas: Sequence[Persona],
    themes: Sequence[Theme],
    evidence: Sequence[Evidence] = (),
    *,
    product_name: str | None = None,
    revision: dict | None = None,
    recommendations_feed: str = "",
    panel_stats: dict | None = None,
    required_context: Sequence[str] | None = None,
) -> Deliverable:
    """Draft one research-grounded deliverable in a single LLM call.

    A context-loading gate runs first and raises :class:`MissingContextError`
    (before any LLM call) when a required input for ``kind`` is absent. On
    success, exactly one ``role="writer"`` call renders the kind's template with
    the fenced brief, themes, personas, evidence, and the standing untrusted-content
    rules. For consulting kinds (exec_memo, market_sizing, competitive_landscape),
    structured outputs are rendered deterministically in code and appended,
    an Evidence Map is generated, lint checks run, and the research limitations
    disclaimer is appended.

    Parameters
    ----------
    llm : LLM
        Completion backend; the writing call uses ``role="writer"``.
    kind : str
        One of :data:`KINDS`.
    brief : Brief or None
        The cited market brief; required for every kind.
    personas : Sequence[Persona]
        Calibrated personas; required for positioning, icp, context_pack,
        exec_memo, market_sizing, and competitive_landscape.
    themes : Sequence[Theme]
        Coded themes; required for positioning, messaging, context_pack,
        exec_memo, market_sizing, and competitive_landscape.
    evidence : Sequence[Evidence], optional
        Evidence snippets; required for market_sizing and competitive_landscape.
    product_name : str or None, optional
        Product name for the templates; falls back to the brief's company.
    revision : dict or None, optional
        Prior markdown, panel themes, and gate vetoes fenced as REVISION_INPUT
        with instruction to address or rebut every objection.
    recommendations_feed : str, optional
        Prior recommendations fenced as REPORT_RECOMMENDATIONS with adopt-or-rebut
        instruction.
    panel_stats : dict or None, optional
        Rendered into a panel_stats note stating n personas, coding runs, and
        the maximum attainable synthetic-panel support tier (a ceiling).
    required_context : Sequence[str] or None, optional
        Overrides the kind's required inputs. ``agora foundation`` passes
        ``("brief", "evidence")`` so a competitive landscape can be drafted
        from desk research before any persona or study exists.

    Returns
    -------
    Deliverable
        The drafted deliverable, with an empty gate and provenance recorded in
        ``meta`` (brief id, persona ids, theme ids, evidence ids, product name).
        Citation warnings from lint_artifact are persisted in
        ``meta['citation_warnings']``.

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
        "evidence": bool(evidence),
    }
    required = _REQUIRED_CONTEXT[kind] if required_context is None else tuple(required_context)
    missing = [name for name in required if not available[name]]
    if missing:
        raise MissingContextError(missing)

    if brief is None:  # pragma: no cover
        raise MissingContextError(["brief"])
    resolved_name = product_name or brief.company

    # Build prompt with all context
    prompt_vars = {
        "untrusted_rules": UNTRUSTED_RULES,
        "brief": fence_data(brief.markdown, "BRIEF"),
        "themes": fence_data(render_themes(themes, personas), "THEMES"),
        "personas": fence_data(render_personas(personas), "PERSONAS"),
        "evidence": fence_data(render_evidence(evidence), "EVIDENCE"),
        "product_name": resolved_name,
    }
    prompt = render_prompt(f"deliverable_{kind}", **prompt_vars)

    # Append optional revision, recommendations, and panel-stats sections in code
    # (kept out of the templates so they stay single-purpose and every kind can
    # opt into these inputs without a template change).
    if revision is not None:
        prompt += (
            "\n\n## Revision input\n\nAddress or explicitly rebut every objection "
            "below. You may only claim capabilities and proof that the brief "
            "evidences; where the panel demanded proof that does not exist yet, "
            "state the validation step instead of asserting the proof.\n\n"
            + fence_data(str(revision), "REVISION_INPUT")
        )
    if recommendations_feed:
        prompt += (
            "\n\n## Report recommendations\n\nAdopt or explicitly rebut each relevant "
            "recommendation below.\n\n" + fence_data(recommendations_feed, "REPORT_RECOMMENDATIONS")
        )
    if panel_stats is not None:
        n_personas = panel_stats.get("n_personas", len(personas))
        coding_runs = panel_stats.get("coding_runs", "unknown")
        max_label = panel_stats.get("max_support_label", "Single panelist")
        prompt += (
            f"\n\n## Panel stats\n\nThis study drew on {n_personas} synthetic personas over "
            f"{coding_runs} coding runs; the maximum attainable synthetic-panel support tier is "
            f"{max_label}. This is a ceiling from panel size, not an observed tier: actual "
            "field support still requires breadth across personas and stable coder reliability. "
            "Never claim broader panel support than this ceiling. This is process-internal panel "
            "breadth, not real-market confidence or validation."
        )

    required_keys = _REQUIRED_KEYS.get(kind, ("markdown",))
    written = llm.complete_json(prompt, role="writer", required_keys=required_keys)

    # Extract markdown
    markdown = ""
    if isinstance(written, dict):
        markdown = str(written.get("markdown", "")).strip()

    # Assemble (consulting kinds add structured sections and an Evidence Map),
    # then lint every kind and retry ONCE on warnings. The retry report names
    # the exact valid theme labels, persona names, and evidence ids so a
    # near-miss citation is corrected instead of regenerated blind; the gate
    # still binds any surviving unresolved citation to a code-owned veto.
    theme_labels = tuple(t.label for t in themes)
    persona_names = tuple(p.name for p in personas)
    evidence_ids = tuple(e.id for e in evidence)
    trust_map = provenance.trust_by_id(evidence)

    def _finalize(payload: object, base_markdown: str) -> str:
        if kind in _CONSULTING_KINDS and isinstance(payload, dict):
            assembled = _assemble_structured(kind, payload, base_markdown, trust_by_id=trust_map)
            return _append_evidence_map(assembled, evidence, themes, personas)
        if kind in FRAMEWORK_KINDS:
            assembled = base_markdown
            if isinstance(payload, dict):
                assembled = _assemble_structured(kind, payload, base_markdown)
            return _append_evidence_map(assembled, evidence, themes, personas)
        return base_markdown

    def _lint(text: str) -> list[str]:
        return assumptions.lint_artifact(
            text,
            theme_labels=theme_labels,
            persona_names=persona_names,
            evidence_ids=evidence_ids,
        )

    markdown = _finalize(written, markdown)
    citation_warnings: list[str] = _lint(markdown)
    if citation_warnings and isinstance(written, dict):
        lint_report = "\n".join(f"- {w}" for w in citation_warnings)
        valid_lists = (
            f"Valid theme labels: {'; '.join(theme_labels) or '(none)'}\n"
            f"Valid persona names: {'; '.join(persona_names) or '(none)'}\n"
            f"Valid evidence ids: {', '.join(evidence_ids) or '(none)'}"
        )
        retry_prompt = (
            f"{prompt}\n\nLINT REPORT (address these issues, citing only the exact "
            f"labels, names, and ids listed):\n{lint_report}\n\n{valid_lists}"
        )
        written = llm.complete_json(retry_prompt, role="writer", required_keys=required_keys)
        markdown = ""
        if isinstance(written, dict):
            markdown = str(written.get("markdown", "")).strip()
            markdown = _finalize(written, markdown)
        citation_warnings = _lint(markdown)

    # Persist the writer's structured assumptions so the gate can credit prose
    # numbers whose value appears in a ledger row.
    writer_assumptions: list = []
    if kind in _CONSULTING_KINDS and isinstance(written, dict):
        raw_assumptions = written.get("assumptions", [])
        if isinstance(raw_assumptions, list):
            writer_assumptions = raw_assumptions

    # Append an Evidence Basis disclosure (consulting kinds) then limitations.
    if kind in _CONSULTING_KINDS:
        basis_note = provenance.evidence_basis_note(evidence)
        markdown += f"\n\n## Evidence Basis\n\n{basis_note}\n"
        limitations = LIMITATIONS_MD.strip()
        if provenance.summarize_trust(evidence).get("unverified", 0) > 0:
            limitations += (
                "\n\nThe evidence base for this analysis includes unverified, "
                "user-supplied material; treat any quantity resting on it as an "
                "assumption to validate, not a confirmed fact."
            )
        markdown = f"{markdown}\n\n{limitations}\n"
    elif kind in FRAMEWORK_KINDS:
        resolve = resolver_from(evidence)
        markdown = label_consumer_reported(markdown, resolve=resolve, brand=brief.company)
        basis_note = provenance.evidence_basis_note(evidence)
        markdown += f"\n\n## Evidence Basis\n\n{basis_note}\n"
        markdown = f"{markdown}\n\n{FRAMEWORK_LIMITATIONS_MD.strip()}\n"
        cited = [(None, item) for item in map(resolve, cited_evidence_ids(markdown)) if item]
        markdown = f"{markdown}\n{render_sources(cited, brand=brief.company)}\n"
    else:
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
            "evidence_ids": [e.id for e in evidence],
            "product_name": resolved_name,
            "citation_warnings": citation_warnings,
            "assumptions": writer_assumptions,
            # The structured data behind code-rendered tables, kept so the deck
            # can chart it (positioning and perceptual maps, BCG units).
            "chart_data": {
                key: written[key]
                for key in _CHART_KEYS
                if isinstance(written, dict) and isinstance(written.get(key), dict)
            },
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
    deliverable: Deliverable | None = None,
) -> tuple[Study, list[Theme], Report]:
    """Loop a drafted artifact back through the persona panel for a reaction test.

    A fixed five-question reaction guide is built from ``panel_test_guide.md``
    (first impression; clarity in the persona's own words; believability and
    specific doubts; strongest objection; would-you-act and what would stop
    them), with the artifact fenced inside the first question. The guide is run
    as an interview study across ``personas``; the transcripts are coded into
    themes, a saturation curve is computed, a report is written with segment names
    resolved, and the study, themes, and report are persisted.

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
    deliverable : Deliverable or None, optional
        The deliverable under test; if provided, its id and content hash are
        recorded in ``study.meta``.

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

    meta: dict = {"panel_test": True}
    if deliverable:
        content_hash = hashlib.sha1(deliverable.markdown.encode("utf-8")).hexdigest()
        meta["deliverable_id"] = deliverable.id
        meta["deliverable_hash"] = content_hash

    study = Study(
        id=new_id("stu"),
        kind="interview",
        goal=goal,
        guide=guide,
        persona_ids=[persona.id for persona in personas],
        meta=meta,
    )
    StudyStore(conn).create(study)

    transcripts = run_study(llm, conn, study, personas, max_probes=max_probes)
    themes = code_transcripts(llm, study, transcripts, personas, runs=runs)
    saturation = saturation_curve(themes, [transcript.id for transcript in transcripts])

    # Build segment_names map
    segment_names = {}
    cursor = conn.execute("SELECT id, name FROM segments")
    for row in cursor:
        segment_names[row[0]] = row[1]

    report = write_report(llm, study, personas, themes, saturation, segment_names=segment_names)

    ThemeStore(conn).save_many(themes)
    ReportStore(conn).save(report)
    return study, themes, report
