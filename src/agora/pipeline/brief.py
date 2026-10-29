"""Generate a cited market brief from a company description plus evidence.

The brief is the first pipeline stage: it turns a company name, an optional
research goal, and a handful of evidence snippets into a structured Markdown
brief with fixed section headings that downstream stages parse.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from agora.llm.base import LLM
from agora.pipeline.assumptions import parse_citation_tags
from agora.prompting import UNTRUSTED_RULES, fence_data, render_prompt
from agora.sources.citations import label_consumer_reported, render_sources, resolver_from
from agora.types import Brief, Evidence, new_id

MAX_BRIEF_EVIDENCE = 12
_SNIPPET_CHARS = 800


class BriefFormatError(RuntimeError):
    """The model returned conversational text instead of a structured brief."""


def _is_brief_shaped(markdown: str) -> bool:
    """Return True when the output is structurally a brief, not a chat reply.

    The prompt requires the literal first line "# Market Brief"; anything else
    (refusals, clarifying questions, preambles) fails this check.
    """
    return markdown.startswith("# Market Brief")


def format_evidence_snippets(
    evidence: Sequence[Evidence],
    limit: int,
    *,
    suffix: Callable[[Evidence], str] | None = None,
) -> tuple[str, list[str]]:
    """Render evidence as tagged snippets for a prompt.

    Parameters
    ----------
    evidence : Sequence of Evidence
        Evidence items to include, in priority order.
    limit : int
        Maximum number of snippets to include.
    suffix : callable, optional
        When given, called per included item and its return value is appended
        to that item's rendered line. The default (``None``) appends nothing,
        so the rendered block is byte-identical to the plain snippet form.

    Returns
    -------
    tuple of (str, list of str)
        The rendered snippet block (or a placeholder when empty) and the list of
        evidence ids actually included, in order.
    """
    included = list(evidence)[:limit]
    if not included:
        return "No evidence was supplied; treat all claims as hypotheses.", []
    lines: list[str] = []
    for item in included:
        text = item.text.strip().replace("\n", " ")
        if len(text) > _SNIPPET_CHARS:
            text = text[:_SNIPPET_CHARS].rstrip() + " ..."
        title = f" {item.title.strip()}:" if item.title else ""
        line = f"[E:{item.id}]{title} {text}"
        if suffix is not None:
            line += suffix(item)
        lines.append(line)
    return "\n\n".join(lines), [item.id for item in included]


def generate_brief(
    llm: LLM,
    company: str,
    evidence: Sequence[Evidence] = (),
    *,
    goal: str | None = None,
) -> Brief:
    """Generate a market brief for a company, grounded in evidence.

    Parameters
    ----------
    llm : LLM
        Completion backend; called once with ``role="writer"``.
    company : str
        Name or short description of the company under study.
    evidence : Sequence of Evidence, optional
        Source snippets to ground the brief; up to 12 are included, each tagged
        ``[E:<id>]`` for inline citation.
    goal : str or None, optional
        Additional research goal to steer the brief.

    Returns
    -------
    Brief
        The generated brief. ``markdown`` uses the fixed section headings and
        ``meta["evidence_ids"]`` records the fed rows the brief actually cites
        inline (fed ids intersected with ``[E:<id>]`` tags in the markdown), so
        a brief that disclaims irrelevant evidence carries no evidence_ids.

    Raises
    ------
    BriefFormatError
        If the model returns conversational text instead of a brief twice in
        a row (checked structurally: the output must start with the
        "# Market Brief" heading).
    """
    snippets, fed_ids = format_evidence_snippets(evidence, MAX_BRIEF_EVIDENCE)
    prompt = render_prompt(
        "brief",
        company=company,
        goal=goal or "(none specified)",
        evidence=fence_data(snippets, "EVIDENCE"),
        untrusted_rules=UNTRUSTED_RULES,
    )
    markdown = llm.complete(prompt, role="writer").strip()
    if not _is_brief_shaped(markdown):
        # One corrective retry: a refusal or chatty reply is a hard structural
        # defect the model can fix when told exactly what was wrong.
        retry_prompt = (
            f"{prompt}\n\nFORMAT ERROR: your previous reply was conversational text, "
            "not a brief. Reply with ONLY the Markdown brief, starting with the "
            'line "# Market Brief". If the evidence does not pertain to this '
            "company, ignore it and write every market claim as a hypothesis."
        )
        markdown = llm.complete(retry_prompt, role="writer").strip()
    if not _is_brief_shaped(markdown):
        raise BriefFormatError(
            "brief generation returned conversational text instead of a brief "
            '(expected markdown starting with "# Market Brief")'
        )
    # Record only the fed rows the brief actually cites inline, so a brief that
    # disclaims irrelevant evidence (citing nothing) carries no evidence_ids and
    # downstream stages ground on nothing rather than on rows the brief ignored.
    fed = set(fed_ids)
    cited_ids = list(
        dict.fromkeys(
            tag["value"]
            for tag in parse_citation_tags(markdown)
            if tag["type"] == "evidence" and tag["value"] in fed
        )
    )
    markdown = _with_sources(markdown, evidence, cited_ids, company)
    return Brief(
        id=new_id("brf"),
        company=company,
        markdown=markdown,
        meta={"evidence_ids": cited_ids},
    )


def _with_sources(
    markdown: str, evidence: Sequence[Evidence], cited_ids: list[str], company: str
) -> str:
    """Label consumer-reported claims and append a code-rendered Sources list."""
    resolve = resolver_from(evidence)
    markdown = label_consumer_reported(markdown, resolve=resolve, brand=company)
    cited = [(None, resolve(evidence_id)) for evidence_id in cited_ids]
    return f"{markdown}\n\n{render_sources(cited, brand=company)}"
