"""The creator budget plan: how many creators per tier, each with a job, and what it costs.

Worked out in code, no model. The shape follows the team's own influencer
pitch (Champi Club): a few mid-tier creators lead with the brand story, micro
creators show it working, nano creators make it everyday, and everyone
replies to each other so the content ties together. Lines are priced from
industry benchmark ranges per Instagram post; usage rights are 15% of creator
fees and contingency is 10%, as in that deck.

With no budget, :func:`plan_budget` returns the default roster (3 mid, 8 micro,
25 nano). With a budget, it splits the money across tiers that fit it.
This is a budget plan, not an A/B test: nothing here measures results.
"""

from __future__ import annotations

from typing import Any

# tier: (rate per post used, benchmark band, posts each, follower midpoint, job)
TIERS: dict[str, dict[str, Any]] = {
    "macro": {
        "rate": 30_000,
        "band": "$20K to $50K",
        "posts": 1,
        "followers": 750_000,
        "range": "500K to 1M",
        "job": "One big moment people screenshot. Skip it if the brand is already famous.",
    },
    "mid": {
        "rate": 8_000,
        "band": "$5K to $20K",
        "posts": 2,
        "followers": 300_000,
        "range": "100K to 500K",
        "job": "Leads the story. Their posts go up first and the rest reply to them.",
    },
    "micro": {
        "rate": 1_500,
        "band": "$500 to $5K",
        "posts": 2,
        "followers": 55_000,
        "range": "10K to 100K",
        "job": "Shows it working: first tries, honest takes, before and after.",
    },
    "nano": {
        "rate": 250,
        "band": "$50 to $500",
        "posts": 1,
        "followers": 5_500,
        "range": "1K to 10K",
        "job": "Makes it everyday. Real friends, real tables, lots of small posts.",
    },
}
ORDER = ("macro", "mid", "micro", "nano")
DEFAULT_MIX = {"mid": 3, "micro": 8, "nano": 25}
USAGE_RIGHTS = 0.15
CONTINGENCY = 0.10
ORGANIC_REACH = 0.25
# One part-time manager can look after about 36 creators (Champi deck), so
# counts are capped; money past the caps boosts the best posts instead.
CAPS = {"macro": 2, "mid": 6, "micro": 15, "nano": 30}

# Share of creator fees per tier, by budget size (smaller budgets drop the top tiers).
_SPLITS: tuple[tuple[float, dict[str, float]], ...] = (
    (250_000, {"macro": 0.25, "mid": 0.40, "micro": 0.22, "nano": 0.13}),
    (40_000, {"mid": 0.55, "micro": 0.28, "nano": 0.17}),
    (8_000, {"micro": 0.65, "nano": 0.35}),
    (0, {"nano": 1.0}),
)


def _money(value: float) -> str:
    return f"${round(value):,}"


def _lines(counts: dict[str, int], boost: float = 0.0) -> dict[str, Any]:
    lines = []
    fees = 0.0
    reach = 0
    for tier in ORDER:
        n = counts.get(tier, 0)
        if n <= 0:
            continue
        info = TIERS[tier]
        cost = n * info["posts"] * info["rate"]
        fees += cost
        reach += int(n * info["posts"] * info["followers"] * ORGANIC_REACH)
        lines.append(
            {
                "line": f"{'Mid-tier' if tier == 'mid' else tier.capitalize()}",
                "tier": tier,
                "count": n,
                "math": f"{n} × {info['posts']} post{'s' if info['posts'] > 1 else ''} × "
                f"{_money(info['rate'])}",
                "cost": cost,
                "job": info["job"],
            }
        )
    usage = fees * USAGE_RIGHTS
    if boost >= 500:
        lines.append(
            {
                "line": "Paid boost",
                "tier": None,
                "count": None,
                "math": "best-performing posts",
                "cost": boost,
                "job": None,
            }
        )
    lines.append(
        {
            "line": "Usage rights",
            "tier": None,
            "count": None,
            "math": "15% of creator fees",
            "cost": usage,
            "job": None,
        }
    )
    subtotal = fees + usage + (boost if boost >= 500 else 0)
    contingency = subtotal * CONTINGENCY
    lines.append(
        {
            "line": "Contingency",
            "tier": None,
            "count": None,
            "math": "10%",
            "cost": contingency,
            "job": None,
        }
    )
    for line in lines:
        line["cost_label"] = _money(line["cost"])
    total = subtotal + contingency
    return {
        "lines": lines,
        "creator_fees": round(fees),
        "total": round(total),
        "total_label": _money(total),
        "reach": reach,
        "reach_note": "Estimate: follower midpoint × posts × 25% organic reach. Not measured.",
    }


def plan_budget(budget: float | None = None) -> dict[str, Any]:
    """A tiered creator roster and its cost; the default mix when ``budget`` is None.

    Returns
    -------
    dict
        ``{"budget", "default", "lines": [{"line", "tier", "count", "math",
        "cost", "cost_label", "job"}], "creator_fees", "total", "total_label",
        "reach", "reach_note", "tiers", "note"}``.
    """
    tiers = [
        {"tier": t, "range": TIERS[t]["range"], "band": TIERS[t]["band"], "job": TIERS[t]["job"]}
        for t in ORDER
    ]
    note = "A budget plan from benchmark rates, not an A/B test. Real quotes will differ."
    if budget is None or budget <= 0:
        return {
            "budget": None,
            "default": True,
            **_lines(DEFAULT_MIX),
            "tiers": tiers,
            "note": note,
        }
    pool = budget / ((1 + USAGE_RIGHTS) * (1 + CONTINGENCY))
    split = next(s for floor, s in _SPLITS if budget >= floor)
    counts: dict[str, int] = {}
    spent = 0.0
    for tier in ORDER:
        share = split.get(tier, 0.0)
        if not share:
            continue
        unit = TIERS[tier]["rate"] * TIERS[tier]["posts"]
        counts[tier] = min(CAPS[tier], int((pool * share) // unit))
        spent += counts[tier] * unit
    # Left over: more nano creators up to the cap, then a paid boost.
    nano_unit = TIERS["nano"]["rate"] * TIERS["nano"]["posts"]
    extra = min(CAPS["nano"] - counts.get("nano", 0), int((pool - spent) // nano_unit))
    if extra > 0:
        counts["nano"] = counts.get("nano", 0) + extra
        spent += extra * nano_unit
    # The boost is not a creator fee, so it carries no usage rights.
    boost = max(0.0, budget / (1 + CONTINGENCY) - spent * (1 + USAGE_RIGHTS))
    return {
        "budget": round(budget),
        "default": False,
        **_lines(counts, boost),
        "tiers": tiers,
        "note": note,
    }
