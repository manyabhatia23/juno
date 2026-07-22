"""Tests for thematic analysis, report assembly, insight stores, and validation."""

from __future__ import annotations

import json

import pytest

from agora.llm.base import FakeLLM
from agora.pipeline.analysis import code_transcripts, saturation_curve
from agora.pipeline.report import LIMITATIONS_MD, write_report
from agora.store.insights import ReportStore, ThemeStore
from agora.types import Persona, Report, Study, Theme, Transcript


def _persona(persona_id: str, name: str, segment_id: str | None = None) -> Persona:
    """Build a minimal persona with a TinyTroupe-shaped profile."""
    return Persona(
        id=persona_id,
        name=name,
        profile={
            "name": name,
            "age": 34,
            "occupation": {"title": "Designer", "description": "Designs things."},
        },
        segment_id=segment_id,
    )


def _study() -> Study:
    """Build a study focused on pricing sensitivity."""
    return Study(
        id="stu_1",
        kind="interview",
        goal="Understand pricing sensitivity",
        guide=["What do you think about pricing?", "Would you pay more?"],
        persona_ids=["p1", "p2"],
    )


def _transcripts() -> list[Transcript]:
    """Build two transcripts with known verbatim turns."""
    t1 = Transcript(
        id="t1",
        study_id="stu_1",
        persona_id="p1",
        turns=[
            {"role": "moderator", "text": "What do you think about pricing?"},
            {"role": "persona", "text": "The price is too high for me."},
        ],
    )
    t2 = Transcript(
        id="t2",
        study_id="stu_1",
        persona_id="p2",
        turns=[
            {"role": "moderator", "text": "How about pricing?"},
            {"role": "persona", "text": "I would pay more for better support."},
        ],
    )
    return [t1, t2]


def _coding_llm() -> FakeLLM:
    """FakeLLM scripted for a 3-run coding pass plus one merge call.

    Run 0 emits a real quote alongside a fabricated one and a fabricated-only
    theme. Run 1 emits a real quote. Run 2 emits nothing. The merge response
    itself carries a fabricated quote and a fabricated-only theme to exercise the
    post-merge guard.
    """
    run0 = [
        {
            "label": "Price sensitivity",
            "description": "Cost matters.",
            "quotes": [
                {"transcript_id": "t1", "turn_idx": 1, "text": "price is too high"},
                {
                    "transcript_id": "t1",
                    "turn_idx": 1,
                    "text": "I absolutely hate the color scheme",
                },
            ],
        },
        {
            "label": "Fabricated theme",
            "description": "Not grounded.",
            "quotes": [{"transcript_id": "t2", "turn_idx": 1, "text": "this quote was never said"}],
        },
    ]
    run1 = [
        {
            "label": "Cost concern",
            "description": "Worried about cost.",
            "quotes": [{"transcript_id": "t1", "turn_idx": 1, "text": "too high for me"}],
        }
    ]
    run2: list = []
    merge = [
        {
            "label": "Price sensitivity",
            "description": "Respondents find the price high.",
            "source": [
                {"run": 0, "label": "Price sensitivity"},
                {"run": 1, "label": "Cost concern"},
            ],
            "quotes": [
                {"transcript_id": "t1", "turn_idx": 1, "text": "price is too high"},
                {
                    "transcript_id": "t2",
                    "turn_idx": 1,
                    "text": "pay more for better support",
                },
                {"transcript_id": "t1", "turn_idx": 1, "text": "too high for me"},
                {
                    "transcript_id": "t1",
                    "turn_idx": 1,
                    "text": "a fabricated post merge quote",
                },
            ],
        },
        {
            "label": "Ghost theme",
            "description": "Entirely fabricated.",
            "source": [{"run": 0, "label": "Price sensitivity"}],
            "quotes": [{"transcript_id": "t2", "turn_idx": 1, "text": "another fabrication"}],
        },
    ]
    return FakeLLM([json.dumps(run0), json.dumps(run1), json.dumps(run2), json.dumps(merge)])


def _writer_json(**overrides: object) -> str:
    """Return a scripted report_writer response carrying the six pyramid keys."""
    base: dict[str, object] = {
        "title": "Findings led headline",
        "governing_thought": "Conditional go: price clears only with proof.",
        "executive_summary": "",
        "pillars": [],
        "theme_narratives": {},
        "recommendations": [],
    }
    base.update(overrides)
    return json.dumps(base)


def test_verbatim_guard_drops_fabricated_quotes_and_themes(monkeypatch) -> None:
    """Fabricated quotes are dropped pre and post merge; empty themes vanish."""
    monkeypatch.setenv("AGORA_MAX_WORKERS", "1")
    llm = _coding_llm()
    themes = code_transcripts(
        llm, _study(), _transcripts(), [_persona("p1", "Alice"), _persona("p2", "Bob")]
    )

    # Post-merge guard: only the grounded theme survives.
    assert len(themes) == 1
    theme = themes[0]
    assert theme.label == "Price sensitivity"

    quote_texts = {quote["text"] for quote in theme.quotes}
    assert quote_texts == {"price is too high", "too high for me", "pay more for better support"}
    assert "a fabricated post merge quote" not in quote_texts
    assert all(t.label != "Ghost theme" for t in themes)

    # Pre-merge guard: fabricated run-level quotes never reached the merge prompt.
    merge_prompt = llm.calls[3]["prompt"]
    assert "I absolutely hate the color scheme" not in merge_prompt
    assert "this quote was never said" not in merge_prompt
    assert "price is too high" in merge_prompt
    assert "too high for me" in merge_prompt


def test_agreement_and_support_math(monkeypatch) -> None:
    """Agreement is distinct source runs over runs; support counts personas."""
    monkeypatch.setenv("AGORA_MAX_WORKERS", "1")
    llm = _coding_llm()
    themes = code_transcripts(
        llm,
        _study(),
        _transcripts(),
        [_persona("p1", "Alice"), _persona("p2", "Bob")],
        runs=3,
    )
    theme = themes[0]
    assert theme.agreement == pytest.approx(2 / 3)
    # Quotes cite t1 (persona p1) and t2 (persona p2): two distinct personas.
    assert theme.support == 2
    persona_ids = {quote["persona_id"] for quote in theme.quotes}
    assert persona_ids == {"p1", "p2"}


def test_coding_runs_execute_concurrently_by_default() -> None:
    """Default parallel coding matches serial theme count and agreement.

    Runs the default worker pool (order-dependent response assignment) and
    asserts only order-independent properties, which must equal the serial
    result: exactly one grounded theme with agreement 2/3.
    """
    llm = _coding_llm()
    personas = [_persona("p1", "Alice"), _persona("p2", "Bob")]
    themes = code_transcripts(llm, _study(), _transcripts(), personas, runs=3)
    assert len(themes) == 1
    assert themes[0].agreement == pytest.approx(2 / 3)


def test_agreement_derived_from_quote_anchors_not_reported_source(monkeypatch) -> None:
    """Agreement is derived from run-level quote anchors, not source claims."""
    monkeypatch.setenv("AGORA_MAX_WORKERS", "1")
    run0 = [
        {
            "label": "Price sensitivity",
            "description": "Cost matters.",
            "quotes": [{"transcript_id": "t1", "turn_idx": 1, "text": "price is too high"}],
        }
    ]
    run1 = [
        {
            "label": "Support value",
            "description": "Support matters.",
            "quotes": [
                {
                    "transcript_id": "t2",
                    "turn_idx": 1,
                    "text": "pay more for better support",
                }
            ],
        }
    ]
    merge = [
        {
            "label": "Price sensitivity",
            "description": "The merge claims both runs, but quotes only one anchor.",
            "source": [
                {"run": 0, "label": "Price sensitivity"},
                {"run": 1, "label": "Support value"},
            ],
            "quotes": [{"transcript_id": "t1", "turn_idx": 1, "text": "price is too high"}],
        }
    ]
    llm = FakeLLM([json.dumps(run0), json.dumps(run1), json.dumps(merge)])

    themes = code_transcripts(
        llm,
        _study(),
        _transcripts(),
        [_persona("p1", "Alice"), _persona("p2", "Bob")],
        runs=2,
    )

    assert len(themes) == 1
    assert themes[0].agreement == pytest.approx(0.5)


def test_agreement_distinguishes_quotes_from_the_same_turn(monkeypatch) -> None:
    """Two different snippets from one turn are distinct cross-run evidence."""
    monkeypatch.setenv("AGORA_MAX_WORKERS", "1")
    transcript = Transcript(
        id="t1",
        study_id="stu_1",
        persona_id="p1",
        turns=[
            {"role": "moderator", "text": "How do you feel about it?"},
            {"role": "persona", "text": "The price is too high and the support is weak."},
        ],
    )
    run0 = [
        {
            "label": "Price",
            "description": "Cost matters.",
            "quotes": [{"transcript_id": "t1", "turn_idx": 1, "text": "price is too high"}],
        }
    ]
    run1 = [
        {
            "label": "Support",
            "description": "Support matters.",
            "quotes": [{"transcript_id": "t1", "turn_idx": 1, "text": "support is weak"}],
        }
    ]
    # Both merged themes falsely claim both runs in "source"; anchors must win.
    both_source = [{"run": 0, "label": "Price"}, {"run": 1, "label": "Support"}]
    merge = [
        {
            "label": "Price",
            "description": "Price is high.",
            "source": both_source,
            "quotes": [{"transcript_id": "t1", "turn_idx": 1, "text": "price is too high"}],
        },
        {
            "label": "Support",
            "description": "Support is weak.",
            "source": both_source,
            "quotes": [{"transcript_id": "t1", "turn_idx": 1, "text": "support is weak"}],
        },
    ]
    llm = FakeLLM([json.dumps(run0), json.dumps(run1), json.dumps(merge)])

    themes = code_transcripts(llm, _study(), [transcript], [_persona("p1", "Alice")], runs=2)

    assert len(themes) == 2
    by_label = {theme.label: theme for theme in themes}
    assert by_label["Price"].agreement == pytest.approx(0.5)
    assert by_label["Support"].agreement == pytest.approx(0.5)


def test_agreement_fallback_filters_out_of_range_runs(monkeypatch) -> None:
    """Fallback source runs are bounded and cannot inflate agreement."""
    monkeypatch.setenv("AGORA_MAX_WORKERS", "1")
    run0 = [
        {
            "label": "Price sensitivity",
            "description": "Cost matters.",
            "quotes": [{"transcript_id": "t1", "turn_idx": 1, "text": "price is too high"}],
        }
    ]
    run1: list = []
    merge = [
        {
            "label": "Support value",
            "description": "No merge quote anchor matches a run-level theme.",
            "source": [
                {"run": -1, "label": "bad"},
                {"run": 0, "label": "Price sensitivity"},
                {"run": 1, "label": "Empty run"},
                {"run": 2, "label": "out of range"},
                {"run": 7, "label": "out of range"},
            ],
            "quotes": [
                {
                    "transcript_id": "t2",
                    "turn_idx": 1,
                    "text": "pay more for better support",
                }
            ],
        }
    ]
    llm = FakeLLM([json.dumps(run0), json.dumps(run1), json.dumps(merge)])

    themes = code_transcripts(
        llm,
        _study(),
        _transcripts(),
        [_persona("p1", "Alice"), _persona("p2", "Bob")],
        runs=2,
    )

    assert len(themes) == 1
    assert themes[0].agreement == pytest.approx(1.0)


def test_micro_fragment_quote_is_dropped(monkeypatch) -> None:
    """One-character quote fragments are not sufficient grounding."""
    monkeypatch.setenv("AGORA_MAX_WORKERS", "1")
    run0 = [
        {
            "label": "Tiny fragment",
            "description": "Not meaningful evidence.",
            "quotes": [{"transcript_id": "t2", "turn_idx": 1, "text": "I"}],
        }
    ]
    llm = FakeLLM([json.dumps(run0)])

    themes = code_transcripts(
        llm,
        _study(),
        _transcripts(),
        [_persona("p1", "Alice"), _persona("p2", "Bob")],
        runs=1,
    )
    assert themes == []


def test_verbatim_guard_persists_verified_normalized_quote(monkeypatch) -> None:
    """Whitespace-normalized quote text is the value persisted on themes."""
    monkeypatch.setenv("AGORA_MAX_WORKERS", "1")
    run0 = [
        {
            "label": "Price sensitivity",
            "description": "Cost matters.",
            "quotes": [
                {
                    "transcript_id": "t1",
                    "turn_idx": 1,
                    "text": "price   is\n too high",
                }
            ],
        }
    ]
    merge = [
        {
            "label": "Price sensitivity",
            "description": "The normalized quote remains grounded.",
            "source": [{"run": 0, "label": "Price sensitivity"}],
            "quotes": [
                {
                    "transcript_id": "t1",
                    "turn_idx": 1,
                    "text": "price   is\n too high",
                }
            ],
        }
    ]
    llm = FakeLLM([json.dumps(run0), json.dumps(merge)])

    themes = code_transcripts(
        llm,
        _study(),
        _transcripts(),
        [_persona("p1", "Alice"), _persona("p2", "Bob")],
        runs=1,
    )

    assert themes[0].quotes[0]["text"] == "price is too high"


def test_coding_prompt_fences_transcript_content(monkeypatch) -> None:
    """Transcript text is wrapped in untrusted-data markers for coding."""
    monkeypatch.setenv("AGORA_MAX_WORKERS", "1")
    llm = FakeLLM([json.dumps([])])

    code_transcripts(
        llm,
        _study(),
        _transcripts(),
        [_persona("p1", "Alice"), _persona("p2", "Bob")],
        runs=1,
    )

    coding_prompt = llm.calls[0]["prompt"]
    assert "<<<TRANSCRIPTS>>>" in coding_prompt
    assert "T1 [persona]: The price is too high for me." in coding_prompt
    assert "<<<END TRANSCRIPTS>>>" in coding_prompt


def test_saturation_curve_hand_built() -> None:
    """Cumulative distinct themes accumulate at each transcript position."""
    order = ["t1", "t2", "t3"]
    a = Theme(
        id="a",
        study_id="s",
        label="A",
        description="",
        quotes=[{"transcript_id": "t1", "turn_idx": 0, "text": "x"}],
    )
    b = Theme(
        id="b",
        study_id="s",
        label="B",
        description="",
        quotes=[{"transcript_id": "t2", "turn_idx": 0, "text": "x"}],
    )
    c = Theme(
        id="c",
        study_id="s",
        label="C",
        description="",
        quotes=[
            {"transcript_id": "t2", "turn_idx": 0, "text": "x"},
            {"transcript_id": "t3", "turn_idx": 0, "text": "x"},
        ],
    )
    d = Theme(
        id="d",
        study_id="s",
        label="D",
        description="",
        quotes=[{"transcript_id": "t3", "turn_idx": 0, "text": "x"}],
    )
    e = Theme(
        id="e",
        study_id="s",
        label="E",
        description="",
        quotes=[{"transcript_id": "unknown", "turn_idx": 0, "text": "x"}],
    )

    assert saturation_curve([a, b, c, d, e], order) == [1, 3, 4]


def _report_theme(
    label: str = "Price sensitivity",
    description: str = "Cost matters.",
    *,
    support: int = 1,
    agreement: float = 1.0,
    persona_id: str = "p1",
    text: str = "too high for me",
) -> Theme:
    """Build a single-quote theme for report-rendering tests."""
    return Theme(
        id="thm_1",
        study_id="stu_1",
        label=label,
        description=description,
        quotes=[{"persona_id": persona_id, "transcript_id": "t1", "turn_idx": 1, "text": text}],
        support=support,
        agreement=agreement,
    )


def test_write_report_injects_quotes_from_code() -> None:
    """The report shows verbatim quotes and pyramid structure; LLM called once."""
    study = _study()
    personas = [_persona("p1", "Alice", segment_id="seg_1")]
    theme = _report_theme(text="the price is too high")
    writer_response = _writer_json(
        title="Price is the blocker",
        governing_thought="Conditional go: pricing is the deciding factor.",
        executive_summary="Pricing is the dominant concern.",
        pillars=[
            {"label": "Pricing", "governing_line": "Pricing blocks trial.", "theme_numbers": ["1"]}
        ],
        theme_narratives={"1": "So what: respondents balk at the price."},
        recommendations=[
            {
                "action": "Validate the price point with real users.",
                "driven_by": ["1"],
                "priority_rank": 1,
                "first_step": "Run a 20 person willingness-to-pay test.",
                "success_metric": "Conversion at the target price.",
                "kill_criterion": "Fewer than 20 percent accept.",
                "owner_role": "Product marketing.",
            }
        ],
    )
    llm = FakeLLM([writer_response])

    report = write_report(llm, study, personas, [theme], saturation=[1])

    assert "the price is too high" in report.markdown
    assert "(Alice, T1)" in report.markdown
    assert "## Limitations" in report.markdown
    assert report.study_id == "stu_1"
    assert len(llm.calls) == 1
    assert "So what: respondents balk at the price." in report.markdown
    assert "# Price is the blocker" in report.markdown
    assert "**Answer:** Conditional go: pricing is the deciding factor." in report.markdown
    assert "Synthetic panel (n=1), directional only" in report.markdown
    assert "## Key Line" in report.markdown
    assert "### Pricing" in report.markdown
    assert "#### Price sensitivity" in report.markdown
    assert (
        "| Rank | Action | Driven by | First step | Success metric | Kill criterion | Owner |"
        in (report.markdown)
    )
    assert "Validate the price point with real users." in report.markdown
    writer_prompt = llm.calls[0]["prompt"]
    assert "<<<THEMES>>>" in writer_prompt
    assert '"number": "1"' in writer_prompt


def test_write_report_requires_new_writer_keys() -> None:
    """The writer contract now requires the pyramid keys."""
    from agora.llm.base import LLMError

    study = _study()
    personas = [_persona("p1", "Alice")]
    theme = _report_theme()
    legacy = json.dumps({"executive_summary": "x", "theme_narratives": {}, "recommendations": []})
    llm = FakeLLM([legacy])
    with pytest.raises(LLMError):
        write_report(llm, study, personas, [theme], saturation=[1])


def test_write_report_prefixes_every_multiline_quote_line() -> None:
    """Multi-line quotes keep every text line inside the blockquote."""
    study = _study()
    personas = [_persona("p1", "Alice")]
    theme = _report_theme(
        label="Detailed concern",
        description="The concern has two parts.",
        text="First line of evidence\nSecond line of evidence",
    )
    llm = FakeLLM([_writer_json(theme_narratives={"1": "So what: the concern spans two points."})])

    report = write_report(llm, study, personas, [theme], saturation=[1])

    assert "> First line of evidence\n> Second line of evidence" in report.markdown
    assert "\n> (Alice, T1)" in report.markdown


def test_write_report_missing_narrative_keeps_section() -> None:
    """A theme with no LLM narrative still renders, showing its description."""
    study = _study()
    personas = [_persona("p1", "Alice")]
    theme = _report_theme(label="Onboarding friction", description="Setup is hard.", agreement=0.5)
    llm = FakeLLM([_writer_json()])

    report = write_report(llm, study, personas, [theme], saturation=[1])
    assert "#### Onboarding friction" in report.markdown
    assert "Setup is hard." in report.markdown
    assert "too high for me" in report.markdown


def test_write_report_renders_raw_run_counts_not_percentages() -> None:
    """Coder reliability is shown as raw k/N run counts, never a percentage."""
    study = _study()
    personas = [_persona("p1", "Alice"), _persona("p2", "Bob")]
    theme = _report_theme(support=1, agreement=0.5, text="too high")
    llm = FakeLLM([_writer_json()])

    report = write_report(llm, study, personas, [theme], saturation=[1, 2], runs=2)

    assert "Coder reliability: re-identified in 1/2 independent coding passes" in report.markdown
    assert "Breadth: 1 of 2 synthetic personas" in report.markdown
    assert "Agreement:" not in report.markdown
    assert "- Coding runs: 2" in report.markdown


def test_write_report_groups_themes_into_pillars() -> None:
    """Duplicate pillar claims resolve to one owner; leftovers are collected."""
    study = _study()
    personas = [_persona("p1", "Alice")]

    def _theme(number: int, label: str) -> Theme:
        return Theme(
            id=f"thm_{number}",
            study_id="stu_1",
            label=label,
            description="",
            quotes=[
                {"persona_id": "p1", "transcript_id": "t1", "turn_idx": 1, "text": "a quote here"}
            ],
            support=1,
            agreement=1.0,
        )

    themes = [_theme(1, "Alpha"), _theme(2, "Beta"), _theme(3, "Gamma"), _theme(4, "Delta")]
    writer = _writer_json(
        pillars=[
            {"label": "First", "governing_line": "First matters.", "theme_numbers": ["1", "2"]},
            {"label": "Second", "governing_line": "Second matters.", "theme_numbers": ["2", "3"]},
        ]
    )
    llm = FakeLLM([writer])

    report = write_report(llm, study, personas, themes, saturation=[1], runs=1)
    md = report.markdown

    assert "### First" in md
    assert "### Second" in md
    assert "### Additional Findings" in md
    # Theme 2 (Beta) was claimed twice but rendered once, under First.
    assert md.count("#### Beta") == 1
    assert md.index("#### Beta") < md.index("### Second")
    # Theme 4 (Delta) was unassigned and fell through to Additional Findings.
    assert md.index("### Additional Findings") < md.index("#### Delta")


def test_write_report_reconciles_collective_language_on_single_support() -> None:
    """A 'both' description contradicting support 1 is reconciled away."""
    study = _study()
    personas = [_persona("p1", "Alice")]
    theme = _report_theme(
        label="Timeline doubt",
        description="Both personas doubt the timeline. Pricing remains unclear.",
        support=1,
    )
    llm = FakeLLM([_writer_json()])

    report = write_report(llm, study, personas, [theme], saturation=[1], runs=1)

    assert "Both personas" not in report.markdown
    assert "Pricing remains unclear." in report.markdown


def test_write_report_normalizes_em_dashes() -> None:
    """Em dashes in writer prose are normalized to commas before rendering."""
    study = _study()
    personas = [_persona("p1", "Alice")]
    theme = _report_theme()
    llm = FakeLLM(
        [_writer_json(theme_narratives={"1": "So what: pricing blocks trial\u2014publish costs."})]
    )

    report = write_report(llm, study, personas, [theme], saturation=[1], runs=1)

    assert "\u2014" not in report.markdown
    assert "pricing blocks trial, publish costs." in report.markdown


def test_write_report_limitations_are_dynamic() -> None:
    """Limitations name the real persona count and coding runs, not boilerplate."""
    study = _study()
    personas = [_persona("p1", "Alice"), _persona("p2", "Bob"), _persona("p3", "Cara")]
    theme = _report_theme()
    llm = FakeLLM([_writer_json()])

    report = write_report(llm, study, personas, [theme], saturation=[1, 2, 3], runs=4)

    assert "of 3 persona(s)" in report.markdown
    assert "4 independent coding run(s)" in report.markdown
    assert "saturation cannot be assessed" not in report.markdown
    assert LIMITATIONS_MD.strip() not in report.markdown


def test_write_report_saturation_caveat_when_fewer_than_three() -> None:
    """With fewer than three interviews, saturation is declared unassessable."""
    study = _study()
    personas = [_persona("p1", "Alice")]
    theme = _report_theme()
    llm = FakeLLM([_writer_json()])

    report = write_report(llm, study, personas, [theme], saturation=[1], runs=1)

    assert "saturation cannot be assessed" in report.markdown


def test_write_report_recommendations_table_sorts_and_wraps_legacy() -> None:
    """Recommendation objects render as a rank-sorted table; strings still work."""
    study = _study()
    personas = [_persona("p1", "Alice")]
    theme = _report_theme()
    writer = _writer_json(
        recommendations=[
            {
                "action": "Second action",
                "priority_rank": 2,
                "driven_by": ["1"],
                "first_step": "b",
                "success_metric": "m2",
                "kill_criterion": "k2",
                "owner_role": "o2",
            },
            {
                "action": "First action",
                "priority_rank": 1,
                "driven_by": ["2"],
                "first_step": "a",
                "success_metric": "m1",
                "kill_criterion": "k1",
                "owner_role": "o1",
            },
            "A legacy plain string recommendation",
        ]
    )
    llm = FakeLLM([writer])

    report = write_report(llm, study, personas, [theme], saturation=[1], runs=1)
    md = report.markdown

    assert (
        "| Rank | Action | Driven by | First step | Success metric | Kill criterion | Owner |" in md
    )
    assert md.index("First action") < md.index("Second action")
    assert "A legacy plain string recommendation" in md
    assert md.index("Second action") < md.index("A legacy plain string recommendation")


def test_write_report_renders_support_matrix() -> None:
    """A theme-by-persona support matrix is generated from quote persona ids."""
    study = _study()
    personas = [_persona("p1", "Alice"), _persona("p2", "Bob")]
    theme = _report_theme(support=1, agreement=1.0)
    llm = FakeLLM([_writer_json()])

    report = write_report(llm, study, personas, [theme], saturation=[1, 2], runs=2)
    md = report.markdown

    assert "## Theme support matrix" in md
    assert "_Breadth (k of N synthetic personas)_" in md
    assert "| Theme | Alice | Bob | Breadth k/N |" in md
    assert "| 1. Price sensitivity | \u2713 |  | 1/2 |" in md


def test_write_report_injects_synthetic_caveat_under_key_line() -> None:
    """Key Line section starts with a co-located synthetic caveat."""
    study = _study()
    personas = [_persona("p1", "Alice")]
    theme = _report_theme(support=1, agreement=1.0, text="too high")
    llm = FakeLLM([_writer_json()])

    report = write_report(llm, study, personas, [theme], saturation=[1])
    md = report.markdown

    assert "## Key Line" in md
    key_line_idx = md.index("## Key Line")
    caveat = (
        "> Every finding below is a hypothesis from synthetic personas, not real users. "
        "The two numbers are process-internal (coder stability + how many personas raised it), "
        "not real-market prevalence. Validate before betting."
    )
    assert caveat in md
    caveat_idx = md.index(caveat)
    assert caveat_idx > key_line_idx
    assert caveat_idx < md.index("###")  # Before first pillar


def test_theme_and_report_stores_roundtrip(conn) -> None:
    """Themes and reports persist and reload with fields intact."""
    theme = Theme(
        id="thm_1",
        study_id="stu_1",
        label="Price sensitivity",
        description="Cost matters.",
        quotes=[{"persona_id": "p1", "transcript_id": "t1", "turn_idx": 1, "text": "too high"}],
        support=2,
        agreement=0.75,
    )
    theme_store = ThemeStore(conn)
    assert theme_store.save_many([theme]) == 1
    loaded = theme_store.list_by_study("stu_1")
    assert len(loaded) == 1
    assert loaded[0].agreement == pytest.approx(0.75)
    assert loaded[0].support == 2
    assert loaded[0].quotes == theme.quotes

    report_store = ReportStore(conn)
    early = Report(
        id="rep_1", study_id="stu_1", markdown="# early", created_at="2026-01-01T00:00:00+00:00"
    )
    late = Report(
        id="rep_2", study_id="stu_1", markdown="# late", created_at="2026-02-01T00:00:00+00:00"
    )
    report_store.save(early)
    report_store.save(late)

    assert report_store.get("rep_1").markdown == "# early"
    assert report_store.get("missing") is None
    assert report_store.latest_for_study("stu_1").id == "rep_2"


def test_compare_distributions_similar_samples() -> None:
    """compare_distributions returns the expected keys and a bool verdict."""
    pytest.importorskip("scipy")
    from agora.validation import compare_distributions

    simulated = [4.0, 5.0, 4.5, 5.0, 4.0]
    real = [4.2, 4.8, 5.1, 4.9, 4.1]
    result = compare_distributions(simulated, real)

    assert set(result) == {
        "t_stat",
        "t_pvalue",
        "ks_stat",
        "ks_pvalue",
        "means",
        "same_distribution",
    }
    assert isinstance(result["same_distribution"], bool)
    assert result["means"]["simulated"] == pytest.approx(sum(simulated) / len(simulated))
    # Two similar samples should not be flagged as different distributions.
    assert result["same_distribution"] is True
