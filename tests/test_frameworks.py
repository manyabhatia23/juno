"""Tests for the strategy-framework deliverables (swot, pestle, bcg, ...)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from agora import cli
from agora.llm.base import FakeLLM
from agora.pipeline.assumptions import (
    bcg_quadrant,
    render_bcg,
    render_perceptual_map,
    validate_citations,
)
from agora.pipeline.deliverables import (
    FRAMEWORK_KINDS,
    FRAMEWORK_LIMITATIONS_MD,
    MissingContextError,
    generate_deliverable,
)
from agora.pipeline.gates import GATE_PROFILE_BY_KIND
from agora.prompting import load_prompt
from agora.types import Brief, Evidence


def _brief() -> Brief:
    return Brief(id="bri_1", company="Glossy", markdown="Glossy sells lipstick [E:ev_1].")


def _evidence() -> list[Evidence]:
    return [
        Evidence(id="ev_1", source_type="web", text="Glossy grew 12% last year.", title="News"),
        Evidence(id="ev_2", source_type="web", text="Rival Matte leads share.", title="Report"),
    ]


@pytest.mark.parametrize("kind", FRAMEWORK_KINDS)
def test_framework_prompts_require_evidence_citations(kind: str) -> None:
    template = load_prompt(f"deliverable_{kind}")
    assert "Every claim must end with at least one `[E:<id>]` citation" in template
    assert GATE_PROFILE_BY_KIND[kind] == "marketing"


@pytest.mark.parametrize("kind", FRAMEWORK_KINDS)
def test_frameworks_need_only_brief_and_evidence(kind: str) -> None:
    llm = FakeLLM()
    with pytest.raises(MissingContextError) as excinfo:
        generate_deliverable(llm, kind, _brief(), [], [], evidence=[])
    assert excinfo.value.missing == ["evidence"]
    assert llm.calls == []


def test_swot_runs_without_personas_and_appends_framework_limitations() -> None:
    llm = FakeLLM([json.dumps({"markdown": "## Strengths\n- Fast growth [E:ev_1]."})])
    deliverable = generate_deliverable(llm, "swot", _brief(), [], [], evidence=_evidence())
    assert len(llm.calls) == 1
    assert llm.calls[0]["role"] == "writer"
    assert "Glossy grew 12% last year." in llm.calls[0]["prompt"]
    assert "## Evidence Map" in deliverable.markdown
    assert "[E:ev_1]: News" in deliverable.markdown
    assert "desk research, not primary research" in deliverable.markdown
    assert deliverable.meta["citation_warnings"] == []


def test_framework_boilerplate_adds_no_unresolved_citations() -> None:
    """The appended Limitations text must not read as a citation to the gate."""
    assert validate_citations(FRAMEWORK_LIMITATIONS_MD, set(), set(), set()) == []
    llm = FakeLLM([json.dumps({"markdown": "## Strengths\n- Fast growth [E:ev_1]."})])
    deliverable = generate_deliverable(llm, "swot", _brief(), [], [], evidence=_evidence())
    ids = {e.id for e in _evidence()}
    assert validate_citations(deliverable.markdown, ids, set(), set()) == []


def test_bcg_table_is_rendered_in_code_from_json() -> None:
    written = {
        "markdown": "## Summary\nInvest in lipstick [E:ev_1].",
        "bcg": {
            "units": [
                {"name": "Lipstick", "market_growth_pct": 12, "relative_share": 1.5,
                 "source": "[E:ev_1]"},
                {"name": "Nail", "market_growth_pct": 2, "relative_share": 0.3,
                 "source": "[E:ev_2]"},
            ]
        },
    }
    llm = FakeLLM([json.dumps(written)])
    deliverable = generate_deliverable(llm, "bcg", _brief(), [], [], evidence=_evidence())
    assert "| Lipstick | 12.0% | 1.50x | Star | [E:ev_1] |" in deliverable.markdown
    assert "| Nail | 2.0% | 0.30x | Dog | [E:ev_2] |" in deliverable.markdown


def test_bcg_quadrants_and_bad_numbers() -> None:
    assert bcg_quadrant(15, 2.0) == "Star"
    assert bcg_quadrant(15, 0.5) == "Question mark"
    assert bcg_quadrant(3, 2.0) == "Cash cow"
    assert bcg_quadrant(3, 0.5) == "Dog"
    rendered = render_bcg({"units": [{"name": "X", "market_growth_pct": "lots"}]})
    assert "| X | n/a | n/a | Unclassified |" in rendered
    assert "No portfolio units" in render_bcg({})


def test_perceptual_map_clamps_and_tabulates() -> None:
    rendered = render_perceptual_map(
        {
            "x_axis": "Affordable to Premium",
            "y_axis": "Classic to Trendy",
            "points": [
                {"label": "Glossy", "x": 1.7, "y": 0.25, "source": "[E:ev_1]"},
                {"label": "Ghost"},
            ],
        }
    )
    assert '"Glossy": [1.00, 0.25]' in rendered
    assert "| Glossy | 1.00 | 0.25 | [E:ev_1] |" in rendered
    assert "Not placed (no numeric coordinates): Ghost." in rendered


def test_cli_generates_framework_without_personas(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from agora.store.db import connect
    from agora.store.evidence import EvidenceStore
    from agora.store.research import BriefStore

    project = tmp_path / "proj"
    assert cli.main(["init", "-p", str(project)]) == 0
    conn = connect(project / "agora.db")
    EvidenceStore(conn).add(_evidence())
    [ev_id] = [e.id for e in EvidenceStore(conn).recent(limit=5) if "12%" in e.text]
    BriefStore(conn).save(Brief(id="bri_1", company="Glossy", markdown=f"Brief [E:{ev_id}]."))
    conn.close()

    llm = FakeLLM([json.dumps({"markdown": f"## Summary\nGrowing [E:{ev_id}]."})])
    monkeypatch.setattr(cli, "build_llm", lambda config, conn: llm)
    code = cli.main(
        ["deliverable", "generate", "brand-audit", "-p", str(project), "--no-gate"]
    )
    assert code == 0
    out = capsys.readouterr().out
    assert "(brand_audit) written to" in out
