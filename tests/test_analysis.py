"""Tests for thematic analysis, report assembly, insight stores, and validation."""

from __future__ import annotations

import json

import pytest

from agora.llm.base import FakeLLM
from agora.pipeline.analysis import (
    code_transcripts,
    derive_research_questions,
    map_themes_to_questions,
    saturation_curve,
)
from agora.pipeline.report import LIMITATIONS_MD, write_report
from agora.store.insights import ReportStore, ThemeStore
from agora.types import Report, Study, Theme, Transcript
from conftest import make_persona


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
        llm, _study(), _transcripts(), [make_persona("p1", "Alice"), make_persona("p2", "Bob")]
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
        [make_persona("p1", "Alice"), make_persona("p2", "Bob")],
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
    personas = [make_persona("p1", "Alice"), make_persona("p2", "Bob")]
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
        [make_persona("p1", "Alice"), make_persona("p2", "Bob")],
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

    themes = code_transcripts(llm, _study(), [transcript], [make_persona("p1", "Alice")], runs=2)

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
        [make_persona("p1", "Alice"), make_persona("p2", "Bob")],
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
        [make_persona("p1", "Alice"), make_persona("p2", "Bob")],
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
        [make_persona("p1", "Alice"), make_persona("p2", "Bob")],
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
        [make_persona("p1", "Alice"), make_persona("p2", "Bob")],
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
    personas = [make_persona("p1", "Alice", segment_id="seg_1")]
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
    personas = [make_persona("p1", "Alice")]
    theme = _report_theme()
    legacy = json.dumps({"executive_summary": "x", "theme_narratives": {}, "recommendations": []})
    llm = FakeLLM([legacy])
    with pytest.raises(LLMError):
        write_report(llm, study, personas, [theme], saturation=[1])


def test_write_report_prefixes_every_multiline_quote_line() -> None:
    """Multi-line quotes keep every text line inside the blockquote."""
    study = _study()
    personas = [make_persona("p1", "Alice")]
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
    personas = [make_persona("p1", "Alice")]
    theme = _report_theme(label="Onboarding friction", description="Setup is hard.", agreement=0.5)
    llm = FakeLLM([_writer_json()])

    report = write_report(llm, study, personas, [theme], saturation=[1])
    assert "#### Onboarding friction" in report.markdown
    assert "Setup is hard." in report.markdown
    assert "too high for me" in report.markdown


def test_write_report_renders_raw_run_counts_not_percentages() -> None:
    """Coder reliability is shown as raw k/N run counts, never a percentage."""
    study = _study()
    personas = [make_persona("p1", "Alice"), make_persona("p2", "Bob")]
    theme = _report_theme(support=1, agreement=0.5, text="too high")
    llm = FakeLLM([_writer_json()])

    report = write_report(llm, study, personas, [theme], saturation=[1, 2], runs=2)

    assert "Coder reliability: re-identified in 1/2 independent coding passes" in report.markdown
    assert "Breadth: 1 of 2 synthetic personas" in report.markdown
    assert "Agreement:" not in report.markdown
    assert "- Coding runs: 2" in report.markdown


def test_write_report_uses_interviewed_panel_not_enrolled() -> None:
    """A partial study reports the interviewed panel consistently; enrolled stated apart."""
    personas = [make_persona(f"p{i}", f"Name{i}") for i in range(8)]
    study = Study(
        id="stu_partial",
        kind="interview",
        goal="adoption",
        guide=["What stops you?"],
        persona_ids=[p.id for p in personas],
    )
    # Only p0, p1, p2 were actually interviewed.
    transcripts = [
        Transcript(
            id=f"t{i}",
            study_id="stu_partial",
            persona_id=f"p{i}",
            turns=[{"role": "persona", "text": "cost matters a lot here"}],
            status="complete",
        )
        for i in range(3)
    ]
    theme = Theme(
        id="thm_x",
        study_id="stu_partial",
        label="Cost",
        description="Price matters.",
        quotes=[
            {
                "persona_id": f"p{i}",
                "transcript_id": f"t{i}",
                "turn_idx": 0,
                "text": "cost matters a lot here",
            }
            for i in range(3)
        ],
        support=3,
        agreement=1.0,
    )
    llm = FakeLLM([_writer_json()])

    report = write_report(
        llm, study, personas, [theme], saturation=[1, 2, 3], transcripts=transcripts
    )
    md = report.markdown

    # Panel size, breadth denominator, and matrix all use the 3 interviewed personas.
    assert "Synthetic panel (n=3)" in md
    assert "Breadth: 3 of 3 synthetic personas" in md
    # Enrolled versus interviewed are stated separately, never conflated.
    assert "- Personas enrolled: 8" in md
    assert "- Personas interviewed: 3" in md
    # An enrolled-but-not-interviewed persona is not a support-matrix column.
    assert "Name2" in md
    assert "Name7" not in md


def test_write_report_empty_transcripts_do_not_fabricate_panel() -> None:
    """Zero interviews report n=0, never a silent fallback to the enrolled roster."""
    personas = [make_persona(f"p{i}", f"Name{i}") for i in range(4)]
    study = Study(
        id="stu_empty",
        kind="interview",
        goal="adoption",
        guide=["What stops you?"],
        persona_ids=[p.id for p in personas],
    )
    llm = FakeLLM([_writer_json()])

    report = write_report(llm, study, personas, [], saturation=[], transcripts=[])
    md = report.markdown

    assert "Synthetic panel (n=0)" in md
    assert "- Personas enrolled: 4" in md
    assert "- Personas interviewed: 0" in md


def test_write_report_missing_persona_profile_still_counts() -> None:
    """A transcript persona missing from the roster still counts toward interviewed n."""
    personas = [make_persona("p0", "Name0")]
    study = Study(
        id="stu_missing",
        kind="interview",
        goal="adoption",
        guide=["What stops you?"],
        persona_ids=["p0"],
    )
    transcripts = [
        Transcript(
            id="t0",
            study_id="stu_missing",
            persona_id="p0",
            turns=[{"role": "persona", "text": "x"}],
            status="complete",
        ),
        Transcript(
            id="t1",
            study_id="stu_missing",
            persona_id="p_ghost",
            turns=[{"role": "persona", "text": "x"}],
            status="complete",
        ),
    ]
    theme = _report_theme(support=2, agreement=1.0, persona_id="p0")
    llm = FakeLLM([_writer_json()])

    report = write_report(llm, study, personas, [theme], saturation=[1, 2], transcripts=transcripts)
    md = report.markdown

    # Two distinct personas were interviewed; the count is authoritative even
    # though one profile is unavailable and cannot be rendered.
    assert "Synthetic panel (n=2)" in md
    assert "- Personas enrolled: 1" in md
    assert "- Personas interviewed: 2" in md
    assert "Name0" in md
    # Breadth denominator is the authoritative interviewed count, so the matrix
    # reads 2/2, never a contradictory 2/1 against the single rendered column.
    assert "2/2" in md
    assert "2/1" not in md
    # The unavailable profile is disclosed, not silently dropped.
    assert "unavailable" in md


def test_write_report_groups_themes_into_pillars() -> None:
    """Duplicate pillar claims resolve to one owner; leftovers are collected."""
    study = _study()
    personas = [make_persona("p1", "Alice")]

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
    personas = [make_persona("p1", "Alice")]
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
    personas = [make_persona("p1", "Alice")]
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
    personas = [make_persona("p1", "Alice"), make_persona("p2", "Bob"), make_persona("p3", "Cara")]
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
    personas = [make_persona("p1", "Alice")]
    theme = _report_theme()
    llm = FakeLLM([_writer_json()])

    report = write_report(llm, study, personas, [theme], saturation=[1], runs=1)

    assert "saturation cannot be assessed" in report.markdown


def test_write_report_recommendations_table_sorts_and_wraps_legacy() -> None:
    """Recommendation objects render as a rank-sorted table; strings still work."""
    study = _study()
    personas = [make_persona("p1", "Alice")]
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
    personas = [make_persona("p1", "Alice"), make_persona("p2", "Bob")]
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
    personas = [make_persona("p1", "Alice")]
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


# --------------------------------------------------------------------------- #
# derive_research_questions
# --------------------------------------------------------------------------- #
def test_derive_research_questions_parses_list() -> None:
    """A JSON list is parsed, trimmed, and non-string or empty entries dropped."""
    llm = FakeLLM([json.dumps(["Q1?", "  Q2?  ", "", 5])])
    result = derive_research_questions(llm, "Understand pricing", ["What about price?"])
    assert result == ["Q1?", "Q2?"]
    assert llm.calls[0]["role"] == "analyst"


def test_derive_research_questions_falls_back_to_goal_on_garbage() -> None:
    """An unparseable response falls back deterministically to [goal]."""
    llm = FakeLLM(["not json at all"])
    assert derive_research_questions(llm, "Understand pricing", ["Q?"]) == ["Understand pricing"]


def test_derive_research_questions_empty_list_falls_back_to_goal() -> None:
    """An empty list is unusable, so the goal is carried forward as the sole question."""
    llm = FakeLLM([json.dumps([])])
    assert derive_research_questions(llm, "Goal here", ["Q?"]) == ["Goal here"]


# --------------------------------------------------------------------------- #
# map_themes_to_questions
# --------------------------------------------------------------------------- #
def test_map_themes_keeps_valid_indices_and_drops_out_of_range() -> None:
    """Valid indices survive (deduped, sorted); out-of-range indices are dropped."""
    research_questions = ["Q0", "Q1"]
    first = _report_theme(label="A")
    second = _report_theme(label="B")
    second.id = "thm_2"
    response = [
        {"theme_index": 0, "question_ids": [0, 2, 1, 0]},
        {"theme_index": 1, "question_ids": []},
    ]
    llm = FakeLLM([json.dumps(response)])

    mapped_ok = map_themes_to_questions(llm, research_questions, [first, second])

    assert mapped_ok is True
    assert first.research_question_ids == [0, 1]
    assert second.research_question_ids == []
    assert llm.calls[0]["role"] == "analyst"


def test_map_themes_empties_on_garbage_and_signals_failure() -> None:
    """An unusable response returns False and leaves every mapping empty."""
    theme = _report_theme()
    theme.research_question_ids = [0]
    llm = FakeLLM(["totally not json"])

    mapped_ok = map_themes_to_questions(llm, ["Q0"], [theme])

    assert mapped_ok is False
    assert theme.research_question_ids == []


def test_map_themes_empty_list_fails_closed() -> None:
    """An empty list addresses no theme, so it is malformed, not all-gaps."""
    first = _report_theme(label="A")
    second = _report_theme(label="B")
    first.research_question_ids = [0]
    llm = FakeLLM([json.dumps([])])

    mapped_ok = map_themes_to_questions(llm, ["Q0", "Q1"], [first, second])

    assert mapped_ok is False
    assert first.research_question_ids == []
    assert second.research_question_ids == []


def test_map_themes_partial_coverage_fails_closed() -> None:
    """A response that omits a theme is incomplete, so it fails closed."""
    first = _report_theme(label="A")
    second = _report_theme(label="B")
    llm = FakeLLM([json.dumps([{"theme_index": 0, "question_ids": [0]}])])

    mapped_ok = map_themes_to_questions(llm, ["Q0", "Q1"], [first, second])

    assert mapped_ok is False
    assert first.research_question_ids == []
    assert second.research_question_ids == []


def test_map_themes_duplicate_theme_index_fails_closed() -> None:
    """A repeated theme index is malformed and fails closed."""
    first = _report_theme(label="A")
    second = _report_theme(label="B")
    response = [
        {"theme_index": 0, "question_ids": [0]},
        {"theme_index": 0, "question_ids": [1]},
    ]
    llm = FakeLLM([json.dumps(response)])

    mapped_ok = map_themes_to_questions(llm, ["Q0", "Q1"], [first, second])

    assert mapped_ok is False
    assert first.research_question_ids == []
    assert second.research_question_ids == []


def test_map_themes_unknown_theme_index_fails_closed() -> None:
    """A theme index outside the theme range is malformed and fails closed."""
    theme = _report_theme()
    llm = FakeLLM([json.dumps([{"theme_index": 5, "question_ids": [0]}])])

    mapped_ok = map_themes_to_questions(llm, ["Q0"], [theme])

    assert mapped_ok is False
    assert theme.research_question_ids == []


def test_map_themes_non_list_question_ids_fails_closed() -> None:
    """A malformed question_ids value fails the whole mapping closed."""
    theme = _report_theme()
    llm = FakeLLM([json.dumps([{"theme_index": 0, "question_ids": "0"}])])

    mapped_ok = map_themes_to_questions(llm, ["Q0"], [theme])

    assert mapped_ok is False
    assert theme.research_question_ids == []


def test_map_themes_all_orphan_but_well_formed_is_complete() -> None:
    """Every theme addressed with empty question_ids is a genuine (usable) result."""
    first = _report_theme(label="A")
    second = _report_theme(label="B")
    response = [
        {"theme_index": 0, "question_ids": []},
        {"theme_index": 1, "question_ids": []},
    ]
    llm = FakeLLM([json.dumps(response)])

    mapped_ok = map_themes_to_questions(llm, ["Q0", "Q1"], [first, second])

    assert mapped_ok is True
    assert first.research_question_ids == []
    assert second.research_question_ids == []


# --------------------------------------------------------------------------- #
# write_report: findings by research question
# --------------------------------------------------------------------------- #
def _rq_study() -> Study:
    """A pricing study carrying two research questions."""
    study = _study()
    study.research_questions = [
        "How price sensitive are buyers?",
        "What features matter most?",
    ]
    return study


def test_write_report_findings_by_question_tiers_answers_and_gaps() -> None:
    """A completed mapping renders tiers, per-question answers, and evidence gaps."""
    study = _rq_study()
    personas = [make_persona("p1", "Alice"), make_persona("p2", "Bob"), make_persona("p3", "Cara")]
    theme = _report_theme(support=3, agreement=1.0)
    theme.research_question_ids = [0]
    llm = FakeLLM(
        [_writer_json(pillars=[{"label": "Pricing", "governing_line": "", "theme_numbers": ["1"]}])]
    )

    report = write_report(
        llm,
        study,
        personas,
        [theme],
        saturation=[1],
        n_interviewed=3,
        mapping_complete=True,
    )
    md = report.markdown

    assert "## Findings by research question" in md
    assert "Decision-readiness: Broad." in md
    assert "(Broad)" in md
    assert "Synthetic answer (directional):" in md
    assert (
        "No synthetic findings addressed this question. Evidence gap - "
        "design a follow-up study or run real research." in md
    )
    assert "1 of 2 research questions drew at least one synthetic finding." in md
    assert "Decision-readiness legend:" in md
    assert "validated" not in md.lower()


def test_write_report_mapping_unavailable_is_not_an_evidence_gap() -> None:
    """When mapping did not complete, coverage is unavailable, never a full gap sweep."""
    study = _rq_study()
    personas = [make_persona("p1", "Alice")]
    theme = _report_theme()
    theme.research_question_ids = []
    llm = FakeLLM([_writer_json()])

    report = write_report(
        llm,
        study,
        personas,
        [theme],
        saturation=[1],
        n_interviewed=1,
        mapping_complete=False,
    )
    md = report.markdown

    assert "## Findings by research question" in md
    assert "Coverage is UNAVAILABLE" in md
    assert "Evidence gap" not in md
    assert "drew at least one synthetic finding" not in md


def test_write_report_readiness_uses_interviewed_denominator() -> None:
    """Breadth uses the interviewed count, not the enrolled roster size."""
    study = _rq_study()
    personas = [make_persona(f"p{i}", f"Name{i}") for i in range(6)]
    theme = _report_theme(support=2, agreement=1.0)
    theme.research_question_ids = [0]
    llm = FakeLLM(
        [_writer_json(pillars=[{"label": "Pricing", "governing_line": "", "theme_numbers": ["1"]}])]
    )

    report = write_report(
        llm,
        study,
        personas,
        [theme],
        saturation=[1],
        n_interviewed=2,
        mapping_complete=True,
    )

    assert "Breadth: 2 of 2 synthetic personas." in report.markdown


def test_coding_passes_use_distinct_salted_prompts() -> None:
    """Every coding pass renders a distinct prompt so a warm response cache
    (keyed on the exact prompt) can never return one pass's output for another
    and silently collapse agreement to 100%.
    """
    llm = FakeLLM(["[]", "[]", "[]"])
    code_transcripts(llm, _study(), _transcripts(), [make_persona("p1", "Alice")], runs=3)

    prompts = [call["prompt"] for call in llm.calls]
    assert len(prompts) == 3
    assert len(set(prompts)) == 3
    markers = {f"coding pass {n} of 3" for n in (1, 2, 3)}
    for marker in markers:
        assert any(marker in prompt for prompt in prompts), marker
