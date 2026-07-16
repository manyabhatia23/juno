"""Shared utilities for consulting deliverables and their quality gate.

Provides deterministic rendering of assumptions ledgers, sizing tables, positioning
maps, capability tables, and battlecards, plus validation helpers (citation
resolution, quantification coverage, style lints, footnote conversion) that the
consulting deliverables and gate use to enforce grounding discipline.
"""

from __future__ import annotations

import re
from typing import Any


def render_ledger(assumptions: list[dict[str, Any]]) -> str:
    """Render the Assumptions Ledger as a markdown table.

    Parameters
    ----------
    assumptions : list of dict
        Each dict must have keys ``quantity``, ``value``, ``basis``,
        ``citation``, ``assumption_text``, and ``sensitivity``.

    Returns
    -------
    str
        A markdown table with columns Quantity, Value, Source, Sensitivity, where
        Source shows ``[E:<id>]`` verbatim for ``basis="source"`` or
        ``assumption: <text>`` for ``basis="assumption"``.

    Example
    -------
    >>> render_ledger([{"quantity": "TAM", "value": "$1B", "basis": "source",
    ...                 "citation": "E:e1", "assumption_text": "",
    ...                 "sensitivity": "Low"}]).splitlines()[0]
    '| Quantity | Value | Source | Sensitivity |'
    """
    if not assumptions:
        return "No assumptions recorded.\n"

    lines = [
        "| Quantity | Value | Source | Sensitivity |",
        "|----------|-------|--------|-------------|",
    ]
    for a in assumptions:
        quantity = str(a.get("quantity", "")).replace("|", "\\|").replace("\n", " ")
        value = str(a.get("value", "")).replace("|", "\\|").replace("\n", " ")
        basis = a.get("basis", "")
        if basis == "source":
            source = str(a.get("citation", "")).replace("|", "\\|")
        else:
            source = f"assumption: {a.get('assumption_text', '')}".replace("|", "\\|").replace(
                "\n", " "
            )
        sensitivity = str(a.get("sensitivity", "")).replace("|", "\\|").replace("\n", " ")
        lines.append(f"| {quantity} | {value} | {source} | {sensitivity} |")

    return "\n".join(lines) + "\n"


def render_sizing(sizing: dict[str, Any]) -> str:
    """Compute and render TAM/SAM/SOM sizing with top-down/bottom-up triangulation.

    For ``formula`` in ``{"product", "sum"}`` the total is computed in code from
    the atomic ``inputs`` (model arithmetic is never trusted for these). For
    ``formula == "custom"`` the model's stated total is rendered verbatim with an
    explicit ``(unverified arithmetic)`` flag. A triangulation delta between the
    top-down and bottom-up TAM totals is computed; when it exceeds 15% a warning
    line is appended. A Bear/Base/Bull scenario table is rendered from
    ``scenarios``.

    Parameters
    ----------
    sizing : dict
        Must have keys ``tam``, ``sam``, ``som`` (each with ``top_down`` and
        ``bottom_up`` builds) and ``scenarios`` (with ``bear``, ``base``,
        ``bull``).

    Returns
    -------
    str
        Rendered markdown with calc tables, triangulation note, and scenarios.
    """

    def _render_build(build: dict[str, Any], label: str) -> tuple[str, float]:
        formula = build.get("formula", "custom")
        inputs = build.get("inputs", [])
        total_label = build.get("total_label", "Total")

        lines = [f"**{label}**", ""]
        if not inputs and formula != "custom":
            lines.append("No inputs provided.")
            return "\n".join(lines), 0.0

        if formula == "product":
            total = 1.0
            for inp in inputs:
                val = float(inp.get("value", 1))
                total *= val
                lines.append(
                    f"- {inp.get('label', '')}: {val:,} {inp.get('unit', '')} "
                    f"({inp.get('source', '')})"
                )
            lines.append(f"\n**{total_label}**: {total:,.0f}")
            return "\n".join(lines), total
        if formula == "sum":
            total = 0.0
            for inp in inputs:
                val = float(inp.get("value", 0))
                total += val
                lines.append(
                    f"- {inp.get('label', '')}: {val:,} {inp.get('unit', '')} "
                    f"({inp.get('source', '')})"
                )
            lines.append(f"\n**{total_label}**: {total:,.0f}")
            return "\n".join(lines), total
        # custom formula: list inputs, flag total as unverified
        for inp in inputs:
            lines.append(
                f"- {inp.get('label', '')}: {inp.get('value', '')} "
                f"{inp.get('unit', '')} ({inp.get('source', '')})"
            )
        total = float(build.get("total", 0))
        lines.append(f"\n**{total_label}**: {total:,.0f} (unverified arithmetic)")
        return "\n".join(lines), total

    parts: list[str] = []
    tier_totals: dict[str, tuple[float, float]] = {}
    for tier in ("tam", "sam", "som"):
        block = sizing.get(tier, {})
        top_md, top_val = _render_build(block.get("top_down", {}), "Top-Down")
        bot_md, bot_val = _render_build(block.get("bottom_up", {}), "Bottom-Up")
        parts.append(f"### {tier.upper()}\n\n{top_md}\n\n{bot_md}")
        tier_totals[tier] = (top_val, bot_val)

    # Triangulation check on TAM
    tam_top, tam_bot = tier_totals.get("tam", (0.0, 0.0))
    if tam_top > 0 and tam_bot > 0:
        delta_pct = abs(tam_top - tam_bot) / max(tam_top, tam_bot)
        if delta_pct > 0.15:
            parts.append(
                f"\n**Triangulation Note**: Top-down and bottom-up TAM diverge by "
                f"{delta_pct:.0%}; revisit the assumptions above."
            )

    scenarios = sizing.get("scenarios", {})
    if scenarios:
        table = ["\n### Sensitivity Analysis", ""]
        table.append("| Scenario | Key Assumption Delta | Result Note |")
        table.append("|----------|---------------------|-------------|")
        for label in ("bear", "base", "bull"):
            sc = scenarios.get(label, {})
            delta = str(sc.get("key_assumption_delta", "")).replace("|", "\\|").replace("\n", " ")
            note = str(sc.get("result_note", "")).replace("|", "\\|").replace("\n", " ")
            table.append(f"| {label.capitalize()} | {delta} | {note} |")
        parts.append("\n".join(table))

    return "\n\n".join(parts) + "\n"


def render_positioning_map(positioning_map: dict[str, Any]) -> str:
    """Render a fenced mermaid quadrantChart from axis labels and coordinates.

    Parameters
    ----------
    positioning_map : dict
        Must have keys ``x_axis``, ``y_axis``, and ``points`` (list of dicts with
        ``label``, ``x``, ``y``; x and y in [0, 1]).

    Returns
    -------
    str
        A fenced ``mermaid quadrantChart`` block.
    """
    x_axis = positioning_map.get("x_axis", "Low to High")
    y_axis = positioning_map.get("y_axis", "Low to High")
    points = positioning_map.get("points", [])

    lines = [
        "```mermaid",
        "quadrantChart",
        f'    x-axis "{x_axis}"',
        f'    y-axis "{y_axis}"',
    ]
    for pt in points:
        label = str(pt.get("label", "")).replace('"', "'")
        x = float(pt.get("x", 0.5))
        y = float(pt.get("y", 0.5))
        lines.append(f'    "{label}": [{x:.2f}, {y:.2f}]')
    lines.append("```")

    return "\n".join(lines) + "\n"


def render_capability_table(capabilities: dict[str, Any]) -> str:
    """Render a competitors-by-dimensions markdown table.

    Parameters
    ----------
    capabilities : dict
        Must have keys ``dimensions`` (list of str) and ``rows`` (list of dicts
        with ``competitor`` and ``ratings`` dict).

    Returns
    -------
    str
        A markdown table with competitors as rows and dimensions as columns.
    """
    dimensions = capabilities.get("dimensions", [])
    rows = capabilities.get("rows", [])

    if not dimensions or not rows:
        return "No capability table data provided.\n"

    header = "| Competitor | " + " | ".join(dimensions) + " |"
    sep = "|------------|" + "|".join(["--------"] * len(dimensions)) + "|"
    lines = [header, sep]

    for row in rows:
        competitor = str(row.get("competitor", "")).replace("|", "\\|")
        ratings = row.get("ratings", {})
        cells = [competitor]
        for dim in dimensions:
            rating = str(ratings.get(dim, "")).replace("|", "\\|").replace("\n", " ")
            cells.append(rating)
        lines.append("| " + " | ".join(cells) + " |")

    return "\n".join(lines) + "\n"


def render_battlecards(battlecards: list[dict[str, Any]]) -> str:
    """Render fixed-subsection battlecards per competitor.

    Fixed subsections: Overview, They Say vs Reality, Strengths, Weaknesses,
    Our Advantages, When We Win, When We Lose, Talk Track.

    Parameters
    ----------
    battlecards : list of dict
        Each dict has keys ``competitor``, ``overview``, ``they_say``,
        ``reality``, ``strengths``, ``weaknesses``, ``our_advantages``,
        ``when_we_win``, ``when_we_lose``, ``objection``, and ``response``.

    Returns
    -------
    str
        Markdown with one fixed-structure block per competitor.
    """
    if not battlecards:
        return "No battlecards provided.\n"

    blocks = []
    for bc in battlecards:
        comp = bc.get("competitor", "Unknown")
        lines = [
            f"### {comp}",
            "",
            f"**Overview**: {bc.get('overview', 'Not evidenced')}",
            "",
            "**They Say vs Reality**",
            f"- They Say: {bc.get('they_say', 'Not evidenced')}",
            f"- Reality: {bc.get('reality', 'Not evidenced')}",
            "",
            "**Strengths**",
        ]
        for s in bc.get("strengths", []):
            lines.append(f"- {s}")
        lines.append("")
        lines.append("**Weaknesses**")
        for w in bc.get("weaknesses", []):
            lines.append(f"- {w}")
        lines.append("")
        lines.append("**Our Advantages**")
        for adv in bc.get("our_advantages", []):
            lines.append(f"- {adv}")
        lines.append("")
        lines.append(f"**When We Win**: {bc.get('when_we_win', 'Not evidenced')}")
        lines.append("")
        lines.append(f"**When We Lose**: {bc.get('when_we_lose', 'Not evidenced')}")
        lines.append("")
        lines.append("**Talk Track**")
        lines.append(f"- Objection: {bc.get('objection', 'Not evidenced')}")
        lines.append(f"- Response: {bc.get('response', 'Not evidenced')}")

        blocks.append("\n".join(lines))

    return "\n\n".join(blocks) + "\n"


def validate_citations(
    markdown: str,
    evidence_ids: set[str],
    theme_labels: set[str],
    persona_names: set[str],
) -> list[str]:
    """Regex-scan for citation tags and return warnings for unresolved references.

    Scans for ``[E:...]``, ``(theme: ...)``, and ``(persona: ...)``. Returns one
    warning per tag that does not resolve against the provided sets.

    Parameters
    ----------
    markdown : str
        The deliverable markdown to scan.
    evidence_ids : set of str
        Valid evidence ids.
    theme_labels : set of str
        Valid theme labels.
    persona_names : set of str
        Valid persona names.

    Returns
    -------
    list of str
        Human-readable warnings, one per unresolved tag. Empty if all resolve.
    """
    warnings: list[str] = []

    for match in re.finditer(r"\[E:([^\]]+)\]", markdown):
        eid = match.group(1).strip()
        if eid not in evidence_ids:
            warnings.append(f"[E:{eid}] cited but not present in the fenced evidence.")

    for match in re.finditer(r"\(theme:\s*([^)]+)\)", markdown, re.IGNORECASE):
        label = match.group(1).strip()
        if label not in theme_labels:
            warnings.append(f"(theme: {label}) cited but not present in the fenced themes.")

    for match in re.finditer(r"\(persona:\s*([^)]+)\)", markdown, re.IGNORECASE):
        name = match.group(1).strip()
        if name not in persona_names:
            warnings.append(f"(persona: {name}) cited but not present in the fenced personas.")

    return warnings


def quantification_coverage(markdown: str) -> tuple[int, int]:
    """Count numeric tokens and how many are followed by a citation tag.

    Parameters
    ----------
    markdown : str
        Deliverable markdown to scan.

    Returns
    -------
    tuple[int, int]
        (tagged_count, total_count) where tagged_count is the number of numeric
        tokens followed within ~40 characters by a ``[E:`` or ``[assumption:``
        tag, and total_count is the total number of numeric tokens found (currency,
        percentages, or 2+ digit runs).

    Notes
    -----
    Numeric tokens are identified by the pattern: currency symbols (``$``, ``euro``,
    ``pound``, ``yen``) followed by digits with optional comma separators;
    standalone percentages (digits followed by ``%``); or runs of 2 or more digits
    optionally separated by commas.

    A numeric token is considered "tagged" if there is a ``[E:`` or
    ``[assumption:`` citation within the next 40 characters.
    """
    numeric_pattern = re.compile(r"(?:[$\u20ac\u00a3\u00a5][\d,]+|\d+%|\d{2,}(?:,\d{3})*)")
    citation_pattern = re.compile(r"\[(?:E:|assumption:)")

    matches = list(numeric_pattern.finditer(markdown))
    total = len(matches)
    if total == 0:
        return (0, 0)

    tagged = 0
    for match in matches:
        start = match.end()
        end = min(start + 40, len(markdown))
        window = markdown[start:end]
        if citation_pattern.search(window):
            tagged += 1

    return (tagged, total)


def lint_artifact(
    markdown: str,
    *,
    theme_labels: tuple[str, ...] = (),
    persona_names: tuple[str, ...] = (),
    evidence_ids: tuple[str, ...] = (),
) -> list[str]:
    """Run deterministic style and citation lints on deliverable markdown.

    Checks: em dash on non-blockquote lines; banned proof-words
    (verified, proven, guaranteed) outside blockquotes; unresolved citation tags
    via :func:`validate_citations`.

    Parameters
    ----------
    markdown : str
        The deliverable markdown to lint.
    theme_labels : tuple of str, optional
        Valid theme labels for citation validation.
    persona_names : tuple of str, optional
        Valid persona names for citation validation.
    evidence_ids : tuple of str, optional
        Valid evidence ids for citation validation.

    Returns
    -------
    list of str
        Lint warnings, one per issue. Empty if all checks pass.
    """
    warnings: list[str] = []

    banned = re.compile(r"\b(verified|proven|guaranteed)\b", re.IGNORECASE)
    for i, line in enumerate(markdown.split("\n"), start=1):
        if line.lstrip().startswith(">"):
            continue
        if "\u2014" in line:
            warnings.append(f"Line {i}: contains em dash (use two hyphens or rephrase).")
        if banned.search(line):
            warnings.append(
                f"Line {i}: contains banned proof-word "
                "(verified/proven/guaranteed) outside blockquote."
            )

    warnings.extend(
        validate_citations(
            markdown,
            set(evidence_ids),
            set(theme_labels),
            set(persona_names),
        )
    )

    return warnings


def to_footnotes(markdown: str) -> tuple[str, str]:
    """Convert inline citation tags to footnote markers and generate a Sources section.

    Inline ``(theme: LABEL)`` and ``(persona: NAME)`` tags are replaced with
    ``[^n]`` markers and a ``## Sources`` section is generated mapping each marker
    to its original tag. Evidence tags ``[E:id]`` are left inline. Returns both the
    clean markdown (for client-facing export) and an audit version with inline tags
    intact.

    Parameters
    ----------
    markdown : str
        The deliverable markdown with inline tags.

    Returns
    -------
    tuple of (str, str)
        ``(clean_markdown_with_footnotes, audit_markdown_with_inline_tags)``. The
        audit version is the input unchanged; the clean version has footnote
        markers and a generated Sources section.
    """
    audit = markdown
    clean = markdown
    sources: list[tuple[str, str]] = []
    counter = 1

    def _theme_sub(match: re.Match[str]) -> str:
        nonlocal counter
        label = match.group(1).strip()
        marker = f"[^{counter}]"
        sources.append((marker, f"Theme: {label}"))
        counter += 1
        return marker

    clean = re.sub(r"\(theme:\s*([^)]+)\)", _theme_sub, clean, flags=re.IGNORECASE)

    def _persona_sub(match: re.Match[str]) -> str:
        nonlocal counter
        name = match.group(1).strip()
        marker = f"[^{counter}]"
        sources.append((marker, f"Persona: {name}"))
        counter += 1
        return marker

    clean = re.sub(r"\(persona:\s*([^)]+)\)", _persona_sub, clean, flags=re.IGNORECASE)

    if sources:
        sources_section = "\n\n## Sources\n\n"
        for marker, text in sources:
            sources_section += f"{marker}: {text}  \n"
        clean += sources_section

    return clean, audit
