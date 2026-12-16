"""Tests for the experiment statistics engine: every figure checked against a reference.

Reference values come from hand calculation or from the textbook formulas the
functions implement; SciPy is used directly only where the function wraps it,
to make sure the wrapper passes the right arguments.
"""

from __future__ import annotations

import json
import math

import pytest
from scipy import stats as sp

from agora.pipeline import stats

RATINGS_A = [5, 4, 4, 3, 5, 4, 3, 5, 4, 4]
RATINGS_B = [3, 3, 2, 4, 3, 2, 3, 3, 4, 2]


# ------------------------------------------------------------ descriptives


def test_describe_matches_hand_computed_summary() -> None:
    summary = stats.describe([2, 4, 4, 4, 5, 5, 7, 9])
    assert summary["n"] == 8
    assert summary["mean"] == 5.0
    assert summary["sd"] == pytest.approx(2.138, abs=1e-3)
    assert summary["median"] == 4.5
    crit = sp.t.ppf(0.975, 7)
    assert summary["ci"] == pytest.approx(
        [5 - crit * 2.138 / math.sqrt(8), 5 + crit * 2.138 / math.sqrt(8)], abs=1e-2
    )


def test_describe_handles_tiny_samples() -> None:
    assert stats.describe([])["mean"] is None
    single = stats.describe([4])
    assert single["mean"] == 4.0
    assert single["sd"] is None
    assert single["ci"] is None


def test_wilson_interval_matches_textbook_example() -> None:
    # 10 successes out of 40 at 95%, worked by hand from the Wilson formula:
    # centre 0.2719, half-width 0.1300, so (0.1419, 0.4020).
    low, high = stats.wilson_interval(10, 40)
    assert low == pytest.approx(0.1419, abs=1e-3)
    assert high == pytest.approx(0.4020, abs=1e-3)
    assert stats.wilson_interval(0, 0) is None


def test_describe_binary_rejects_non_binary() -> None:
    with pytest.raises(ValueError):
        stats.describe_binary([0, 1, 2])
    summary = stats.describe_binary([1, 0, 1, 1])
    assert summary["rate"] == 0.75
    assert summary["successes"] == 3


# ------------------------------------------------------------ effect sizes


def test_cohens_d_and_dz() -> None:
    assert stats.cohens_d([1, 2, 3, 4, 5], [1, 2, 3, 4, 5]) == 0.0
    d = stats.cohens_d(RATINGS_A, RATINGS_B)
    pooled = math.sqrt((9 * 0.5444 + 9 * 0.5444) / 18)
    assert d == pytest.approx((4.1 - 2.9) / pooled, abs=1e-2)
    assert stats.cohens_d([1], [2]) is None
    assert stats.cohens_dz([1, 1, 1]) is None  # zero spread, nonzero mean: undefined
    assert stats.cohens_dz([0, 0, 0]) == 0.0
    assert stats.cohens_dz([1, 2, 3]) == pytest.approx(2.0)


def test_cliffs_delta_bounds_and_direction() -> None:
    assert stats.cliffs_delta([5, 5, 5], [1, 1, 1]) == 1.0
    assert stats.cliffs_delta([1, 1], [5, 5]) == -1.0
    assert stats.cliffs_delta([1, 2, 3], [1, 2, 3]) == 0.0
    assert stats.cliffs_delta([], [1]) is None


def test_cohens_h_known_value() -> None:
    assert stats.cohens_h(0.5, 0.5) == 0.0
    assert stats.cohens_h(0.6, 0.4) == pytest.approx(0.4027, abs=1e-3)


def test_holm_adjustment_steps_down_and_keeps_order() -> None:
    adjusted = stats.holm_adjust([0.01, 0.04, 0.03, None])
    assert adjusted[3] is None
    assert adjusted[0] == pytest.approx(0.03)
    assert adjusted[2] == pytest.approx(0.06)
    assert adjusted[1] == pytest.approx(0.06)  # never below an earlier step
    assert stats.holm_adjust([0.9]) == [0.9]
    assert stats.holm_adjust([]) == []


# ------------------------------------------------- independent-group tests


def test_welch_t_matches_scipy_and_interval_covers_difference() -> None:
    result = stats.welch_t_test(RATINGS_A, RATINGS_B)
    reference = sp.ttest_ind(RATINGS_A, RATINGS_B, equal_var=False)
    assert result["statistic"] == pytest.approx(float(reference.statistic))
    assert result["p_value"] == pytest.approx(float(reference.pvalue))
    assert result["estimate"] == pytest.approx(1.2)
    low, high = result["ci"]
    assert low < 1.2 < high
    assert result["effect_size"]["name"] == "cohens_d"
    assert result["n"] == [10, 10]


def test_welch_t_degenerate_inputs() -> None:
    assert stats.welch_t_test([1], [2, 3])["p_value"] is None
    same = stats.welch_t_test([3, 3, 3], [3, 3, 3])
    assert same["p_value"] == 1.0
    assert same["statistic"] == 0.0


def test_mann_whitney_wraps_scipy() -> None:
    result = stats.mann_whitney(RATINGS_A, RATINGS_B)
    reference = sp.mannwhitneyu(RATINGS_A, RATINGS_B, alternative="two-sided")
    assert result["statistic"] == pytest.approx(float(reference.statistic))
    assert result["p_value"] == pytest.approx(float(reference.pvalue))
    assert result["effect_size"]["value"] > 0


def test_two_proportion_z_hand_computed() -> None:
    # 30/100 vs 20/100: pooled 0.25, se = sqrt(.25*.75*.02) = 0.06124, z = 1.633
    result = stats.two_proportion_test(30, 100, 20, 100)
    assert result["test"] == "two_proportion_z"
    assert result["statistic"] == pytest.approx(1.633, abs=1e-3)
    assert result["p_value"] == pytest.approx(2 * sp.norm.sf(1.633), abs=1e-3)
    assert result["estimate"] == pytest.approx(0.10)
    assert result["relative_lift"] == pytest.approx(0.5)
    assert result["small_sample"] is False
    low, high = result["ci"]
    assert low < 0.10 < high
    assert low == pytest.approx(-0.0211, abs=2e-3)  # Newcombe hybrid score bounds
    assert high == pytest.approx(0.2168, abs=2e-3)


def test_two_proportion_falls_back_to_fisher_for_sparse_tables() -> None:
    result = stats.two_proportion_test(1, 12, 4, 12)
    assert result["test"] == "fisher_exact"
    assert result["small_sample"] is True
    assert result["p_value"] == pytest.approx(float(sp.fisher_exact([[1, 11], [4, 8]]).pvalue))
    assert "z_p_value" in result


def test_two_proportion_validates_counts() -> None:
    with pytest.raises(ValueError):
        stats.two_proportion_test(5, 4, 1, 4)
    empty = stats.two_proportion_test(0, 0, 1, 4)
    assert empty["p_value"] is None


# ------------------------------------------------------------ paired tests


def test_paired_t_matches_scipy_and_dz() -> None:
    result = stats.paired_t_test(RATINGS_A, RATINGS_B)
    reference = sp.ttest_rel(RATINGS_A, RATINGS_B)
    assert result["statistic"] == pytest.approx(float(reference.statistic))
    assert result["p_value"] == pytest.approx(float(reference.pvalue))
    assert result["df"] == 9
    assert result["estimate"] == pytest.approx(1.2)
    diffs = [a - b for a, b in zip(RATINGS_A, RATINGS_B, strict=True)]
    assert result["effect_size"]["value"] == pytest.approx(stats.cohens_dz(diffs))
    assert result["ci"][0] < 1.2 < result["ci"][1]


def test_paired_t_requires_aligned_samples_and_handles_constants() -> None:
    with pytest.raises(ValueError):
        stats.paired_t_test([1, 2], [1])
    identical = stats.paired_t_test([3, 4, 5], [3, 4, 5])
    assert identical["p_value"] == 1.0
    shifted = stats.paired_t_test([4, 5, 6], [3, 4, 5])
    assert shifted["p_value"] == 0.0
    assert shifted["ci"] == [1.0, 1.0]


def test_wilcoxon_drops_zero_differences_and_reports_rank_biserial() -> None:
    result = stats.wilcoxon_signed_rank([5, 4, 3, 3], [3, 3, 3, 4])
    assert result["n"] == 4
    assert result["n_nonzero"] == 3
    reference = sp.wilcoxon([2, 1, -1])
    assert result["p_value"] == pytest.approx(float(reference.pvalue))
    # ranks of |2, 1, -1| are 3, 1.5, 1.5: positive 4.5, negative 1.5 -> 0.5
    assert result["effect_size"]["value"] == pytest.approx(0.5)
    flat = stats.wilcoxon_signed_rank([2, 2], [2, 2])
    assert flat["p_value"] == 1.0


def test_mcnemar_exact_for_few_discordant_pairs() -> None:
    # 8 respondents: A yes/B no for 5, A no/B yes for 1, both yes for 2.
    a = [1, 1, 1, 1, 1, 0, 1, 1]
    b = [0, 0, 0, 0, 0, 1, 1, 1]
    result = stats.mcnemar_test(a, b)
    assert result["discordant"] == [5, 1]
    assert result["method"] == "exact"
    assert result["p_value"] == pytest.approx(float(sp.binomtest(1, 6, 0.5).pvalue))
    assert result["estimate"] == pytest.approx((7 - 3) / 8)
    assert result["odds_ratio"] == 5.0
    low, high = result["ci"]
    assert low < result["estimate"] < high


def test_mcnemar_chi_square_for_many_discordant_pairs() -> None:
    # b = 30, c = 10 discordant pairs, 10 concordant: (|30-10|-1)^2 / 40 = 9.025
    a = [1] * 30 + [0] * 10 + [1] * 5 + [0] * 5
    b = [0] * 30 + [1] * 10 + [1] * 5 + [0] * 5
    result = stats.mcnemar_test(a, b)
    assert result["method"] == "chi_square"
    assert result["statistic"] == pytest.approx(9.025)
    assert result["p_value"] == pytest.approx(float(sp.chi2.sf(9.025, 1)))


def test_mcnemar_no_discordance_is_null() -> None:
    result = stats.mcnemar_test([1, 0, 1], [1, 0, 1])
    assert result["p_value"] == 1.0
    assert result["odds_ratio"] is None


# ----------------------------------------------------------- omnibus tests


def test_anova_matches_scipy_with_eta_squared() -> None:
    groups = [[5, 4, 4, 5], [3, 3, 2, 3], [4, 4, 3, 4]]
    result = stats.one_way_anova(groups)
    reference = sp.f_oneway(*groups)
    assert result["statistic"] == pytest.approx(float(reference.statistic))
    assert result["p_value"] == pytest.approx(float(reference.pvalue))
    assert result["df"] == [2, 9]
    # SS_between = 4*((4.5-3.667)^2 + (2.75-3.667)^2 + (3.75-3.667)^2) = 6.167; SS_total = 8.667
    assert result["effect_size"]["value"] == pytest.approx(6.1667 / 8.6667, abs=1e-3)
    assert stats.one_way_anova([[1], [2, 3]])["p_value"] is None


def test_kruskal_wraps_scipy_with_epsilon_squared() -> None:
    groups = [[5, 4, 4, 5], [3, 3, 2, 3], [4, 4, 3, 4]]
    result = stats.kruskal_wallis(groups)
    reference = sp.kruskal(*groups)
    assert result["statistic"] == pytest.approx(float(reference.statistic))
    assert result["effect_size"]["value"] == pytest.approx(float(reference.statistic) * 13 / 143)
    assert stats.kruskal_wallis([[2, 2], [2, 2]])["p_value"] is None


def test_chi_square_independence_and_fisher_fallback() -> None:
    result = stats.chi_square_independence([30, 20, 10], [100, 100, 100])
    reference = sp.chi2_contingency([[30, 70], [20, 80], [10, 90]], correction=False)
    assert result["statistic"] == pytest.approx(float(reference[0]))
    assert result["df"] == 2
    assert result["effect_size"]["value"] == pytest.approx(math.sqrt(float(reference[0]) / 300))
    sparse = stats.chi_square_independence([1, 4], [12, 12])
    assert sparse["test"] == "fisher_exact"
    assert sparse["small_sample"] is True


def test_friedman_matches_scipy_with_kendalls_w() -> None:
    rows = [[5, 3, 4], [4, 3, 4], [4, 2, 3], [5, 3, 3], [4, 2, 4], [5, 3, 4]]
    result = stats.friedman_test(rows)
    columns = list(zip(*rows, strict=True))
    reference = sp.friedmanchisquare(*columns)
    assert result["statistic"] == pytest.approx(float(reference.statistic))
    assert result["p_value"] == pytest.approx(float(reference.pvalue))
    assert result["effect_size"]["value"] == pytest.approx(float(reference.statistic) / (6 * 2))
    assert stats.friedman_test([[1, 2]])["p_value"] is None
    flat = stats.friedman_test([[3, 3, 3], [4, 4, 4]])
    assert flat["p_value"] == 1.0


def test_cochran_q_hand_computed() -> None:
    # Classic layout: 6 respondents x 3 variants.
    rows = [
        [1, 1, 0],
        [1, 0, 0],
        [1, 1, 0],
        [1, 0, 0],
        [1, 1, 1],
        [0, 0, 0],
    ]
    # Column sums 5, 3, 1 (sum 9, squares 35); row sums 2,1,2,1,3,0 (sum 9, squares 19).
    # Q = (k-1)(k*35 - 81) / (k*9 - 19) = 2 * 24 / 8 = 6.0, df 2.
    result = stats.cochran_q(rows)
    assert result["statistic"] == pytest.approx(6.0)
    assert result["df"] == 2
    assert result["p_value"] == pytest.approx(float(sp.chi2.sf(6.0, 2)))
    assert result["rates"] == pytest.approx([5 / 6, 3 / 6, 1 / 6])
    with pytest.raises(ValueError):
        stats.cochran_q([[1, 2, 0]])
    assert stats.cochran_q([[1, 1, 1], [0, 0, 0]])["p_value"] == 1.0


# --------------------------------------------------------------- bootstrap


def test_bootstrap_is_seeded_and_brackets_the_estimate() -> None:
    first = stats.bootstrap_mean_difference(RATINGS_A, RATINGS_B, paired=True, seed=7)
    second = stats.bootstrap_mean_difference(RATINGS_A, RATINGS_B, paired=True, seed=7)
    assert first == second
    assert first[0] < 1.2 < first[1]
    independent = stats.bootstrap_mean_difference(RATINGS_A, RATINGS_B, paired=False, seed=1)
    assert independent[0] < 1.2 < independent[1]
    assert stats.bootstrap_mean_difference([], [1], paired=False) is None


# ------------------------------------------------------------------- power


def test_required_n_means_matches_standard_tables() -> None:
    # Cohen's d = 0.5, alpha 0.05 two-sided, power 0.8: 64 per group (G*Power).
    assert stats.required_n_means(0.5) == 64
    # Paired dz = 0.5: 34 pairs.
    assert stats.required_n_means(0.5, paired=True) == 34
    # One-sided needs fewer.
    assert stats.required_n_means(0.5, alternative="greater") < 64
    with pytest.raises(ValueError):
        stats.required_n_means(0)


def test_required_n_proportions_matches_standard_formula() -> None:
    # 10% vs 15%: about 686 per group.
    assert stats.required_n_proportions(0.10, 0.15) == 686
    with pytest.raises(ValueError):
        stats.required_n_proportions(0.2, 0.2)


def test_power_for_means_recovers_the_target() -> None:
    assert stats.power_for_means(64, 0.5) == pytest.approx(0.80, abs=0.01)
    assert stats.power_for_means(34, 0.5, paired=True) == pytest.approx(0.80, abs=0.01)
    assert stats.power_for_means(10, 0.2) < 0.2
    assert stats.power_for_means(1, 0.5) == 0.0


# --------------------------------------------------------- test selection


@pytest.mark.parametrize(
    ("design", "metric", "k", "pairwise", "companion", "omnibus"),
    [
        ("paired", "binary", 2, "mcnemar", None, None),
        ("paired", "binary", 3, "mcnemar", None, "cochran_q"),
        ("paired", "continuous", 2, "paired_t", "wilcoxon", None),
        ("paired", "continuous", 3, "paired_t", "wilcoxon", "friedman"),
        ("independent", "binary", 2, "two_proportion_z", None, None),
        ("independent", "binary", 3, "two_proportion_z", None, "chi_square"),
        ("independent", "continuous", 2, "welch_t", "mann_whitney", None),
        ("independent", "continuous", 3, "welch_t", "mann_whitney", "anova"),
    ],
)
def test_select_tests_picks_the_right_family(
    design: str, metric: str, k: int, pairwise: str, companion: str | None, omnibus: str | None
) -> None:
    choice = stats.select_tests(design, metric, k)
    assert choice["pairwise"] == pairwise
    assert choice["companion"] == companion
    assert choice["omnibus"] == omnibus
    assert choice["correction"] == ("holm" if k > 2 else None)
    assert choice["rationale"]
    assert all(name in stats.TEST_LABELS for name in (pairwise, companion, omnibus) if name)


def test_select_tests_rejects_bad_inputs() -> None:
    with pytest.raises(ValueError):
        stats.select_tests("crossover", "binary", 2)
    with pytest.raises(ValueError):
        stats.select_tests("paired", "ordinal", 2)
    with pytest.raises(ValueError):
        stats.select_tests("paired", "binary", 1)


# --------------------------------------------------------------- decisions


def test_classify_difference_covers_every_verdict() -> None:
    both = stats.classify_difference(0.8, [0.4, 1.2], 0.01, threshold=0.5)
    assert both["verdict"] == "Significant and meaningful"
    small = stats.classify_difference(0.1, [0.02, 0.18], 0.01, threshold=0.5)
    assert small["verdict"] == "Significant but too small to matter"
    large = stats.classify_difference(0.8, [-0.2, 1.8], 0.2, threshold=0.5)
    assert large["verdict"] == "Large but not statistically supported"
    none = stats.classify_difference(0.05, [-0.2, 0.3], 0.6, threshold=0.5)
    assert none["verdict"] == "No meaningful difference"
    assert none["inconclusive"] is False
    wide = stats.classify_difference(0.2, [-0.6, 1.0], 0.5, threshold=0.5)
    assert wide["verdict"] == "Inconclusive"
    assert wide["inconclusive"] is True
    unassessed = stats.classify_difference(0.2, [-0.6, 1.0], 0.5)
    assert unassessed["practical"] == "not_assessed"
    assert unassessed["verdict"] == "Not statistically significant"
    missing = stats.classify_difference(None, None, None, threshold=0.5)
    assert missing["verdict"] == "Not enough data to test"
    assert missing["statistical"] is None


def _paired_data() -> dict[str, dict[str, float]]:
    ids = [f"p{i}" for i in range(10)]
    return {
        "A": dict(zip(ids, RATINGS_A, strict=True)),
        "B": dict(zip(ids, RATINGS_B, strict=True)),
    }


def test_compare_variants_paired_continuous_supports_a_winner() -> None:
    result = stats.compare_variants(
        _paired_data(), design="paired", metric_type="continuous", threshold=0.5
    )
    assert result["selection"]["pairwise"] == "paired_t"
    assert [row["letter"] for row in result["variants"]] == ["A", "B"]
    assert result["variants"][0]["rank"] == 1
    assert result["omnibus"] is None
    pair = result["pairwise"][0]
    assert pair["test"]["test"] == "paired_t"
    assert pair["companion"]["test"] == "wilcoxon"
    assert pair["adjusted_p"] == pair["p_value"]  # one pair: no correction
    assert pair["classification"]["verdict"] == "Significant and meaningful"
    assert result["decision"]["winner"] == "A"
    assert result["decision"]["status"] == "supported"
    assert result["vs_control"][0]["variant"] == "B"
    assert result["vs_control"][0]["estimate"] == pytest.approx(-1.2)
    json.dumps(result)  # every figure is JSON-safe


def test_compare_variants_keeps_pairing_when_a_respondent_is_filtered() -> None:
    data = _paired_data()
    del data["B"]["p3"]  # one respondent lacks a B rating after filtering
    result = stats.compare_variants(data, design="paired", metric_type="continuous")
    pair = result["pairwise"][0]
    assert pair["n"] == 9
    assert result["variants"][0]["n"] == 10  # descriptives still use every rating


def test_compare_variants_inconclusive_when_nothing_separates() -> None:
    data = {
        "A": {"p1": 4, "p2": 3, "p3": 4, "p4": 3},
        "B": {"p1": 3, "p2": 4, "p3": 4, "p4": 4},
    }
    result = stats.compare_variants(data, design="paired", metric_type="continuous", threshold=0.5)
    decision = result["decision"]
    assert decision["highest"] == "B"
    assert decision["winner"] is None
    assert decision["status"] == "inconclusive"


def test_compare_variants_three_binary_independent_with_omnibus_and_holm() -> None:
    def group(prefix: str, yes: int, no: int) -> dict[str, float]:
        return {f"{prefix}{i}": (1.0 if i < yes else 0.0) for i in range(yes + no)}

    data = {"A": group("a", 40, 10), "B": group("b", 20, 30), "C": group("c", 22, 28)}
    result = stats.compare_variants(
        data, design="independent", metric_type="binary", control="B", threshold=0.1
    )
    assert result["selection"]["omnibus"] == "chi_square"
    assert result["omnibus"]["test"] == "chi_square"
    assert result["omnibus"]["p_value"] < 0.05
    assert len(result["pairwise"]) == 3
    raw = [pair["p_value"] for pair in result["pairwise"]]
    assert [pair["adjusted_p"] for pair in result["pairwise"]] == stats.holm_adjust(raw)
    decision = result["decision"]
    assert decision["highest"] == "A"
    assert decision["winner"] == "A"
    assert [row["letter"] for row in result["variants"]] == ["A", "C", "B"]
    assert {entry["variant"] for entry in result["vs_control"]} == {"A", "C"}
    a_vs_b = next(entry for entry in result["vs_control"] if entry["variant"] == "A")
    assert a_vs_b["estimate"] == pytest.approx(0.4)


def test_compare_variants_partial_when_top_beats_some_only() -> None:
    ids = [f"p{i}" for i in range(12)]
    data = {
        "A": dict(zip(ids, [5, 5, 4, 5, 4, 5, 5, 4, 5, 5, 4, 5], strict=True)),
        "B": dict(zip(ids, [5, 4, 4, 5, 4, 5, 4, 4, 5, 5, 4, 5], strict=True)),
        "C": dict(zip(ids, [2, 3, 2, 2, 3, 2, 2, 3, 2, 2, 3, 2], strict=True)),
    }
    result = stats.compare_variants(data, design="paired", metric_type="continuous")
    assert result["omnibus"]["test"] == "friedman"
    decision = result["decision"]
    assert decision["highest"] == "A"
    assert decision["winner"] is None
    assert decision["status"] == "partial"
    assert "C" in decision["reason"]


def test_compare_variants_paired_binary_uses_mcnemar_and_cochran() -> None:
    ids = [f"p{i}" for i in range(8)]
    data = {
        "A": dict(zip(ids, [1, 1, 1, 1, 1, 0, 1, 1], strict=True)),
        "B": dict(zip(ids, [0, 0, 0, 0, 0, 1, 1, 1], strict=True)),
        "C": dict(zip(ids, [0, 1, 0, 0, 1, 0, 1, 0], strict=True)),
    }
    result = stats.compare_variants(data, design="paired", metric_type="binary")
    assert result["omnibus"]["test"] == "cochran_q"
    assert all(pair["test"]["test"] == "mcnemar" for pair in result["pairwise"])
    assert result["variants"][0]["letter"] == "A"


def test_compare_variants_validates_inputs() -> None:
    with pytest.raises(ValueError):
        stats.compare_variants({"A": {"p": 1}}, design="paired", metric_type="binary")
    with pytest.raises(ValueError):
        stats.compare_variants(
            _paired_data(), design="paired", metric_type="continuous", control="Z"
        )


# ----------------------------------------------------------- profitability


def test_expected_value_per_mille_propagates_the_interval() -> None:
    result = stats.expected_value_per_mille(
        0.04, [0.03, 0.05], value_per_outcome=25.0, cost_per_mille=200.0
    )
    assert result["gross"] == pytest.approx(1000.0)
    assert result["value"] == pytest.approx(800.0)
    assert result["ci"] == pytest.approx([550.0, 1050.0])
    assert result["break_even_rate"] == pytest.approx(0.008)
    assert stats.expected_value_per_mille(None, None, value_per_outcome=5)["value"] is None
    free = stats.expected_value_per_mille(0.1, None, value_per_outcome=0)
    assert free["break_even_rate"] is None
