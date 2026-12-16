"""Statistics for experiments: tests, effect sizes, intervals, power and decisions.

Everything in this module is arithmetic over numbers that are already stored.
Nothing here calls the model, and nothing the model says is ever used as a
figure: Vera's experiments elicit responses, and this module turns them into
the statistics a marketing analyst would compute by hand or in R.

The module is organised in layers:

1. Descriptives and intervals: :func:`describe`, :func:`describe_binary`,
   :func:`wilson_interval`.
2. Two-group tests for independent groups (:func:`welch_t_test`,
   :func:`mann_whitney`, :func:`two_proportion_test`) and for paired data
   (:func:`paired_t_test`, :func:`wilcoxon_signed_rank`, :func:`mcnemar_test`).
3. Omnibus tests for three or more variants (:func:`one_way_anova`,
   :func:`kruskal_wallis`, :func:`chi_square_independence`,
   :func:`friedman_test`, :func:`cochran_q`).
4. Effect sizes, the Holm correction and a seeded bootstrap.
5. Power and required sample size.
6. :func:`select_tests` (which test fits the design and data type, with the
   reason in plain words) and :func:`compare_variants`, the one entry point the
   experiment report and the dashboard call. It ranks variants, runs the right
   tests, adjusts for multiple comparisons, classifies every difference as
   statistically and practically meaningful or not, and separates the
   highest-performing variant from a statistically supported winner.

Conventions
-----------
Values are plain Python floats, never NumPy scalars, and an undefined figure
(a zero-variance effect size, a test that needs more data) is ``None``, so a
result dict serialises to JSON as it is. ``alpha`` is the significance
threshold and every interval is two-sided at ``1 - alpha``. ``design`` is
``"paired"`` (every respondent rated every variant) or ``"independent"`` (each
respondent saw one variant). ``metric_type`` is ``"continuous"`` (ratings,
seconds, counts) or ``"binary"`` (clicked or not, would buy or not).
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np
from scipy import stats as sp

DEFAULT_ALPHA = 0.05
DEFAULT_POWER = 0.8
DESIGNS = ("paired", "independent")
METRIC_TYPES = ("continuous", "binary")
ALTERNATIVES = ("two-sided", "greater", "less")

# A McNemar test with fewer discordant pairs than this uses the exact binomial
# distribution; above it the chi-square approximation with continuity
# correction is standard.
MCNEMAR_EXACT_BELOW = 25
# Expected cell counts below this make the chi-square approximation unreliable
# for a 2x2 table, so Fisher's exact test is reported instead.
SMALL_EXPECTED_COUNT = 5
BOOTSTRAP_RESAMPLES = 2000

TEST_LABELS: dict[str, str] = {
    "welch_t": "Welch's t-test",
    "mann_whitney": "Mann-Whitney U test",
    "paired_t": "Paired t-test",
    "wilcoxon": "Wilcoxon signed-rank test",
    "two_proportion_z": "Two-proportion z-test",
    "fisher_exact": "Fisher's exact test",
    "mcnemar": "McNemar's test",
    "anova": "One-way ANOVA",
    "kruskal_wallis": "Kruskal-Wallis test",
    "friedman": "Friedman test",
    "cochran_q": "Cochran's Q test",
    "chi_square": "Chi-square test of independence",
}


# ----------------------------------------------------------------- helpers


def _f(value: Any) -> float | None:
    """Return ``value`` as a plain float, or ``None`` when it is not finite."""
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _check(design: str, metric_type: str, alternative: str = "two-sided") -> None:
    if design not in DESIGNS:
        raise ValueError(f"design must be one of {DESIGNS}, got {design!r}")
    if metric_type not in METRIC_TYPES:
        raise ValueError(f"metric_type must be one of {METRIC_TYPES}, got {metric_type!r}")
    if alternative not in ALTERNATIVES:
        raise ValueError(f"alternative must be one of {ALTERNATIVES}, got {alternative!r}")


def _tail(alpha: float, alternative: str) -> float:
    return alpha / 2 if alternative == "two-sided" else alpha


def _array(values: Sequence[float]) -> np.ndarray:
    return np.asarray(list(values), dtype=float)


def _binary(values: Sequence[float]) -> np.ndarray:
    array = _array(values)
    if array.size and not np.all((array == 0) | (array == 1)):
        raise ValueError("binary values must be 0 or 1")
    return array.astype(int)


def _p_from_z(z: float, alternative: str) -> float:
    if alternative == "two-sided":
        return float(2 * sp.norm.sf(abs(z)))
    if alternative == "greater":
        return float(sp.norm.sf(z))
    return float(sp.norm.cdf(z))


# ------------------------------------------------------------ descriptives


def describe(values: Sequence[float], *, alpha: float = DEFAULT_ALPHA) -> dict[str, Any]:
    """Summarise a continuous sample with a t-based confidence interval.

    Parameters
    ----------
    values : Sequence[float]
        The observations.
    alpha : float, optional
        Interval is two-sided at ``1 - alpha``.

    Returns
    -------
    dict
        ``n``, ``mean``, ``sd`` (sample standard deviation, ``None`` below two
        observations), ``se``, ``median``, ``min``, ``max`` and ``ci`` as a
        ``[low, high]`` list (``None`` when it cannot be computed).
    """
    array = _array(values)
    n = int(array.size)
    if n == 0:
        return {
            "n": 0,
            "mean": None,
            "sd": None,
            "se": None,
            "median": None,
            "min": None,
            "max": None,
            "ci": None,
        }
    mean = float(array.mean())
    sd = float(array.std(ddof=1)) if n > 1 else None
    se = sd / math.sqrt(n) if sd is not None else None
    ci = None
    if se is not None:
        crit = float(sp.t.ppf(1 - alpha / 2, n - 1))
        ci = [mean - crit * se, mean + crit * se]
    return {
        "n": n,
        "mean": mean,
        "sd": sd,
        "se": se,
        "median": float(np.median(array)),
        "min": float(array.min()),
        "max": float(array.max()),
        "ci": ci,
    }


def wilson_interval(successes: int, n: int, *, alpha: float = DEFAULT_ALPHA) -> list[float] | None:
    """Wilson score interval for a proportion; ``None`` when ``n`` is zero."""
    if n <= 0:
        return None
    z = float(sp.norm.ppf(1 - alpha / 2))
    p = successes / n
    denominator = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denominator
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denominator
    return [max(0.0, centre - half), min(1.0, centre + half)]


def describe_binary(values: Sequence[float], *, alpha: float = DEFAULT_ALPHA) -> dict[str, Any]:
    """Summarise a 0/1 sample: ``n``, ``successes``, ``rate`` and a Wilson ``ci``."""
    array = _binary(values)
    n = int(array.size)
    successes = int(array.sum())
    return {
        "n": n,
        "successes": successes,
        "rate": successes / n if n else None,
        "ci": wilson_interval(successes, n, alpha=alpha),
    }


# ------------------------------------------------------------ effect sizes


def cohens_d(a: Sequence[float], b: Sequence[float]) -> float | None:
    """Cohen's d with the pooled standard deviation; ``None`` when undefined."""
    x, y = _array(a), _array(b)
    if x.size < 2 or y.size < 2:
        return None
    pooled = math.sqrt(
        ((x.size - 1) * x.var(ddof=1) + (y.size - 1) * y.var(ddof=1)) / (x.size + y.size - 2)
    )
    if pooled == 0:
        return 0.0 if x.mean() == y.mean() else None
    return float((x.mean() - y.mean()) / pooled)


def cohens_dz(differences: Sequence[float]) -> float | None:
    """Cohen's d for paired data: mean difference over the SD of differences."""
    d = _array(differences)
    if d.size < 2:
        return None
    sd = d.std(ddof=1)
    if sd == 0:
        return 0.0 if d.mean() == 0 else None
    return float(d.mean() / sd)


def cliffs_delta(a: Sequence[float], b: Sequence[float]) -> float | None:
    """Cliff's delta: P(a > b) - P(a < b) over all pairs, in ``[-1, 1]``."""
    x, y = _array(a), _array(b)
    if x.size == 0 or y.size == 0:
        return None
    return float(np.sign(x[:, None] - y[None, :]).mean())


def cohens_h(p1: float, p2: float) -> float:
    """Cohen's h, the arcsine difference between two proportions."""
    clamp = lambda p: min(1.0, max(0.0, p))  # noqa: E731
    return float(2 * math.asin(math.sqrt(clamp(p1))) - 2 * math.asin(math.sqrt(clamp(p2))))


def holm_adjust(p_values: Sequence[float | None]) -> list[float | None]:
    """Holm step-down adjustment; ``None`` entries are left out and returned as ``None``."""
    indexed = [(p, i) for i, p in enumerate(p_values) if p is not None]
    adjusted: list[float | None] = [None] * len(p_values)
    m = len(indexed)
    running = 0.0
    for rank, (p, index) in enumerate(sorted(indexed)):
        running = max(running, (m - rank) * p)
        adjusted[index] = min(1.0, running)
    return adjusted


# ------------------------------------------------- independent-group tests


def welch_t_test(
    a: Sequence[float],
    b: Sequence[float],
    *,
    alpha: float = DEFAULT_ALPHA,
    alternative: str = "two-sided",
) -> dict[str, Any]:
    """Welch's t-test for a difference in means between two independent groups.

    Returns
    -------
    dict
        ``test``, ``statistic``, ``df``, ``p_value``, ``n`` (``[n_a, n_b]``),
        ``estimate`` (mean of ``a`` minus mean of ``b``), ``ci`` for that
        difference, ``effect_size`` (Cohen's d) and ``alternative``. With fewer
        than two observations on either side the test fields are ``None``.
    """
    _check("independent", "continuous", alternative)
    x, y = _array(a), _array(b)
    result: dict[str, Any] = {
        "test": "welch_t",
        "n": [int(x.size), int(y.size)],
        "alternative": alternative,
        "estimate": _f(x.mean() - y.mean()) if x.size and y.size else None,
        "effect_size": {"name": "cohens_d", "value": cohens_d(x, y)},
        "statistic": None,
        "df": None,
        "p_value": None,
        "ci": None,
    }
    if x.size < 2 or y.size < 2:
        return result
    va, vb = x.var(ddof=1), y.var(ddof=1)
    se = math.sqrt(va / x.size + vb / y.size)
    if se == 0:
        result.update({"statistic": 0.0, "p_value": 1.0, "ci": [result["estimate"]] * 2})
        return result
    outcome = sp.ttest_ind(x, y, equal_var=False, alternative=alternative)
    df = (va / x.size + vb / y.size) ** 2 / (
        (va / x.size) ** 2 / (x.size - 1) + (vb / y.size) ** 2 / (y.size - 1)
    )
    crit = float(sp.t.ppf(1 - alpha / 2, df))
    diff = float(x.mean() - y.mean())
    result.update(
        {
            "statistic": _f(outcome.statistic),
            "df": _f(df),
            "p_value": _f(outcome.pvalue),
            "ci": [diff - crit * se, diff + crit * se],
        }
    )
    return result


def mann_whitney(
    a: Sequence[float], b: Sequence[float], *, alternative: str = "two-sided"
) -> dict[str, Any]:
    """Mann-Whitney U test for two independent groups, with Cliff's delta."""
    _check("independent", "continuous", alternative)
    x, y = _array(a), _array(b)
    result: dict[str, Any] = {
        "test": "mann_whitney",
        "n": [int(x.size), int(y.size)],
        "alternative": alternative,
        "effect_size": {"name": "cliffs_delta", "value": cliffs_delta(x, y)},
        "statistic": None,
        "p_value": None,
    }
    if x.size == 0 or y.size == 0:
        return result
    outcome = sp.mannwhitneyu(x, y, alternative=alternative)
    result.update({"statistic": _f(outcome.statistic), "p_value": _f(outcome.pvalue)})
    return result


def _newcombe_interval(k1: int, n1: int, k2: int, n2: int, *, alpha: float) -> list[float] | None:
    """Newcombe's hybrid score interval for a difference in proportions."""
    first, second = wilson_interval(k1, n1, alpha=alpha), wilson_interval(k2, n2, alpha=alpha)
    if first is None or second is None:
        return None
    p1, p2 = k1 / n1, k2 / n2
    diff = p1 - p2
    low = diff - math.sqrt((p1 - first[0]) ** 2 + (second[1] - p2) ** 2)
    high = diff + math.sqrt((first[1] - p1) ** 2 + (p2 - second[0]) ** 2)
    return [max(-1.0, low), min(1.0, high)]


def two_proportion_test(
    successes_a: int,
    n_a: int,
    successes_b: int,
    n_b: int,
    *,
    alpha: float = DEFAULT_ALPHA,
    alternative: str = "two-sided",
) -> dict[str, Any]:
    """Two-proportion z-test, with Fisher's exact test when any expected count is small.

    Returns
    -------
    dict
        ``test`` (``"two_proportion_z"`` or ``"fisher_exact"`` when the table
        is too sparse for the z approximation), ``statistic``, ``p_value``,
        ``n``, ``rates``, ``estimate`` (rate a minus rate b), ``ci``
        (Newcombe), ``relative_lift`` (``None`` when rate b is zero),
        ``effect_size`` (Cohen's h), ``small_sample`` and, when Fisher's test
        ran, ``z_p_value`` so the approximation is still visible.
    """
    _check("independent", "binary", alternative)
    for value, name in ((successes_a, "successes_a"), (successes_b, "successes_b")):
        if value < 0:
            raise ValueError(f"{name} must not be negative")
    if successes_a > n_a or successes_b > n_b:
        raise ValueError("successes cannot exceed the group size")
    result: dict[str, Any] = {
        "test": "two_proportion_z",
        "n": [int(n_a), int(n_b)],
        "alternative": alternative,
        "statistic": None,
        "p_value": None,
        "rates": [None, None],
        "estimate": None,
        "ci": None,
        "relative_lift": None,
        "effect_size": {"name": "cohens_h", "value": None},
        "small_sample": False,
    }
    if n_a == 0 or n_b == 0:
        return result
    p1, p2 = successes_a / n_a, successes_b / n_b
    pooled = (successes_a + successes_b) / (n_a + n_b)
    se = math.sqrt(pooled * (1 - pooled) * (1 / n_a + 1 / n_b))
    z = (p1 - p2) / se if se > 0 else 0.0
    z_p = _p_from_z(z, alternative) if se > 0 else 1.0
    result.update(
        {
            "statistic": z,
            "p_value": z_p,
            "rates": [p1, p2],
            "estimate": p1 - p2,
            "ci": _newcombe_interval(successes_a, n_a, successes_b, n_b, alpha=alpha),
            "relative_lift": (p1 - p2) / p2 if p2 > 0 else None,
            "effect_size": {"name": "cohens_h", "value": cohens_h(p1, p2)},
        }
    )
    expected = min(pooled * n_a, pooled * n_b, (1 - pooled) * n_a, (1 - pooled) * n_b)
    if expected < SMALL_EXPECTED_COUNT:
        table = [[successes_a, n_a - successes_a], [successes_b, n_b - successes_b]]
        fisher = sp.fisher_exact(table, alternative=alternative)
        result.update(
            {
                "test": "fisher_exact",
                "statistic": _f(fisher.statistic),
                "p_value": _f(fisher.pvalue),
                "z_p_value": z_p,
                "small_sample": True,
            }
        )
    return result


# ------------------------------------------------------------ paired tests


def _pairs(a: Sequence[float], b: Sequence[float]) -> tuple[np.ndarray, np.ndarray]:
    if len(a) != len(b):
        raise ValueError("paired samples must have the same length")
    return _array(a), _array(b)


def paired_t_test(
    a: Sequence[float],
    b: Sequence[float],
    *,
    alpha: float = DEFAULT_ALPHA,
    alternative: str = "two-sided",
) -> dict[str, Any]:
    """Paired t-test on ``a[i] - b[i]``: each respondent rated both variants.

    Returns
    -------
    dict
        ``test``, ``statistic``, ``df``, ``p_value``, ``n`` (pairs),
        ``estimate`` (mean difference), ``ci`` for the mean difference,
        ``effect_size`` (Cohen's dz) and ``alternative``.
    """
    _check("paired", "continuous", alternative)
    x, y = _pairs(a, b)
    d = x - y
    n = int(d.size)
    result: dict[str, Any] = {
        "test": "paired_t",
        "n": n,
        "alternative": alternative,
        "estimate": float(d.mean()) if n else None,
        "effect_size": {"name": "cohens_dz", "value": cohens_dz(d)},
        "statistic": None,
        "df": None,
        "p_value": None,
        "ci": None,
    }
    if n < 2:
        return result
    sd = d.std(ddof=1)
    if sd == 0:
        result.update(
            {
                "statistic": 0.0,
                "df": n - 1,
                "p_value": 1.0 if d.mean() == 0 else 0.0,
                "ci": [float(d.mean())] * 2,
            }
        )
        return result
    outcome = sp.ttest_rel(x, y, alternative=alternative)
    crit = float(sp.t.ppf(1 - alpha / 2, n - 1))
    se = sd / math.sqrt(n)
    result.update(
        {
            "statistic": _f(outcome.statistic),
            "df": n - 1,
            "p_value": _f(outcome.pvalue),
            "ci": [float(d.mean() - crit * se), float(d.mean() + crit * se)],
        }
    )
    return result


def wilcoxon_signed_rank(
    a: Sequence[float], b: Sequence[float], *, alternative: str = "two-sided"
) -> dict[str, Any]:
    """Wilcoxon signed-rank test on paired differences, with the rank-biserial correlation.

    Zero differences are dropped (the classic Wilcoxon treatment), so
    ``n_nonzero`` says how many pairs the test actually used.
    """
    _check("paired", "continuous", alternative)
    x, y = _pairs(a, b)
    d = x - y
    nonzero = d[d != 0]
    result: dict[str, Any] = {
        "test": "wilcoxon",
        "n": int(d.size),
        "n_nonzero": int(nonzero.size),
        "alternative": alternative,
        "statistic": None,
        "p_value": None,
        "effect_size": {"name": "rank_biserial", "value": None},
    }
    if nonzero.size == 0:
        result.update(
            {
                "statistic": 0.0,
                "p_value": 1.0,
                "effect_size": {"name": "rank_biserial", "value": 0.0},
            }
        )
        return result
    outcome = sp.wilcoxon(nonzero, alternative=alternative)
    ranks = sp.rankdata(np.abs(nonzero))
    positive = float(ranks[nonzero > 0].sum())
    negative = float(ranks[nonzero < 0].sum())
    total = positive + negative
    result.update(
        {
            "statistic": _f(outcome.statistic),
            "p_value": _f(outcome.pvalue),
            "effect_size": {
                "name": "rank_biserial",
                "value": (positive - negative) / total if total else 0.0,
            },
        }
    )
    return result


def mcnemar_test(
    a: Sequence[float], b: Sequence[float], *, alpha: float = DEFAULT_ALPHA
) -> dict[str, Any]:
    """McNemar's test for paired binary outcomes (the same people, two variants).

    Only discordant pairs carry information: ``b`` counts respondents who said
    yes to the first variant and no to the second, ``c`` the reverse. With
    fewer than :data:`MCNEMAR_EXACT_BELOW` discordant pairs the exact binomial
    test is used; otherwise the chi-square statistic with continuity
    correction.

    Returns
    -------
    dict
        ``test``, ``method`` (``"exact"`` or ``"chi_square"``), ``statistic``,
        ``p_value``, ``n`` (pairs), ``discordant`` (``[b, c]``), ``estimate``
        (rate a minus rate b, over all pairs), ``ci`` (Wald interval for the
        paired difference), ``rates`` and ``odds_ratio`` (``b / c``, ``None``
        when ``c`` is zero).
    """
    x, y = _binary(a), _binary(b)
    if x.size != y.size:
        raise ValueError("paired samples must have the same length")
    n = int(x.size)
    yes_no = int(np.sum((x == 1) & (y == 0)))
    no_yes = int(np.sum((x == 0) & (y == 1)))
    result: dict[str, Any] = {
        "test": "mcnemar",
        "method": None,
        "n": n,
        "discordant": [yes_no, no_yes],
        "statistic": None,
        "p_value": None,
        "rates": [float(x.mean()), float(y.mean())] if n else [None, None],
        "estimate": float(x.mean() - y.mean()) if n else None,
        "ci": None,
        "odds_ratio": yes_no / no_yes if no_yes else None,
    }
    if n == 0:
        return result
    discordant = yes_no + no_yes
    if discordant == 0:
        result.update({"method": "exact", "statistic": 0.0, "p_value": 1.0})
    elif discordant < MCNEMAR_EXACT_BELOW:
        exact = sp.binomtest(min(yes_no, no_yes), discordant, 0.5, alternative="two-sided")
        result.update(
            {
                "method": "exact",
                "statistic": float(min(yes_no, no_yes)),
                "p_value": _f(exact.pvalue),
            }
        )
    else:
        statistic = (abs(yes_no - no_yes) - 1) ** 2 / discordant
        result.update(
            {
                "method": "chi_square",
                "statistic": float(statistic),
                "p_value": _f(sp.chi2.sf(statistic, 1)),
            }
        )
    diff = (yes_no - no_yes) / n
    se = math.sqrt(max(0.0, discordant - (yes_no - no_yes) ** 2 / n)) / n
    z = float(sp.norm.ppf(1 - alpha / 2))
    result["ci"] = [max(-1.0, diff - z * se), min(1.0, diff + z * se)]
    return result


# ----------------------------------------------------------- omnibus tests


def one_way_anova(groups: Sequence[Sequence[float]]) -> dict[str, Any]:
    """One-way ANOVA across independent groups, with eta squared."""
    arrays = [_array(g) for g in groups]
    result: dict[str, Any] = {
        "test": "anova",
        "k": len(arrays),
        "n": [int(g.size) for g in arrays],
        "statistic": None,
        "df": None,
        "p_value": None,
        "effect_size": {"name": "eta_squared", "value": None},
    }
    if len(arrays) < 2 or any(g.size < 2 for g in arrays):
        return result
    pooled = np.concatenate(arrays)
    grand = pooled.mean()
    between = sum(g.size * (g.mean() - grand) ** 2 for g in arrays)
    total = float(((pooled - grand) ** 2).sum())
    outcome = sp.f_oneway(*arrays)
    result.update(
        {
            "statistic": _f(outcome.statistic),
            "df": [len(arrays) - 1, int(pooled.size) - len(arrays)],
            "p_value": _f(outcome.pvalue),
            "effect_size": {
                "name": "eta_squared",
                "value": float(between / total) if total > 0 else None,
            },
        }
    )
    return result


def kruskal_wallis(groups: Sequence[Sequence[float]]) -> dict[str, Any]:
    """Kruskal-Wallis H test across independent groups, with epsilon squared."""
    arrays = [_array(g) for g in groups]
    result: dict[str, Any] = {
        "test": "kruskal_wallis",
        "k": len(arrays),
        "n": [int(g.size) for g in arrays],
        "statistic": None,
        "df": None,
        "p_value": None,
        "effect_size": {"name": "epsilon_squared", "value": None},
    }
    if len(arrays) < 2 or any(g.size == 0 for g in arrays):
        return result
    total_n = sum(g.size for g in arrays)
    if total_n < 3 or np.unique(np.concatenate(arrays)).size < 2:
        return result
    outcome = sp.kruskal(*arrays)
    h = float(outcome.statistic)
    result.update(
        {
            "statistic": h,
            "df": len(arrays) - 1,
            "p_value": _f(outcome.pvalue),
            "effect_size": {
                "name": "epsilon_squared",
                "value": h * (total_n + 1) / (total_n * total_n - 1),
            },
        }
    )
    return result


def chi_square_independence(successes: Sequence[int], totals: Sequence[int]) -> dict[str, Any]:
    """Chi-square test that success rates differ across independent variants.

    With a 2x2 table whose smallest expected count is below
    :data:`SMALL_EXPECTED_COUNT`, Fisher's exact test is reported instead.
    """
    if len(successes) != len(totals):
        raise ValueError("successes and totals must align")
    table = np.array(
        [[int(k), int(n) - int(k)] for k, n in zip(successes, totals, strict=True)], dtype=float
    )
    result: dict[str, Any] = {
        "test": "chi_square",
        "k": int(table.shape[0]),
        "n": [int(n) for n in totals],
        "rates": [int(k) / int(n) if n else None for k, n in zip(successes, totals, strict=True)],
        "statistic": None,
        "df": None,
        "p_value": None,
        "effect_size": {"name": "cramers_v", "value": None},
        "small_sample": False,
    }
    if table.shape[0] < 2 or table.sum() == 0 or (table.sum(axis=0) == 0).any():
        return result
    chi2, p, df, expected = sp.chi2_contingency(table, correction=False)
    n_total = table.sum()
    result.update(
        {
            "statistic": _f(chi2),
            "df": int(df),
            "p_value": _f(p),
            "effect_size": {
                "name": "cramers_v",
                "value": float(math.sqrt(chi2 / (n_total * min(table.shape[0] - 1, 1)))),
            },
            "small_sample": bool(expected.min() < SMALL_EXPECTED_COUNT),
        }
    )
    if table.shape[0] == 2 and result["small_sample"]:
        fisher = sp.fisher_exact(table.astype(int))
        result.update(
            {
                "test": "fisher_exact",
                "statistic": _f(fisher.statistic),
                "p_value": _f(fisher.pvalue),
                "chi_square_p_value": _f(p),
            }
        )
    return result


def _rows(rows: Sequence[Sequence[float]]) -> np.ndarray:
    matrix = np.asarray([list(r) for r in rows], dtype=float)
    if matrix.ndim != 2:
        raise ValueError("rows must be a rectangular table: one row per respondent")
    return matrix


def friedman_test(rows: Sequence[Sequence[float]]) -> dict[str, Any]:
    """Friedman test for three or more variants rated by the same respondents.

    ``rows`` holds one list per respondent with that respondent's value for
    each variant in a fixed order. Kendall's W is the effect size (agreement
    on the ranking, from 0 to 1).
    """
    matrix = _rows(rows) if len(rows) else np.empty((0, 0))
    n, k = (int(matrix.shape[0]), int(matrix.shape[1])) if matrix.size else (0, 0)
    result: dict[str, Any] = {
        "test": "friedman",
        "k": k,
        "n": n,
        "statistic": None,
        "df": None,
        "p_value": None,
        "effect_size": {"name": "kendalls_w", "value": None},
    }
    if k < 3 or n < 2:
        return result
    if np.all(matrix == matrix[:, [0]]):
        result.update({"statistic": 0.0, "df": k - 1, "p_value": 1.0})
        result["effect_size"]["value"] = 0.0
        return result
    outcome = sp.friedmanchisquare(*(matrix[:, j] for j in range(k)))
    statistic = float(outcome.statistic)
    result.update(
        {
            "statistic": statistic,
            "df": k - 1,
            "p_value": _f(outcome.pvalue),
            "effect_size": {"name": "kendalls_w", "value": statistic / (n * (k - 1))},
        }
    )
    return result


def cochran_q(rows: Sequence[Sequence[float]]) -> dict[str, Any]:
    """Cochran's Q test for three or more binary outcomes from the same respondents.

    ``rows`` holds one 0/1 list per respondent, one entry per variant. A
    respondent who answered the same way to every variant carries no
    information about differences between them, which the formula handles
    without any trimming.
    """
    matrix = _rows(rows) if len(rows) else np.empty((0, 0))
    if matrix.size and not np.all((matrix == 0) | (matrix == 1)):
        raise ValueError("binary values must be 0 or 1")
    n, k = (int(matrix.shape[0]), int(matrix.shape[1])) if matrix.size else (0, 0)
    result: dict[str, Any] = {
        "test": "cochran_q",
        "k": k,
        "n": n,
        "rates": [float(v) for v in matrix.mean(axis=0)] if matrix.size else [],
        "statistic": None,
        "df": None,
        "p_value": None,
    }
    if k < 3 or n < 2:
        return result
    columns = matrix.sum(axis=0)
    row_sums = matrix.sum(axis=1)
    numerator = (k - 1) * (k * float((columns**2).sum()) - float(columns.sum()) ** 2)
    denominator = k * float(row_sums.sum()) - float((row_sums**2).sum())
    if denominator == 0:
        result.update({"statistic": 0.0, "df": k - 1, "p_value": 1.0})
        return result
    q = numerator / denominator
    result.update({"statistic": q, "df": k - 1, "p_value": _f(sp.chi2.sf(q, k - 1))})
    return result


# --------------------------------------------------------------- bootstrap


def bootstrap_mean_difference(
    a: Sequence[float],
    b: Sequence[float],
    *,
    paired: bool,
    alpha: float = DEFAULT_ALPHA,
    seed: int = 0,
    resamples: int = BOOTSTRAP_RESAMPLES,
) -> list[float] | None:
    """Percentile bootstrap interval for ``mean(a) - mean(b)``, seeded for reproducibility.

    Paired data resamples respondents (keeping each person's pair together);
    independent data resamples each group on its own.
    """
    x, y = _pairs(a, b) if paired else (_array(a), _array(b))
    if x.size == 0 or y.size == 0:
        return None
    rng = np.random.default_rng(seed)
    if paired:
        d = x - y
        draws = rng.choice(d, size=(resamples, d.size), replace=True).mean(axis=1)
    else:
        xs = rng.choice(x, size=(resamples, x.size), replace=True).mean(axis=1)
        ys = rng.choice(y, size=(resamples, y.size), replace=True).mean(axis=1)
        draws = xs - ys
    low, high = np.percentile(draws, [100 * alpha / 2, 100 * (1 - alpha / 2)])
    return [float(low), float(high)]


# ------------------------------------------------------------------- power


def required_n_means(
    effect_size: float,
    *,
    alpha: float = DEFAULT_ALPHA,
    power: float = DEFAULT_POWER,
    paired: bool = False,
    alternative: str = "two-sided",
) -> int:
    """Respondents needed to detect a standardised mean difference.

    Parameters
    ----------
    effect_size : float
        Cohen's d (independent groups) or dz (paired), greater than zero.
    paired : bool, optional
        When true the answer is the number of pairs; otherwise it is the
        number per group.

    Returns
    -------
    int
        The sample size, rounded up, after iterating the t-distribution
        correction to the normal approximation.
    """
    if effect_size <= 0:
        raise ValueError("effect_size must be greater than zero")
    if not 0 < alpha < 1 or not 0 < power < 1:
        raise ValueError("alpha and power must be between 0 and 1")
    tail = _tail(alpha, alternative)
    z_alpha, z_beta = float(sp.norm.ppf(1 - tail)), float(sp.norm.ppf(power))
    n = ((z_alpha + z_beta) / effect_size) ** 2 * (1 if paired else 2)
    for _ in range(25):
        df = max(1.0, n - 1 if paired else 2 * n - 2)
        t_alpha, t_beta = float(sp.t.ppf(1 - tail, df)), float(sp.t.ppf(power, df))
        updated = ((t_alpha + t_beta) / effect_size) ** 2 * (1 if paired else 2)
        if abs(updated - n) < 1e-6:
            n = updated
            break
        n = updated
    return max(2, math.ceil(n))


def required_n_proportions(
    p1: float,
    p2: float,
    *,
    alpha: float = DEFAULT_ALPHA,
    power: float = DEFAULT_POWER,
    alternative: str = "two-sided",
) -> int:
    """Respondents per group needed to tell two rates apart (normal approximation)."""
    if not 0 <= p1 <= 1 or not 0 <= p2 <= 1:
        raise ValueError("rates must be between 0 and 1")
    if p1 == p2:
        raise ValueError("the two rates must differ")
    tail = _tail(alpha, alternative)
    z_alpha, z_beta = float(sp.norm.ppf(1 - tail)), float(sp.norm.ppf(power))
    pooled = (p1 + p2) / 2
    numerator = (
        z_alpha * math.sqrt(2 * pooled * (1 - pooled))
        + z_beta * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2))
    ) ** 2
    return max(2, math.ceil(numerator / (p1 - p2) ** 2))


def power_for_means(
    n: int,
    effect_size: float,
    *,
    alpha: float = DEFAULT_ALPHA,
    paired: bool = False,
    alternative: str = "two-sided",
) -> float:
    """Power of a t-test to detect ``effect_size`` with ``n`` per group (or pairs)."""
    if n < 2:
        return 0.0
    tail = _tail(alpha, alternative)
    df = n - 1 if paired else 2 * n - 2
    noncentrality = abs(effect_size) * math.sqrt(n if paired else n / 2)
    crit = float(sp.t.ppf(1 - tail, df))
    power = float(sp.nct.sf(crit, df, noncentrality))
    if alternative == "two-sided":
        power += float(sp.nct.cdf(-crit, df, noncentrality))
    return min(1.0, max(0.0, power))


# --------------------------------------------------------- test selection


def select_tests(design: str, metric_type: str, k: int) -> dict[str, Any]:
    """Name the tests that fit a design and metric, with the reason in plain words.

    Returns
    -------
    dict
        ``pairwise`` (the test for any two variants), ``companion`` (a
        distribution-free check run alongside it for ratings, or ``None``),
        ``omnibus`` (the single test across all variants when ``k > 2``, else
        ``None``), ``correction`` (``"holm"`` when more than one pair is
        compared) and ``rationale``.
    """
    _check(design, metric_type)
    if k < 2:
        raise ValueError("an experiment compares at least two variants")
    paired = design == "paired"
    if metric_type == "binary":
        pairwise = "mcnemar" if paired else "two_proportion_z"
        companion = None
        omnibus = ("cochran_q" if paired else "chi_square") if k > 2 else None
        rationale = (
            "Each respondent answered yes or no to every variant, so the right question is "
            "how many people changed their answer between two variants, which is what "
            "McNemar's test measures."
            if paired
            else "Each respondent saw one variant and answered yes or no, so the variants are "
            "compared as independent rates with a two-proportion z-test."
        )
        if k > 2:
            rationale += (
                " With more than two variants, Cochran's Q first checks whether any variant "
                "differs at all, then the pairs are compared."
                if paired
                else " With more than two variants, a chi-square test first checks whether "
                "the rates differ at all, then the pairs are compared."
            )
    else:
        pairwise = "paired_t" if paired else "welch_t"
        companion = "wilcoxon" if paired else "mann_whitney"
        omnibus = ("friedman" if paired else "anova") if k > 2 else None
        rationale = (
            "Each respondent rated every variant, so the test looks at each person's own "
            "difference between two variants (a paired t-test), which cancels out how "
            "generous or harsh that person is overall."
            if paired
            else "Each respondent rated one variant, so the variants are compared as "
            "independent groups with Welch's t-test, which does not assume the groups "
            "spread the same way."
        )
        rationale += (
            " Ratings on a short scale are not perfectly normal, so a rank-based check "
            "is run alongside it; agreement between the two is reassuring."
        )
        if k > 2:
            rationale += (
                " With more than two variants, a Friedman test first checks whether the "
                "ratings differ at all."
                if paired
                else " With more than two variants, a one-way ANOVA first checks whether the "
                "ratings differ at all."
            )
    pairs = k * (k - 1) // 2
    if pairs > 1:
        rationale += (
            f" The {pairs} pairwise comparisons are Holm-corrected so that testing several "
            "pairs does not inflate the chance of a false positive."
        )
    return {
        "design": design,
        "metric_type": metric_type,
        "k": k,
        "pairwise": pairwise,
        "companion": companion,
        "omnibus": omnibus,
        "correction": "holm" if pairs > 1 else None,
        "rationale": rationale,
    }


# --------------------------------------------------------------- decisions


def classify_difference(
    estimate: float | None,
    ci: Sequence[float] | None,
    p_value: float | None,
    *,
    alpha: float = DEFAULT_ALPHA,
    threshold: float | None = None,
) -> dict[str, Any]:
    """Say whether a difference is statistically and practically meaningful.

    Parameters
    ----------
    estimate : float or None
        The observed difference (first variant minus second).
    ci : sequence of two floats or None
        Its confidence interval.
    p_value : float or None
        The (adjusted) p-value for the difference.
    alpha : float, optional
        Significance threshold.
    threshold : float or None, optional
        The smallest difference that would matter to the business, in the
        metric's own units. ``None`` or zero means practical significance is
        not assessed.

    Returns
    -------
    dict
        ``statistical`` (bool or ``None`` when no p-value), ``practical``
        (``"meaningful"``, ``"not_meaningful"``, ``"uncertain"`` or
        ``"not_assessed"``), ``verdict`` (a short phrase for the dashboard)
        and ``inconclusive`` (true when the interval is too wide to say either
        way).
    """
    statistical = None if p_value is None else bool(p_value < alpha)
    low, high = (ci[0], ci[1]) if ci is not None else (None, None)
    inconclusive = False
    if threshold is None or threshold <= 0:
        practical = "not_assessed"
    elif estimate is None or low is None or high is None:
        practical = "uncertain"
        inconclusive = True
    elif abs(estimate) >= threshold:
        practical = "meaningful"
    elif high < threshold and low > -threshold:
        practical = "not_meaningful"
    else:
        practical = "uncertain"
        inconclusive = True

    if statistical is None:
        verdict = "Not enough data to test"
    elif statistical and practical == "meaningful":
        verdict = "Significant and meaningful"
    elif statistical and practical == "not_meaningful":
        verdict = "Significant but too small to matter"
    elif statistical:
        verdict = "Statistically significant"
    elif practical == "meaningful":
        verdict = "Large but not statistically supported"
    elif practical == "not_meaningful":
        verdict = "No meaningful difference"
    elif practical == "not_assessed":
        verdict = "Not statistically significant"
    else:
        verdict = "Inconclusive"
    return {
        "statistical": statistical,
        "practical": practical,
        "inconclusive": inconclusive,
        "verdict": verdict,
    }


def _complete_cases(data: Mapping[str, Mapping[str, float]], letters: Sequence[str]) -> list[str]:
    """Respondent ids with a value for every listed variant, in a stable order."""
    common = None
    for letter in letters:
        ids = set(data.get(letter, {}))
        common = ids if common is None else common & ids
    return sorted(common or [])


def _pair_test(
    a: Sequence[float],
    b: Sequence[float],
    *,
    design: str,
    metric_type: str,
    alpha: float,
    alternative: str,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Run the primary and companion test for one pair of variants."""
    if metric_type == "binary":
        if design == "paired":
            return mcnemar_test(a, b, alpha=alpha), None
        return (
            two_proportion_test(
                int(sum(a)), len(a), int(sum(b)), len(b), alpha=alpha, alternative=alternative
            ),
            None,
        )
    if design == "paired":
        return (
            paired_t_test(a, b, alpha=alpha, alternative=alternative),
            wilcoxon_signed_rank(a, b, alternative=alternative),
        )
    return (
        welch_t_test(a, b, alpha=alpha, alternative=alternative),
        mann_whitney(a, b, alternative=alternative),
    )


def _omnibus(
    data: Mapping[str, Mapping[str, float]],
    letters: Sequence[str],
    *,
    design: str,
    metric_type: str,
) -> dict[str, Any] | None:
    if len(letters) < 3:
        return None
    if design == "paired":
        ids = _complete_cases(data, letters)
        rows = [[data[letter][pid] for letter in letters] for pid in ids]
        return cochran_q(rows) if metric_type == "binary" else friedman_test(rows)
    groups = [list(data.get(letter, {}).values()) for letter in letters]
    if metric_type == "binary":
        return chi_square_independence([int(sum(g)) for g in groups], [len(g) for g in groups])
    result = one_way_anova(groups)
    result["companion"] = kruskal_wallis(groups)
    return result


def compare_variants(
    data: Mapping[str, Mapping[str, float]],
    *,
    design: str,
    metric_type: str,
    control: str | None = None,
    alpha: float = DEFAULT_ALPHA,
    threshold: float | None = None,
    alternative: str = "two-sided",
    higher_is_better: bool = True,
    seed: int = 0,
) -> dict[str, Any]:
    """Compare every variant on one metric and decide what the data supports.

    Parameters
    ----------
    data : mapping
        ``{variant: {respondent_id: value}}``. For a paired design the same
        respondent ids appear under several variants; only respondents with a
        value for both variants enter a pairwise test, so filtering by
        segment or persona keeps the pairing intact.
    design : str
        ``"paired"`` or ``"independent"``.
    metric_type : str
        ``"continuous"`` or ``"binary"``.
    control : str or None, optional
        The variant the others are compared against in ``vs_control``;
        defaults to the first letter.
    alpha, threshold, alternative
        See :func:`classify_difference`. ``alternative`` applies to the
        pairwise tests as "first minus second".
    higher_is_better : bool, optional
        Ranking direction.
    seed : int, optional
        Seed for the bootstrap interval.

    Returns
    -------
    dict
        ``selection`` (from :func:`select_tests`), ``variants`` (descriptives
        per variant, in rank order, each with ``rank`` and ``estimate``),
        ``omnibus``, ``pairwise`` (every pair with the test, companion, Holm
        adjusted p-value, bootstrap interval and classification),
        ``vs_control`` and ``decision`` with ``highest`` (best point
        estimate), ``winner`` (the highest only when it beats every other
        variant after correction), ``status`` (``"supported"``,
        ``"partial"``, ``"inconclusive"`` or ``"no_difference"``) and
        ``reason``.
    """
    _check(design, metric_type, alternative)
    letters = list(data)
    if len(letters) < 2:
        raise ValueError("compare_variants needs at least two variants")
    control = control or letters[0]
    if control not in data:
        raise ValueError(f"control {control!r} is not one of the variants")
    paired = design == "paired"
    selection = select_tests(design, metric_type, len(letters))

    variants: list[dict[str, Any]] = []
    for letter in letters:
        values = list(data[letter].values())
        summary = (
            describe_binary(values, alpha=alpha)
            if metric_type == "binary"
            else describe(values, alpha=alpha)
        )
        summary["letter"] = letter
        summary["estimate"] = summary["rate"] if metric_type == "binary" else summary["mean"]
        summary["spread"] = None if metric_type == "binary" else summary["sd"]
        variants.append(summary)

    pairwise: list[dict[str, Any]] = []
    for i, first in enumerate(letters):
        for second in letters[i + 1 :]:
            if paired:
                ids = _complete_cases(data, [first, second])
                a = [data[first][pid] for pid in ids]
                b = [data[second][pid] for pid in ids]
            else:
                a, b = list(data[first].values()), list(data[second].values())
            primary, companion = _pair_test(
                a, b, design=design, metric_type=metric_type, alpha=alpha, alternative=alternative
            )
            pairwise.append(
                {
                    "a": first,
                    "b": second,
                    "n": primary["n"],
                    "test": primary,
                    "companion": companion,
                    "estimate": primary.get("estimate"),
                    "ci": primary.get("ci"),
                    "bootstrap_ci": bootstrap_mean_difference(
                        a, b, paired=paired, alpha=alpha, seed=seed
                    )
                    if a and b
                    else None,
                    "effect_size": primary.get("effect_size"),
                    "p_value": primary.get("p_value"),
                }
            )
    adjusted = holm_adjust([pair["p_value"] for pair in pairwise])
    for pair, adjusted_p in zip(pairwise, adjusted, strict=True):
        pair["adjusted_p"] = adjusted_p
        pair["classification"] = classify_difference(
            pair["estimate"], pair["ci"], adjusted_p, alpha=alpha, threshold=threshold
        )

    sign = -1 if higher_is_better else 1
    ranked = sorted(
        variants,
        key=lambda row: (
            row["estimate"] is None,
            sign * (row["estimate"] or 0.0),
            row["spread"] if row["spread"] is not None else 0.0,
            row["letter"],
        ),
    )
    for rank, row in enumerate(ranked, start=1):
        row["rank"] = rank if row["estimate"] is not None else None

    highest = ranked[0]["letter"] if ranked[0]["estimate"] is not None else None
    decision = _decide(highest, letters, pairwise, alpha=alpha, higher_is_better=higher_is_better)

    vs_control = []
    for pair in pairwise:
        if control not in (pair["a"], pair["b"]):
            continue
        other = pair["b"] if pair["a"] == control else pair["a"]
        flip = pair["a"] == control
        estimate = pair["estimate"]
        ci = pair["ci"]
        if flip and estimate is not None:
            estimate = -estimate
            ci = [-ci[1], -ci[0]] if ci else None
        vs_control.append(
            {
                "variant": other,
                "control": control,
                "estimate": estimate,
                "ci": ci,
                "p_value": pair["p_value"],
                "adjusted_p": pair["adjusted_p"],
                "classification": classify_difference(
                    estimate, ci, pair["adjusted_p"], alpha=alpha, threshold=threshold
                ),
            }
        )

    return {
        "selection": selection,
        "alpha": alpha,
        "threshold": threshold,
        "control": control,
        "higher_is_better": higher_is_better,
        "variants": ranked,
        "omnibus": _omnibus(data, letters, design=design, metric_type=metric_type),
        "pairwise": pairwise,
        "vs_control": vs_control,
        "decision": decision,
    }


def _decide(
    highest: str | None,
    letters: Sequence[str],
    pairwise: Sequence[Mapping[str, Any]],
    *,
    alpha: float,
    higher_is_better: bool,
) -> dict[str, Any]:
    """Separate the best point estimate from a statistically supported winner."""
    if highest is None:
        return {
            "highest": None,
            "winner": None,
            "status": "inconclusive",
            "reason": "No variant has enough responses to estimate.",
        }
    beaten: list[str] = []
    unresolved: list[str] = []
    for pair in pairwise:
        if highest not in (pair["a"], pair["b"]):
            continue
        other = pair["b"] if pair["a"] == highest else pair["a"]
        estimate = pair["estimate"]
        if estimate is not None and pair["a"] != highest:
            estimate = -estimate
        favours = estimate is not None and ((estimate > 0) if higher_is_better else (estimate < 0))
        significant = pair["adjusted_p"] is not None and pair["adjusted_p"] < alpha
        (beaten if favours and significant else unresolved).append(other)
    any_significant = any(
        pair["adjusted_p"] is not None and pair["adjusted_p"] < alpha for pair in pairwise
    )
    if not unresolved:
        return {
            "highest": highest,
            "winner": highest,
            "status": "supported",
            "reason": (
                f"{highest} scores highest and the difference from every other variant "
                f"holds after correction at alpha {alpha:g}."
            ),
        }
    if beaten:
        return {
            "highest": highest,
            "winner": None,
            "status": "partial",
            "reason": (
                f"{highest} scores highest and beats {', '.join(beaten)}, but is not "
                f"separable from {', '.join(unresolved)} at alpha {alpha:g}."
            ),
        }
    if any_significant:
        return {
            "highest": highest,
            "winner": None,
            "status": "partial",
            "reason": (
                f"{highest} has the best point estimate but none of its own comparisons "
                "is significant; some other pair differs."
            ),
        }
    return {
        "highest": highest,
        "winner": None,
        "status": "inconclusive",
        "reason": (
            f"{highest} has the best point estimate, but no difference between variants "
            f"is statistically significant at alpha {alpha:g}. The sample cannot tell "
            "the variants apart."
        ),
    }


# ----------------------------------------------------------- profitability


def expected_value_per_mille(
    rate: float | None,
    ci: Sequence[float] | None,
    *,
    value_per_outcome: float,
    cost_per_mille: float = 0.0,
) -> dict[str, Any]:
    """Expected net value per 1,000 exposures from an outcome rate and its interval.

    Parameters
    ----------
    rate : float or None
        Outcome rate per exposure (for example the click or purchase rate).
    ci : sequence of two floats or None
        Confidence interval for that rate; the interval for the value is
        propagated from it directly, since the calculation is linear.
    value_per_outcome : float
        What one outcome is worth, in the user's currency.
    cost_per_mille : float, optional
        Cost to deliver 1,000 exposures of this variant.

    Returns
    -------
    dict
        ``value`` (net expected value per 1,000), ``ci``, ``gross``,
        ``cost`` and ``break_even_rate`` (the rate at which value covers
        cost, ``None`` when there is no value per outcome).
    """
    if rate is None:
        return {
            "value": None,
            "ci": None,
            "gross": None,
            "cost": cost_per_mille,
            "break_even_rate": None,
        }
    gross = rate * 1000 * value_per_outcome
    interval = None
    if ci is not None:
        bounds = sorted(bound * 1000 * value_per_outcome - cost_per_mille for bound in ci)
        interval = [float(bounds[0]), float(bounds[1])]
    return {
        "value": float(gross - cost_per_mille),
        "ci": interval,
        "gross": float(gross),
        "cost": float(cost_per_mille),
        "break_even_rate": (
            float(cost_per_mille / (1000 * value_per_outcome)) if value_per_outcome else None
        ),
    }
