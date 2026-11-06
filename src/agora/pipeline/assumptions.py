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
_EVIDENCE_ID_RE = re.compile(r"\bE:\s*([A-Za-z0-9_.\-]+)")
_ASTROTURF_PATTERNS = (
    re.compile(r"seed.{0,40}(?:unaffiliated|independent|organic|grassroots)", re.IGNORECASE),
    re.compile(r"(?:unaffiliated|independent|organic|grassroots).{0,40}seed", re.IGNORECASE),
    re.compile(r"without company outreach", re.IGNORECASE),
    re.compile(r"appear independent", re.IGNORECASE),
    re.compile(r"astroturf", re.IGNORECASE),
    re.compile(r"fake review", re.IGNORECASE),
)


def _normalize_number(token: str) -> str:
    """Strip currency, percent, comma, and whitespace decoration from a numeric token."""
    core = token.strip().lstrip("$\u20ac\u00a3\u00a5").strip().rstrip("%").strip()
    return core.replace(",", "")


def _extract_numbers(text: str) -> set[str]:
    """Return the set of normalized numeric values appearing anywhere in ``text``."""
    return {norm for m in _NUMBER_RE.finditer(text) if (norm := _normalize_number(m.group(0)))}


_CODE_SECTIONS = frozenset({"evidence basis", "limitations", "sources", "evidence map"})


def _iter_scan_units(markdown: str) -> Iterator[str]:
    """Yield the enclosing scan unit (heading, list item, or sentence) for numeric scanning.

    Blockquote lines (including exported gate headers) and markdown table rows
    (the code-rendered ledger, sizing, and gate-appendix tables) are skipped so
    their numbers never enter the quantification denominator.
    """
    skipping = False
    for raw in markdown.split("\n"):
        stripped = raw.strip()
        heading = re.match(r"^(#{1,2})\s+(.*)$", stripped)
        if heading:
            # Sections code appends after the model's text (the Evidence Basis
            # count, limitations, the source list) state counts, not claims.
            skipping = heading.group(2).strip().lower() in _CODE_SECTIONS
        if skipping or not stripped or stripped.startswith(">") or stripped.startswith("|"):
            continue
        marker = re.match(r"^(?:[-*+]\s+|\d+\.\s+|#{1,6}\s+)", stripped)
        if marker:
            yield stripped[marker.end() :]
        else:
            for sentence in re.split(r"(?<=[.!?])\s+", stripped):
                sentence = sentence.strip()
                if sentence:
                    yield sentence


def _unverified_citation_id(citation: str, trust_by_id: dict[str, str] | None) -> str | None:
    """Return the first evidence id in ``citation`` mapped to the unverified tier."""
    if not trust_by_id:
        return None
    for match in _EVIDENCE_ID_RE.finditer(citation):
        eid = match.group(1)
        if trust_by_id.get(eid) == "unverified":
            return eid
    return None


def render_ledger(
    assumptions: list[dict[str, Any]], *, trust_by_id: dict[str, str] | None = None
) -> str:
    """Render the Assumptions Ledger as a markdown table.

    Parameters
    ----------
    assumptions : list of dict
        Each dict must have keys ``quantity``, ``value``, ``basis``,
        ``citation``, ``assumption_text``, and ``sensitivity``.
    trust_by_id : dict of str to str, optional
        Evidence id to trust tier. When a ``basis="source"`` row cites an
        ``unverified`` id, its Source cell is rendered as user-supplied and
        unconfirmed instead of a confirmed source. Defaults to None, which
        reproduces the prior output.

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
            if not citation:
                source = "MISSING BASIS"
            else:
                unverified_id = _unverified_citation_id(citation, trust_by_id)
                if unverified_id:
                    source = f"unverified source E:{unverified_id} (user-supplied, unconfirmed)"
                else:
                    source = citation.replace("|", "\\|")
        else:
            assumption_text = str(a.get("assumption_text", "")).strip()
            if assumption_text:
                source = f"assumption: {assumption_text}".replace("|", "\\|").replace("\n", " ")
            else:
                source = "MISSING BASIS"
        sensitivity = str(a.get("sensitivity", "")).replace("|", "\\|").replace("\n", " ")
        lines.append(f"| {quantity} | {value} | {source} | {sensitivity} |")

    return "\n".join(lines) + "\n"


def _norm_input_key(inp: dict[str, Any]) -> tuple[str, str]:
    """Return a normalized (label, value) key for build-input comparison."""
    label = str(inp.get("label", "")).strip().lower()
    value = _normalize_number(str(inp.get("value", "")))
    return (label, value)


def _input_is_assumption(inp: dict[str, Any]) -> bool:
    """Return True when an input carries no evidence id in its source (assumption basis)."""
    return not bool(_EVIDENCE_ID_RE.search(str(inp.get("source", ""))))


def _sizing_model_warnings(
    sizing: dict[str, Any], tier_totals: dict[str, tuple[float, float]]
) -> list[tuple[str, str]]:
    """Derive deterministic model-soundness warnings for a sizing dict.

    Covers computed-total ordering (TAM >= SAM >= SOM), reused bottom-up builds,
    share or ratio inputs on an assumption basis (universe-mismatch risk), and
    capture or conversion rate inputs lacking an external basis. Never raises on
    missing or malformed fields; on any internal error it returns the warnings
    collected so far.

    Parameters
    ----------
    sizing : dict
        The structured sizing dict passed to :func:`render_sizing`.
    tier_totals : dict of str to tuple of float
        Per-tier ``(top_down, bottom_up)`` computed totals.

    Returns
    -------
    list of tuple of str
        ``(severity, message)`` pairs, severity ``"WARNING"`` for defects code
        can prove (ordering, reused build) or ``"REVIEW"`` for heuristic flags
        code cannot prove from labels alone (undeclared-universe ratios,
        unjustified capture rates), in a deterministic order.
    """
    warnings: list[tuple[str, str]] = []
    try:
        rep: dict[str, float] = {}
        for tier in ("tam", "sam", "som"):
            top_val, bot_val = tier_totals.get(tier, (0.0, 0.0))
            rep[tier] = top_val if top_val > 0 else bot_val
        present = [(t, rep[t]) for t in ("tam", "sam", "som") if rep[t] > 0]
        for (name_hi, val_hi), (name_lo, val_lo) in zip(present, present[1:], strict=False):
            if val_lo > val_hi:
                warnings.append(
                    (
                        "WARNING",
                        f"computed {name_lo.upper()} exceeds computed {name_hi.upper()}; "
                        "TAM >= SAM >= SOM ordering violated",
                    )
                )

        build_sets: dict[str, frozenset[tuple[str, str]]] = {}
        for tier in ("tam", "sam", "som"):
            block = sizing.get(tier, {}) or {}
            for role in ("top_down", "bottom_up"):
                build = block.get(role, {}) or {}
                inputs = build.get("inputs", []) or []
                keys = frozenset(_norm_input_key(inp) for inp in inputs if isinstance(inp, dict))
                if keys:
                    build_sets[f"{tier.upper()} {role.replace('_', '-')}"] = keys
        for tier in ("tam", "sam", "som"):
            name = f"{tier.upper()} bottom-up"
            keys = build_sets.get(name)
            if not keys:
                continue
            for other_name, other_keys in build_sets.items():
                if other_name != name and keys == other_keys:
                    warnings.append(
                        (
                            "WARNING",
                            f"{tier.upper()} bottom-up reuses the same inputs as "
                            f"{other_name}; not an independent triangulation path",
                        )
                    )
                    break

        for tier in ("sam", "som"):
            block = sizing.get(tier, {}) or {}
            for role in ("top_down", "bottom_up"):
                build = block.get(role, {}) or {}
                for inp in build.get("inputs", []) or []:
                    if not isinstance(inp, dict):
                        continue
                    label = str(inp.get("label", ""))
                    low = label.lower()
                    has_numeric_ratio = bool(re.search(r"\d[\d,.]*\s*[mbk]?\s*/\s*\d", low))
                    has_share_word = bool(
                        re.search(r"\b(share|proportion|fraction|percent(?:age)?)\b", low)
                    )
                    is_ratio = has_numeric_ratio or has_share_word
                    if is_ratio:
                        warnings.append(
                            (
                                "REVIEW",
                                f"{tier.upper()} input '{label}' applies a population share or "
                                "ratio; confirm numerator and denominator share the TAM "
                                "population universe (a with-children share applied to an "
                                "all-households TAM is a mismatch)",
                            )
                        )

        for tier in ("tam", "sam", "som"):
            block = sizing.get(tier, {}) or {}
            for role in ("top_down", "bottom_up"):
                build = block.get(role, {}) or {}
                for inp in build.get("inputs", []) or []:
                    if not isinstance(inp, dict):
                        continue
                    label = str(inp.get("label", ""))
                    low = label.lower()
                    if ("capture" in low or "rate" in low) and _input_is_assumption(inp):
                        text = " ".join(
                            str(inp.get(key, ""))
                            for key in ("source", "assumption", "assumption_text")
                        ).lower()
                        has_basis = (
                            "benchmark" in text
                            or "based on" in text
                            or bool(_EVIDENCE_ID_RE.search(text))
                        )
                        if not has_basis:
                            warnings.append(
                                (
                                    "REVIEW",
                                    f"input '{label}' capture rate lacks an external basis",
                                )
                            )
    except Exception:  # crash-safe by contract: return whatever warnings were collected
        return warnings
    return warnings


def render_sizing(sizing: dict[str, Any]) -> str:
    """Compute and render TAM/SAM/SOM sizing with top-down/bottom-up triangulation.

    For ``formula`` in ``{"product", "sum"}`` the total is computed in code from
    the atomic ``inputs`` (model arithmetic is never trusted for these). For
    ``formula == "custom"`` the model's stated total is rendered verbatim with an
    explicit ``(unverified arithmetic)`` flag. A triangulation delta between the
    top-down and bottom-up TAM totals is computed; when it exceeds 15% a warning
    line is appended. A Bear/Base/Bull scenario table is rendered from
    ``scenarios``.

    Deterministic ``MODEL WARNING:`` lines are appended for model-soundness
    defects: a computed TAM >= SAM >= SOM ordering violation, a bottom-up build
    that reuses another build's inputs, a SAM or SOM share/ratio input on an
    assumption basis (universe-mismatch risk), and a capture or conversion rate
    input lacking an external basis. This never raises on missing fields.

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

    model_notes = _sizing_model_warnings(sizing, tier_totals)
    if model_notes:
        parts.append("\n".join(f"MODEL {severity}: {msg}" for severity, msg in model_notes))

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


BCG_GROWTH_THRESHOLD_PCT = 10.0
BCG_SHARE_THRESHOLD = 1.0


def _as_float(value: Any) -> float | None:
    """Coerce a JSON number (or numeric string like ``"6.5%"``) to float."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip().rstrip("%").replace(",", ""))
        except ValueError:
            return None
    return None


def bcg_quadrant(growth_pct: float, relative_share: float) -> str:
    """Classify a unit into a BCG quadrant from its growth and relative share.

    Thresholds are the textbook defaults: 10% market growth and a relative
    share of 1.0 (equal to the largest rival).

    Parameters
    ----------
    growth_pct : float
        Annual market growth in percent.
    relative_share : float
        The unit's share divided by its largest rival's share.

    Returns
    -------
    str
        ``"Star"``, ``"Cash cow"``, ``"Question mark"``, or ``"Dog"``.
    """
    high_growth = growth_pct >= BCG_GROWTH_THRESHOLD_PCT
    high_share = relative_share >= BCG_SHARE_THRESHOLD
    if high_growth and high_share:
        return "Star"
    if high_share:
        return "Cash cow"
    if high_growth:
        return "Question mark"
    return "Dog"


def render_bcg(bcg: dict[str, Any]) -> str:
    """Render a BCG growth-share table with quadrants classified in code.

    Parameters
    ----------
    bcg : dict
        ``{"units": [{"name", "market_growth_pct", "relative_share", "source"}]}``.
        Units whose numbers are missing or non-numeric are listed as
        unclassified rather than guessed.

    Returns
    -------
    str
        A ``## BCG Matrix`` section: a table sorted by quadrant then name, a
        quadrant count line, and the thresholds used.
    """
    order = {"Star": 0, "Question mark": 1, "Cash cow": 2, "Dog": 3, "Unclassified": 4}
    rows: list[tuple[str, str, str, str, str]] = []
    for unit in bcg.get("units", []) or []:
        if not isinstance(unit, dict):
            continue
        name = str(unit.get("name", "")).strip().replace("|", "\\|") or "Unnamed"
        growth = _as_float(unit.get("market_growth_pct"))
        share = _as_float(unit.get("relative_share"))
        source = str(unit.get("source", "")).strip().replace("|", "\\|")
        source = source or "[assumption: unsourced]"
        if growth is None or share is None or share < 0:
            quadrant = "Unclassified"
            growth_text = "n/a" if growth is None else f"{growth:.1f}%"
            share_text = "n/a" if share is None or share < 0 else f"{share:.2f}x"
        else:
            quadrant = bcg_quadrant(growth, share)
            growth_text, share_text = f"{growth:.1f}%", f"{share:.2f}x"
        rows.append((quadrant, name, growth_text, share_text, source))
    if not rows:
        return "## BCG Matrix\n\nNo portfolio units were provided.\n"
    rows.sort(key=lambda row: (order[row[0]], row[1].lower()))
    lines = [
        "## BCG Matrix",
        "",
        "| Unit | Market growth | Relative share | Quadrant | Source |",
        "|---|---|---|---|---|",
    ]
    lines += [f"| {n} | {g} | {r} | {q} | {src} |" for q, n, g, r, src in rows]
    counts = {name: sum(1 for row in rows if row[0] == name) for name in order}
    summary = ", ".join(f"{name}: {count}" for name, count in counts.items() if count)
    lines += [
        "",
        f"Quadrant counts: {summary}.",
        "",
        f"Quadrants are computed in code: high growth means at least "
        f"{BCG_GROWTH_THRESHOLD_PCT:.0f}% annual market growth; high share means a relative "
        f"share of at least {BCG_SHARE_THRESHOLD:.1f}x the largest rival.",
    ]
    return "\n".join(lines) + "\n"


def render_perceptual_map(perceptual_map: dict[str, Any]) -> str:
    """Render a perceptual map chart plus a coordinates table, in code.

    Coordinates are clamped to [0, 1]; points without numeric coordinates are
    dropped from the chart and listed as unplaced.

    Parameters
    ----------
    perceptual_map : dict
        ``{"x_axis", "y_axis", "points": [{"label", "x", "y", "source"}]}``.

    Returns
    -------
    str
        A ``## Perceptual Map`` section: a mermaid quadrant chart and a
        markdown table of every placement with its source.
    """
    placed: list[dict[str, Any]] = []
    unplaced: list[str] = []
    for point in perceptual_map.get("points", []) or []:
        if not isinstance(point, dict):
            continue
        label = str(point.get("label", "")).strip() or "Unnamed"
        x, y = _as_float(point.get("x")), _as_float(point.get("y"))
        if x is None or y is None:
            unplaced.append(label)
            continue
        placed.append(
            {
                "label": label,
                "x": min(1.0, max(0.0, x)),
                "y": min(1.0, max(0.0, y)),
                "source": str(point.get("source", "")).strip() or "[assumption: unsourced]",
            }
        )
    x_axis = str(perceptual_map.get("x_axis", "Low to High"))
    y_axis = str(perceptual_map.get("y_axis", "Low to High"))
    chart = render_positioning_map({"x_axis": x_axis, "y_axis": y_axis, "points": placed})
    lines = [
        "## Perceptual Map",
        "",
        chart.rstrip(),
        "",
        f"| Brand | {x_axis.replace('|', '/')} (x) | {y_axis.replace('|', '/')} (y) | Source |",
        "|---|---|---|---|",
    ]
    for point in placed:
        label = point["label"].replace("|", "\\|")
        source = point["source"].replace("|", "\\|")
        lines.append(f"| {label} | {point['x']:.2f} | {point['y']:.2f} | {source} |")
    if not placed:
        lines.append("| (no placements provided) | | | |")
    if unplaced:
        lines += ["", "Not placed (no numeric coordinates): " + ", ".join(unplaced) + "."]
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
    forms ``(E:<id>)``, ``(theme: LABEL)``, and ``(persona: NAME)``. Compound
    groups are split into one tag each: paren groups on ``;`` and evidence
    brackets on ``,`` or ``;`` (with any embedded ``E:`` prefix stripped), so
    ``(theme: A; theme: B)`` yields two tags and ``[E:ev_a, E:ev_b]`` yields two
    evidence tags that share the enclosing span. Assumption brackets are never
    split, since their free text may contain commas.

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
        span = match.span()
        if match.group(1).lower() == "e":
            for part in re.split(r"[;,]", match.group(2)):
                value = re.sub(r"^\s*E\s*:\s*", "", part, flags=re.IGNORECASE).strip()
                if value:
                    tags.append({"type": "evidence", "value": value, "span": span})
        else:
            tags.append({"type": "assumption", "value": match.group(2).strip(), "span": span})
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


_DASH_VARIANTS_RE = re.compile(r"\s*(?:--+|\u2014|\u2013)\s*")
_WHITESPACE_RE = re.compile(r"\s+")
_TOKEN_BOUNDARY = " -:,;.?!)\"'"


def _boundary_prefix(shorter: str, longer: str) -> bool:
    """Return True when ``shorter`` is ``longer`` cut at a token boundary.

    A mid-word prefix (``price`` against ``priceless``) never matches: the
    character in ``longer`` right after the shared prefix must be a token
    boundary (whitespace or separator punctuation).
    """
    if not longer.startswith(shorter):
        return False
    return len(longer) == len(shorter) or longer[len(shorter)] in _TOKEN_BOUNDARY


def _resolves_uniquely(cited: str, valid: set[str], *, first_token: bool) -> bool:
    """Return True when a cited name or label resolves to exactly one valid entry.

    Resolution is casefolded and punctuation-normalized (dash variants such as
    ``--``, an en dash, or an em dash all read as ``-``; whitespace runs
    collapse) and accepts, besides an exact match: the cited text being a
    token-boundary prefix of one valid entry (a shorthand cite), one valid
    entry being a token-boundary prefix of the cited text (a label restated
    with an explanatory suffix), and, when ``first_token`` is set, the cited
    text equalling the first whitespace token of one valid entry (a persona
    cited by first name). Mid-word prefixes never match (``Priceless`` cannot
    resolve to ``Price``), anything matching zero or more than one valid
    entry stays unresolved, and divergent text past a shared prefix never
    resolves: ambiguity is never guessed.

    Parameters
    ----------
    cited : str
        The cited name or label as written in the artifact.
    valid : set of str
        The known-good names or labels.
    first_token : bool
        Also accept a unique first-token match (personas cited by first name).

    Returns
    -------
    bool
        True when exactly one valid entry matches.
    """

    def _norm(text: str) -> str:
        text = text.casefold().strip().strip("\"'").strip()
        text = _DASH_VARIANTS_RE.sub(" - ", text)
        return _WHITESPACE_RE.sub(" ", text).strip()

    needle = _norm(cited)
    if not needle:
        return False
    matches = set()
    for entry in valid:
        hay = _norm(entry)
        if (
            needle == hay
            or _boundary_prefix(needle, hay)
            or _boundary_prefix(hay, needle)
            or (first_token and hay.split() and needle == hay.split()[0])
        ):
            matches.add(entry)
    return len(matches) == 1


def validate_citations(
    markdown: str,
    evidence_ids: set[str],
    theme_labels: set[str],
    persona_names: set[str],
) -> list[str]:
    """Regex-scan for citation tags and return warnings for unresolved references.

    Delegates tag parsing to :func:`parse_citation_tags` (bracket and paren forms,
    compound groups) and returns one warning per evidence, theme, or persona tag
    that does not resolve. Evidence ids resolve by exact match only. Theme labels
    and persona names also resolve on a unique casefolded prefix or containment
    match (and personas on a unique first-name match), so natural restatements
    like ``(persona: Dana)`` for "Dana Okafor-Reyes" or a theme label carrying an
    explanatory suffix do not read as fabrications; ambiguous matches stay
    unresolved.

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
            if not _resolves_uniquely(value, theme_labels, first_token=False):
                warnings.append(f"(theme: {value}) cited but not present in the fenced themes.")
        elif tag_type == "persona" and value not in persona_names:
            if not _resolves_uniquely(value, persona_names, first_token=True):
                warnings.append(f"(persona: {value}) cited but not present in the fenced personas.")
    return warnings


def _has_grounding_tag(tags: list[dict[str, Any]]) -> bool:
    """Return True if a quantity carries any provenance tag.

    Traceability is trust-agnostic: an evidence, assumption, theme, or persona
    tag all make a quantity traceable. Source reliability (verified vs reported
    vs unverified) is a separate, categorical concern surfaced by the ledger,
    the Evidence Basis disclosure, and the grounding gate dimension, never
    blended into this coverage count as an invented confidence weight.
    """
    return bool(tags)


def quantification_coverage(
    markdown: str,
    *,
    ledger_values: Sequence[str] = (),
) -> tuple[int, int]:
    """Count unique decision quantities and how many carry provenance.

    This is a deterministic TRACEABILITY metric, not a reliability score: a
    numeric token is credited when any citation tag (see
    :func:`parse_citation_tags`) appears within its enclosing sentence or list
    item, or when its normalized value appears in ``ledger_values`` (an
    assumptions-ledger row). Source reliability (the verified, reported, or
    unverified trust tier of a cited row) is handled separately and
    categorically by the assumptions ledger rendering, the Evidence Basis
    disclosure, and the grounding gate dimension, so no invented confidence
    coefficient is blended into this count. Quantities are counted once per
    normalized value, so repeating a figure needs no re-tagging.

    Blockquote lines (including exported gate headers) and markdown table rows
    (the code-rendered ledger, sizing, and gate-appendix tables) are excluded
    from the denominator, as are bare years (19xx/20xx), version-like tokens,
    and numbers inside citation anchors (``[E:<id>]``, ``T5``).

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
        ``(traceable_count, total_count)`` over unique normalized quantities.
    """
    credited = _credit_quantities(markdown, ledger_values)
    total = len(credited)
    tagged = sum(1 for is_credited, _ in credited.values() if is_credited)
    return (tagged, total)


def uncited_quantities(markdown: str, *, ledger_values: Sequence[str] = ()) -> list[str]:
    """Return the figures in ``markdown`` that carry no citation, as first written.

    Uses exactly the scan rules of :func:`quantification_coverage`, so table
    rows, blockquotes, bare years and version-like tokens never count.
    """
    return [
        token
        for is_credited, token in _credit_quantities(markdown, ledger_values).values()
        if not is_credited
    ]


_ISO_DATE_RE = re.compile(
    r"\b\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}(?::\d{2})?(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?)?\b"
)


def _credit_quantities(
    markdown: str, ledger_values: Sequence[str]
) -> dict[str, tuple[bool, str]]:
    """Map each normalized quantity to (credited anywhere, first token as written)."""
    ledger_norm: set[str] = set()
    for value in ledger_values:
        ledger_norm |= _extract_numbers(str(value))

    credited: dict[str, tuple[bool, str]] = {}
    for unit in _iter_scan_units(markdown):
        tags = parse_citation_tags(unit)
        has_tag = _has_grounding_tag(tags)
        spans = [tag["span"] for tag in tags]
        # Dates (e.g. "accessed 2026-11-05" in a Sources line) are not figures.
        scan = _ISO_DATE_RE.sub(lambda m: " " * len(m.group(0)), unit)
        for match in _NUMBER_RE.finditer(scan):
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
            previous, first_token = credited.get(norm, (False, token.strip()))
            credited[norm] = (previous or crediting, first_token)
    return credited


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
    An astroturf and undisclosed-endorsement heuristic also scans the joined
    non-blockquote text for a "seed" recommendation near words like
    "unaffiliated" or "independent", and for phrases such as "without company
    outreach", "appear independent", "astroturf", or "fake review".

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

    scan_text = " ".join(line for line in markdown.split("\n") if not line.lstrip().startswith(">"))
    if any(pattern.search(scan_text) for pattern in _ASTROTURF_PATTERNS):
        warnings.append(
            "possible undisclosed-endorsement or astroturf recommendation; "
            "require disclosed testers and published methodology"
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
