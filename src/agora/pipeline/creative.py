"""Nora's Instagram concepts, aimed at one persona and grounded in the brief.

One ``role="writer"`` JSON call drafts ``n`` concepts (hook, caption, visual
direction, format) for a single persona from the latest brief and the language
bank. Code then enforces the contract:

- ``format`` must be ``reel``, ``carousel``, or ``static`` (else recorded as
  ``"unspecified"``, never guessed);
- every claimed language-bank phrase must be one that was offered AND must
  appear word for word (case- and whitespace-insensitive) in the hook or
  caption, otherwise the claim is removed, so "phrases used" is provable;
- concepts missing a hook or caption are dropped.

Concepts are plain text, so any one can be fed to Vera's ``ab_test`` as a
variant (see :func:`concept_variant_text`).
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

from agora.llm.base import LLM
from agora.pipeline.persona_render import serialize_profile
from agora.prompting import UNTRUSTED_RULES, fence_data, render_prompt
from agora.types import Brief, Persona

FORMATS = ("reel", "carousel", "static")
MAX_CONCEPTS = 10
MAX_PROMPT_PHRASES = 25
_WS_RE = re.compile(r"\s+")


def _norm(text: str) -> str:
    return _WS_RE.sub(" ", text).strip().lower()


def _render_phrases(phrases: Sequence[dict[str, Any]]) -> str:
    if not phrases:
        return "The language bank is empty; write in the persona's natural voice."
    return "\n".join(f'- {p["id"]} ({p["sentiment"]}): "{p["text"]}"' for p in phrases)


def pick_phrases(
    phrases: Sequence[dict[str, Any]], persona: Persona, limit: int = MAX_PROMPT_PHRASES
) -> list[dict[str, Any]]:
    """Choose language-bank phrases for a persona: its segment's first.

    Parameters
    ----------
    phrases : Sequence of dict
        Language-bank rows (``id``, ``text``, ``sentiment``, ``segment_id``).
    persona : Persona
        Target persona; phrases tagged with its segment lead.
    limit : int, optional
        Maximum phrases offered to the model.

    Returns
    -------
    list of dict
        Up to ``limit`` phrases, own-segment first, then the rest in bank order.
    """
    own = [p for p in phrases if persona.segment_id and p.get("segment_id") == persona.segment_id]
    rest = [p for p in phrases if p not in own]
    return (own + rest)[:limit]


def generate_concepts(
    llm: LLM,
    persona: Persona,
    brief: Brief,
    phrases: Sequence[dict[str, Any]] = (),
    *,
    n: int = 5,
) -> list[dict[str, Any]]:
    """Draft ``n`` Instagram concepts for one persona and validate them in code.

    Parameters
    ----------
    llm : LLM
        Completion backend; one ``role="writer"`` JSON call.
    persona : Persona
        The single target persona.
    brief : Brief
        The brief the concepts must stay grounded in.
    phrases : Sequence of dict, optional
        Language-bank phrases offered to the writer (see :func:`pick_phrases`).
    n : int, optional
        Concepts to request (1 to :data:`MAX_CONCEPTS`).

    Returns
    -------
    list of dict
        ``{"hook", "caption", "visual", "format", "phrase_ids"}`` per surviving
        concept, in the order written.

    Raises
    ------
    ValueError
        If ``n`` is out of range.
    """
    if not 1 <= n <= MAX_CONCEPTS:
        raise ValueError(f"ask for between 1 and {MAX_CONCEPTS} concepts")
    prompt = render_prompt(
        "creative_concepts",
        untrusted_rules=UNTRUSTED_RULES,
        n=str(n),
        company=brief.company,
        brief=fence_data(brief.markdown, "BRIEF"),
        persona=fence_data(
            f"Name: {persona.name}\n\n{serialize_profile(persona.profile)}", "PERSONA"
        ),
        phrases=fence_data(_render_phrases(phrases), "LANGUAGE_BANK"),
    )
    raw = llm.complete_json(prompt, role="writer", required_keys=("concepts",))
    proposals = raw.get("concepts") if isinstance(raw, dict) else None
    offered = {p["id"]: p for p in phrases}
    concepts: list[dict[str, Any]] = []
    for item in proposals if isinstance(proposals, list) else []:
        if not isinstance(item, dict):
            continue
        hook = str(item.get("hook", "")).strip()
        caption = str(item.get("caption", "")).strip()
        if not hook or not caption:
            continue
        fmt = str(item.get("format", "")).strip().lower()
        body = _norm(f"{hook} {caption}")
        claimed = item.get("phrase_ids") if isinstance(item.get("phrase_ids"), list) else []
        used = [
            str(pid)
            for pid in dict.fromkeys(str(p) for p in claimed)
            if pid in offered and _norm(offered[pid]["text"]) in body
        ]
        concepts.append(
            {
                "hook": hook,
                "caption": caption,
                "visual": str(item.get("visual", "")).strip(),
                "format": fmt if fmt in FORMATS else "unspecified",
                "phrase_ids": used,
                "image_query": " ".join(str(item.get("image_query", "")).split()[:6]),
                "hashtags": [str(t) for t in item.get("hashtags") or [] if str(t).strip()][:8],
            }
        )
        if len(concepts) >= n:
            break
    return concepts


def concept_variant_text(concept: dict[str, Any]) -> str:
    """Render a concept as one A/B test variant: hook, then caption."""
    return f"{concept['hook']}\n\n{concept['caption']}"
