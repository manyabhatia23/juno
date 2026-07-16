"""Empirical validation of simulated persona outputs against real data.

Adapted from microsoft/TinyTroupe (MIT License), specifically the t-test and
Kolmogorov-Smirnov comparison logic in
``tinytroupe/experimentation/statistical_tests.py``. TinyTroupe uses these tests
to check whether simulated agent responses reproduce the distribution of real
human responses. Here the same idea is reduced to a single pure function that
compares one simulated sample against one real sample.

SciPy is an optional dependency: install it with ``pip install agora[validation]``.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any


def compare_distributions(
    simulated: Sequence[float],
    real: Sequence[float],
    *,
    alpha: float = 0.05,
) -> dict[str, Any]:
    """Compare a simulated response distribution against a real one.

    Runs a Student t-test (difference in means, equal variance) and a two-sample
    Kolmogorov-Smirnov test (difference in the full distribution) between the two
    samples. The samples are treated as independent. This mirrors the empirical
    validation TinyTroupe performs when checking whether synthetic respondents
    match real human data.

    Parameters
    ----------
    simulated : Sequence[float]
        Numeric responses produced by the synthetic personas.
    real : Sequence[float]
        Numeric responses collected from real participants.
    alpha : float, optional
        Significance level for both tests, by default ``0.05``. A KS p-value at or
        above ``alpha`` means we fail to reject the null hypothesis that the two
        samples come from the same distribution.

    Returns
    -------
    dict
        Dictionary with keys ``t_stat``, ``t_pvalue``, ``ks_stat``, ``ks_pvalue``,
        ``means`` (a dict with ``simulated`` and ``real`` sample means), and
        ``same_distribution`` (``True`` when the KS p-value is at or above
        ``alpha``, i.e. the distributions are not distinguishable at ``alpha``).

    Raises
    ------
    ImportError
        If SciPy is not installed.
    ValueError
        If either sample is empty.

    Example
    -------
    >>> result = compare_distributions([4.0, 5.0, 4.5], [4.2, 4.8, 5.1])
    >>> result["same_distribution"]
    True
    """
    try:
        import numpy as np
        from scipy import stats
    except ImportError as exc:  # pragma: no cover - exercised only without scipy
        raise ImportError(
            "compare_distributions requires SciPy and NumPy. "
            "Install them with: pip install agora[validation]"
        ) from exc

    if len(simulated) == 0 or len(real) == 0:
        raise ValueError("both 'simulated' and 'real' samples must be non-empty")

    simulated_arr = np.asarray(simulated, dtype=float)
    real_arr = np.asarray(real, dtype=float)

    t_stat, t_pvalue = stats.ttest_ind(simulated_arr, real_arr, equal_var=True)
    ks_stat, ks_pvalue = stats.ks_2samp(simulated_arr, real_arr)

    return {
        "t_stat": float(t_stat),
        "t_pvalue": float(t_pvalue),
        "ks_stat": float(ks_stat),
        "ks_pvalue": float(ks_pvalue),
        "means": {
            "simulated": float(np.mean(simulated_arr)),
            "real": float(np.mean(real_arr)),
        },
        "same_distribution": bool(ks_pvalue >= alpha),
    }
