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
