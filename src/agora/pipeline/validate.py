"""Empirical validation of the synthetic persona panel against real data.

This is the one pipeline that answers Agora's literal purpose question: do the
synthetic personas actually reproduce real human responses? It elicits numeric
answers to a scaled question from the active persona panel, compares their
distribution against a real sample with
:func:`agora.validation.compare_distributions`, and records the result as a
:class:`~agora.types.Validation`.

Statistical honesty is the whole point, so three rules are enforced in code,
not left to the caller:

1. Unit of analysis is the DISTINCT persona. Repeated draws from one persona
   are correlated LLM sampling noise, not independent market observations, so
   they are averaged into ONE representative value per persona before the test.
   ``n_simulated`` is therefore the persona count, never persona x draws.
   Treating draws as independent would be pseudo-replication and would inflate
   apparent power.
2. Within-persona spread is reported separately as a ``response_stability``
   diagnostic, never folded into the market sample size.
3. A positive "match" reading is gated on ``MIN_PERSONAS_FOR_MATCH`` distinct
   personas on BOTH sides. Below that, the KS non-rejection boolean is reported
   as "insufficient power" (absence of evidence), never as validation.
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

from agora.llm.base import LLM, LLMError
from agora.pipeline.persona_render import render_persona_system
from agora.prompting import UNTRUSTED_RULES, render_prompt
from agora.store.personas import PersonaStore
from agora.store.validations import ValidationStore
from agora.types import Persona, Validation, new_id
from agora.validation import compare_distributions

# Distinct personas required on BOTH sides before a "match" verdict is allowed.
# Below this the comparison has too little power for a non-significant result to
# mean anything; it is reported as "insufficient power" instead. Thirty is the
# conventional floor for the central-limit approximation the t-test leans on and
# a realistic (expensive) target for a calibrated panel.
MIN_PERSONAS_FOR_MATCH = 30

# Prompt framings cycled across the internal draws for one persona. Varying the
# framing spreads sampling noise so the per-persona mean is a more stable point
# estimate; the variation is a stability device, not extra market observations.
_FRAMINGS = (
    "Answer with a single number and nothing else.",
    "First impression only: reply with just the number.",
    "Weighing the downsides too, give your honest rating as one number.",
    "If a friend asked you right now, what would you say? Reply with only the number.",
    "Take a moment, then answer with one number on the scale.",
)

_NUMBER_RE = re.compile(r"[-+]?\d+(?:\.\d+)?")


def _parse_number(text: str, scale_min: int, scale_max: int) -> float | None:
    """Extract the first number from ``text`` and clamp it to the scale.

    Parameters
    ----------
    text : str
        Raw LLM completion.
    scale_min, scale_max : int
        Inclusive bounds the answer is clamped into.

    Returns
    -------
    float or None
        The parsed, clamped value, or ``None`` when no number is present.
    """
    match = _NUMBER_RE.search(text)
    if match is None:
        return None
    value = float(match.group())
    return max(float(scale_min), min(float(scale_max), value))


def elicit_numeric_responses(
    llm: LLM,
    persona: Persona,
    question: str,
    scale_min: int,
    scale_max: int,
    draws: int = 5,
) -> list[float]:
    """Elicit ``draws`` numeric answers to a scaled question from one persona.

    Each draw uses a different prompt framing (cycled from :data:`_FRAMINGS`) so
    the returned values sample the persona's response noise rather than repeating
    one deterministic answer. The caller averages these into a single
    representative value; the spread across them is a per-persona stability
    diagnostic, not independent observations.

    Parameters
    ----------
    llm : LLM
        Completion backend; calls use role ``"respondent"`` so the persona
        answers in character.
    persona : Persona
        The synthetic respondent.
    question : str
        The scaled question to answer, e.g. "Rate the appeal of this meal kit".
    scale_min, scale_max : int
        Inclusive numeric scale bounds; parsed answers are clamped into them.
    draws : int, optional
        Number of draws to elicit, by default 5. Must be positive.

    Returns
    -------
    list of float
        One value per successfully parsed draw, in order.

    Raises
    ------
    ValueError
        If ``draws`` is not positive or the scale is empty (``scale_min`` above
        ``scale_max``).
    LLMError
        If not a single draw yields a parseable number.
    """
    if draws <= 0:
        raise ValueError("draws must be a positive integer")
    if scale_min > scale_max:
        raise ValueError("scale_min must not exceed scale_max")

    system = (
        render_persona_system(persona)
        + "\n\n"
        + render_prompt("respondent_rules")
        + "\n\n"
        + UNTRUSTED_RULES
    )

    values: list[float] = []
    for index in range(draws):
        framing = _FRAMINGS[index % len(_FRAMINGS)]
        prompt = (
            f"Question: {question}\n"
            f"Rate on a scale from {scale_min} to {scale_max} "
            "(whole or decimal numbers allowed).\n"
            f"{framing}"
        )
        answer = llm.complete(prompt, system=system, role="respondent")
        parsed = _parse_number(answer, scale_min, scale_max)
        if parsed is not None:
            values.append(parsed)

    if not values:
        raise LLMError(
            f"persona {persona.id} produced no parseable numeric answer over {draws} draw(s)"
        )
    return values


def read_numeric_csv(path: str | Path) -> list[float]:
    """Read a column of real numeric responses from a CSV file.

    Reads the first cell of every row, coercing it to ``float``. Cells that do
    not parse (a header label, a blank line) are skipped, so a single-column CSV
    with or without a header both work.

    Parameters
    ----------
    path : str or Path
        Path to the CSV file.

    Returns
    -------
    list of float
        Every parseable value, in file order.

    Raises
    ------
    FileNotFoundError
        If ``path`` does not exist.
    ValueError
        If the file contains no parseable numeric value.
    """
    csv_path = Path(path).expanduser()
    if not csv_path.exists():
        raise FileNotFoundError(f"real responses CSV not found: {csv_path}")

    values: list[float] = []
    with csv_path.open(newline="", encoding="utf-8") as handle:
        for row in csv.reader(handle):
            if not row:
                continue
            try:
                values.append(float(row[0].strip()))
            except (ValueError, IndexError):
                continue

    if not values:
        raise ValueError(f"no numeric values found in {csv_path}")
    return values


def _cohens_d(simulated: list[float], real: list[float]) -> float:
    """Return the pooled-standard-deviation effect size between two samples.

    Parameters
    ----------
    simulated, real : list of float
        The two samples. Each must be non-empty.

    Returns
    -------
    float
        Cohen's d, the standardized mean difference. ``0.0`` when the pooled
        standard deviation is zero (identical, zero-variance samples).
    """
    import numpy as np

    sim = np.asarray(simulated, dtype=float)
    rea = np.asarray(real, dtype=float)
    n_sim, n_rea = len(sim), len(rea)
    # Sample variances; guard the single-observation case where ddof=1 is undefined.
    var_sim = float(np.var(sim, ddof=1)) if n_sim > 1 else 0.0
    var_rea = float(np.var(rea, ddof=1)) if n_rea > 1 else 0.0
    if n_sim + n_rea - 2 <= 0:
        return 0.0
    pooled_var = ((n_sim - 1) * var_sim + (n_rea - 1) * var_rea) / (n_sim + n_rea - 2)
    pooled_std = pooled_var**0.5
    if pooled_std == 0.0:
        return 0.0
    return (float(np.mean(sim)) - float(np.mean(rea))) / pooled_std


def interpret(
    n_simulated: int,
    n_real: int,
    same_distribution: bool,
    ks_pvalue: float,
    effect_size: float,
    *,
    alpha: float = 0.05,
    min_personas: int = MIN_PERSONAS_FOR_MATCH,
) -> tuple[str, str]:
    """Turn raw test output into a power-aware verdict and honest reading.

    The verdict is one of ``"insufficient_power"``, ``"match"``, or
    ``"mismatch"``. A "match" is only ever returned when BOTH samples reach
    ``min_personas`` distinct observations; below that a non-significant KS
    result is reported as insufficient power (absence of evidence), never as
    validation.

    Parameters
    ----------
    n_simulated, n_real : int
        Distinct-persona / real-respondent counts (the effective sample sizes).
    same_distribution : bool
        The raw KS non-rejection boolean from
        :func:`~agora.validation.compare_distributions`.
    ks_pvalue : float
        The KS p-value, quoted in the interpretation.
    effect_size : float
        Cohen's d between the two samples.
    alpha : float, optional
        Significance level, by default 0.05.
    min_personas : int, optional
        Distinct-persona floor for a "match" verdict, by default
        :data:`MIN_PERSONAS_FOR_MATCH`.

    Returns
    -------
    tuple of (str, str)
        ``(verdict, interpretation)``.
    """
    effective_n = min(n_simulated, n_real)
    if effective_n < min_personas:
        interpretation = (
            f"Insufficient power to validate (n={n_simulated} simulated personas vs "
            f"n={n_real} real responses; effective n={effective_n}). A non-significant "
            "test here is absence of evidence, not evidence of a match: with so few "
            "distinct personas the comparison cannot detect a real difference. "
            f"Validation-grade comparison needs at least {min_personas} distinct "
            "calibrated personas on each side. Treat this result as directional only "
            f"(Cohen's d={effect_size:.2f}, KS p={ks_pvalue:.3f})."
        )
        return "insufficient_power", interpretation

    if same_distribution:
        interpretation = (
            f"At adequate sample size (n={n_simulated} vs n={n_real}) the simulated and "
            f"real distributions are not distinguishable (KS p={ks_pvalue:.3f} >= {alpha}, "
            f"Cohen's d={effect_size:.2f}). This supports fidelity, though non-rejection "
            "is never proof of identical distributions."
        )
        return "match", interpretation

    interpretation = (
        f"At adequate sample size (n={n_simulated} vs n={n_real}) the simulated and real "
        f"distributions differ significantly (KS p={ks_pvalue:.3f} < {alpha}, Cohen's "
        f"d={effect_size:.2f}). The synthetic panel does not reproduce the real "
        "distribution on this question."
    )
    return "mismatch", interpretation


def run_validation(
    llm: LLM,
    conn,
    question: str,
    scale_min: int,
    scale_max: int,
    real_csv_path: str | Path,
    *,
    draws: int = 5,
    project_id: str = "",
    alpha: float = 0.05,
) -> Validation:
    """Validate the active persona panel against a real numeric sample.

    Elicits ``draws`` answers from each active persona, averages them into one
    representative value per persona (so the effective sample size is the number
    of DISTINCT personas), reads the real sample from ``real_csv_path``, runs the
    distribution comparison, and persists a :class:`~agora.types.Validation`.

    Parameters
    ----------
    llm : LLM
        Completion backend; respondent calls use role ``"respondent"``.
    conn : sqlite3.Connection
        Open project database connection. Active personas are read from it and
        the resulting validation is saved back to it.
    question : str
        The scaled question posed to both the personas and (implicitly) the real
        respondents behind the CSV.
    scale_min, scale_max : int
        Inclusive numeric scale bounds.
    real_csv_path : str or Path
        CSV of real responses (first column numeric).
    draws : int, optional
        Internal draws per persona, averaged for stability, by default 5.
    project_id : str, optional
        Project identifier stored on the row, by default "".
    alpha : float, optional
        Significance level for the tests, by default 0.05.

    Returns
    -------
    Validation
        The persisted validation, with the honest verdict, interpretation, and
        stability diagnostics in ``meta``.

    Raises
    ------
    ValueError
        If no active personas exist, or the real CSV is empty.
    LLMError
        If a persona yields no parseable numeric answer.
    """
    import numpy as np

    personas = PersonaStore(conn).list(status="active")
    if not personas:
        raise ValueError("no active personas found (generate and calibrate personas first)")

    real_responses = read_numeric_csv(real_csv_path)

    per_persona_means: list[float] = []
    per_persona_std: list[float] = []
    for persona in personas:
        draw_values = elicit_numeric_responses(
            llm, persona, question, scale_min, scale_max, draws=draws
        )
        per_persona_means.append(float(np.mean(draw_values)))
        per_persona_std.append(float(np.std(draw_values, ddof=1)) if len(draw_values) > 1 else 0.0)

    comparison = compare_distributions(per_persona_means, real_responses, alpha=alpha)
    effect_size = _cohens_d(per_persona_means, real_responses)

    n_simulated = len(per_persona_means)
    n_real = len(real_responses)
    verdict, interpretation = interpret(
        n_simulated,
        n_real,
        comparison["same_distribution"],
        comparison["ks_pvalue"],
        effect_size,
        alpha=alpha,
    )

    mean_within_std = float(np.mean(per_persona_std)) if per_persona_std else 0.0
    validation = Validation(
        id=new_id("val"),
        project_id=project_id,
        question=question,
        scale_min=scale_min,
        scale_max=scale_max,
        simulated_responses=[round(value, 4) for value in per_persona_means],
        real_responses=real_responses,
        t_stat=comparison["t_stat"],
        t_pvalue=comparison["t_pvalue"],
        ks_stat=comparison["ks_stat"],
        ks_pvalue=comparison["ks_pvalue"],
        same_distribution=comparison["same_distribution"],
        n_simulated=n_simulated,
        n_real=n_real,
        meta={
            "verdict": verdict,
            "interpretation": interpretation,
            "effect_size": round(effect_size, 4),
            "alpha": alpha,
            "draws_per_persona": draws,
            "min_personas_for_match": MIN_PERSONAS_FOR_MATCH,
            "means": comparison["means"],
            "response_stability": {
                "mean_within_persona_std": round(mean_within_std, 4),
                "per_persona_std": [round(value, 4) for value in per_persona_std],
                "note": (
                    "Within-persona spread across draws is a response-stability "
                    "diagnostic, not market sample size. Effective n is the number "
                    "of distinct personas."
                ),
            },
        },
    )
    ValidationStore(conn).save(validation)
    return validation
