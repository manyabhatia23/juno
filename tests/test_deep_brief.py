"""Tests for the STORM-lite deep brief engine.

All tests use the scripted :class:`agora.llm.base.FakeLLM`, the in-memory
``conn`` fixture, and a seeded :class:`agora.store.evidence.EvidenceStore`; no
network and no real CLI are touched.
"""

from __future__ import annotations

import sqlite3

import pytest

from agora.llm.base import FakeLLM
from agora.pipeline.deep_brief import (
    MIN_DEEP_EVIDENCE,
    NO_EVIDENCE_REFUSAL,
    CitationLedger,
    Conversation,
    ConversationTurn,
    InsufficientEvidenceError,
    Perspective,
    _clean_section,
    _demote_headings,
    _flatten_conversations,
    _is_refusal,
    ask_question,
    assemble_deep_brief,
    discover_perspectives,
    ground_answer,
    limit_word_count_preserve_newline,
    outline_sections,
    parse_citation_indices,
    run_conversation,
    run_deep_brief,
    update_citation_index,
    write_section,
)
from agora.store.evidence import EvidenceStore
from agora.types import Brief, Evidence


def _seed_brief(company: str = "Acme Analytics") -> Brief:
    return Brief(
        id="brf_seed01",
        company=company,
        markdown="# Market Brief\n## Company\nAcme sells analytics.",
        meta={"evidence_ids": ["ev_seed"]},
    )


def _store_with(conn: sqlite3.Connection, items: list[Evidence]) -> EvidenceStore:
    store = EvidenceStore(conn)
    store.add(items)
    return store


def _ev(evidence_id: str, text: str, title: str | None = None) -> Evidence:
    return Evidence(id=evidence_id, source_type="test", text=text, title=title)


# ---------------------------------------------------------------------------
# Stage 1: perspective discovery.
# ---------------------------------------------------------------------------


def test_discover_perspectives_parses_list_and_prepends_default() -> None:
    llm = FakeLLM(
        [
            '[{"name": "Pricing strategist", "focus": "buyer price response"},'
            ' {"name": "Ops buyer", "focus": "operational fit"}]'
        ]
    )
    perspectives = discover_perspectives(llm, _seed_brief(), n=2)

    assert len(perspectives) == 3
    assert perspectives[0].name == "Generalist market analyst"
    assert perspectives[0].focus == "broadly covering the company, market, and customers"
    assert [p.name for p in perspectives[1:]] == ["Pricing strategist", "Ops buyer"]
    assert llm.calls[0]["role"] == "analyst"


def test_discover_perspectives_accepts_dict_and_slices_to_n() -> None:
    llm = FakeLLM(
        [
            '{"perspectives": [{"name": "A", "focus": "a"}, {"name": "B", "focus": "b"},'
            ' {"name": "C", "focus": "c"}]}'
        ]
    )
    perspectives = discover_perspectives(llm, _seed_brief(), n=1)

    # Default plus exactly one discovered (sliced to n=1).
    assert [p.name for p in perspectives] == ["Generalist market analyst", "A"]


# ---------------------------------------------------------------------------
# Stage 2: conversation loop.
# ---------------------------------------------------------------------------


def test_ask_question_returns_none_on_sentinel_and_empty() -> None:
    brief = _seed_brief()
    persp = Perspective("Pricing", "prices")

    assert ask_question(FakeLLM(["THANK_YOU_DONE"]), brief, persp, []) is None
    assert ask_question(FakeLLM(["   "]), brief, persp, []) is None
    assert ask_question(FakeLLM(["What is the churn rate?"]), brief, persp, []) == (
        "What is the churn rate?"
    )


def test_run_conversation_stops_on_sentinel_without_answer_call(
    conn: sqlite3.Connection,
) -> None:
    store = _store_with(conn, [_ev("ev_1", "market pricing data")])
    llm = FakeLLM(["THANK_YOU_DONE"])

    conversation = run_conversation(
        llm, store, _seed_brief(), Perspective("Pricing", "prices"), max_turns=3, top_k=5
    )

    assert conversation.turns == []
    # Only the single question call was consumed; no answer call.
    assert len(llm.calls) == 1


def test_ground_answer_empty_retrieval_refuses_without_llm_call(
    conn: sqlite3.Connection,
) -> None:
    store = _store_with(conn, [_ev("ev_1", "totally unrelated content")])
    llm = FakeLLM()  # No responses queued: any LLM call would raise.

    answer, evidence = ground_answer(llm, store, "quantum teleportation latency")

    assert answer == NO_EVIDENCE_REFUSAL
    assert evidence == []
    assert llm.calls == []


def test_ground_answer_hallucination_guard_drops_out_of_range_from_text(
    conn: sqlite3.Connection,
) -> None:
    store = _store_with(
        conn,
        [
            _ev("ev_1", "widget pricing is competitive"),
            _ev("ev_2", "widget pricing varies by region"),
        ],
    )
    llm = FakeLLM(["First point [1]. Second point [2]. Invented third point [3]."])

    answer, evidence = ground_answer(llm, store, "widget pricing", top_k=5)

    assert len(evidence) == 2
    assert "[1]" in answer
    assert "[2]" in answer
    assert "[3]" not in answer


# ---------------------------------------------------------------------------
# Stage 4: section writing + citation guard into the ledger.
# ---------------------------------------------------------------------------


def test_write_section_guard_drops_out_of_range_from_text_and_ledger(
    conn: sqlite3.Connection,
) -> None:
    store = _store_with(
        conn,
        [
            _ev("ev_1", "the market grew fast", title="Report A"),
            _ev("ev_2", "the market is crowded", title="Report B"),
        ],
    )
    llm = FakeLLM(["# Market\n\nClaim one [1]. Claim two [2]. Phantom [3]."])

    section, evidence = write_section(llm, store, _seed_brief(), "# Market", "Market", top_k=5)

    assert "[3]" not in section
    assert parse_citation_indices(section) == [1, 2]

    ledger = CitationLedger()
    ledger.merge_local(evidence, parse_citation_indices(section))
    citation_ids = {c.evidence_id for c in ledger.citations()}
    # Only the two real evidence items enter the ledger; no phantom source.
    assert citation_ids == {"ev_1", "ev_2"}
    assert len(ledger.citations()) == 2


# ---------------------------------------------------------------------------
# Citation ledger: dedupe + first-appearance renumbering + pruning.
# ---------------------------------------------------------------------------


def test_ledger_dedupes_across_sections_and_renumbers_by_first_appearance() -> None:
    ev_a = _ev("ev_a", "alpha", title="Alpha")
    ev_b = _ev("ev_b", "beta", title="Beta")
    ev_c = _ev("ev_c", "gamma", title="Gamma")
    ledger = CitationLedger()

    sec1 = "Alpha claim [1]. Beta claim [2]."
    map1 = ledger.merge_local([ev_a, ev_b], parse_citation_indices(sec1))
    sec1u = ledger.rewrite(sec1, map1)

    # Section 2 re-cites ev_a (dedupe) plus a new ev_c.
    sec2 = "Alpha again [1]. Gamma claim [2]."
    map2 = ledger.merge_local([ev_a, ev_c], parse_citation_indices(sec2))
    sec2u = ledger.rewrite(sec2, map2)

    assert map1 == {1: 1, 2: 2}
    assert map2 == {1: 1, 2: 3}  # ev_a reused as 1, ev_c allocated 3
    assert sec1u == "Alpha claim [1]. Beta claim [2]."
    assert sec2u == "Alpha again [1]. Gamma claim [3]."

    # Assemble with section 2 before section 1 so first appearance reorders.
    document = f"{sec2u}\n\n{sec1u}"
    reordered = ledger.reorder_by_first_appearance(document)

    # Appearance order 1, 3, 1, 2 -> {1:1, 3:2, 2:3}; the 2<->3 swap needs the
    # placeholder bounce to stay correct.
    assert reordered == "Alpha again [1]. Gamma claim [2].\n\nAlpha claim [1]. Beta claim [3]."
    assert [(c.index, c.evidence_id) for c in ledger.citations()] == [
        (1, "ev_a"),
        (2, "ev_c"),
        (3, "ev_b"),
    ]


def test_ledger_reorder_prunes_uncited_entries() -> None:
    ev_a = _ev("ev_a", "alpha")
    ev_b = _ev("ev_b", "beta")
    ev_c = _ev("ev_c", "gamma")
    ledger = CitationLedger()
    ledger.merge_local([ev_a, ev_b, ev_c], [1, 2, 3])

    reordered = ledger.reorder_by_first_appearance("Only alpha survives [1].")

    assert reordered == "Only alpha survives [1]."
    assert [c.evidence_id for c in ledger.citations()] == ["ev_a"]


# ---------------------------------------------------------------------------
# Stage 3: outline section parsing.
# ---------------------------------------------------------------------------


def test_outline_sections_skip_logic() -> None:
    outline = (
        "# Introduction\n"
        "# Market Overview\n"
        "## Segment detail\n"
        "# Competitive Landscape\n"
        "# Conclusion and Next Steps\n"
        "# Summary\n"
    )
    assert outline_sections(outline) == ["Market Overview", "Competitive Landscape"]


# ---------------------------------------------------------------------------
# End-to-end orchestration.
# ---------------------------------------------------------------------------


def test_run_deep_brief_end_to_end(conn: sqlite3.Connection) -> None:
    store = _store_with(
        conn,
        [
            _ev(
                "ev_market",
                "The overall market size for the product is large and growing. "
                "Customers value pricing and product quality.",
                title="Market report",
            ),
            _ev(
                "ev_pricing",
                "Customers respond to pricing changes and are price sensitive across the market.",
                title="Pricing survey",
            ),
            _ev(
                "ev_quality",
                "Product quality and reliability drive customer retention in this market.",
                title="Quality study",
            ),
            _ev(
                "ev_growth",
                "Market growth is steady as more customers adopt the product each year.",
                title="Growth outlook",
            ),
            _ev(
                "ev_segment",
                "Customer segments differ in how they value pricing and product features.",
                title="Segment analysis",
            ),
        ],
    )
    # K = n_perspectives + 1 = 2, N = max_turns = 1, S = 2 sections.
    n_perspectives, max_turns, sections = 1, 1, 2
    llm = FakeLLM(
        [
            # 1. perspective discovery
            '[{"name": "Pricing strategist", "focus": "how buyers respond to price"}]',
            # 2-3. Generalist conversation (ask + answer)
            "What is the overall market size for the product?",
            "The market is large and growing [1].",
            # 4-5. Pricing strategist conversation (ask + answer)
            "How do customers respond to pricing changes?",
            "Customers are highly price sensitive [1].",
            # 6-7. outline draft + refine
            "# Market Overview\n# Pricing Dynamics",
            "# Market Overview\n# Pricing Dynamics",
            # 8-9. sections
            "# Market Overview\n\nThe market is large and growing [1].",
            "# Pricing Dynamics\n\nCustomers are price sensitive [1].",
            # 10. executive summary
            "Acme competes in a large, price-sensitive market [1].",
        ]
    )

    result = run_deep_brief(
        llm,
        store,
        _seed_brief(),
        n_perspectives=n_perspectives,
        max_turns=max_turns,
        turn_top_k=5,
        section_top_k=5,
    )

    # A new brief id; the seed is never overwritten (its id is recorded in meta).
    assert result.id != "brf_seed01"
    assert result.id.startswith("brf_")
    assert result.meta["seed_id"] == "brf_seed01"
    assert result.company == "Acme Analytics"

    # Call budget: 4 + C + S, with C = 2 * K * N fully consumed.
    expected_calls = 4 + 2 * (n_perspectives + 1) * max_turns + sections
    assert expected_calls == 10
    assert len(llm.calls) == expected_calls

    # Audit trail in meta.
    meta = result.meta
    assert meta["mode"] == "deep"
    assert meta["dedupe_applied"] is False
    assert [p["name"] for p in meta["perspectives"]] == [
        "Generalist market analyst",
        "Pricing strategist",
    ]
    assert len(meta["conversations"]) == 2
    for conversation in meta["conversations"]:
        assert len(conversation["turns"]) == 1
        turn = conversation["turns"][0]
        assert turn["question"]
        assert turn["evidence_ids"]  # grounded, non-empty
    assert meta["outline_draft"]
    assert meta["outline_final"]
    assert [s["heading"] for s in meta["sections"]] == ["Market Overview", "Pricing Dynamics"]
    assert meta["citations"], "at least one unified citation recorded"

    # Assembled document.
    assert result.markdown.startswith("# Deep Market Brief: Acme Analytics")
    assert "## Executive Summary" in result.markdown
    assert "## Sources" in result.markdown
    # Preserved seed meta.
    assert meta["evidence_ids"] == ["ev_seed"]


def test_run_deep_brief_dedupe_adds_one_call(conn: sqlite3.Connection) -> None:
    store = _store_with(
        conn,
        [
            _ev("ev_1", "the market is large and growing for the product", title="R"),
            _ev("ev_2", "the market rewards product quality and reliability", title="R2"),
            _ev("ev_3", "customers in the market value fair pricing", title="R3"),
            _ev("ev_4", "the product market grows year over year", title="R4"),
            _ev("ev_5", "market demand for the product is broad", title="R5"),
        ],
    )
    llm = FakeLLM(
        [
            "[]",  # no specialized perspectives; only the Generalist runs
            "What is the market size?",
            "The market is large [1].",
            "# Market Overview",
            "# Market Overview",
            "# Market Overview\n\nThe market is large [1].",
            "Acme is in a large market [1].",
            "# Deep Market Brief: Acme Analytics\n\ndeduped body [1]\n\n## Sources\n[1] R",
        ]
    )

    result = run_deep_brief(
        llm,
        store,
        _seed_brief(),
        n_perspectives=0,
        max_turns=1,
        dedupe=True,
    )

    # 4 fixed + C(2, one perspective one turn) + S(1) + 1 dedupe = 8.
    assert len(llm.calls) == 8
    assert result.meta["dedupe_applied"] is True
    assert "deduped body" in result.markdown


# ---------------------------------------------------------------------------
# Text helpers: word cap, placeholder-safe reindexing, list-safe cleaning.
# ---------------------------------------------------------------------------


def test_limit_word_count_preserves_line_breaks_and_stops_at_word_boundary() -> None:
    # Cap of 3 keeps the first three words and the newline between the lines.
    assert limit_word_count_preserve_newline("alpha beta\ngamma delta", 3) == "alpha beta\ngamma"


def test_update_citation_index_leaves_literal_placeholder_text_uncorrupted() -> None:
    # CodexAudit4 repro: a literal __PLACEHOLDER_1__ must survive the remap.
    text = "Literal __PLACEHOLDER_1__ plus [1]."
    assert update_citation_index(text, {1: 2}) == "Literal __PLACEHOLDER_1__ plus [2]."


def test_update_citation_index_swap_is_atomic() -> None:
    assert update_citation_index("[2] and [5]", {2: 5, 5: 2}) == "[5] and [2]"


def test_clean_section_preserves_list_items() -> None:
    # QualityAudit2 repro: list items lack terminal punctuation and must not be
    # amputated at the item marker's own period ("1. Pilot..." -> "1.").
    raw = (
        "1. Pilot participant interviews about perceived benefits\n"
        "2. Survey on packaging preferences\n"
        "- Bullet without a period\n"
        "* Another bullet item"
    )
    cleaned = _clean_section(raw)
    assert "1. Pilot participant interviews about perceived benefits" in cleaned
    assert "2. Survey on packaging preferences" in cleaned
    assert "- Bullet without a period" in cleaned
    assert "* Another bullet item" in cleaned
    assert "1.\n" not in cleaned and not cleaned.endswith("1.")


def test_clean_section_still_trims_incomplete_prose() -> None:
    cleaned = _clean_section("A complete sentence [1]. Then a dangling fragment without")
    assert cleaned == "A complete sentence [1]."


# ---------------------------------------------------------------------------
# Heading demotion and assembly-level collision avoidance.
# ---------------------------------------------------------------------------


def test_demote_headings_shifts_every_heading_one_level() -> None:
    body = "## Subsection\n\nbody text\n### Deeper"
    assert _demote_headings(body) == "### Subsection\n\nbody text\n#### Deeper"


def test_assemble_demotes_section_subheadings_below_document_headings() -> None:
    ledger = CitationLedger()
    sections = [("Customer Problem", "# Customer Problem\n\n## Target Profile\n\nDetail.")]
    doc = assemble_deep_brief("Acme", "Summary.", sections, ledger)
    lines = doc.splitlines()
    assert "## Customer Problem" in lines
    # The model's own subsection is demoted so it no longer collides at "##".
    assert "### Target Profile" in lines
    assert "## Target Profile" not in lines


def test_assemble_appends_evidence_gaps_section() -> None:
    ledger = CitationLedger()
    doc = assemble_deep_brief(
        "Acme",
        "Summary.",
        [("Overview", "# Overview\n\nBody.")],
        ledger,
        evidence_gaps=["What is the CAC?", "What is the CAC?", "What are unit margins?"],
    )
    assert "## Evidence Gaps" in doc
    assert "- What is the CAC?" in doc
    assert "- What are unit margins?" in doc
    # Duplicate questions are collapsed to a single bullet.
    assert doc.count("- What is the CAC?") == 1


# ---------------------------------------------------------------------------
# Citation safety: invented indices are dropped, not renumbered.
# ---------------------------------------------------------------------------


def test_reorder_drops_invented_index_without_renumbering_it() -> None:
    ev_a = _ev("ev_a", "alpha", title="Alpha")
    ledger = CitationLedger()
    ledger.merge_local([ev_a], [1])  # ev_a -> unified index 1

    # [99] is invented (no ledger entry) and appears first; it must be dropped,
    # never renumbered into a valid-looking [1] (CodexAudit4 HIGH).
    reordered = ledger.reorder_by_first_appearance("Invented [99]. Real [1].")

    assert "[99]" not in reordered
    assert "[2]" not in reordered
    assert reordered.count("[1]") == 1
    assert [c.evidence_id for c in ledger.citations()] == ["ev_a"]


# ---------------------------------------------------------------------------
# Grounding honesty: refusal detection, exclusion, and fallbacks.
# ---------------------------------------------------------------------------


def test_is_refusal_detects_no_evidence_and_non_answers() -> None:
    assert _is_refusal(NO_EVIDENCE_REFUSAL)
    assert _is_refusal("")
    assert _is_refusal("The provided evidence does not address CAC.")
    assert not _is_refusal("The market is large and growing [1].")


def test_flatten_conversations_excludes_refused_turns() -> None:
    grounded = ConversationTurn(question="What is the market size?", answer="It is large [1].")
    refused = ConversationTurn(question="What is the CAC?", answer=NO_EVIDENCE_REFUSAL)
    convo = Conversation(perspective=Perspective("Generalist", "broad"), turns=[grounded, refused])
    flat = _flatten_conversations([convo])
    assert "What is the market size?" in flat
    assert "What is the CAC?" not in flat
    assert NO_EVIDENCE_REFUSAL not in flat


def test_write_section_falls_back_to_recent_when_search_empty(
    conn: sqlite3.Connection,
) -> None:
    store = _store_with(conn, [_ev("ev_1", "market pricing content", title="R")])
    llm = FakeLLM(["# Zzqqxx\n\nGrounded on recent evidence [1]."])
    section, evidence = write_section(llm, store, _seed_brief(), "# Zzqqxx", "Zzqqxx Topic")
    assert evidence  # recent() fallback supplied evidence when FTS missed
    assert evidence[0].id == "ev_1"
    prompt = llm.calls[0]["prompt"]
    assert "No evidence was retrieved" not in prompt
    assert section


# ---------------------------------------------------------------------------
# Deep-mode precondition: minimum evidence threshold (boundary at 4 vs 5).
# ---------------------------------------------------------------------------


def test_run_deep_brief_raises_below_threshold(conn: sqlite3.Connection) -> None:
    store = _store_with(conn, [_ev(f"ev_{i}", f"market datum {i}") for i in range(4)])
    llm = FakeLLM([])  # guard must fire before any LLM call
    with pytest.raises(InsufficientEvidenceError) as exc_info:
        run_deep_brief(llm, store, _seed_brief(), n_perspectives=0, max_turns=1)
    assert exc_info.value.count == 4
    message = str(exc_info.value)
    assert str(MIN_DEEP_EVIDENCE) in message
    assert "shallow" in message
    assert llm.calls == []


def test_run_deep_brief_runs_at_threshold(conn: sqlite3.Connection) -> None:
    store = _store_with(
        conn, [_ev(f"ev_{i}", f"market growth and product pricing angle {i}") for i in range(5)]
    )
    llm = FakeLLM(
        [
            "[]",
            "What is the market size?",
            "The market is large [1].",
            "# Market Overview",
            "# Market Overview",
            "# Market Overview\n\nThe market is large [1].",
            "Acme is in a large market [1].",
        ]
    )
    result = run_deep_brief(llm, store, _seed_brief(), n_perspectives=0, max_turns=1)
    assert result.meta["mode"] == "deep"
    assert result.id.startswith("brf_")
    assert result.meta["seed_id"] == "brf_seed01"


def test_run_deep_brief_refusal_becomes_evidence_gap(conn: sqlite3.Connection) -> None:
    store = _store_with(
        conn,
        [_ev(f"ev_{i}", f"market growth and product pricing dynamics {i}") for i in range(5)],
    )
    gap_question = "Zqxwv pllkjh mnbvcx qwertz?"
    llm = FakeLLM(
        [
            "[]",  # no specialized perspectives; only the Generalist runs
            gap_question,  # Generalist asks an unanswerable question
            # ground_answer retrieves nothing -> refusal, NO answer LLM call
            "# Market Overview",  # outline draft
            "# Market Overview",  # outline refine
            "# Market Overview\n\nThe market is large [1].",  # section
            "Acme is in a large market [1].",  # executive summary
        ]
    )
    result = run_deep_brief(llm, store, _seed_brief(), n_perspectives=0, max_turns=1)

    # The refusal guard skips the answer LLM call: 6 calls, not 7.
    assert len(llm.calls) == 6
    assert result.meta["evidence_gaps"] == [gap_question]
    assert "## Evidence Gaps" in result.markdown
    assert gap_question in result.markdown
    assert NO_EVIDENCE_REFUSAL not in result.markdown
