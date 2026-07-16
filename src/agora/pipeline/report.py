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
from collections.abc import Mapping, Sequence
from typing import Any

from agora.llm.base import LLM
from agora.prompting import UNTRUSTED_RULES, fence_data, render_prompt
from agora.types import Persona, Report, Study, Theme, new_id, utcnow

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
) -> list[dict[str, Any]]:
    """Build the compact theme payload passed to the writer LLM.

    Parameters
    ----------
    themes : Sequence[Theme]
        Coded themes to summarize.
    persona_names : dict[str, str]
        Mapping of persona id to display name.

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
                "agreement": round(theme.agreement, 3),
                "support": theme.support,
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


def write_report(
    llm: LLM,
    study: Study,
    personas: Sequence[Persona],
    themes: Sequence[Theme],
    saturation: list[int],
    *,
    segment_names: Mapping[str, str] | None = None,
) -> Report:
    """Assemble the consolidated markdown report for a study.

    The document skeleton, method section, persona roster, saturation sentence,
    per-theme statistics, verbatim quotes, and limitations are built in code. The
    LLM is called exactly once to produce the executive summary, per-theme
    narratives, and recommendations; quotes are always injected from code.

    Parameters
    ----------
    llm : LLM
        Completion backend; the writing call uses ``role="writer"``.
    study : Study
        The study being reported on.
    personas : Sequence[Persona]
        Personas enrolled in the study, rendered in the roster table.
    themes : Sequence[Theme]
        Coded themes; sections are ordered by agreement then support, descending.
    saturation : list[int]
        Saturation curve from :func:`agora.pipeline.analysis.saturation_curve`.
    segment_names : Mapping[str, str], optional
        Segment id to name mapping used in the roster table.

    Returns
    -------
    Report
        The assembled report with a fresh ``rep`` id.
    """
    persona_names = {persona.id: persona.name for persona in personas}
    ordered_themes = sorted(themes, key=lambda theme: (-theme.agreement, -theme.support))

    payload = _theme_payload(ordered_themes, persona_names)
    writer_prompt = render_prompt(
        "report_writer",
        goal=study.goal,
        themes=fence_data(json.dumps(payload, indent=2, ensure_ascii=False), "THEMES"),
        untrusted_rules=UNTRUSTED_RULES,
    )
    written = llm.complete_json(
        writer_prompt,
        role="writer",
        required_keys=("executive_summary", "theme_narratives", "recommendations"),
    )

    executive_summary = ""
    theme_narratives: dict[str, Any] = {}
    recommendations: list[Any] = []
    if isinstance(written, dict):
        executive_summary = str(written.get("executive_summary", "")).strip()
        narratives = written.get("theme_narratives")
        if isinstance(narratives, dict):
            theme_narratives = narratives
        recs = written.get("recommendations")
        if isinstance(recs, list):
            recommendations = recs

    date = utcnow()
    parts: list[str] = [
        f"# Market research report: {study.goal}",
        f"_Generated {date}. Synthetic {study.kind} study._",
    ]

    if executive_summary:
        parts.append("## Executive summary\n\n" + executive_summary)

    method_lines = [
        "## Method",
        "",
        f"- Study type: {study.kind}",
        f"- Goal: {study.goal}",
        f"- Personas interviewed: {len(personas)}",
        f"- Discussion guide length: {len(study.guide)} question(s)",
        (
            "- Coding: themes were extracted across independent coding runs. "
            "**Agreement** is the fraction of runs in which a theme appeared; "
            "**support** is the number of distinct personas quoted for it."
        ),
    ]
    parts.append("\n".join(method_lines))

    parts.append("## Participants\n\n" + _roster_table(personas, segment_names))

    parts.append("## Saturation\n\n" + _saturation_sentence(saturation))

    findings: list[str] = ["## Findings"]
    if not ordered_themes:
        findings.append("No themes met the verbatim grounding bar for this study.")
    for index, theme in enumerate(ordered_themes, start=1):
        section = [
            f"### {theme.label}",
            "",
            f"Agreement: {theme.agreement:.0%} | Support: {theme.support} persona(s)",
        ]
        if theme.description:
            section.append("")
            section.append(theme.description)
        narrative = str(theme_narratives.get(str(index), "")).strip()
        if narrative:
            section.append("")
            section.append(narrative)
        for quote in theme.quotes:
            section.append("")
            section.append(_render_quote(quote, persona_names))
        findings.append("\n".join(section))
    parts.append("\n\n".join(findings))

    rec_lines = ["## Recommendations"]
    if recommendations:
        rec_lines.extend(f"- {str(rec).strip()}" for rec in recommendations)
    else:
        rec_lines.append("No recommendations were generated.")
    parts.append("\n".join(rec_lines))

    parts.append(LIMITATIONS_MD.strip())

    markdown = "\n\n".join(parts) + "\n"
    return Report(id=new_id("rep"), study_id=study.id, markdown=markdown)
