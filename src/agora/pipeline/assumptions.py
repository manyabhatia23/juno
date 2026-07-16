"""Shared utilities for consulting deliverables and their quality gate.

Provides deterministic rendering of assumptions ledgers, sizing tables, positioning
maps, capability tables, and battlecards, plus validation helpers (citation
resolution, quantification coverage, style lints, footnote conversion) that the
consulting deliverables and gate use to enforce grounding discipline.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Sequence
from typing import Any

_CURRENCY_RE = r"[$\u20ac\u00a3\u00a5]\s?\d[\d,]*(?:\.\d+)?"
_PERCENT_RE = r"\d+(?:\.\d+)?\s?%"
_BARE_NUMBER_RE = r"(?<![A-Za-z\d._])\d[\d,]*(?:\.\d+)?"
_NUMBER_RE = re.compile(f"{_CURRENCY_RE}|{_PERCENT_RE}|{_BARE_NUMBER_RE}")
_YEAR_RE = re.compile(r"^(?:19|20)\d{2}$")


def _normalize_number(token: str) -> str:
    """Strip currency, percent, comma, and whitespace decoration from a numeric token."""
    core = token.strip().lstrip("$\u20ac\u00a3\u00a5").strip().rstrip("%").strip()
    return core.replace(",", "")


def _extract_numbers(text: str) -> set[str]:
    """Return the set of normalized numeric values appearing anywhere in ``text``."""
    return {norm for m in _NUMBER_RE.finditer(text) if (norm := _normalize_number(m.group(0)))}


def _iter_scan_units(markdown: str) -> Iterator[str]:
    """Yield the enclosing scan unit (heading, list item, or sentence) for numeric scanning.

    Blockquote lines (including exported gate headers) and markdown table rows
    (the code-rendered ledger, sizing, and gate-appendix tables) are skipped so
    their numbers never enter the quantification denominator.
    """
    for raw in markdown.split("\n"):
        stripped = raw.strip()
        if not stripped or stripped.startswith(">") or stripped.startswith("|"):
            continue
        marker = re.match(r"^(?:[-*+]\s+|\d+\.\s+|#{1,6}\s+)", stripped)
        if marker:
            yield stripped[marker.end() :]
        else:
            for sentence in re.split(r"(?<=[.!?])\s+", stripped):
                sentence = sentence.strip()
                if sentence:
                    yield sentence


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
            citation = str(a.get("citation", "")).strip()
            source = citation.replace("|", "\\|") if citation else "MISSING BASIS"
        else:
            assumption_text = str(a.get("assumption_text", "")).strip()
            if assumption_text:
                source = f"assumption: {assumption_text}".replace("|", "\\|").replace("\n", " ")
            else:
                source = "MISSING BASIS"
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

    def _to_number(raw: object) -> tuple[float, bool]:
        """Coerce a sizing input to float; return ``(value, ok)``."""
        try:
            return float(raw), True
        except (TypeError, ValueError):
            return 0.0, False

    def _render_build(build: dict[str, Any], label: str) -> tuple[str, float]:
        formula = build.get("formula", "custom")
        inputs = build.get("inputs", [])
        total_label = build.get("total_label", "Total")

        lines = [f"**{label}**", ""]
        if not inputs and formula != "custom":
            lines.append("No inputs provided.")
            return "\n".join(lines), 0.0

        if formula in ("product", "sum"):
            values: list[float] = []
            invalid = False
            negative = False
            for inp in inputs:
                val, ok = _to_number(inp.get("value", 1 if formula == "product" else 0))
                if not ok:
                    invalid = True
                    display = str(inp.get("value", ""))
                else:
                    if val < 0:
                        negative = True
                    values.append(val)
                    display = f"{val:,}"
                lines.append(
                    f"- {inp.get('label', '')}: {display} {inp.get('unit', '')} "
                    f"({inp.get('source', '')})"
                )
            if invalid or negative:
                reason = "non-numeric" if invalid else "negative"
                lines.append(
                    f"\n**{total_label}**: not computed ({reason} input; arithmetic skipped)"
                )
                return "\n".join(lines), 0.0
            if formula == "product":
                total = 1.0
                for val in values:
                    total *= val
            else:
                total = sum(values)
            lines.append(f"\n**{total_label}**: {total:,.0f}")
            return "\n".join(lines), total
        # custom formula: list inputs, flag total as unverified
        for inp in inputs:
            lines.append(
                f"- {inp.get('label', '')}: {inp.get('value', '')} "
                f"{inp.get('unit', '')} ({inp.get('source', '')})"
            )
        total_raw = build.get("total", 0)
        total, ok = _to_number(total_raw)
        if not ok:
            lines.append(f"\n**{total_label}**: (invalid total: {total_raw!r})")
            return "\n".join(lines), 0.0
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


def parse_citation_tags(text: str) -> list[dict[str, Any]]:
    """Parse every citation tag form the consulting prompts teach.

    Recognizes bracket forms ``[E:<id>]`` and ``[assumption: <text>]`` and paren
    forms ``(E:<id>)``, ``(theme: LABEL)``, and ``(persona: NAME)``. Compound paren
    groups separated by ``;`` are split into one tag each, so
    ``(theme: A; theme: B; persona: C)`` yields three tags that share the group's
    character span.

    Parameters
    ----------
    text : str
        Markdown or a single line to scan.

    Returns
    -------
    list of dict
        One dict per tag with keys ``type`` (``"evidence"``, ``"theme"``,
        ``"persona"``, or ``"assumption"``), ``value`` (the id, label, name, or
        assumption text), and ``span`` (the ``(start, end)`` character offsets of
        the enclosing tag or paren group).
    """
    tags: list[dict[str, Any]] = []
    for match in re.finditer(r"\[(E|assumption)\s*:\s*([^\]]+)\]", text, re.IGNORECASE):
        tag_type = "evidence" if match.group(1).lower() == "e" else "assumption"
        tags.append({"type": tag_type, "value": match.group(2).strip(), "span": match.span()})
    for match in re.finditer(r"\(([^)]+)\)", text):
        span = match.span()
        for part in match.group(1).split(";"):
            part_match = re.match(r"\s*(theme|persona|E)\s*:\s*(.+?)\s*$", part, re.IGNORECASE)
            if not part_match:
                continue
            key = part_match.group(1).lower()
            tag_type = {"theme": "theme", "persona": "persona", "e": "evidence"}[key]
            tags.append({"type": tag_type, "value": part_match.group(2).strip(), "span": span})
    return tags


def validate_citations(
    markdown: str,
    evidence_ids: set[str],
    theme_labels: set[str],
    persona_names: set[str],
) -> list[str]:
    """Regex-scan for citation tags and return warnings for unresolved references.

    Delegates tag parsing to :func:`parse_citation_tags` (bracket and paren forms,
    compound groups) and returns one warning per evidence, theme, or persona tag
    that does not resolve against the provided sets.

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
    for tag in parse_citation_tags(markdown):
        tag_type = tag["type"]
        value = tag["value"]
        if tag_type == "evidence" and value not in evidence_ids:
            warnings.append(f"[E:{value}] cited but not present in the fenced evidence.")
        elif tag_type == "theme" and value not in theme_labels:
            warnings.append(f"(theme: {value}) cited but not present in the fenced themes.")
        elif tag_type == "persona" and value not in persona_names:
            warnings.append(f"(persona: {value}) cited but not present in the fenced personas.")
    return warnings


def quantification_coverage(markdown: str, *, ledger_values: Sequence[str] = ()) -> tuple[int, int]:
    """Count unique decision quantities and how many are grounded.

    A numeric token is credited when any citation tag (see
    :func:`parse_citation_tags`) appears within its enclosing sentence or list
    item, or when its normalized value appears in ``ledger_values`` (an
    assumptions-ledger row). Quantities are counted once per normalized value, so
    repeating a figure needs no re-tagging.

    Blockquote lines (including exported gate headers) and markdown table rows
    (the code-rendered ledger, sizing, and gate-appendix tables) are excluded from
    the denominator, as are bare years (19xx/20xx), version-like tokens, and
    numbers inside citation anchors (``[E:<id>]``, ``T5``).

    Parameters
    ----------
    markdown : str
        Deliverable markdown to scan.
    ledger_values : Sequence[str], optional
        Values from structured assumptions-ledger rows (quantity and value
        fields). A prose number whose normalized form matches one of these is
        credited even without an inline tag.

    Returns
    -------
    tuple[int, int]
        ``(credited_count, total_count)`` over unique normalized quantities.
    """
    ledger_norm: set[str] = set()
    for value in ledger_values:
        ledger_norm |= _extract_numbers(str(value))

    credited: dict[str, bool] = {}
    for unit in _iter_scan_units(markdown):
        tags = parse_citation_tags(unit)
        has_tag = bool(tags)
        spans = [tag["span"] for tag in tags]
        for match in _NUMBER_RE.finditer(unit):
            start, end = match.start(), match.end()
            if any(s <= start and end <= e for s, e in spans):
                continue
            token = match.group(0)
            is_currency = token[0] in "$\u20ac\u00a3\u00a5"
            is_percent = token.rstrip().endswith("%")
            norm = _normalize_number(token)
            if not norm:
                continue
            if not is_currency and not is_percent:
                if len(norm.replace(".", "")) < 2:
                    continue
                if _YEAR_RE.match(norm):
                    continue
                tail = unit[end : end + 2]
                if len(tail) == 2 and tail[0] == "." and tail[1].isdigit():
                    continue
            crediting = has_tag or norm in ledger_norm
            credited[norm] = credited.get(norm, False) or crediting

    total = len(credited)
    tagged = sum(1 for value in credited.values() if value)
    return (tagged, total)


def lint_artifact(
    markdown: str,
    *,
    theme_labels: tuple[str, ...] = (),
    persona_names: tuple[str, ...] = (),
    evidence_ids: tuple[str, ...] = (),
) -> list[str]:
    """Run deterministic style and citation lints on deliverable markdown.

    Checks (all skipping blockquote lines): em dash; banned proof-words
    (verified, proven, guaranteed) outside citation tags; bare ``[n]`` markers
    carried over from a brief; assumptions-ledger rows rendered ``MISSING BASIS``;
    and unresolved citation tags via :func:`validate_citations`.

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
    bare_citation = re.compile(r"\[\d+\]")
    for i, line in enumerate(markdown.split("\n"), start=1):
        if line.lstrip().startswith(">"):
            continue
        if "\u2014" in line:
            warnings.append(f"Line {i}: contains em dash (use two hyphens or rephrase).")
        tag_spans = [tag["span"] for tag in parse_citation_tags(line)]
        for banned_match in banned.finditer(line):
            if any(s <= banned_match.start() and banned_match.end() <= e for s, e in tag_spans):
                continue
            warnings.append(
                f"Line {i}: contains banned proof-word "
                "(verified/proven/guaranteed) outside blockquote."
            )
            break
        if bare_citation.search(line):
            warnings.append(
                f"Line {i}: bare [n] citation marker "
                "(untranslatable brief-style citation); re-cite as [E:<id>]."
            )
        if "MISSING BASIS" in line:
            warnings.append(
                f"Line {i}: assumptions ledger row missing its basis "
                "(source citation or assumption text)."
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
