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


def test_verbatim_guard_drops_fabricated_quotes_and_themes() -> None:
    """Fabricated quotes are dropped pre and post merge; empty themes vanish."""
    llm = _coding_llm()
    themes = code_transcripts(
        llm, _study(), _transcripts(), [_persona("p1", "Alice"), _persona("p2", "Bob")]
    )

    # Post-merge guard: only the grounded theme survives.
    assert len(themes) == 1
    theme = themes[0]
    assert theme.label == "Price sensitivity"

    quote_texts = {quote["text"] for quote in theme.quotes}
    assert quote_texts == {"price is too high", "pay more for better support"}
    assert "a fabricated post merge quote" not in quote_texts
    assert all(t.label != "Ghost theme" for t in themes)

    # Pre-merge guard: fabricated run-level quotes never reached the merge prompt.
    merge_prompt = llm.calls[3]["prompt"]
    assert "I absolutely hate the color scheme" not in merge_prompt
    assert "this quote was never said" not in merge_prompt
    assert "price is too high" in merge_prompt
    assert "too high for me" in merge_prompt


def test_agreement_and_support_math() -> None:
    """Agreement is distinct source runs over runs; support counts personas."""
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


def test_agreement_derived_from_quote_anchors_not_reported_source() -> None:
    """Agreement is derived from run-level quote anchors, not source claims."""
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


def test_agreement_fallback_filters_out_of_range_runs() -> None:
    """Fallback source runs are bounded and cannot inflate agreement."""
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


def test_micro_fragment_quote_is_dropped() -> None:
    """One-character quote fragments are not sufficient grounding."""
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


def test_verbatim_guard_persists_verified_normalized_quote() -> None:
    """Whitespace-normalized quote text is the value persisted on themes."""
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


def test_coding_prompt_fences_transcript_content() -> None:
    """Transcript text is wrapped in untrusted-data markers for coding."""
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


def test_write_report_injects_quotes_from_code() -> None:
    """The report shows verbatim quotes and citations; the LLM is called once."""
    study = _study()
    personas = [_persona("p1", "Alice", segment_id="seg_1")]
    theme = Theme(
        id="thm_1",
        study_id="stu_1",
        label="Price sensitivity",
        description="Cost matters.",
        quotes=[
            {
                "persona_id": "p1",
                "transcript_id": "t1",
                "turn_idx": 1,
                "text": "the price is too high",
            }
        ],
        support=1,
        agreement=1.0,
    )
    writer_response = {
        "executive_summary": "Pricing is the dominant concern.",
        "theme_narratives": {"1": "Respondents balk at the price."},
        "recommendations": ["Validate the price point with real users."],
    }
    llm = FakeLLM([json.dumps(writer_response)])

    report = write_report(llm, study, personas, [theme], saturation=[1])

    assert "the price is too high" in report.markdown
    assert "(Alice, T1)" in report.markdown
    assert "## Limitations" in report.markdown
    assert LIMITATIONS_MD.strip() in report.markdown
    assert report.study_id == "stu_1"
    assert len(llm.calls) == 1
    assert "Respondents balk at the price." in report.markdown
    writer_prompt = llm.calls[0]["prompt"]
    assert "<<<THEMES>>>" in writer_prompt
    assert '"number": "1"' in writer_prompt


def test_write_report_prefixes_every_multiline_quote_line() -> None:
    """Multi-line quotes keep every text line inside the blockquote."""
    study = _study()
    personas = [_persona("p1", "Alice")]
    theme = Theme(
        id="thm_1",
        study_id="stu_1",
        label="Detailed concern",
        description="The concern has two parts.",
        quotes=[
            {
                "persona_id": "p1",
                "transcript_id": "t1",
                "turn_idx": 1,
                "text": "First line of evidence\nSecond line of evidence",
            }
        ],
        support=1,
        agreement=1.0,
    )
    llm = FakeLLM(
        [
            json.dumps(
                {
                    "executive_summary": "",
                    "theme_narratives": {"1": "The concern spans two points."},
                    "recommendations": [],
                }
            )
        ]
    )

    report = write_report(llm, study, personas, [theme], saturation=[1])

    assert "> First line of evidence\n> Second line of evidence" in report.markdown
    assert "\n> (Alice, T1)" in report.markdown


def test_write_report_missing_narrative_keeps_section() -> None:
    """A theme with no LLM narrative still gets a rendered section."""
    study = _study()
    personas = [_persona("p1", "Alice")]
    theme = Theme(
        id="thm_1",
        study_id="stu_1",
        label="Onboarding friction",
        description="Setup is hard.",
        quotes=[
            {"persona_id": "p1", "transcript_id": "t1", "turn_idx": 1, "text": "too high for me"}
        ],
        support=1,
        agreement=0.5,
    )
    llm = FakeLLM(
        [json.dumps({"executive_summary": "", "theme_narratives": {}, "recommendations": []})]
    )

    report = write_report(llm, study, personas, [theme], saturation=[1])
    assert "### Onboarding friction" in report.markdown
    assert "too high for me" in report.markdown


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
