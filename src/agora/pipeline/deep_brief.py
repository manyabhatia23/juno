"""STORM-lite deep market brief engine.

This module upgrades a shallow :class:`~agora.types.Brief` into a deeply
researched, multi-perspective brief by porting the five-stage STORM pipeline
(Stanford OVAL, MIT) onto Agora primitives: perspective discovery, a
perspective-guided question/answer conversation grounded in the evidence store,
a draft-then-refine outline, per-section retrieval and drafting with positional
``[n]`` citations, and a code-assembled document with a unified ``## Sources``
list. The STORM citation bookkeeping (local-to-unified index merging, the
two-pass placeholder-bounce rewrite, and final first-appearance renumbering) is
ported near verbatim into :class:`CitationLedger`, keyed by ``Evidence.id``.

Execution is strictly sequential (Agora's Claude CLI and shared SQLite
connection are not thread safe), so STORM's per-persona and per-section
``ThreadPoolExecutor`` fan-out is dropped. STORM's live Wikipedia scraping,
``QuestionToQuery`` reformulation, and sentence-transformer retrieval index are
also dropped: perspectives ground in ``brief.markdown``, and every retrieval is
a direct :meth:`agora.store.evidence.EvidenceStore.search` (per turn: the raw
question; per section: the section heading).

LLM call budget
---------------
Let ``K`` be the number of perspectives including the always-prepended
Generalist (``K = n_perspectives + 1``), ``N = max_turns``, and ``S`` the number
of first-level outline sections left after dropping intro/conclusion/summary
headings. ``run_deep_brief`` (which receives an already-built seed brief) issues::

    total = 1            # discover_perspectives
          + C            # conversations, C <= 2 * K * N
          + 2            # draft_outline + refine_outline
          + S            # write_section per surviving section
          + 1            # write_executive_summary
          + (1 if dedupe else 0)
          = 4 + C + S + (1 if dedupe else 0)     # with C <= 2 * K * N

``C`` is below ``2KN`` whenever a perspective stops early (empty question or the
``THANK_YOU_DONE`` sentinel) or an answer is refused with zero LLM calls because
the evidence search returned nothing. A cold start that must first synthesize
the seed brief via :func:`agora.pipeline.brief.generate_brief` adds one more
call (``5 + C + S + ...``). At STORM-matching defaults (``n_perspectives=3`` so
``K=4``, ``N=3``, ``S=5``, no dedupe) the upper bound is ``4 + 24 + 5 = 33``.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from agora.llm.base import LLM, LLMError
from agora.prompting import UNTRUSTED_RULES, fence_data, render_prompt
from agora.sources.citations import (
    NUMBERED_TAG_RE,
    label_consumer_reported,
    numbered_tag_keys,
    render_sources,
)
from agora.store.evidence import EvidenceStore
from agora.types import Brief, Evidence, new_id

# STORM defaults are noted per constant (knowledge_storm/storm_wiki/engine.py).
DEFAULT_MAX_PERSPECTIVES = 3  # STORM max_perspective=3 (+1 default => K=4)
DEFAULT_MAX_TURNS = 3  # STORM max_conv_turn=3
DEFAULT_TURN_TOP_K = 5  # STORM search_top_k=3 (raised: small curated corpus)
DEFAULT_SECTION_TOP_K = 5  # STORM retrieve_top_k=3
MAX_ANSWER_WORDS = 1000  # STORM TopicExpert answer info cap
MAX_CONV_CONTEXT_WORDS = 2500  # STORM WikiWriter conversation-window cap
MAX_OUTLINE_CONV_WORDS = 5000  # STORM WriteOutline conversation-window cap
MAX_SECTION_INFO_WORDS = 1500  # STORM ConvToSection info cap

# Sentinel the question-asker emits when it has no more questions. Renamed from
# STORM's natural-language stop phrase for prompt-injection robustness.
DONE_SENTINEL = "THANK_YOU_DONE"

# Fixed refusal returned with zero LLM calls when retrieval is empty, mirroring
# STORM's TopicExpert no-information guard (knowledge_curation.py:240).
NO_EVIDENCE_REFUSAL = (
    "Sorry, I cannot find information for this question. Please ask another question."
)

# Minimum evidence rows required before the deep pipeline is worth running; below
# this the STORM-lite stages produce non-MECE, refusal-laden output (QualityAudit2).
MIN_DEEP_EVIDENCE = 5


class InsufficientEvidenceError(ValueError):
    """Raised when the evidence corpus is too small for a deep brief.

    Attributes
    ----------
    count : int
        The number of evidence rows found, strictly below
        :data:`MIN_DEEP_EVIDENCE`.
    """

    def __init__(self, count: int) -> None:
        self.count = count
        super().__init__(
            f"deep brief needs at least {MIN_DEEP_EVIDENCE} evidence items but found "
            f"{count}; run a shallow brief instead"
        )


# Always-prepended default perspective, mirroring STORM's hardcoded "Basic fact
# writer" default persona (persona_generator.py:143-144).
GENERALIST = ("Generalist market analyst", "broadly covering the company, market, and customers")


@dataclass
class Perspective:
    """One research lens used to drive a grounded conversation."""

    name: str
    focus: str


@dataclass
class ConversationTurn:
    """One question/answer exchange with the evidence-grounded expert.

    ``evidence_ids`` are in local 1-based order matching the ``[n]`` markers the
    answer was generated against, mirroring STORM's positional DialogueTurn
    binding.
    """

    question: str
    answer: str
    evidence_ids: list[str] = field(default_factory=list)


@dataclass
class Conversation:
    """A full perspective-guided conversation."""

    perspective: Perspective
    turns: list[ConversationTurn] = field(default_factory=list)


@dataclass
class Citation:
    """One unified citation entry in the assembled document's source list."""

    index: int
    evidence_id: str
    title: str | None
    url: str | None


# ---------------------------------------------------------------------------
# Pure text helpers ported from knowledge_storm/utils.py (MIT).
# ---------------------------------------------------------------------------


def limit_word_count_preserve_newline(text: str, max_words: int) -> str:
    """Truncate ``text`` to ``max_words`` words, preserving line breaks.

    Port of ``ArticleTextProcessing.limit_word_count_preserve_newline``
    (utils.py:303-334). Words are whitespace separated and appended in reading
    order until the budget is reached; the newline structure between retained
    words is kept, so a plain word-join cannot collapse the layout. Truncation
    stops at a word boundary and may end partway through a line when the budget
    falls mid-line.

    Parameters
    ----------
    text : str
        Multi-line input to truncate.
    max_words : int
        Maximum number of words to retain.

    Returns
    -------
    str
        The truncated text, stripped of trailing whitespace.
    """
    word_count = 0
    limited = ""
    for line in text.split("\n"):
        for word in line.split():
            if word_count < max_words:
                limited += word + " "
                word_count += 1
            else:
                break
        if word_count >= max_words:
            break
        limited = limited.strip() + "\n"
    return limited.strip()


def remove_citations(text: str) -> str:
    """Strip ``[n]`` and ``[n, m]`` citation markers from ``text``.

    Port of ``ArticleTextProcessing.remove_citations`` (utils.py:337-350).

    Parameters
    ----------
    text : str
        Text possibly containing bracketed citation markers.

    Returns
    -------
    str
        The text with every citation marker removed.
    """
    return re.sub(r"\[\d+(?:,\s*\d+)*\]", "", text)


def parse_citation_indices(text: str) -> list[int]:
    """Return every ``[n]`` citation index in ``text`` in order of appearance.

    Port of ``ArticleTextProcessing.parse_citation_indices``
    (utils.py:352-364). Duplicates are preserved so callers can compute a
    first-appearance ordering.

    Parameters
    ----------
    text : str
        Text containing bracketed single-number citations.

    Returns
    -------
    list of int
        The citation indices, in the order they appear.
    """
    return [int(match[1:-1]) for match in re.findall(r"\[\d+\]", text)]


def remove_uncompleted_sentences_with_citations(text: str) -> str:
    """Trim ``text`` to its last complete sentence, normalizing citations.

    Port of ``ArticleTextProcessing.remove_uncompleted_sentences_with_citations``
    (utils.py:366-425): grouped citations ``[1, 2]`` become individual
    ``[1][2]``, contiguous runs are de-duplicated and sorted, and any trailing
    fragment after the last sentence-ending punctuation is dropped.

    Parameters
    ----------
    text : str
        Raw generated text with inline citations.

    Returns
    -------
    str
        The cleaned text ending on a complete sentence.
    """

    def _split_group(match: re.Match[str]) -> str:
        numbers = match.group(1).split(", ")
        return " ".join(f"[{n}]" for n in numbers)

    def _dedupe_group(match: re.Match[str]) -> str:
        citations = match.group(0)
        unique = list(set(re.findall(r"\[\d+\]", citations)))
        ordered = sorted(unique, key=lambda item: int(item.strip("[]")))
        return "".join(ordered)

    text = re.sub(r"\[([0-9, ]+)\]", _split_group, text)
    text = re.sub(r"(\[\d+\])+", _dedupe_group, text)

    matches = list(re.finditer(r"([.!?])\s*(\[\d+\])?\s*", text))
    if matches:
        text = text[: matches[-1].end()].strip()
    return text


def drop_out_of_range_citations(text: str, evidence_count: int) -> str:
    """Delete ``[i]`` markers whose index exceeds ``evidence_count``.

    Hallucination guard ported from STORM's ``clean_up_citation``
    (utils.py:427-454) and ``StormArticle.update_section`` (storm_dataclass.py:
    267-288): any citation index strictly greater than the number of supplied
    evidence items refers to a source the model invented and is removed.

    Parameters
    ----------
    text : str
        Generated text with inline ``[n]`` citations.
    evidence_count : int
        Number of numbered evidence items the text was grounded on.

    Returns
    -------
    str
        The text with out-of-range citation markers stripped.
    """
    indices = parse_citation_indices(text)
    if not indices:
        return text
    max_ref = max(indices)
    if max_ref > evidence_count:
        for i in range(evidence_count + 1, max_ref + 1):
            text = text.replace(f"[{i}]", "")
    return text


def update_citation_index(text: str, mapping: dict[int, int]) -> str:
    """Rewrite ``[k]`` markers to ``[mapping[k]]`` in a single pass.

    Adapts ``ArticleTextProcessing.update_citation_index`` (utils.py:540-550).
    The original two-pass placeholder bounce could corrupt literal text that
    happened to match its sentinel; a single :func:`re.sub` callback rewrites
    each ``[k]`` from the source positions instead, so a swap such as
    ``2 -> 5`` and ``5 -> 2`` is applied atomically and non-citation text (even
    a literal ``__PLACEHOLDER_1__``) is never touched. Indices absent from
    ``mapping`` are left unchanged.

    Parameters
    ----------
    text : str
        Text whose citation indices are to be remapped.
    mapping : dict of int to int
        Original-index to new-index mapping.

    Returns
    -------
    str
        The text with remapped citation indices.
    """

    def _remap(match: re.Match[str]) -> str:
        index = int(match.group(1))
        if index in mapping:
            return f"[{mapping[index]}]"
        return match.group(0)

    return re.sub(r"\[(\d+)\]", _remap, text)


def _clean_answer(text: str, evidence_count: int) -> str:
    """Apply the STORM per-answer citation guard and sentence trim."""
    text = text.replace("Answer:", "").strip()
    for marker in ("References:", "Sources:"):
        if marker in text:
            text = text[: text.find(marker)]
    text = drop_out_of_range_citations(text, evidence_count)
    return remove_uncompleted_sentences_with_citations(text).strip()


_LIST_ITEM_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s")


def _clean_section(text: str) -> str:
    """Clean a drafted section paragraph-wise.

    Port of ``ArticleTextProcessing.clean_up_section`` (utils.py:505-538):
    per-paragraph sentence trimming, dropping hallucinated summary/conclusion
    bodies and boilerplate lead-ins.
    """
    output: list[str] = []
    summary_flag = False
    for para in text.split("\n"):
        para = para.strip()
        if not para:
            continue
        if not para.startswith("#") and not _LIST_ITEM_RE.match(para):
            para = remove_uncompleted_sentences_with_citations(para)
        if summary_flag:
            if para.startswith("#"):
                summary_flag = False
            else:
                continue
        if para.startswith(("Overall", "In summary", "In conclusion")):
            continue
        if "# Summary" in para or "# Conclusion" in para:
            summary_flag = True
            continue
        output.append(para)
    return "\n\n".join(output)


_OUTLINE_SKIP_HEADINGS = {"sources", "references", "see also", "external links", "bibliography"}


def _clean_outline(outline: str) -> str:
    """Keep only heading lines, strip citation markers and boilerplate headings.

    Trimmed port of ``ArticleTextProcessing.clean_up_outline``
    (utils.py:456-503): the Wikipedia-specific denylist is reduced to a short
    reference/sources set and only the citation-marker strip is retained.
    """
    lines: list[str] = []
    for raw in outline.split("\n"):
        stripped = raw.strip()
        if not stripped.startswith("#"):
            continue
        heading = re.sub(r"\[.*?\]", "", stripped.lstrip("#")).strip()
        if not heading or heading.lower() in _OUTLINE_SKIP_HEADINGS:
            continue
        level = len(stripped) - len(stripped.lstrip("#"))
        lines.append(f"{'#' * level} {heading}")
    return "\n".join(lines)


def _strip_leading_heading(body: str, heading: str) -> str:
    """Drop a leading heading line that duplicates ``heading``."""
    lines = body.split("\n")
    while lines and not lines[0].strip():
        lines.pop(0)
    if lines and lines[0].lstrip().startswith("#"):
        first = lines[0].lstrip("#").strip().lower()
        if first == heading.strip().lower():
            lines.pop(0)
    return "\n".join(lines).strip()


_REFUSAL_MARKERS = (
    "cannot find information for this question",
    "please ask another question",
    "i cannot write",
    "please provide evidence",
    "does not address",
    "does not provide",
)


def _is_refusal(answer: str) -> bool:
    """Return whether ``answer`` is an ungrounded refusal or non-answer.

    Detects the fixed :data:`NO_EVIDENCE_REFUSAL` plus the common phrasings a
    model emits when the retrieved evidence cannot support the question, so
    such turns can be excluded from outline synthesis and surfaced as gaps.
    """
    text = answer.strip().lower()
    if not text:
        return True
    return any(marker in text for marker in _REFUSAL_MARKERS)


def _demote_headings(body: str) -> str:
    """Demote every markdown heading in ``body`` by one level (capped at h6).

    Applied after the duplicated leading heading is stripped so a section's
    own ``##``/``###`` subsections never collide with the document's own
    ``## <section>`` headings emitted during assembly.
    """
    lines: list[str] = []
    for line in body.split("\n"):
        stripped = line.lstrip()
        if stripped.startswith("#"):
            indent = line[: len(line) - len(stripped)]
            level = len(stripped) - len(stripped.lstrip("#"))
            if level < 6:
                stripped = "#" + stripped
            lines.append(f"{indent}{stripped}")
        else:
            lines.append(line)
    return "\n".join(lines)


def _render_evidence_gaps(questions: Sequence[str]) -> str:
    """Render the deterministic ``## Evidence Gaps`` section (no LLM call).

    Lists the research questions that retrieval could not answer, in
    first-appearance order with duplicates removed.
    """
    seen: set[str] = set()
    unique: list[str] = []
    for question in questions:
        normalized = question.strip()
        if normalized and normalized not in seen:
            seen.add(normalized)
            unique.append(normalized)
    lines = [
        "## Evidence Gaps",
        "The following questions could not be answered from the available evidence:",
    ]
    lines.extend(f"- {question}" for question in unique)
    return "\n".join(lines)


def _numbered_evidence_block(evidence: Sequence[Evidence], max_words: int) -> str:
    """Render evidence as a 1-based numbered block for positional citation."""
    lines: list[str] = []
    for idx, item in enumerate(evidence):
        text = item.text.strip().replace("\n", " ")
        title = f"{item.title.strip()}: " if item.title else ""
        lines.append(f"[{idx + 1}] {title}{text}")
    return limit_word_count_preserve_newline("\n".join(lines), max_words)


# ---------------------------------------------------------------------------
# Citation ledger (port of StormArticle reference bookkeeping, MIT).
# ---------------------------------------------------------------------------


class CitationLedger:
    """Merge section-local ``[n]`` citations into a unified, deduped index.

    Direct structural port of ``StormArticle._merge_new_info_to_references``
    (storm_dataclass.py:174-207) and ``reorder_reference_index``
    (storm_dataclass.py:374-412), keyed by :class:`Evidence.id` instead of a
    URL string. Unified indices start at 1 and are allocated on first use;
    repeated evidence reuses its existing index.
    """

    def __init__(self) -> None:
        self._id_to_index: dict[str, int] = {}
        self._id_to_evidence: dict[str, Evidence] = {}

    def merge_local(
        self, evidence: Sequence[Evidence], used_indices: Iterable[int]
    ) -> dict[int, int]:
        """Allocate unified indices for cited evidence, in local order.

        Parameters
        ----------
        evidence : Sequence of Evidence
            The section-local evidence list, ``[n]`` refers to ``evidence[n-1]``.
        used_indices : iterable of int
            Local 1-based indices actually cited in the section text.

        Returns
        -------
        dict of int to int
            Mapping from local index to unified index for every cited item.
        """
        used = set(used_indices)
        mapping: dict[int, int] = {}
        for idx, item in enumerate(evidence):
            local = idx + 1
            if local not in used:
                continue
            if item.id not in self._id_to_index:
                self._id_to_index[item.id] = len(self._id_to_index) + 1
                self._id_to_evidence[item.id] = item
            mapping[local] = self._id_to_index[item.id]
        return mapping

    @staticmethod
    def rewrite(text: str, mapping: dict[int, int]) -> str:
        """Rewrite local citation indices to unified indices in ``text``."""
        return update_citation_index(text, mapping)

    def reorder_by_first_appearance(self, text: str) -> str:
        """Renumber citations to ``[1][2]...`` in first-appearance order.

        Any ``[n]`` whose index is not a live ledger entry (an invented
        citation) is dropped before renumbering, never remapped. Rewrites
        ``text`` and prunes any ledger entry whose unified index never appears,
        mirroring ``reorder_reference_index``.

        Parameters
        ----------
        text : str
            The assembled document body containing unified citation indices.

        Returns
        -------
        str
            The body with citations renumbered by first appearance.
        """
        valid = set(self._id_to_index.values())
        # Drop citations whose index is not a live ledger entry (for example a
        # model-invented [99] in the summary) so it is never renumbered into a
        # valid-looking source (CodexAudit4 HIGH).
        text = re.sub(
            r"\[(\d+)\]",
            lambda m: m.group(0) if int(m.group(1)) in valid else "",
            text,
        )
        mapping: dict[int, int] = {}
        for index in parse_citation_indices(text):
            if index not in mapping:
                mapping[index] = len(mapping) + 1
        text = update_citation_index(text, mapping)
        kept_index: dict[str, int] = {}
        kept_evidence: dict[str, Evidence] = {}
        for evidence_id, old_index in self._id_to_index.items():
            if old_index not in mapping:
                continue
            kept_index[evidence_id] = mapping[old_index]
            kept_evidence[evidence_id] = self._id_to_evidence[evidence_id]
        self._id_to_index = kept_index
        self._id_to_evidence = kept_evidence
        return text

    def citations(self) -> list[Citation]:
        """Return every unified citation, ordered by index."""
        result = [
            Citation(
                index=index,
                evidence_id=evidence_id,
                title=self._id_to_evidence[evidence_id].title,
                url=self._id_to_evidence[evidence_id].url,
            )
            for evidence_id, index in self._id_to_index.items()
        ]
        result.sort(key=lambda citation: citation.index)
        return result

    def evidence_for_index(self, key: str) -> Evidence | None:
        """Return the evidence row behind unified citation ``[key]``, if any."""
        for evidence_id, index in self._id_to_index.items():
            if str(index) == key:
                return self._id_to_evidence[evidence_id]
        return None

    def render_sources_section(self, *, brand: str | None = None) -> str:
        """Render the ``## Sources`` block: title, domain, tier, date accessed, URL."""
        entries = [
            (str(citation.index), self._id_to_evidence[citation.evidence_id])
            for citation in self.citations()
        ]
        return render_sources(entries, brand=brand)


# ---------------------------------------------------------------------------
# Stage 1: perspective discovery.
# ---------------------------------------------------------------------------


def discover_perspectives(
    llm: LLM, brief: Brief, *, n: int = DEFAULT_MAX_PERSPECTIVES
) -> list[Perspective]:
    """Discover research perspectives grounded in the brief.

    One ``role="analyst"`` JSON call, adapting STORM's ``GenPersona``. The
    Generalist default perspective is always prepended, mirroring STORM's
    hardcoded default persona, so the result has ``len(discovered) + 1`` items.

    Parameters
    ----------
    llm : LLM
        Completion backend; called once with ``role="analyst"``.
    brief : Brief
        The seed brief whose markdown grounds discovery.
    n : int, optional
        Maximum number of specialized perspectives to discover (default 3).

    Returns
    -------
    list of Perspective
        The Generalist default followed by up to ``n`` discovered perspectives.

    Raises
    ------
    LLMError
        If the response is neither a JSON list nor an object with a
        ``"perspectives"`` key.
    """
    raw = llm.complete_json(
        render_prompt(
            "deep_brief_perspectives",
            brief=fence_data(brief.markdown, "BRIEF"),
            n=str(n),
            untrusted_rules=UNTRUSTED_RULES,
        ),
        role="analyst",
    )
    if isinstance(raw, list):
        items = raw
    elif isinstance(raw, dict):
        items = raw.get("perspectives", [])
    else:
        raise LLMError(
            f"perspective discovery returned {type(raw).__name__}, expected a JSON "
            "list or an object with a 'perspectives' key"
        )
    discovered: list[Perspective] = []
    for item in items[:n]:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name", "")).strip()
        focus = str(item.get("focus", "")).strip()
        if name:
            discovered.append(Perspective(name=name, focus=focus))
    return [Perspective(*GENERALIST), *discovered]


# ---------------------------------------------------------------------------
# Stage 2: perspective-guided conversation.
# ---------------------------------------------------------------------------


def _format_conversation_window(turns: Sequence[ConversationTurn]) -> str:
    """Render the conversation context window for the question-asker.

    Port of ``WikiWriter.forward`` (knowledge_curation.py:95-110): the last four
    turns keep their answers (citation-stripped), older turns drop them, and the
    whole window is capped to ``MAX_CONV_CONTEXT_WORDS``.
    """
    lines: list[str] = []
    for turn in turns[:-4]:
        lines.append(f"You: {turn.question}")
        lines.append("Expert: (answer omitted to save space)")
    for turn in turns[-4:]:
        lines.append(f"You: {turn.question}")
        lines.append(f"Expert: {remove_citations(turn.answer)}")
    return limit_word_count_preserve_newline("\n".join(lines), MAX_CONV_CONTEXT_WORDS)


def ask_question(
    llm: LLM, brief: Brief, perspective: Perspective, turns: Sequence[ConversationTurn]
) -> str | None:
    """Ask one question from ``perspective``, or signal that the loop should stop.

    One ``role="analyst"`` call, adapting STORM's ``AskQuestionWithPersona``.

    Parameters
    ----------
    llm : LLM
        Completion backend.
    brief : Brief
        The seed brief; its company frames the topic.
    perspective : Perspective
        The lens the question is asked from.
    turns : Sequence of ConversationTurn
        Conversation so far, used to build the context window.

    Returns
    -------
    str or None
        The next question, or ``None`` when the model emits an empty question or
        the ``THANK_YOU_DONE`` sentinel.
    """
    conv = _format_conversation_window(turns) or "(no questions asked yet)"
    prompt = render_prompt(
        "deep_brief_question",
        company=brief.company,
        perspective=f"{perspective.name}: {perspective.focus}",
        conversation=fence_data(conv, "CONVERSATION"),
        untrusted_rules=UNTRUSTED_RULES,
    )
    question = llm.complete(prompt, role="analyst").strip()
    if not question or DONE_SENTINEL in question:
        return None
    return question


def ground_answer(
    llm: LLM, evidence_store: EvidenceStore, question: str, *, top_k: int = DEFAULT_TURN_TOP_K
) -> tuple[str, list[Evidence]]:
    """Answer ``question`` using only retrieved evidence.

    Searches the evidence store with the raw question. On empty retrieval the
    fixed refusal is returned with zero LLM calls (STORM's no-information
    guard). Otherwise one ``role="analyst"`` call answers against a numbered
    evidence block and out-of-range citations are stripped.

    Parameters
    ----------
    llm : LLM
        Completion backend.
    evidence_store : EvidenceStore
        Retrieval source.
    question : str
        The question to answer; also used verbatim as the search query.
    top_k : int, optional
        Maximum evidence items to retrieve (default 5).

    Returns
    -------
    tuple of (str, list of Evidence)
        The answer text and the evidence it was grounded on, in ``[n]`` order.
    """
    evidence = evidence_store.search(question, limit=top_k)
    if not evidence:
        return NO_EVIDENCE_REFUSAL, []
    prompt = render_prompt(
        "deep_brief_answer",
        question=question,
        evidence=fence_data(_numbered_evidence_block(evidence, MAX_ANSWER_WORDS), "EVIDENCE"),
        untrusted_rules=UNTRUSTED_RULES,
    )
    answer = _clean_answer(llm.complete(prompt, role="analyst"), len(evidence))
    return answer, list(evidence)


def run_conversation(
    llm: LLM,
    evidence_store: EvidenceStore,
    brief: Brief,
    perspective: Perspective,
    *,
    max_turns: int = DEFAULT_MAX_TURNS,
    top_k: int = DEFAULT_TURN_TOP_K,
) -> Conversation:
    """Run one perspective's question/answer conversation, sequentially.

    Up to ``2 * max_turns`` LLM calls; the loop stops early when
    :func:`ask_question` returns ``None``.

    Parameters
    ----------
    llm : LLM
        Completion backend.
    evidence_store : EvidenceStore
        Retrieval source for grounding answers.
    brief : Brief
        The seed brief.
    perspective : Perspective
        The lens driving the conversation.
    max_turns : int, optional
        Maximum question/answer exchanges (default 3).
    top_k : int, optional
        Evidence retrieved per answer (default 5).

    Returns
    -------
    Conversation
        The perspective and its recorded turns.
    """
    turns: list[ConversationTurn] = []
    for _ in range(max_turns):
        question = ask_question(llm, brief, perspective, turns)
        if question is None:
            break
        answer, evidence = ground_answer(llm, evidence_store, question, top_k=top_k)
        turns.append(
            ConversationTurn(
                question=question,
                answer=answer,
                evidence_ids=[item.id for item in evidence],
            )
        )
    return Conversation(perspective=perspective, turns=turns)


def run_perspective_conversations(
    llm: LLM,
    evidence_store: EvidenceStore,
    brief: Brief,
    perspectives: Sequence[Perspective],
    *,
    max_turns: int = DEFAULT_MAX_TURNS,
    top_k: int = DEFAULT_TURN_TOP_K,
) -> list[Conversation]:
    """Run every perspective's conversation sequentially.

    Parameters
    ----------
    llm : LLM
        Completion backend.
    evidence_store : EvidenceStore
        Retrieval source.
    brief : Brief
        The seed brief.
    perspectives : Sequence of Perspective
        Perspectives to interview.
    max_turns : int, optional
        Maximum turns per conversation (default 3).
    top_k : int, optional
        Evidence retrieved per answer (default 5).

    Returns
    -------
    list of Conversation
        One conversation per perspective, in order.
    """
    return [
        run_conversation(llm, evidence_store, brief, perspective, max_turns=max_turns, top_k=top_k)
        for perspective in perspectives
    ]


# ---------------------------------------------------------------------------
# Stage 3: outline (draft then refine).
# ---------------------------------------------------------------------------


def _flatten_conversations(conversations: Sequence[Conversation]) -> str:
    """Flatten conversations into a citation-free transcript for the outline.

    Refused or ungrounded turns (see :func:`_is_refusal`) are omitted so the
    outline refinement is driven only by answers the evidence actually supports.
    """
    lines: list[str] = []
    for conversation in conversations:
        for turn in conversation.turns:
            if _is_refusal(turn.answer):
                continue
            lines.append(f"Analyst ({conversation.perspective.name}): {turn.question}")
            lines.append(f"Expert: {remove_citations(turn.answer)}")
    return limit_word_count_preserve_newline("\n".join(lines), MAX_OUTLINE_CONV_WORDS)


def draft_outline(llm: LLM, brief: Brief) -> str:
    """Draft a section outline from the brief alone.

    One ``role="writer"`` call, adapting STORM's ``WritePageOutline``.

    Parameters
    ----------
    llm : LLM
        Completion backend.
    brief : Brief
        The seed brief.

    Returns
    -------
    str
        A cleaned ``#``/``##`` markdown outline.
    """
    outline = llm.complete(
        render_prompt(
            "deep_brief_outline_draft",
            company=brief.company,
            brief=fence_data(brief.markdown, "BRIEF"),
            untrusted_rules=UNTRUSTED_RULES,
        ),
        role="writer",
    )
    return _clean_outline(outline)


def refine_outline(
    llm: LLM, brief: Brief, draft: str, conversations: Sequence[Conversation]
) -> str:
    """Refine a draft outline using the research conversations.

    One ``role="writer"`` call, adapting STORM's ``WritePageOutlineFromConv``.

    Parameters
    ----------
    llm : LLM
        Completion backend.
    brief : Brief
        The seed brief.
    draft : str
        The draft outline to improve.
    conversations : Sequence of Conversation
        Research conversations flattened into the prompt.

    Returns
    -------
    str
        The cleaned, refined outline.
    """
    outline = llm.complete(
        render_prompt(
            "deep_brief_outline_refine",
            company=brief.company,
            draft=fence_data(draft, "DRAFT_OUTLINE"),
            conversations=fence_data(_flatten_conversations(conversations), "CONVERSATIONS"),
            untrusted_rules=UNTRUSTED_RULES,
        ),
        role="writer",
    )
    return _clean_outline(outline)


def generate_outline(
    llm: LLM, brief: Brief, conversations: Sequence[Conversation]
) -> tuple[str, str]:
    """Produce the final outline and its draft (two ``role="writer"`` calls).

    Parameters
    ----------
    llm : LLM
        Completion backend.
    brief : Brief
        The seed brief.
    conversations : Sequence of Conversation
        Research conversations used to refine the draft.

    Returns
    -------
    tuple of (str, str)
        ``(final_outline, draft_outline)``.
    """
    draft = draft_outline(llm, brief)
    final = refine_outline(llm, brief, draft, conversations)
    return final, draft


def outline_sections(outline_markdown: str) -> list[str]:
    """Return first-level section headings, skipping intro/conclusion/summary.

    Port of STORM's section filter (article_generation.py:83-103): the shallowest
    heading level is treated as the section level, ``"introduction"`` is skipped,
    and headings starting with ``"conclusion"``/``"summary"`` are skipped.

    Parameters
    ----------
    outline_markdown : str
        A ``#``/``##`` markdown outline.

    Returns
    -------
    list of str
        First-level section headings to write.
    """
    headings: list[tuple[int, str]] = []
    for raw in outline_markdown.split("\n"):
        stripped = raw.strip()
        if not stripped.startswith("#"):
            continue
        level = len(stripped) - len(stripped.lstrip("#"))
        text = re.sub(r"\[.*?\]", "", stripped.lstrip("#")).strip()
        if text:
            headings.append((level, text))
    if not headings:
        return []
    top_level = min(level for level, _ in headings)
    sections: list[str] = []
    for level, text in headings:
        if level != top_level:
            continue
        lowered = text.lower()
        if lowered == "introduction" or lowered.startswith(("conclusion", "summary")):
            continue
        sections.append(text)
    return sections


# ---------------------------------------------------------------------------
# Stage 4: per-section retrieval and drafting.
# ---------------------------------------------------------------------------


def write_section(
    llm: LLM,
    evidence_store: EvidenceStore,
    brief: Brief,
    outline: str,
    section_heading: str,
    *,
    top_k: int = DEFAULT_SECTION_TOP_K,
) -> tuple[str, list[Evidence]]:
    """Write one section, grounded in evidence re-queried by its heading.

    One evidence search plus one ``role="writer"`` call, adapting STORM's
    ``WriteSection``. Local ``[n]`` citations index the retrieved evidence;
    out-of-range citations are stripped.

    Parameters
    ----------
    llm : LLM
        Completion backend.
    evidence_store : EvidenceStore
        Retrieval source, queried with ``section_heading``.
    brief : Brief
        The seed brief.
    outline : str
        The full outline, supplied for context.
    section_heading : str
        The heading of the section to write.
    top_k : int, optional
        Evidence retrieved for the section (default 5).

    Returns
    -------
    tuple of (str, list of Evidence)
        The cleaned section markdown (local ``[n]`` citations) and its evidence.
    """
    evidence = evidence_store.search(section_heading, limit=top_k)
    if not evidence:
        # FTS on the heading can miss even when the corpus has rows; ground on
        # the most recent evidence rather than refusing (QualityAudit2).
        evidence = evidence_store.recent(limit=top_k)
    block = (
        _numbered_evidence_block(evidence, MAX_SECTION_INFO_WORDS)
        if evidence
        else "No evidence was retrieved for this section."
    )
    raw = llm.complete(
        render_prompt(
            "deep_brief_section",
            company=brief.company,
            section=section_heading,
            outline=fence_data(outline, "OUTLINE"),
            evidence=fence_data(block, "EVIDENCE"),
            untrusted_rules=UNTRUSTED_RULES,
        ),
        role="writer",
    )
    section = drop_out_of_range_citations(_clean_section(raw), len(evidence))
    return section, list(evidence)


def generate_sections(
    llm: LLM,
    evidence_store: EvidenceStore,
    brief: Brief,
    outline: str,
    *,
    top_k: int = DEFAULT_SECTION_TOP_K,
) -> list[tuple[str, str, list[Evidence]]]:
    """Write every outline section sequentially.

    Parameters
    ----------
    llm : LLM
        Completion backend.
    evidence_store : EvidenceStore
        Retrieval source.
    brief : Brief
        The seed brief.
    outline : str
        The final outline whose sections are written.
    top_k : int, optional
        Evidence retrieved per section (default 5).

    Returns
    -------
    list of (str, str, list of Evidence)
        ``(heading, section_markdown, evidence)`` per written section.
    """
    results: list[tuple[str, str, list[Evidence]]] = []
    for heading in outline_sections(outline):
        section, evidence = write_section(llm, evidence_store, brief, outline, heading, top_k=top_k)
        results.append((heading, section, evidence))
    return results


# ---------------------------------------------------------------------------
# Stage 5: executive summary and optional dedupe.
# ---------------------------------------------------------------------------


def write_executive_summary(llm: LLM, brief: Brief, sections_markdown: str) -> str:
    """Write a 2-4 paragraph executive summary of the drafted sections.

    One ``role="writer"`` call, adapting STORM's ``WriteLeadSection``.

    Parameters
    ----------
    llm : LLM
        Completion backend.
    brief : Brief
        The seed brief.
    sections_markdown : str
        The assembled section bodies (with unified ``[n]`` citations).

    Returns
    -------
    str
        The executive summary markdown.
    """
    return llm.complete(
        render_prompt(
            "deep_brief_summary",
            company=brief.company,
            draft=fence_data(sections_markdown, "DRAFT"),
            untrusted_rules=UNTRUSTED_RULES,
        ),
        role="writer",
    ).strip()


def dedupe_pass(llm: LLM, draft_markdown: str) -> str:
    """Remove repeated information across the document (optional).

    One ``role="writer"`` call, adapting STORM's ``PolishPage``.

    Parameters
    ----------
    llm : LLM
        Completion backend.
    draft_markdown : str
        The assembled document to de-duplicate.

    Returns
    -------
    str
        The de-duplicated document markdown.
    """
    return llm.complete(
        render_prompt(
            "deep_brief_dedupe",
            draft=fence_data(draft_markdown, "DRAFT"),
            untrusted_rules=UNTRUSTED_RULES,
        ),
        role="writer",
    ).strip()


# ---------------------------------------------------------------------------
# Assembly and orchestration.
# ---------------------------------------------------------------------------


def assemble_deep_brief(
    company: str,
    executive_summary: str,
    sections: Sequence[tuple[str, str]],
    ledger: CitationLedger,
    *,
    evidence_gaps: Sequence[str] = (),
) -> str:
    """Assemble the final document in pure code, with unified citations.

    Concatenates the title, executive summary, and sections (whose ``[n]``
    citations are already unified and whose inner headings are demoted one
    level), applies the final first-appearance renumbering pass, appends the
    deterministic ``## Evidence Gaps`` section when unanswered questions are
    supplied, and appends the ``## Sources`` list. No LLM calls.

    Parameters
    ----------
    company : str
        Company name for the document title.
    executive_summary : str
        The executive summary (unified ``[n]`` citations).
    sections : Sequence of (str, str)
        ``(heading, section_markdown)`` pairs with unified citations.
    ledger : CitationLedger
        The populated ledger; mutated by the reorder pass.
    evidence_gaps : Sequence of str, optional
        Research questions retrieval could not answer, rendered as a trailing
        ``## Evidence Gaps`` section (default none).

    Returns
    -------
    str
        The complete deep-brief markdown.
    """
    parts = [
        f"# Deep Market Brief: {company}",
        "## Executive Summary",
        executive_summary.strip(),
    ]
    for heading, body in sections:
        parts.append(f"## {heading}")
        parts.append(_demote_headings(_strip_leading_heading(body, heading)))
    document = "\n\n".join(part for part in parts if part.strip())
    document = ledger.reorder_by_first_appearance(document)
    document = label_consumer_reported(
        document,
        resolve=ledger.evidence_for_index,
        tag_re=NUMBERED_TAG_RE,
        keys_of=numbered_tag_keys,
        brand=company,
    )
    tail = [document]
    if evidence_gaps:
        tail.append(_render_evidence_gaps(evidence_gaps))
    tail.append(ledger.render_sources_section(brand=company))
    return "\n\n".join(tail).strip()


def run_deep_brief(
    llm: LLM,
    evidence_store: EvidenceStore,
    seed_brief: Brief,
    *,
    n_perspectives: int = DEFAULT_MAX_PERSPECTIVES,
    max_turns: int = DEFAULT_MAX_TURNS,
    turn_top_k: int = DEFAULT_TURN_TOP_K,
    section_top_k: int = DEFAULT_SECTION_TOP_K,
    dedupe: bool = False,
) -> Brief:
    """Upgrade a seed brief into a deeply researched, multi-perspective brief.

    Runs the full STORM-lite pipeline sequentially and returns a NEW
    :class:`Brief` (fresh ``new_id("brf")``) that never overwrites the seed;
    ``meta["seed_id"]`` records the originating brief and ``meta["mode"]`` is
    set to ``"deep"``. The full audit trail (perspectives, per-turn
    conversations with evidence ids, both outlines, section evidence, the
    unified citation ledger, and unanswered ``evidence_gaps``) is recorded in
    ``meta``.

    Parameters
    ----------
    llm : LLM
        Completion backend.
    evidence_store : EvidenceStore
        Retrieval source for every conversation turn and section.
    seed_brief : Brief
        An existing shallow brief to deepen; its company is copied and its id
        is recorded as ``meta["seed_id"]``.
    n_perspectives : int, optional
        Specialized perspectives to discover, excluding the Generalist default
        (default 3).
    max_turns : int, optional
        Maximum conversation turns per perspective (default 3).
    turn_top_k : int, optional
        Evidence retrieved per conversation answer (default 5).
    section_top_k : int, optional
        Evidence retrieved per section (default 5).
    dedupe : bool, optional
        Run the optional whole-document dedupe pass (default False).

    Returns
    -------
    Brief
        The deepened brief with a fresh id and ``meta["seed_id"]`` set to the
        seed's id.

    Raises
    ------
    InsufficientEvidenceError
        If the evidence store holds fewer than :data:`MIN_DEEP_EVIDENCE` rows.
    """
    count = evidence_store.count()
    if count < MIN_DEEP_EVIDENCE:
        raise InsufficientEvidenceError(count)

    perspectives = discover_perspectives(llm, seed_brief, n=n_perspectives)
    conversations = run_perspective_conversations(
        llm, evidence_store, seed_brief, perspectives, max_turns=max_turns, top_k=turn_top_k
    )
    evidence_gaps = [
        turn.question
        for conversation in conversations
        for turn in conversation.turns
        if _is_refusal(turn.answer)
    ]
    outline_final, outline_draft = generate_outline(llm, seed_brief, conversations)
    sections_raw = generate_sections(
        llm, evidence_store, seed_brief, outline_final, top_k=section_top_k
    )

    ledger = CitationLedger()
    unified_sections: list[tuple[str, str]] = []
    section_meta: list[dict[str, object]] = []
    for heading, section_md, evidence in sections_raw:
        mapping = ledger.merge_local(evidence, parse_citation_indices(section_md))
        unified_sections.append((heading, ledger.rewrite(section_md, mapping)))
        section_meta.append({"heading": heading, "evidence_ids": [item.id for item in evidence]})

    summary_context = "\n\n".join(
        f"## {heading}\n\n{_strip_leading_heading(body, heading)}"
        for heading, body in unified_sections
    )
    executive_summary = write_executive_summary(llm, seed_brief, summary_context)

    markdown = assemble_deep_brief(
        seed_brief.company,
        executive_summary,
        unified_sections,
        ledger,
        evidence_gaps=evidence_gaps,
    )
    if dedupe:
        markdown = dedupe_pass(llm, markdown)

    meta = dict(seed_brief.meta)
    meta.update(
        {
            "mode": "deep",
            "seed_id": seed_brief.id,
            "evidence_gaps": evidence_gaps,
            "perspectives": [{"name": p.name, "focus": p.focus} for p in perspectives],
            "conversations": [
                {
                    "perspective": conversation.perspective.name,
                    "turns": [
                        {
                            "question": turn.question,
                            "answer": turn.answer,
                            "evidence_ids": turn.evidence_ids,
                        }
                        for turn in conversation.turns
                    ],
                }
                for conversation in conversations
            ],
            "outline_draft": outline_draft,
            "outline_final": outline_final,
            "sections": section_meta,
            "citations": [
                {
                    "index": citation.index,
                    "evidence_id": citation.evidence_id,
                    "title": citation.title,
                    "url": citation.url,
                }
                for citation in ledger.citations()
            ],
            "dedupe_applied": dedupe,
        }
    )
    return Brief(
        id=new_id("brf"),
        company=seed_brief.company,
        markdown=markdown.strip(),
        meta=meta,
    )
