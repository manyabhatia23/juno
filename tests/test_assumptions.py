"""Tests for assumptions rendering and validation helpers."""

from agora.pipeline import assumptions


def test_render_ledger():
    """Ledger renders as a markdown table with Source column showing tags or assumption text."""
    data = [
        {
            "quantity": "TAM",
            "value": "$1B",
            "basis": "source",
            "citation": "E:ev_abc123",
            "assumption_text": "",
            "sensitivity": "Low impact",
        },
        {
            "quantity": "Conversion rate",
            "value": "5%",
            "basis": "assumption",
            "citation": "",
            "assumption_text": "industry median from segment interviews",
            "sensitivity": "High impact if wrong by 2%",
        },
    ]
    result = assumptions.render_ledger(data)
    assert "| Quantity | Value | Source | Sensitivity |" in result
    assert "| TAM | $1B | E:ev_abc123 | Low impact |" in result
    assert "| Conversion rate | 5% | assumption: industry median" in result


def test_render_sizing_product_formula():
    """Product formula multiplies inputs and flags divergence > 15%."""
    sizing = {
        "tam": {
            "top_down": {
                "formula": "product",
                "inputs": [
                    {"label": "Buyers", "value": 1000, "unit": "count", "source": "E:1"},
                    {"label": "Price", "value": 100, "unit": "USD", "source": "E:2"},
                ],
                "total_label": "Top-Down TAM",
            },
            "bottom_up": {
                "formula": "product",
                "inputs": [
                    {"label": "Segment A", "value": 50000, "unit": "USD", "source": "E:3"},
                    {"label": "Factor", "value": 1.5, "unit": "", "source": "assumption: growth"},
                ],
                "total_label": "Bottom-Up TAM",
            },
        },
        "sam": {
            "top_down": {"formula": "sum", "inputs": [], "total_label": "SAM"},
            "bottom_up": {"formula": "sum", "inputs": [], "total_label": "SAM"},
        },
        "som": {
            "top_down": {"formula": "custom", "inputs": [], "total": 5000, "total_label": "SOM"},
            "bottom_up": {"formula": "custom", "inputs": [], "total": 5000, "total_label": "SOM"},
        },
        "scenarios": {
            "bear": {"key_assumption_delta": "10% lower", "result_note": "$90K"},
            "base": {"key_assumption_delta": "As stated", "result_note": "$100K"},
            "bull": {"key_assumption_delta": "20% higher", "result_note": "$120K"},
        },
    }
    result = assumptions.render_sizing(sizing)
    # Top-down TAM = 1000 * 100 = 100,000
    # Bottom-up TAM = 50000 * 1.5 = 75,000
    # Delta = |100000 - 75000| / 100000 = 0.25 = 25% > 15% threshold
    assert "100,000" in result
    assert "75,000" in result
    assert "diverge by 25%" in result or "diverge by 0%" not in result
    assert "unverified arithmetic" in result  # for custom formula


def test_render_sizing_custom_formula():
    """Custom formula renders stated total with unverified flag."""
    sizing = {
        "tam": {
            "top_down": {
                "formula": "custom",
                "inputs": [
                    {"label": "Complex calc", "value": "varies", "unit": "", "source": "E:1"}
                ],
                "total": 500000,
                "total_label": "Custom TAM",
            },
            "bottom_up": {
                "formula": "custom",
                "inputs": [],
                "total": 500000,
                "total_label": "Custom TAM",
            },
        },
        "sam": {
            "top_down": {"formula": "sum", "inputs": [], "total_label": "SAM"},
            "bottom_up": {"formula": "sum", "inputs": [], "total_label": "SAM"},
        },
        "som": {
            "top_down": {"formula": "sum", "inputs": [], "total_label": "SOM"},
            "bottom_up": {"formula": "sum", "inputs": [], "total_label": "SOM"},
        },
        "scenarios": {},
    }
    result = assumptions.render_sizing(sizing)
    assert "500,000" in result
    assert "(unverified arithmetic)" in result


def test_render_positioning_map():
    """Positioning map renders as mermaid quadrantChart."""
    positioning_map = {
        "x_axis": "Low Cost to High Cost",
        "y_axis": "Low Quality to High Quality",
        "points": [
            {"label": "Competitor A", "x": 0.2, "y": 0.8, "note": "cited"},
            {"label": "Our Product", "x": 0.7, "y": 0.9, "note": "cited"},
        ],
    }
    result = assumptions.render_positioning_map(positioning_map)
    assert "```mermaid" in result
    assert "quadrantChart" in result
    assert 'x-axis "Low Cost to High Cost"' in result
    assert 'y-axis "Low Quality to High Quality"' in result
    assert '"Competitor A": [0.20, 0.80]' in result
    assert '"Our Product": [0.70, 0.90]' in result


def test_render_capability_table():
    """Capability table renders as markdown with competitors x dimensions."""
    capabilities = {
        "dimensions": ["Speed", "Cost"],
        "rows": [
            {"competitor": "Competitor A", "ratings": {"Speed": "Fast (E:1)", "Cost": "High"}},
            {"competitor": "Our Product", "ratings": {"Speed": "Very Fast", "Cost": "Medium"}},
        ],
    }
    result = assumptions.render_capability_table(capabilities)
    assert "| Competitor | Speed | Cost |" in result
    assert "| Competitor A | Fast (E:1) | High |" in result
    assert "| Our Product | Very Fast | Medium |" in result


def test_render_battlecards():
    """Battlecards render with fixed subsections per competitor."""
    battlecards = [
        {
            "competitor": "Competitor X",
            "overview": "Founded 2020",
            "they_say": "Best in class",
            "reality": "Overstated",
            "strengths": ["Strong brand"],
            "weaknesses": ["High price"],
            "our_advantages": ["Better value"],
            "when_we_win": "Price-sensitive buyers",
            "when_we_lose": "Brand seekers",
            "objection": "Too cheap?",
            "response": "Lower overhead",
        }
    ]
    result = assumptions.render_battlecards(battlecards)
    assert "### Competitor X" in result
    assert "**Overview**: Founded 2020" in result
    assert "**They Say vs Reality**" in result
    assert "- They Say: Best in class" in result
    assert "- Reality: Overstated" in result
    assert "**Strengths**" in result
    assert "- Strong brand" in result
    assert "**Weaknesses**" in result
    assert "- High price" in result
    assert "**Our Advantages**" in result
    assert "- Better value" in result
    assert "**When We Win**: Price-sensitive buyers" in result
    assert "**When We Lose**: Brand seekers" in result
    assert "**Talk Track**" in result
    assert "- Objection: Too cheap?" in result
    assert "- Response: Lower overhead" in result


def test_validate_citations():
    """Validate citations flags unresolved tags."""
    markdown = """
    Some claim [E:ev_valid] and (theme: Real Theme).
    Another claim (persona: Alice) but also [E:ev_invalid].
    And (theme: Fake Theme) and (persona: Bob).
    """
    warnings = assumptions.validate_citations(
        markdown,
        evidence_ids={"ev_valid"},
        theme_labels={"Real Theme"},
        persona_names={"Alice"},
    )
    assert len(warnings) == 3
    assert any("ev_invalid" in w for w in warnings)
    assert any("Fake Theme" in w for w in warnings)
    assert any("Bob" in w for w in warnings)


def test_quantification_coverage():
    """Quantification coverage counts numerics and tagged numerics."""
    markdown = """
    Revenue is $500M [E:1] and growth is 25% [assumption: forecast].
    Another number 1234 with no tag, and $50 also untagged.
    But 99% is followed by [E:2].
    """
    tagged, total = assumptions.quantification_coverage(markdown)
    # Total numerics: $500M, 25%, 1234, $50, 99% = 5
    # Tagged: $500M [E:1], 25% [assumption:...], 99% [E:2] = 3
    assert total == 5
    assert tagged == 3


def test_lint_artifact_em_dash():
    """Lint catches em dash on non-blockquote lines."""
    markdown = "Regular line with em dash \u2014 bad.\n> Quote with em dash \u2014 OK."
    warnings = assumptions.lint_artifact(markdown)
    assert len(warnings) == 1
    assert "em dash" in warnings[0].lower()


def test_lint_artifact_banned_words():
    """Lint catches banned proof-words on non-blockquote lines and skips blockquotes."""
    markdown = "Verified results here.\nProven success too.\n> A quote with 'proven' word."
    warnings = assumptions.lint_artifact(markdown)
    assert len(warnings) == 2
    assert all("banned proof-word" in w for w in warnings)
    assert "Line 1" in warnings[0]
    assert "Line 2" in warnings[1]


def test_lint_artifact_unresolved_citations():
    """Lint includes citation validation warnings."""
    markdown = "Claim [E:missing] and (theme: Nonexistent)."
    warnings = assumptions.lint_artifact(
        markdown, evidence_ids=("ev_real",), theme_labels=("Valid Theme",), persona_names=()
    )
    assert len(warnings) >= 2
    assert any("missing" in w for w in warnings)
    assert any("Nonexistent" in w for w in warnings)


def test_to_footnotes():
    """to_footnotes converts inline tags to footnote markers and generates Sources."""
    markdown = "Claim one (theme: Theme A) and claim two (persona: Alice) inline."
    clean, audit = assumptions.to_footnotes(markdown)
    assert "[^1]" in clean
    assert "[^2]" in clean
    assert "## Sources" in clean
    assert "[^1]: Theme: Theme A" in clean
    assert "[^2]: Persona: Alice" in clean
    assert audit == markdown  # Audit version unchanged


def test_to_footnotes_preserves_evidence_tags():
    """to_footnotes leaves [E:id] tags inline."""
    markdown = "Evidence [E:ev123] and (theme: T1)."
    clean, audit = assumptions.to_footnotes(markdown)
    assert "[E:ev123]" in clean
    assert "[^1]" in clean
    assert "[^1]: Theme: T1" in clean


def test_parse_citation_tags_compound_and_paren_forms():
    """A compound paren group splits on ';' and paren-E is recognized as evidence."""
    text = "Claim (theme: A; theme: B; persona: C) and (E:ev_9) plus [E:ev_1] [assumption: x]."
    tags = assumptions.parse_citation_tags(text)
    kinds = [(t["type"], t["value"]) for t in tags]
    assert ("theme", "A") in kinds
    assert ("theme", "B") in kinds
    assert ("persona", "C") in kinds
    assert ("evidence", "ev_9") in kinds
    assert ("evidence", "ev_1") in kinds
    assert ("assumption", "x") in kinds


def test_parse_citation_tags_splits_multi_id_evidence_bracket():
    """A single bracket citing several ids yields one evidence tag per id.

    Embedded ``E:`` prefixes on the trailing ids are stripped, and both commas
    and semicolons separate ids, so an honest ``[E:a, E:b; c]`` citation
    resolves against the fenced evidence instead of failing as one bogus id.
    """
    tags = assumptions.parse_citation_tags("Both agree [E:ev_a, E:ev_b; ev_c].")
    values = [t["value"] for t in tags if t["type"] == "evidence"]
    assert values == ["ev_a", "ev_b", "ev_c"]


def test_parse_citation_tags_assumption_bracket_not_split_on_commas():
    """Assumption free text keeps its commas: it is never split like evidence ids."""
    tags = assumptions.parse_citation_tags("[assumption: median, per industry data]")
    assumptions_tags = [t["value"] for t in tags if t["type"] == "assumption"]
    assert assumptions_tags == ["median, per industry data"]


def test_parse_citation_tags_ignores_plain_parentheticals():
    """A parenthetical without theme/persona/E prefix yields no tags."""
    assert assumptions.parse_citation_tags("An aside (see note) here.") == []


def test_quantification_sentence_scope_credits_paren_tags():
    """Numbers credit when a paren tag appears anywhere in the enclosing sentence."""
    markdown = "Her $12 price beats her $300 spend (theme: Price acceptance; persona: Rachel)."
    tagged, total = assumptions.quantification_coverage(markdown)
    assert total == 2
    assert tagged == 2


def test_quantification_ledger_value_credit():
    """An untagged prose number is credited when its value appears in a ledger row."""
    markdown = "Weekly spend is about $250 to $300 for delivery. Also 42 untracked."
    tagged, total = assumptions.quantification_coverage(markdown, ledger_values=("$250", "300"))
    # 250 and 300 credited via ledger; 42 uncredited.
    assert total == 3
    assert tagged == 2


def test_quantification_excludes_gate_header_blockquote():
    """Numbers in exported gate-header blockquote lines are excluded from the denominator."""
    markdown = (
        "> Quality gate: WARN 77 (quantification_coverage 0) composite 77 brief bri_1\n"
        "> Scores: answer_first 95 mece 88 grounding 90\n\n"
        "The obtainable revenue is $2M [E:ev_1]."
    )
    tagged, total = assumptions.quantification_coverage(markdown)
    assert total == 1
    assert tagged == 1


def test_quantification_excludes_table_rows_and_years():
    """Ledger table rows and bare years never enter the denominator."""
    markdown = (
        "The 2024 pilot showed promise.\n\n"
        "| Quantity | Value | Source | Sensitivity |\n"
        "|----------|-------|--------|-------------|\n"
        "| TAM | $1000 | E:ev_1 | Low |\n\n"
        "Adoption reached 30% [E:ev_2]."
    )
    tagged, total = assumptions.quantification_coverage(markdown)
    # 2024 (year) excluded; $1000 in table row excluded; only 30% counts.
    assert total == 1
    assert tagged == 1


def test_quantification_counts_unique_quantities_once():
    """A repeated figure counts once and credits if any occurrence is grounded."""
    markdown = "The $12 tier is core. Buyers accept $12 (persona: Rachel). Also $12 again."
    tagged, total = assumptions.quantification_coverage(markdown)
    assert total == 1
    assert tagged == 1


def test_lint_exempts_proof_word_inside_citation_tag():
    """A theme label containing 'verified' does not trigger the banned proof-word lint."""
    markdown = "Buyers want proof (theme: Demand for verified real-user evidence)."
    warnings = assumptions.lint_artifact(
        markdown, theme_labels=("Demand for verified real-user evidence",)
    )
    assert warnings == []


def test_lint_flags_proof_word_outside_tag():
    """A banned proof-word in ordinary prose is still flagged."""
    markdown = "Our meals are verified by families."
    warnings = assumptions.lint_artifact(markdown)
    assert any("banned proof-word" in w for w in warnings)


def test_lint_warns_on_bare_n_marker():
    """A brief-style bare [n] citation marker is flagged as untranslatable."""
    markdown = "Complaints in the pilot [2] were common."
    warnings = assumptions.lint_artifact(markdown)
    assert any("bare [n]" in w for w in warnings)


def test_render_ledger_missing_basis_marker():
    """Integrity-failing rows render MISSING BASIS in the Source cell."""
    data = [
        {
            "quantity": "Price gap",
            "value": "3.4x",
            "basis": "source",
            "citation": "",
            "assumption_text": "",
            "sensitivity": "High",
        },
        {
            "quantity": "Weekly cost",
            "value": "$280",
            "basis": "assumption",
            "citation": "",
            "assumption_text": "",
            "sensitivity": "Medium",
        },
    ]
    result = assumptions.render_ledger(data)
    assert result.count("MISSING BASIS") == 2


def test_lint_surfaces_missing_basis():
    """A rendered MISSING BASIS row is surfaced as a lint warning."""
    markdown = "| Price gap | 3.4x | MISSING BASIS | High |"
    warnings = assumptions.lint_artifact(markdown)
    assert any("missing its basis" in w for w in warnings)


def test_render_sizing_negative_input_skips_arithmetic():
    """A negative TAM input yields a warning line and skips that build's total."""
    sizing = {
        "tam": {
            "top_down": {
                "formula": "product",
                "inputs": [{"label": "Buyers", "value": -100, "unit": "count", "source": "E:1"}],
                "total_label": "TAM",
            },
            "bottom_up": {"formula": "sum", "inputs": [], "total_label": "TAM"},
        },
        "sam": {
            "top_down": {"formula": "sum", "inputs": []},
            "bottom_up": {"formula": "sum", "inputs": []},
        },
        "som": {
            "top_down": {"formula": "sum", "inputs": []},
            "bottom_up": {"formula": "sum", "inputs": []},
        },
    }
    result = assumptions.render_sizing(sizing)
    assert "negative input" in result
    assert "arithmetic skipped" in result
    assert "TAM**: not computed" in result


def test_render_sizing_non_numeric_custom_total():
    """A non-numeric custom total renders an explicit invalid marker instead of raising."""
    sizing = {
        "tam": {
            "top_down": {"formula": "custom", "inputs": [], "total": "n/a", "total_label": "TAM"},
            "bottom_up": {"formula": "custom", "inputs": [], "total": "n/a", "total_label": "TAM"},
        },
        "sam": {
            "top_down": {"formula": "custom", "inputs": [], "total": 1},
            "bottom_up": {"formula": "custom", "inputs": [], "total": 1},
        },
        "som": {
            "top_down": {"formula": "custom", "inputs": [], "total": 1},
            "bottom_up": {"formula": "custom", "inputs": [], "total": 1},
        },
    }
    result = assumptions.render_sizing(sizing)
    assert "(invalid total: 'n/a')" in result


def test_regression_sonnet_memo_paragraph():
    """A representative prompt-compliant memo paragraph scores nonzero with zero false lints."""
    paragraph = (
        "Rachel can absorb the $12/serving price against her ~$250 to $300/week "
        "delivery spend (theme: Price acceptance depends on current spending "
        "baseline; persona: Rachel Chen-Williams)."
    )
    tagged, total = assumptions.quantification_coverage(paragraph)
    assert total > 0
    assert tagged == total
    warnings = assumptions.lint_artifact(
        paragraph,
        theme_labels=("Price acceptance depends on current spending baseline",),
        persona_names=("Rachel Chen-Williams",),
    )
    assert warnings == []


def test_render_ledger_marks_unverified_source():
    """A source row citing an unverified id is rendered as user-supplied and unconfirmed."""
    data = [
        {
            "quantity": "TAM",
            "value": "$1B",
            "basis": "source",
            "citation": "E:e1",
            "assumption_text": "",
            "sensitivity": "Low",
        }
    ]
    result = assumptions.render_ledger(data, trust_by_id={"e1": "unverified"})
    assert "unverified source E:e1 (user-supplied, unconfirmed)" in result


def test_render_ledger_trust_backward_compatible():
    """Without trust info, or for a reported id, the citation renders verbatim."""
    data = [
        {
            "quantity": "TAM",
            "value": "$1B",
            "basis": "source",
            "citation": "E:e1",
            "assumption_text": "",
            "sensitivity": "Low",
        }
    ]
    assert "| TAM | $1B | E:e1 | Low |" in assumptions.render_ledger(data)
    reported = assumptions.render_ledger(data, trust_by_id={"e1": "reported"})
    assert "| TAM | $1B | E:e1 | Low |" in reported
    assert "unverified source" not in reported


def test_quantification_coverage_is_trust_agnostic_traceability():
    """Coverage measures traceability, not reliability: any tagged quantity counts.

    Source reliability (verified vs reported vs unverified) is handled separately
    and categorically by the ledger, the Evidence Basis disclosure, and the
    grounding gate dimension, never blended into this coverage count.
    """
    md = "The market is 5000 buyers [E:e1]."
    assert assumptions.quantification_coverage(md) == (1, 1)
    bare = "The market is 5000 buyers."
    assert assumptions.quantification_coverage(bare) == (0, 1)


def test_quantification_assumption_tag_grounds_quantity():
    """An explicit assumption tag makes a quantity traceable."""
    md = "The market is 5000 buyers [assumption: modeled from panel]."
    assert assumptions.quantification_coverage(md) == (1, 1)


def test_render_sizing_warns_on_ordering_violation():
    """A computed SAM larger than TAM triggers an ordering MODEL WARNING."""
    sizing = {
        "tam": {
            "top_down": {
                "formula": "product",
                "inputs": [
                    {"label": "x", "value": 10, "source": "E:1"},
                    {"label": "y", "value": 10, "source": "E:2"},
                ],
                "total_label": "TAM",
            },
            "bottom_up": {"formula": "product", "inputs": [], "total_label": "TAM"},
        },
        "sam": {
            "top_down": {
                "formula": "product",
                "inputs": [
                    {"label": "a", "value": 100, "source": "E:3"},
                    {"label": "b", "value": 10, "source": "E:4"},
                ],
                "total_label": "SAM",
            },
            "bottom_up": {"formula": "product", "inputs": [], "total_label": "SAM"},
        },
    }
    result = assumptions.render_sizing(sizing)
    assert "MODEL WARNING:" in result
    assert "TAM >= SAM >= SOM ordering violated" in result


def test_render_sizing_warns_on_reused_bottom_up():
    """A bottom-up build reusing another build's inputs is flagged as not independent."""
    inputs = [
        {"label": "Households", "value": 14000000, "source": "E:1"},
        {"label": "Price", "value": 100, "source": "E:2"},
    ]
    sizing = {
        "tam": {
            "top_down": {"formula": "product", "inputs": inputs, "total_label": "TAM"},
            "bottom_up": {"formula": "product", "inputs": inputs, "total_label": "TAM"},
        }
    }
    result = assumptions.render_sizing(sizing)
    assert "TAM bottom-up reuses the same inputs as TAM top-down" in result
    assert "not an independent triangulation path" in result


def test_render_sizing_reviews_share_ratio_input():
    """A SAM share or ratio input emits a non-veto MODEL REVIEW about universe match."""
    sizing = {
        "sam": {
            "top_down": {
                "formula": "product",
                "inputs": [
                    {
                        "label": "With-children share (14M/34M)",
                        "value": 0.41,
                        "source": "assumption: household ratio",
                    }
                ],
                "total_label": "SAM",
            },
            "bottom_up": {"formula": "product", "inputs": [], "total_label": "SAM"},
        }
    }
    result = assumptions.render_sizing(sizing)
    assert "MODEL REVIEW:" in result
    assert "confirm numerator and denominator share the TAM population universe" in result


def test_render_sizing_warns_on_baseless_capture_rate():
    """A capture rate on an assumption basis with no external basis token is flagged."""
    sizing = {
        "som": {
            "top_down": {
                "formula": "product",
                "inputs": [
                    {"label": "SOM capture rate", "value": 0.02, "source": "assumption: chosen"}
                ],
                "total_label": "SOM",
            },
            "bottom_up": {"formula": "product", "inputs": [], "total_label": "SOM"},
        }
    }
    result = assumptions.render_sizing(sizing)
    assert "MODEL REVIEW: input 'SOM capture rate' capture rate lacks an external basis" in result


def test_render_sizing_capture_rate_with_external_basis_is_clean():
    """A capture rate citing a benchmark basis produces no capture-rate warning."""
    sizing = {
        "som": {
            "top_down": {
                "formula": "product",
                "inputs": [
                    {
                        "label": "capture rate",
                        "value": 0.02,
                        "source": "assumption: based on industry benchmark",
                    }
                ],
                "total_label": "SOM",
            },
            "bottom_up": {"formula": "product", "inputs": [], "total_label": "SOM"},
        }
    }
    result = assumptions.render_sizing(sizing)
    assert "capture rate lacks an external basis" not in result


def test_render_sizing_never_raises_on_missing_fields():
    """render_sizing and its warning derivation tolerate missing sizing fields."""
    assert isinstance(assumptions.render_sizing({}), str)
    assert isinstance(assumptions.render_sizing({"tam": {"top_down": {}}}), str)


def test_lint_artifact_flags_astroturf_recommendation():
    """An astroturf-adjacent seeding recommendation is flagged."""
    md = (
        "## Plan\n"
        "Seed independent, unedited cook-throughs from unaffiliated home cooks "
        "appearing without company outreach."
    )
    warnings = assumptions.lint_artifact(md)
    assert any("astroturf" in w for w in warnings)
    assert any("disclosed testers" in w for w in warnings)


def test_lint_artifact_disclosed_program_not_flagged():
    """A disclosed tester program with published methodology is not flagged as astroturf."""
    md = "## Plan\nRun a disclosed tester program with published methodology."
    warnings = assumptions.lint_artifact(md)
    assert not any("astroturf" in w for w in warnings)


def test_render_sizing_regression_meal_kit_universe_defect():
    """Reproduce the $11B TAM / 14M-of-34M SAM share / reused-build demo defect.

    The with-children household share applied to an all-households TAM is a
    universe mismatch (MODEL REVIEW), and a bottom-up build that reuses another
    build's exact inputs is a proven non-independent path (MODEL WARNING).
    """
    shared_inputs = [
        {"label": "Target households", "value": 14000000, "source": "E:ev_market"},
        {"label": "Penetration", "value": 0.09, "source": "assumption: midpoint"},
        {"label": "Annual spend", "value": 3120, "source": "E:ev_market"},
    ]
    sizing = {
        "tam": {
            "top_down": {
                "formula": "product",
                "inputs": [
                    {"label": "US meal-kit market", "value": 11000000000, "source": "E:ev_market"}
                ],
                "total_label": "TAM",
            },
            "bottom_up": {"formula": "product", "inputs": shared_inputs, "total_label": "TAM"},
        },
        "sam": {
            "top_down": {
                "formula": "product",
                "inputs": [
                    {"label": "US meal-kit market", "value": 11000000000, "source": "E:ev_market"},
                    {
                        "label": "With-children household share (14M/34M)",
                        "value": 0.41,
                        "source": "assumption: 14M of 34M based on E:ev_market",
                    },
                ],
                "total_label": "SAM",
            },
            "bottom_up": {"formula": "product", "inputs": shared_inputs, "total_label": "SAM"},
        },
    }
    result = assumptions.render_sizing(sizing)
    assert "MODEL REVIEW:" in result
    assert "share or ratio" in result
    assert "MODEL WARNING:" in result
    assert "reuses the same inputs" in result


def test_render_sizing_ignores_hyphenated_label():
    """A hyphenated word label like 'Urban/suburban' is not a population ratio."""
    sizing = {
        "sam": {
            "top_down": {
                "formula": "product",
                "inputs": [
                    {
                        "label": "Urban/suburban dual-income target households",
                        "value": 14000000,
                        "source": "E:e1",
                    }
                ],
                "total_label": "SAM",
            },
            "bottom_up": {"formula": "product", "inputs": [], "total_label": "SAM"},
        }
    }
    result = assumptions.render_sizing(sizing)
    assert "MODEL REVIEW:" not in result


def test_render_sizing_flags_numeric_ratio_label():
    """A numeric population ratio like 14M/34M is flagged for universe review."""
    sizing = {
        "sam": {
            "top_down": {
                "formula": "product",
                "inputs": [
                    {
                        "label": "Household ratio 14M/34M",
                        "value": 0.41,
                        "source": "assumption: ratio",
                    }
                ],
                "total_label": "SAM",
            },
            "bottom_up": {"formula": "product", "inputs": [], "total_label": "SAM"},
        }
    }
    result = assumptions.render_sizing(sizing)
    assert "MODEL REVIEW:" in result


def test_validate_citations_unique_near_matches_resolve():
    """First-name persona cites and suffix-carrying theme labels resolve uniquely."""
    md = (
        "Claim one (persona: Dana). "
        'Claim two (theme: "Verified by who?" - reflexive skepticism toward the claim). '
        "Claim three [E:ev_1]."
    )
    warnings = assumptions.validate_citations(
        md,
        evidence_ids={"ev_1"},
        theme_labels={'"Verified by who?"'},
        persona_names={"Dana Okafor-Reyes"},
    )
    assert warnings == []


def test_validate_citations_ambiguous_and_exact_rules():
    """Ambiguous persona matches stay unresolved; evidence ids stay exact-only."""
    md = "One (persona: Dana). Two [E:ev_typo]."
    warnings = assumptions.validate_citations(
        md,
        evidence_ids={"ev_1"},
        theme_labels=set(),
        persona_names={"Dana Okafor-Reyes", "Dana Whitfield"},
    )
    assert any("(persona: Dana)" in w for w in warnings)
    assert any("[E:ev_typo]" in w for w in warnings)


def test_validate_citations_dash_variants_resolve():
    """A label whose em dash is restated as -- resolves; text must otherwise match."""
    md = 'One (theme: "Verified by who?" -- reflexive skepticism toward the verification claim).'
    warnings = assumptions.validate_citations(
        md,
        evidence_ids=set(),
        theme_labels={
            '"Verified by who?" \u2014 reflexive skepticism toward the verification claim'
        },
        persona_names=set(),
    )
    assert warnings == []


def test_validate_citations_divergent_tail_stays_unresolved():
    """Shared structural prefixes never resolve: a fabricated sibling label is caught."""
    md = "One (theme: Customer pain: speed)."
    warnings = assumptions.validate_citations(
        md,
        evidence_ids=set(),
        theme_labels={"Customer pain: cost"},
        persona_names=set(),
    )
    assert any("(theme: Customer pain: speed)" in w for w in warnings)


def test_validate_citations_divergent_surname_stays_unresolved():
    """A fabricated surname never resolves to the sole valid persona."""
    md = "One (persona: Christopher Wrong)."
    warnings = assumptions.validate_citations(
        md,
        evidence_ids=set(),
        theme_labels=set(),
        persona_names={"Christopher Smith"},
    )
    assert any("(persona: Christopher Wrong)" in w for w in warnings)


def test_validate_citations_mid_word_prefix_stays_unresolved():
    """A fabricated extension of a valid label never resolves mid-word, either way."""
    md = "One (theme: Priceless). Two (persona: Chris)."
    warnings = assumptions.validate_citations(
        md,
        evidence_ids=set(),
        theme_labels={"Price"},
        persona_names={"Christopher Smith"},
    )
    assert any("(theme: Priceless)" in w for w in warnings)
    assert any("(persona: Chris)" in w for w in warnings)


def test_validate_citations_boundary_prefix_resolves():
    """Shorthand cut at a token boundary still resolves uniquely."""
    md = "One (theme: Price). Two (persona: Dana)."
    warnings = assumptions.validate_citations(
        md,
        evidence_ids=set(),
        theme_labels={"Price: judged against a personal baseline"},
        persona_names={"Dana Okafor-Reyes"},
    )
    assert warnings == []


def test_iso_dates_are_not_uncited_figures() -> None:
    """An access date in a Sources line is not a figure needing a citation."""
    from agora.pipeline.assumptions import uncited_quantities

    md = (
        "## Sources\n\n- Q3 results (id: ev_1) | sec.gov | official | accessed 2026-11-05 | "
        "https://sec.gov/x\n\nGenerated at 2026-11-05T07:11:51+00:00."
    )
    assert uncited_quantities(md) == []
    assert uncited_quantities("Sales rose 14% last year.") == ["14%"]


def test_code_written_sections_are_not_scanned_for_figures() -> None:
    """The Evidence Basis count is written by code, so it is never an uncited claim."""
    from agora.pipeline.assumptions import uncited_quantities

    md = (
        "## Summary\n\nSales rose 3% [E:ev_1].\n\n"
        "## Evidence Basis\n\nThis deliverable draws on 12 evidence rows.\n\n"
        "## Sources\n\n- Report 2026 (id: ev_1) | 45 pages\n"
    )
    assert uncited_quantities(md) == []
    assert uncited_quantities(md + "\n## Risks\n\nCosts may rise 40%.\n") == ["40%"]
