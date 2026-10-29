"""Vera: A/B (to E) test message variants against the synthetic panel.

Each persona sees every variant once and rates each on a 1 to 5 scale with one
reason, one objection, and ``would_share``: one ``role="respondent"`` JSON call
per persona. To blunt position bias, the display order rotates by one place per
persona while the letters stay attached to their variants.

Everything numeric is computed in code from the per-persona scores, never taken
from the model: per-variant mean, spread (population standard deviation),
rank, share count, and the "alienates" list (personas scoring 1 or 2). A score
that is not a whole number from 1 to 5, or a rating for an unknown letter, is
discarded rather than repaired.

Decision-readiness reuses :func:`agora.pipeline.readiness.readiness_tier` with
breadth = distinct personas who returned usable scores and reliability = 1.0
(there is a single elicitation pass, so there is no re-rating to measure
stability). Because one pass cannot show that rankings are stable, the tier is
capped at ``Moderate`` and the cap is stated in the result.

Generalises the reaction loop of
:func:`agora.pipeline.deliverables.panel_test` (one artifact, free-text
interview) into a structured multi-variant comparison.
"""

from __future__ import annotations

import statistics
import string
from collections.abc import Sequence
from typing import Any

from agora.llm.base import LLM, LLMError
from agora.pipeline.interview import _respondent_system
from agora.pipeline.readiness import readiness_label, readiness_tier
from agora.prompting import RESPONDENT_RULES, fence_data, render_prompt
from agora.types import Persona

MIN_VARIANTS = 2
MAX_VARIANTS = 5
ALIENATE_MAX_SCORE = 2
SINGLE_PASS_CAP = "moderate"
SINGLE_PASS_CAP_REASON = (
    "A single-pass test can reach at most Moderate: each persona rated the variants "
    "once, so this run cannot show whether the ranking would hold if the panel were "
    "asked again."
)
_TRUE_STRINGS = {"true", "yes", "y", "1"}


def variant_letters(count: int) -> list[str]:
    """Return the display letters for ``count`` variants (A, B, C, ...)."""
    return list(string.ascii_uppercase[:count])


def _rotated(letters: list[str], offset: int) -> list[str]:
    """Rotate the display order by ``offset`` places."""
    shift = offset % len(letters)
    return letters[shift:] + letters[:shift]


def _render_variants(variants: Sequence[str], order: list[str]) -> str:
    """Render the variants in display order, each under its letter."""
    by_letter = dict(zip(variant_letters(len(variants)), variants, strict=True))
    return "\n\n".join(
        f"### Version {letter}\n\n{fence_data(by_letter[letter], f'VARIANT_{letter}')}"
        for letter in order
    )


def _as_bool(value: Any) -> bool:
    """Coerce a model-supplied boolean; anything unreadable counts as False."""
    if isinstance(value, bool):
        return value
    return isinstance(value, str) and value.strip().lower() in _TRUE_STRINGS


def _parse_score(value: Any) -> int | None:
    """Return a 1 to 5 whole-number score, or None when invalid."""
    if isinstance(value, bool):
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value.strip())
    if isinstance(value, int) and 1 <= value <= 5:
        return value
    return None


def _elicit(
    llm: LLM, persona: Persona, variants: Sequence[str], order: list[str]
) -> dict[str, dict[str, Any]]:
    """Ask one persona to rate every variant; return valid ratings by letter."""
    prompt = render_prompt(
        "ab_test_rating",
        untrusted_rules=RESPONDENT_RULES,
        n=str(len(variants)),
        variants=_render_variants(variants, order),
    )
    raw = llm.complete_json(
        prompt, system=_respondent_system(persona), role="respondent", required_keys=("ratings",)
    )
    ratings = raw.get("ratings") if isinstance(raw, dict) else None
    if not isinstance(ratings, list):
        raise LLMError("ratings is not a list")
    valid_letters = set(order)
    parsed: dict[str, dict[str, Any]] = {}
    for item in ratings:
        if not isinstance(item, dict):
            continue
        letter = str(item.get("variant", "")).strip().upper().removeprefix("VERSION ").strip()
        score = _parse_score(item.get("score"))
        if letter not in valid_letters or score is None or letter in parsed:
            continue
        parsed[letter] = {
            "score": score,
            "reason": str(item.get("reason", "")).strip(),
            "objection": str(item.get("objection", "")).strip(),
            "would_share": _as_bool(item.get("would_share")),
        }
    return parsed


def ab_test(
    llm: LLM,
    personas: Sequence[Persona],
    variants: list[str],
    *,
    label: str = "A/B test",
) -> dict[str, Any]:
    """Rate 2 to 5 variants with every persona and compute the comparison in code.

    Parameters
    ----------
    llm : LLM
        Completion backend; one ``role="respondent"`` JSON call per persona.
    personas : Sequence[Persona]
        The panel.
    variants : list of str
        Variant texts, lettered A, B, C... in the order given.
    label : str, optional
        A name for the test, carried into the result and report.

    Returns
    -------
    dict
        ``{"label", "variants": [{"letter", "text"}], "panel": [...persona ids
        and names...], "responses": [...per persona ratings or error...],
        "results": [...per variant stats, ranked...], "readiness": {...}}``.
        Each result row holds ``letter``, ``text``, ``rank``, ``n``, ``mean``,
        ``spread``, ``share_count``, ``alienates`` (persona names scoring 1 or
        2), ``objections`` (``{"persona", "text", "score"}``), and ``reasons``.

    Raises
    ------
    ValueError
        If there are no personas, fewer than 2 or more than 5 variants, or a
        variant is blank.
    """
    if not personas:
        raise ValueError("an A/B test needs at least one persona")
    cleaned = [variant.strip() for variant in variants]
    if not MIN_VARIANTS <= len(cleaned) <= MAX_VARIANTS:
        raise ValueError(f"give between {MIN_VARIANTS} and {MAX_VARIANTS} variants")
    if any(not variant for variant in cleaned):
        raise ValueError("a variant is empty")

    letters = variant_letters(len(cleaned))
    responses: list[dict[str, Any]] = []
    for index, persona in enumerate(personas):
        order = _rotated(letters, index)
        entry: dict[str, Any] = {
            "persona_id": persona.id,
            "persona_name": persona.name,
            "display_order": order,
        }
        try:
            entry["ratings"] = _elicit(llm, persona, cleaned, order)
        except LLMError as error:
            entry["error"] = str(error)
            entry["ratings"] = {}
        responses.append(entry)

    results: list[dict[str, Any]] = []
    for letter, text in zip(letters, cleaned, strict=True):
        rated = [
            (response["persona_name"], response["ratings"][letter])
            for response in responses
            if letter in response["ratings"]
        ]
        scores = [rating["score"] for _, rating in rated]
        results.append(
            {
                "letter": letter,
                "text": text,
                "n": len(scores),
                "mean": round(statistics.fmean(scores), 2) if scores else None,
                "spread": round(statistics.pstdev(scores), 2) if scores else None,
                "share_count": sum(1 for _, rating in rated if rating["would_share"]),
                "alienates": [
                    name for name, rating in rated if rating["score"] <= ALIENATE_MAX_SCORE
                ],
                "objections": [
                    {"persona": name, "text": rating["objection"], "score": rating["score"]}
                    for name, rating in rated
                    if rating["objection"]
                ],
                "reasons": [
                    {"persona": name, "text": rating["reason"], "score": rating["score"]}
                    for name, rating in rated
                    if rating["reason"]
                ],
            }
        )

    # Rank: higher mean first; ties broken by lower spread (more agreement),
    # then by letter. Unrated variants sink to the bottom unranked.
    rated_results = sorted(
        (row for row in results if row["mean"] is not None),
        key=lambda row: (-row["mean"], row["spread"], row["letter"]),
    )
    for rank, row in enumerate(rated_results, start=1):
        row["rank"] = rank
    for row in results:
        row.setdefault("rank", None)
    results.sort(key=lambda row: (row["rank"] is None, row["rank"] or 0, row["letter"]))

    responded = [r for r in responses if r["ratings"]]
    raw_tier = readiness_tier(len(responded), 1.0, len(personas))
    capped = raw_tier == "broad"
    tier = SINGLE_PASS_CAP if capped else raw_tier
    readiness = {
        "tier": tier,
        "label": readiness_label(tier),
        "breadth": len(responded),
        "panel_size": len(personas),
        "reliability": 1.0,
        "capped": capped,
        "cap_reason": SINGLE_PASS_CAP_REASON,
    }

    return {
        "label": label,
        "variants": [
            {"letter": letter, "text": text} for letter, text in zip(letters, cleaned, strict=True)
        ],
        "panel": [{"persona_id": p.id, "persona_name": p.name} for p in personas],
        "responses": responses,
        "results": results,
        "readiness": readiness,
    }


AB_LIMITATIONS_MD = """## Limitations

This is a relative ranking of the variants by a synthetic panel of AI personas,
not a prediction of how any variant will perform in the market. Scores show how
these simulated consumers compared the options side by side; they do not
forecast click-through, conversion, sales, or share of voice, and a gap of a few
tenths of a point between means is within what re-asking the same panel could
change. Synthetic respondents also tend to compress extreme opinions toward the
middle and can drift toward agreeable answers. Use this to choose which variants
are worth a real test with real people, not to pick a winner outright.
"""


def _cell(text: str) -> str:
    """Escape a value for a markdown table cell."""
    return str(text).replace("|", "\\|").replace("\n", " ")


def _short(text: str, limit: int = 60) -> str:
    """Single-line preview of a variant for the ranking table."""
    flat = " ".join(text.split())
    return flat if len(flat) <= limit else flat[: limit - 3].rstrip() + "..."


def _fmt(value: float | None, digits: int = 2) -> str:
    return "n/a" if value is None else f"{value:.{digits}f}"


def render_ab_report(result: dict[str, Any]) -> str:
    """Render an A/B test result as markdown, entirely in code.

    Parameters
    ----------
    result : dict
        The value returned by :func:`ab_test`.

    Returns
    -------
    str
        A report with a ranking table, a section per variant (its text, every
        objection, and who it alienates), the decision-readiness line with the
        single-pass cap explained, and the mandatory limitations paragraph.
    """
    readiness = result["readiness"]
    panel_size = readiness["panel_size"]
    responded = readiness["breadth"]
    lines = [
        f"# {result['label']}",
        "",
        f"{len(result['variants'])} variants rated by {responded} of {panel_size} "
        "synthetic persona(s), each scoring every variant from 1 (puts me off) to "
        "5 (I would act on it). All figures below are computed in code from those scores.",
        "",
        "## Ranking",
        "",
        "| Rank | Variant | Mean | Spread | Ratings | Would share | Alienates |",
        "|---|---|---|---|---|---|---|",
    ]
    for row in result["results"]:
        rank = row["rank"] if row["rank"] is not None else "unranked"
        alienates = ", ".join(row["alienates"]) or "none"
        lines.append(
            f"| {rank} | {row['letter']}: {_cell(_short(row['text']))} | {_fmt(row['mean'])} | "
            f"{_fmt(row['spread'])} | {row['n']} | {row['share_count']} of {row['n']} | "
            f"{_cell(alienates)} |"
        )
    lines += [
        "",
        "Spread is the standard deviation of the scores: higher means the panel "
        "disagreed more. Ties in mean are ranked by lower spread. A persona "
        f"\"alienated\" by a variant scored it {ALIENATE_MAX_SCORE} or below.",
        "",
        f"**Decision-readiness:** {readiness['label']} ({responded} of {panel_size} "
        f"persona(s) gave usable ratings). {readiness['cap_reason']}",
    ]
    failed = [r["persona_name"] for r in result["responses"] if not r["ratings"]]
    if failed:
        lines += [
            "",
            f"No usable ratings from: {', '.join(failed)}. They are left out of every figure.",
        ]

    for row in result["results"]:
        lines += ["", f"## Variant {row['letter']}", ""]
        lines += [f"> {line}" if line else ">" for line in row["text"].splitlines()]
        lines += [
            "",
            f"Mean {_fmt(row['mean'])}, spread {_fmt(row['spread'])}, "
            f"{row['share_count']} of {row['n']} would share.",
            "",
            "**Objections**",
            "",
        ]
        if row["objections"]:
            lines += [
                f"- {item['persona']} (score {item['score']}): {item['text']}"
                for item in sorted(row["objections"], key=lambda item: item["score"])
            ]
        else:
            lines.append("- None recorded.")
        if row["alienates"]:
            lines += ["", f"**Alienates:** {', '.join(row['alienates'])}."]

    lines += ["", AB_LIMITATIONS_MD.strip(), ""]
    return "\n".join(lines)
