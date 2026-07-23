"""Consolidated report assembly for a study.

Mirroring TinyTroupe's ResultsReporter, this module reports on already-reduced
data: the coded themes from :func:`agora.pipeline.analysis.code_transcripts`. The
report skeleton, persona roster, statistics, and verbatim quotes are assembled
deterministically in code. The LLM writes only connective prose (executive
summary, per-theme narratives, and recommendations) in a single call, so that
every quote a reader sees is provably code-injected and never model-generated.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from typing import Any

from agora.llm.base import LLM
from agora.pipeline.readiness import READINESS_CAVEAT, readiness_label, readiness_tier
from agora.prompting import UNTRUSTED_RULES, fence_data, render_prompt
from agora.types import Persona, Report, Study, Theme, Transcript, new_id, utcnow

LIMITATIONS_MD = """## Limitations

These findings come from synthetic personas, not real people. They are a
hypothesis-generation tool, not evidence of real user needs. LLM-driven
respondents tend to compress extreme opinions toward the middle (a limitation
documented in the TinyTroupe empirical validation work) and can drift toward
sycophantic, agreeable answers. Treat every theme as a hypothesis to test, and
validate these findings with real participants before making any high-stakes
decision.
"""


def _occupation_title(profile: dict[str, Any]) -> str:
    """Extract a readable occupation title from a persona profile.

    Parameters
    ----------
    profile : dict
        Persona profile following the TinyTroupe agent-spec shape.

    Returns
    -------
    str
        The occupation title, or an empty string when absent.
    """
    occupation = profile.get("occupation")
    if isinstance(occupation, dict):
        return str(occupation.get("title", ""))
    if isinstance(occupation, str):
        return occupation
    return ""


def _roster_table(
    personas: Sequence[Persona], segment_names: Mapping[str, str] | None = None
) -> str:
    """Render the persona roster as a markdown table.

    Parameters
    ----------
    personas : Sequence[Persona]
        Personas enrolled in the study.
    segment_names : Mapping[str, str], optional
        Segment id to human-readable name mapping; unmapped ids fall back to
        the raw id.

    Returns
    -------
    str
        A markdown table with name, age, occupation, and segment columns.
    """
    names = segment_names or {}
    rows = [
        "| Name | Age | Occupation | Segment |",
        "| --- | --- | --- | --- |",
    ]
    for persona in personas:
        age = persona.profile.get("age", "")
        occupation = _occupation_title(persona.profile)
        segment_id = persona.segment_id or ""
        segment = names.get(segment_id, segment_id)
        rows.append(f"| {persona.name} | {age} | {occupation} | {segment} |")
    return "\n".join(rows)


def _saturation_sentence(saturation: list[int]) -> str:
    """Render a one-sentence description of the saturation curve.

    Parameters
    ----------
    saturation : list[int]
        Cumulative distinct-theme counts, one per interview.

    Returns
    -------
    str
        A sentence describing how theme discovery accumulated across interviews.
    """
    if not saturation:
        return "No transcripts were available to assess theme saturation."
    final = saturation[-1]
    count = len(saturation)
    curve = ", ".join(str(value) for value in saturation)
    return (
        f"Across {count} interview(s), the cumulative count of distinct themes "
        f"followed the curve [{curve}], reaching {final} distinct theme(s) by the "
        "final transcript."
    )


def _theme_payload(
    themes: Sequence[Theme],
    persona_names: dict[str, str],
    n_personas: int,
) -> list[dict[str, Any]]:
    """Build the compact theme payload passed to the writer LLM.

    Parameters
    ----------
    themes : Sequence[Theme]
        Coded themes to summarize.
    persona_names : dict[str, str]
        Mapping of persona id to display name.
    n_personas : int
        Total number of personas in the study for breadth calculation.

    Returns
    -------
    list[dict]
        One compact record per theme with stats and quote context.
    """
    payload: list[dict[str, Any]] = []
    for index, theme in enumerate(themes, start=1):
        payload.append(
            {
                "number": str(index),
                "label": theme.label,
                "description": theme.description,
                "coding_reliability": round(theme.agreement, 3),
                "breadth_k_of_n": f"{theme.support}/{n_personas}",
                "quotes": [
                    {
                        "persona": persona_names.get(
                            quote.get("persona_id", ""), quote.get("persona_id", "")
                        ),
                        "turn_idx": quote.get("turn_idx"),
                        "text": quote.get("text", ""),
                    }
                    for quote in theme.quotes
                ],
            }
        )
    return payload


def _render_quote(quote: dict[str, Any], persona_names: dict[str, str]) -> str:
    """Render one verbatim quote as a cited markdown blockquote.

    Parameters
    ----------
    quote : dict
        A theme quote carrying ``persona_id``, ``turn_idx``, and ``text``.
    persona_names : dict[str, str]
        Mapping of persona id to display name.

    Returns
    -------
    str
        A blockquote containing every quote line and a ``(Name, T<idx>)``
        citation.
    """
    persona_id = quote.get("persona_id", "")
    name = persona_names.get(persona_id, persona_id)
    turn_idx = quote.get("turn_idx", "")
    quote_lines = str(quote.get("text", "")).splitlines() or [""]
    rendered_quote = "\n".join(f"> {line}" for line in quote_lines)
    return f"{rendered_quote}\n>\n> ({name}, T{turn_idx})"


_EM_DASH_RE = re.compile(r"\s*\u2014\s*")
_COLLECTIVE_RE = re.compile(r"\b(?:both|all|every)\b", re.IGNORECASE)


def _normalize_dashes(text: str) -> str:
    """Replace em dashes with commas in writer-supplied prose.

    Parameters
    ----------
    text : str
        Prose that may contain em dashes.

    Returns
    -------
    str
        The prose with each em dash (and its surrounding whitespace) collapsed
        to a comma and a single space.
    """
    return _EM_DASH_RE.sub(", ", text)


def _reconcile_support(text: str, support: int) -> str:
    """Drop collective-quantifier sentences that contradict single support.

    When a theme is grounded in only one persona, prose that says "both",
    "all", or "every" respondent contradicts the computed support count. Any
    sentence carrying one of those words is dropped so the narrative and the
    statistics never disagree.

    Parameters
    ----------
    text : str
        A description or narrative sentence block.
    support : int
        Number of distinct personas grounding the theme.

    Returns
    -------
    str
        The text unchanged unless ``support == 1`` and it uses a collective
        quantifier, in which case the offending sentences are removed.
    """
    if support != 1 or not text or not _COLLECTIVE_RE.search(text):
        return text
    sentences = re.split(r"(?<=[.!?])\s+", text)
    kept = [sentence for sentence in sentences if not _COLLECTIVE_RE.search(sentence)]
    return " ".join(kept).strip()


def _group_into_pillars(
    ordered_themes: Sequence[Theme],
    pillars_raw: object,
) -> list[dict[str, Any]]:
    """Resolve model-proposed pillar groupings into a MECE partition of themes.

    Every theme is assigned to exactly one pillar: the first model-declared
    pillar that claims a theme number wins any duplicate claim (code enforces
    mutual exclusivity even when the model's JSON is not itself ME). Any theme
    number the model leaves unassigned is collected into a final,
    code-generated "Additional Findings" pillar so no theme is silently dropped
    (code enforces collective exhaustiveness).

    Parameters
    ----------
    ordered_themes : Sequence[Theme]
        Themes in their rendered order; numbered from 1.
    pillars_raw : object
        The writer's proposed ``pillars`` value (validated here).

    Returns
    -------
    list[dict]
        Pillars, each ``{"label", "governing_line", "theme_numbers"}``, that
        together partition every theme number exactly once.
    """
    numbered = {str(i): theme for i, theme in enumerate(ordered_themes, start=1)}
    claimed: set[str] = set()
    pillars: list[dict[str, Any]] = []
    if isinstance(pillars_raw, list):
        for raw in pillars_raw:
            if not isinstance(raw, dict):
                continue
            label = str(raw.get("label", "")).strip() or "Untitled pillar"
            governing_line = str(raw.get("governing_line", "")).strip()
            numbers: list[str] = []
            theme_numbers = raw.get("theme_numbers")
            if isinstance(theme_numbers, list):
                for number in theme_numbers:
                    key = str(number)
                    if key in numbered and key not in claimed:
                        numbers.append(key)
                        claimed.add(key)
            if numbers:
                pillars.append(
                    {"label": label, "governing_line": governing_line, "theme_numbers": numbers}
                )
    leftover = [key for key in numbered if key not in claimed]
    if leftover:
        pillars.append(
            {"label": "Additional Findings", "governing_line": "", "theme_numbers": leftover}
        )
    return pillars


def _cell(value: object) -> str:
    """Render a table cell: normalize dashes, escape pipes, flatten newlines."""
    text = _normalize_dashes(str(value).strip())
    return text.replace("|", "\\|").replace("\n", " ")


def _recommendations_table(recommendations: Sequence[Any]) -> str:
    """Render recommendations as a rank-sorted markdown table.

    Each recommendation is an object with ``action``, ``driven_by``,
    ``priority_rank``, ``first_step``, ``success_metric``, ``kill_criterion``,
    and ``owner_role``. Legacy plain-string recommendations are wrapped as an
    ``action`` with an unspecified rank so older writers still render.

    Parameters
    ----------
    recommendations : Sequence[Any]
        Recommendation objects or bare strings.

    Returns
    -------
    str
        A markdown table sorted by ascending priority rank.
    """
    columns = [
        "Rank",
        "Action",
        "Driven by",
        "First step",
        "Success metric",
        "Kill criterion",
        "Owner",
    ]
    prepared: list[tuple[int, int, str, dict[str, Any]]] = []
    for index, rec in enumerate(recommendations):
        item = rec if isinstance(rec, dict) else {"action": str(rec)}
        try:
            rank_value = int(item.get("priority_rank"))  # type: ignore[arg-type]
            rank_display = str(rank_value)
        except (TypeError, ValueError):
            rank_value = 10_000 + index
            rank_display = "-"
        prepared.append((rank_value, index, rank_display, item))
    prepared.sort(key=lambda entry: (entry[0], entry[1]))

    rows = [
        "| " + " | ".join(columns) + " |",
        "| " + " | ".join("---" for _ in columns) + " |",
    ]
    for _rank_value, _index, rank_display, item in prepared:
        driven = item.get("driven_by", "")
        if isinstance(driven, (list, tuple)):
            driven = ", ".join(str(entry) for entry in driven)
        cells = [
            rank_display,
            _cell(item.get("action", "")),
            _cell(driven),
            _cell(item.get("first_step", "")),
            _cell(item.get("success_metric", "")),
            _cell(item.get("kill_criterion", "")),
            _cell(item.get("owner_role", "")),
        ]
        rows.append("| " + " | ".join(cells) + " |")
    return "\n".join(rows)


def _support_matrix(
    themes: Sequence[Theme], personas: Sequence[Persona], breadth_n: int | None = None
) -> str:
    """Render a theme-by-persona support matrix from code.

    Rows are numbered themes; columns are persona names plus a breadth k/N
    column. A check mark marks every persona that grounds the theme through at
    least one quote. The matrix is derived entirely from ``theme.quotes``, never
    from model output.

    Parameters
    ----------
    themes : Sequence[Theme]
        Themes in rendered order.
    personas : Sequence[Persona]
        Personas enrolled in the study, used as columns.
    breadth_n : int, optional
        Denominator for the breadth k/N column. Defaults to the number of
        columns; pass the authoritative interviewed count when some interviewed
        profiles are unavailable, so k/N reflects the interviewed synthetic
        personas and never exceeds the true panel.

    Returns
    -------
    str
        A markdown table mapping themes to the personas that support them.
    """
    n_personas = len(personas) if breadth_n is None else max(0, int(breadth_n))
    header = ["Theme"] + [persona.name for persona in personas] + ["Breadth k/N"]
    rows = [
        "_Breadth (k of N synthetic personas)_",
        "",
        "| " + " | ".join(_cell(column) for column in header) + " |",
        "| " + " | ".join("---" for _ in header) + " |",
    ]
    for index, theme in enumerate(themes, start=1):
        covered = {quote.get("persona_id", "") for quote in theme.quotes}
        cells = [_cell(f"{index}. {theme.label}")]
        cells.extend("\u2713" if persona.id in covered else "" for persona in personas)
        cells.append(f"{theme.support}/{n_personas}")
        rows.append("| " + " | ".join(cells) + " |")
    return "\n".join(rows)


def _limitations_section(
    study: Study,
    personas: Sequence[Persona],
    themes: Sequence[Theme],
    runs: int,
    saturation: list[int],
    panel_n: int | None = None,
) -> str:
    """Build the report's Limitations section from actual study statistics.

    Unlike the frozen :data:`LIMITATIONS_MD` boilerplate (still exported for
    deliverables), this section states the study's real exposure: persona
    count, coding runs, per-persona calibration adherence and consistency when
    recorded, segments covered, and an honest saturation caveat.

    Parameters
    ----------
    study : Study
        The study being reported on.
    personas : Sequence[Persona]
        Personas enrolled in the study.
    themes : Sequence[Theme]
        Coded themes surfaced for the study.
    runs : int
        Number of independent coding runs.
    saturation : list[int]
        Saturation curve; its length is the interview count.

    Returns
    -------
    str
        The rendered ``## Limitations`` section.
    """
    n_personas = len(personas) if panel_n is None else max(0, int(panel_n))
    n_interviews = len(saturation)
    lines = [
        "## Limitations",
        "",
        (
            f"These findings come from a synthetic {study.kind} study of "
            f"{n_personas} persona(s), not real people, coded across {runs} "
            f"independent coding run(s) into {len(themes)} theme(s). Treat every "
            "theme as a hypothesis to test, not evidence of real user needs."
        ),
    ]

    segment_ids = sorted({persona.segment_id for persona in personas if persona.segment_id})
    if segment_ids:
        lines.append("")
        lines.append(f"Segments covered: {len(segment_ids)}.")

    calibration_lines: list[str] = []
    for persona in personas:
        calibration = persona.calibration or {}
        adherence = calibration.get("adherence")
        consistency = calibration.get("consistency")
        if adherence is None and consistency is None:
            continue
        scores: list[str] = []
        if adherence is not None:
            scores.append(f"adherence {float(adherence):.2f}")
        if consistency is not None:
            scores.append(f"consistency {float(consistency):.2f}")
        calibration_lines.append(f"- {persona.name}: {', '.join(scores)}")
    if calibration_lines:
        lines.append("")
        lines.append("Per-persona calibration:")
        lines.extend(calibration_lines)

    lines.append("")
    if n_interviews < 3:
        lines.append(
            "With fewer than 3 interviews, saturation cannot be assessed; treat "
            "the theme list as non-exhaustive."
        )
    else:
        lines.append(
            f"Saturation was tracked across {n_interviews} interviews; see the "
            "Saturation section above."
        )

    lines.append("")
    lines.append(
        "LLM-driven respondents tend to compress extreme opinions toward the "
        "middle (a limitation documented in the TinyTroupe empirical validation "
        "work) and can drift toward sycophantic, agreeable answers. Validate "
        "these findings with real participants before any high-stakes decision."
    )
    return "\n".join(lines)


def _synthesize_answer(themes: Sequence[Theme]) -> str:
    """Assemble a one-line answer grounded only in the mapped findings.

    Parameters
    ----------
    themes : Sequence[Theme]
        The themes mapped to one research question.

    Returns
    -------
    str
        A short answer built from the mapped findings' descriptions (falling back
        to labels), never fabricated beyond what those findings state.
    """
    parts: list[str] = []
    for theme in themes:
        source = (
            _normalize_dashes(str(theme.description)).strip()
            or _normalize_dashes(str(theme.label)).strip()
        )
        if not source:
            continue
        if not source.endswith((".", "!", "?")):
            source += "."
        parts.append(source)
    if not parts:
        return "See the mapped findings above."
    return " ".join(parts)


def _findings_by_question(
    research_questions: Sequence[str],
    themes: Sequence[Theme],
    n_interviewed: int,
    mapping_complete: bool,
) -> str:
    """Render the per-research-question findings section.

    Parameters
    ----------
    research_questions : Sequence[str]
        The study's research questions, in order.
    themes : Sequence[Theme]
        Coded themes carrying ``research_question_ids`` mappings.
    n_interviewed : int
        Distinct interviewed personas, the decision-readiness breadth denominator.
    mapping_complete : bool
        Whether the theme-to-question mapping completed. When ``False``, coverage
        is reported as unavailable rather than as a sweep of evidence gaps.

    Returns
    -------
    str
        The rendered ``## Findings by research question`` section.
    """
    out: list[str] = ["## Findings by research question", ""]
    if not mapping_complete:
        out.append(
            "Coverage is UNAVAILABLE: the theme-to-question mapping did not complete "
            "for this study, so which research questions the synthetic panel addressed "
            "is unknown. Re-run `agora study report` to compute coverage."
        )
        for index, question in enumerate(research_questions):
            out.append("")
            out.append(f"### RQ{index + 1}. {_normalize_dashes(str(question)).strip()}")
            out.append("")
            out.append("Mapping unavailable; coverage for this question is unknown.")
        return "\n".join(out)

    covered = 0
    for index, question in enumerate(research_questions):
        mapped = [theme for theme in themes if index in theme.research_question_ids]
        out.append("")
        out.append(f"### RQ{index + 1}. {_normalize_dashes(str(question)).strip()}")
        out.append("")
        if mapped:
            covered += 1
            for theme in mapped:
                tier = readiness_tier(theme.support, theme.agreement, n_interviewed)
                label = _normalize_dashes(str(theme.label)).strip()
                desc = _normalize_dashes(str(theme.description)).strip()
                detail = f": {desc}" if desc else ""
                out.append(f"- {label} ({readiness_label(tier)}){detail}")
            out.append("")
            out.append(f"Synthetic answer (directional): {_synthesize_answer(mapped)}")
        else:
            out.append(
                "No synthetic findings addressed this question. Evidence gap - "
                "design a follow-up study or run real research."
            )
    out.append("")
    out.append(
        f"{covered} of {len(research_questions)} research questions drew at least "
        "one synthetic finding."
    )
    return "\n".join(out)


def write_report(
    llm: LLM,
    study: Study,
    personas: Sequence[Persona],
    themes: Sequence[Theme],
    saturation: list[int],
    *,
    segment_names: Mapping[str, str] | None = None,
    runs: int = 3,
    transcripts: Sequence[Transcript] | None = None,
    n_interviewed: int | None = None,
    mapping_complete: bool = False,
) -> Report:
    """Assemble the consolidated pyramid-principle report for a study.

    The document skeleton, method section, persona roster, saturation sentence,
    per-theme statistics, verbatim quotes, support matrix, and limitations are
    built in code. The LLM is called exactly once to produce a findings-led
    title, a governing thought, an executive summary, the pillar grouping,
    per-theme narratives, and structured recommendations; quotes are always
    injected from code and never model-generated.

    Findings are grouped into MECE pillars (a governing thought at the top, a
    key line of pillars below, each theme nested one level deeper), matching the
    Minto Pyramid Principle. Coder reliability is reported as raw run counts,
    never a market-consensus percentage, and prose is reconciled against the
    computed synthetic breadth.

    Parameters
    ----------
    llm : LLM
        Completion backend; the writing call uses ``role="writer"``.
    study : Study
        The study being reported on.
    personas : Sequence[Persona]
        Personas enrolled in the study. The roster, support matrix, and
        limitations render the personas actually interviewed (the enrolled list
        filtered to those present in ``transcripts``); the full enrolled roster
        is used only when ``transcripts`` is not given.
    themes : Sequence[Theme]
        Coded themes; sections are ordered by coder reliability then synthetic
        breadth, descending.
    saturation : list[int]
        Saturation curve from :func:`agora.pipeline.analysis.saturation_curve`.
    segment_names : Mapping[str, str], optional
        Segment id to name mapping used in the roster table.
    runs : int, optional
        Number of coding runs that produced the themes, by default ``3``. Used
        to render the raw "seen in k/N" coder-reliability counts and the method
        line.
    transcripts : Sequence[Transcript], optional
        Study transcripts. When given they take precedence and are authoritative:
        the distinct transcript persona count is the interviewed count and the
        breadth denominator, and the roster is filtered to those personas.
    n_interviewed : int, optional
        Fallback interviewed count used only when ``transcripts`` is not given.
        Passing both ``transcripts`` and ``n_interviewed`` is a caller error and
        raises ``ValueError`` rather than silently ignoring one. When neither is
        given the enrolled roster size is used.
    mapping_complete : bool, optional
        Whether the theme-to-research-question mapping completed. When ``False``,
        the per-question findings section reports coverage as unavailable rather
        than listing every question as an evidence gap, by default ``False``.

    Returns
    -------
    Report
        The assembled report with a fresh ``rep`` id.
    """
    if transcripts is not None and n_interviewed is not None:
        raise ValueError("pass transcripts or n_interviewed, not both")
    persona_names = {persona.id: persona.name for persona in personas}
    enrolled = len(personas)
    if transcripts is not None:
        interviewed_ids = {transcript.persona_id for transcript in transcripts}
        # The distinct interviewed-persona count is authoritative even if a
        # transcript references a persona whose profile is missing from the
        # roster. panel holds only the profiles we can render, so it may be
        # partial or empty; it is never widened back to the enrolled roster,
        # which would fabricate interview completion.
        interviewed = len(interviewed_ids)
        panel = [persona for persona in personas if persona.id in interviewed_ids]
    elif n_interviewed is not None:
        panel = list(personas)
        interviewed = max(0, int(n_interviewed))
    else:
        panel = list(personas)
        interviewed = len(personas)
    ordered_themes = sorted(themes, key=lambda theme: (-theme.agreement, -theme.support))
    numbered = {str(i): theme for i, theme in enumerate(ordered_themes, start=1)}

    payload = _theme_payload(ordered_themes, persona_names, interviewed)
    writer_prompt = render_prompt(
        "report_writer",
        goal=study.goal,
        themes=fence_data(json.dumps(payload, indent=2, ensure_ascii=False), "THEMES"),
        untrusted_rules=UNTRUSTED_RULES,
    )
    written = llm.complete_json(
        writer_prompt,
        role="writer",
        required_keys=(
            "title",
            "governing_thought",
            "executive_summary",
            "pillars",
            "theme_narratives",
            "recommendations",
        ),
    )

    title = ""
    governing_thought = ""
    executive_summary = ""
    theme_narratives: dict[str, Any] = {}
    recommendations: list[Any] = []
    pillars_raw: object = None
    if isinstance(written, dict):
        title = _normalize_dashes(str(written.get("title", "")).strip())
        governing_thought = _normalize_dashes(str(written.get("governing_thought", "")).strip())
        executive_summary = _normalize_dashes(str(written.get("executive_summary", "")).strip())
        narratives = written.get("theme_narratives")
        if isinstance(narratives, dict):
            theme_narratives = narratives
        recs = written.get("recommendations")
        if isinstance(recs, list):
            recommendations = recs
        pillars_raw = written.get("pillars")

    pillars = _group_into_pillars(ordered_themes, pillars_raw)

    date = utcnow()
    generated = f"_Generated {date}. Synthetic {study.kind} study._"
    if title:
        parts: list[str] = [f"# {title}\n\n_{study.goal}_\n\n{generated}"]
    else:
        parts = [f"# Market research report: {study.goal}\n\n{generated}"]

    answer = governing_thought or "Not provided."
    parts.append(
        f"> **Answer:** {answer}\n>\n> Synthetic panel (n={interviewed}), directional only"
    )

    if executive_summary:
        parts.append("## Executive summary\n\n" + executive_summary)

    method_lines = [
        "## Method",
        "",
        f"- Study type: {study.kind}",
        f"- Goal: {study.goal}",
        f"- Personas enrolled: {enrolled}",
        f"- Personas interviewed: {interviewed}",
        f"- Coding runs: {runs}",
        f"- Discussion guide length: {len(study.guide)} question(s)",
        (
            f"- Coding: themes were extracted across {runs} independent coding "
            "run(s). The 'Seen in k/N coding runs' line reports how many runs "
            "surfaced a theme; support is the number of distinct personas "
            "quoted for it."
        ),
    ]
    parts.append("\n".join(method_lines))

    participants = "## Participants\n\n" + _roster_table(panel, segment_names)
    unavailable = interviewed - len(panel)
    if unavailable > 0:
        participants += (
            f"\n\n{unavailable} interviewed persona profile(s) are unavailable and are "
            "omitted from the roster and support matrix; the breadth denominator still "
            "counts them."
        )
    parts.append(participants)

    parts.append("## Saturation\n\n" + _saturation_sentence(saturation))

    findings: list[str] = [
        "## Key Line",
        "",
        "> Every finding below is a hypothesis from synthetic personas, not real users. "
        "The two numbers are process-internal (coder stability + how many personas raised it), "
        "not real-market prevalence. Validate before betting.",
        "",
        f"_Decision-readiness legend: {READINESS_CAVEAT}_",
    ]
    if not pillars:
        findings.append("No themes met the verbatim grounding bar for this study.")
    for pillar in pillars:
        header = f"### {pillar['label']}"
        if pillar["governing_line"]:
            header += f"\n\n{_normalize_dashes(pillar['governing_line'])}"
        findings.append(header)
        for number in pillar["theme_numbers"]:
            theme = numbered[number]
            seen = max(0, min(runs, int(round(theme.agreement * runs))))
            tier = readiness_tier(theme.support, theme.agreement, interviewed)
            section = [
                f"#### {theme.label}",
                "",
                (
                    f"Coder reliability: re-identified in {seen}/{runs} independent coding passes "
                    f"of the same transcripts (coding stability, not market agreement). "
                    f"Breadth: {theme.support} of {interviewed} synthetic personas. "
                    f"Decision-readiness: {readiness_label(tier)}."
                ),
            ]
            narrative = _normalize_dashes(str(theme_narratives.get(number, "")).strip())
            narrative = _reconcile_support(narrative, theme.support)
            if narrative:
                section.append("")
                section.append(narrative)
            elif theme.description:
                description = _reconcile_support(theme.description, theme.support)
                if description:
                    section.append("")
                    section.append(description)
            for quote in theme.quotes:
                section.append("")
                section.append(_render_quote(quote, persona_names))
            findings.append("\n".join(section))
    parts.append("\n\n".join(findings))
    if study.research_questions:
        parts.append(
            _findings_by_question(
                study.research_questions, ordered_themes, interviewed, mapping_complete
            )
        )

    if ordered_themes:
        parts.append(
            "## Theme support matrix\n\n"
            + _support_matrix(ordered_themes, panel, breadth_n=interviewed)
        )

    rec_lines = ["## Recommendations", ""]
    if recommendations:
        rec_lines.append(_recommendations_table(recommendations))
    else:
        rec_lines.append("No recommendations were generated.")
    parts.append("\n".join(rec_lines))

    parts.append(
        _limitations_section(study, panel, ordered_themes, runs, saturation, panel_n=interviewed)
    )

    markdown = "\n\n".join(parts) + "\n"
    return Report(id=new_id("rep"), study_id=study.id, markdown=markdown)
