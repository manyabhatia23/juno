"""Model prices and call-cost estimates, so a run can say what it will cost before it starts.

Prices are per million tokens in USD, copied from the Claude pricing page on
:data:`PRICES_AS_OF`. They are an estimate, not a bill: token counts per call
are typical figures for this codebase's prompts, and cached responses cost
nothing on a rerun. The figures are shown to the user before any model call
and recorded with the run so a later reader knows what the estimate assumed.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

from agora.config import Config

PRICES_AS_OF = "2026-12-16"
PRICING_SOURCE = "https://platform.claude.com/docs/en/about-claude/pricing"

# USD per million tokens: (input, output). Haiku's figures are for prompts
# under 100,000 tokens, which every prompt here is.
PRICES_PER_MTOK: dict[str, tuple[float, float]] = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-opus-5-5": (4.00, 20.00),
}

# Typical input and output tokens for one call of each kind in this codebase.
# A respondent call carries a persona sheet plus the rules and one creative;
# an analyst call carries the brief, segments and evidence and returns a
# batch of personas.
TOKENS_PER_CALL: dict[str, tuple[int, int]] = {
    "respondent": (2_500, 250),
    "moderator": (1_500, 150),
    "analyst": (6_000, 2_500),
    "judge": (2_000, 150),
    "vision": (4_000, 250),
}


def price_for(model_id: str) -> tuple[float, float] | None:
    """Return (input, output) USD per million tokens for a model id, or None."""
    if model_id in PRICES_PER_MTOK:
        return PRICES_PER_MTOK[model_id]
    for known, price in PRICES_PER_MTOK.items():
        if model_id.startswith(known):
            return price
    return None


def estimate_cost(calls: Mapping[str, int], config: Config) -> dict[str, Any]:
    """Estimate the cost of a set of calls by kind.

    Parameters
    ----------
    calls : mapping
        Call counts by kind: ``respondent``, ``moderator``, ``analyst``,
        ``judge`` (an analyst-routed short call) or ``vision`` (a respondent
        call that carries an image).
    config : Config
        Model routing, so the estimate prices the models this project uses.

    Returns
    -------
    dict
        ``calls`` (total), ``usd`` (total, ``None`` when any model has no
        known price), ``lines`` (one per kind with model, calls, tokens and
        usd), ``as_of`` and ``source``.
    """
    lines: list[dict[str, Any]] = []
    total_calls = 0
    total_usd: float | None = 0.0
    for kind, count in calls.items():
        count = int(count)
        if count <= 0:
            continue
        role = {"judge": "analyst", "vision": "respondent"}.get(kind, kind)
        model_id = config.api_model_for(role)
        tokens_in, tokens_out = TOKENS_PER_CALL.get(kind, TOKENS_PER_CALL["respondent"])
        price = price_for(model_id)
        usd = None
        if price is not None:
            usd = count * (tokens_in * price[0] + tokens_out * price[1]) / 1_000_000
        if usd is None:
            total_usd = None
        elif total_usd is not None:
            total_usd += usd
        total_calls += count
        lines.append(
            {
                "kind": kind,
                "model": model_id,
                "calls": count,
                "input_tokens": count * tokens_in,
                "output_tokens": count * tokens_out,
                "usd": None if usd is None else round(usd, 4),
            }
        )
    return {
        "calls": total_calls,
        "usd": None if total_usd is None else math.ceil(total_usd * 100) / 100,
        "lines": lines,
        "as_of": PRICES_AS_OF,
        "source": PRICING_SOURCE,
        "note": (
            "An estimate from typical prompt sizes at list prices. Cached responses "
            "cost nothing on a rerun; retries after an unusable answer cost extra."
        ),
    }
