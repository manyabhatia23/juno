"""Tests for the STORM-lite deep brief engine.

All tests use the scripted :class:`agora.llm.base.FakeLLM`, the in-memory
``conn`` fixture, and a seeded :class:`agora.store.evidence.EvidenceStore`; no
network and no real CLI are touched.
"""

from __future__ import annotations

import sqlite3

from agora.llm.base import FakeLLM
from agora.pipeline.deep_brief import (
    NO_EVIDENCE_REFUSAL,
    CitationLedger,
    Perspective,
    ask_question,
    discover_perspectives,
    ground_answer,
    outline_sections,
    parse_citation_indices,
    run_conversation,
    run_deep_brief,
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

    # Same id as the seed (upgraded in place).
    assert result.id == "brf_seed01"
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
        [_ev("ev_1", "the market is large and growing for the product", title="R")],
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
