"""Tests for ``agora foundation``: brief plus frameworks stitched into one doc."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from agora import cli
from agora.llm.base import FakeLLM
from agora.store.db import connect
from agora.store.deliverables import DeliverableStore
from agora.store.evidence import EvidenceStore
from agora.types import Evidence


def _seed_evidence(project: Path) -> None:
    conn = connect(project / "agora.db")
    EvidenceStore(conn).add(
        [
            Evidence(id="", source_type="upload", text="Shoppers love the shade range."),
            Evidence(id="", source_type="upload", text="Rival brand leads on price."),
        ]
    )
    conn.close()


def _competitive() -> str:
    return json.dumps(
        {
            "markdown": "## Governing Thought\nThe brand competes on shade range.",
            "positioning_map": {"x_axis": "Price", "y_axis": "Range", "points": []},
            "capabilities": {"dimensions": [], "rows": []},
            "battlecards": [],
            "assumptions": [],
        }
    )


def _more_frameworks() -> list[str]:
    """Responses for the frameworks after the competitive landscape, in order."""
    return [
        json.dumps({"markdown": "## Competitive rivalry\nIntensity: high\n- Many rivals."}),
        json.dumps(
            {
                "markdown": "## Summary\nPremium and trend-led.",
                "perceptual_map": {
                    "x_axis": "Cheap to Premium",
                    "y_axis": "Classic to Trend-led",
                    "points": [],
                },
            }
        ),
        json.dumps({"markdown": "## Market penetration\n- Sell more shades."}),
        json.dumps({"markdown": "## Summary\nOne unit.", "bcg": {"units": []}}),
    ]


def test_foundation_without_key_writes_campaign_foundation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    project = tmp_path / "demo"
    assert cli.main(["init", "-p", str(project)]) == 0
    _seed_evidence(project)
    responses = [
        "# Market Brief\n\n## Overview\nThe brand sells lipstick.",
        json.dumps({"markdown": "## Strengths\n- Loved shade range."}),
        json.dumps({"markdown": "## Political\n- Stable."}),
        json.dumps({"markdown": "## Brand identity\n- Playful."}),
        _competitive(),
        *_more_frameworks(),
    ]
    llm = FakeLLM(responses)
    monkeypatch.setattr(cli, "build_llm", lambda config, conn: llm)

    code = cli.main(
        ["foundation", "-p", str(project), "--company", "Glossy", "--goal", "Launch", "--no-gate"]
    )
    out = capsys.readouterr().out
    assert code == 0, out
    assert "Skipping web search" in out
    assert "using the shallow seed brief instead" in out
    assert out.strip().endswith(
        "Foundation written. Upload primary data with `agora ingest file` "
        "or continue with `agora personas generate`."
    )
    assert llm.responses == []

    doc = (project / "deliverables" / "Campaign_Foundation.md").read_text()
    assert doc.startswith("# Campaign Foundation: Glossy")
    assert "- [1. Market brief](#1-market-brief)" in doc
    assert "- [5. Competitive landscape](#5-competitive-landscape)" in doc
    assert "### Market Brief" in doc  # brief's h1 demoted under its section
    assert "#### Strengths" in doc
    conn = connect(project / "agora.db")
    kinds = sorted(d.kind for d in DeliverableStore(conn).list())
    assert kinds == [
        "ansoff",
        "bcg",
        "brand_audit",
        "competitive_landscape",
        "perceptual_map",
        "pestle",
        "porter",
        "swot",
    ]


def test_foundation_creates_missing_project_and_requires_evidence(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = tmp_path / "fresh"
    code = cli.main(["foundation", "-p", str(project), "--company", "X", "--goal", "Y"])
    assert code == 1
    assert (project / "agora.db").exists()
    err = capsys.readouterr().err
    assert "agora ingest file" in err


def test_foundation_continues_when_one_framework_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    project = tmp_path / "demo"
    assert cli.main(["init", "-p", str(project)]) == 0
    _seed_evidence(project)
    responses = [
        "# Market Brief\n\nText.",
        "not json at all",
        json.dumps({"markdown": "## Political\n- Stable."}),
        json.dumps({"markdown": "## Brand identity\n- Playful."}),
        _competitive(),
        *_more_frameworks(),
    ]
    llm = FakeLLM(responses)
    monkeypatch.setattr(cli, "build_llm", lambda config, conn: llm)
    code = cli.main(
        ["foundation", "-p", str(project), "--company", "Glossy", "--goal", "Launch", "--no-gate"]
    )
    out = capsys.readouterr().out
    assert code == 0, out
    assert "SWOT analysis could not be generated" in out
    assert "7 of 8 frameworks generated" in out
    doc = (project / "deliverables" / "Campaign_Foundation.md").read_text()
    assert "_Not generated:" in doc


def test_foundation_runs_web_search_when_key_present(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    project = tmp_path / "demo"
    assert cli.main(["init", "-p", str(project)]) == 0
    _seed_evidence(project)
    monkeypatch.setattr(cli, "web_search_requirements_error", lambda: None)
    queries: list[str] = []

    def fake_search(query: str, *, limit: int, model: str) -> list[Evidence]:
        queries.append(query)
        return [Evidence(id="", source_type="web", text="Web fact.", url="https://x.example")]

    monkeypatch.setattr(cli, "search_web", fake_search)
    responses = [
        "# Market Brief\n\nText.",
        json.dumps({"markdown": "## Strengths\n- Range."}),
        json.dumps({"markdown": "## Political\n- Stable."}),
        json.dumps({"markdown": "## Brand identity\n- Playful."}),
        _competitive(),
        *_more_frameworks(),
    ]
    llm = FakeLLM(responses)
    monkeypatch.setattr(cli, "build_llm", lambda config, conn: llm)
    code = cli.main(
        [
            "foundation",
            "-p",
            str(project),
            "--company",
            "Glossy",
            "--goal",
            "Launch",
            "--query",
            "glossy lipstick",
            "--no-gate",
        ]
    )
    assert code == 0
    assert queries == ["glossy lipstick"]
    assert "Web search found 1 cited source(s)" in capsys.readouterr().out


def test_foundation_doc_ends_with_combined_sources(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    project = tmp_path / "demo"
    assert cli.main(["init", "-p", str(project)]) == 0
    _seed_evidence(project)
    conn = connect(project / "agora.db")
    shade, rival = sorted(EvidenceStore(conn).recent(10), key=lambda e: e.text, reverse=True)
    conn.close()
    responses = [
        f"# Market Brief\n\n## Overview\nShoppers love the shades [E:{shade.id}].",
        json.dumps({"markdown": f"## Threats\n- A rival leads on price [E:{rival.id}]."}),
        json.dumps({"markdown": "## Political\n- Stable."}),
        json.dumps({"markdown": "## Brand identity\n- Playful."}),
        _competitive(),
        *_more_frameworks(),
    ]
    llm = FakeLLM(responses)
    monkeypatch.setattr(cli, "build_llm", lambda config, conn: llm)
    argv = ["foundation", "-p", str(project), "--company", "Glossy", "--goal", "Launch"]
    assert cli.main([*argv, "--no-gate"]) == 0, capsys.readouterr().out

    doc = (project / "deliverables" / "Campaign_Foundation.md").read_text()
    tail = doc[doc.rindex("## Sources") :]
    assert doc.rstrip().endswith(tail.rstrip())  # the last section of the document
    assert f"(id: {shade.id}) | upload | unrated" in tail
    assert f"(id: {rival.id}) | upload | unrated" in tail
    assert tail.count("(id: ") == 2  # each source once, though cited in two places


def _foundation_llm(monkeypatch: pytest.MonkeyPatch) -> FakeLLM:
    llm = FakeLLM(
        [
            "# Market Brief\n\n## Overview\nThe brand sells lipstick.",
            json.dumps({"markdown": "## Strengths\n- Loved shade range."}),
            json.dumps({"markdown": "## Political\n- Stable."}),
            json.dumps({"markdown": "## Brand identity\n- Playful."}),
            _competitive(),
            *_more_frameworks(),
        ]
    )
    monkeypatch.setattr(cli, "build_llm", lambda config, conn: llm)
    return llm


def test_foundation_reports_social_sources_skipped_without_keys(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    project = tmp_path / "demo"
    assert cli.main(["init", "-p", str(project)]) == 0
    _seed_evidence(project)
    _foundation_llm(monkeypatch)
    argv = ["foundation", "-p", str(project), "--company", "Glossy", "--goal", "Launch"]
    assert cli.main([*argv, "--no-gate"]) == 0
    out = capsys.readouterr().out
    assert "Social sources: ran none; skipped for missing keys Reddit, YouTube" in out


def test_foundation_runs_reddit_and_youtube_with_keys_and_survives_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import requests

    project = tmp_path / "demo"
    assert cli.main(["init", "-p", str(project)]) == 0
    _seed_evidence(project)
    _foundation_llm(monkeypatch)
    monkeypatch.setenv("REDDIT_CLIENT_ID", "rid")
    monkeypatch.setenv("REDDIT_CLIENT_SECRET", "rsecret")
    monkeypatch.setenv("YOUTUBE_API_KEY", "ykey")
    seen: dict[str, str] = {}

    def fake_reddit(query: str, **kwargs):  # noqa: ANN003
        seen["reddit"] = query
        return [Evidence(id="", source_type="reddit_comment", text="Shade 4 is perfect.")]

    def broken_youtube(query: str, **kwargs):  # noqa: ANN003
        seen["youtube"] = query
        raise requests.HTTPError("status 403: quotaExceeded")

    monkeypatch.setattr(cli, "search_reddit_with_comments", fake_reddit)
    monkeypatch.setattr(cli, "search_youtube_with_comments", broken_youtube)
    argv = ["foundation", "-p", str(project), "--company", "Glossy", "--goal", "Launch"]
    assert cli.main([*argv, "--query", "glossy lipstick", "--no-gate"]) == 0
    out = capsys.readouterr().out
    assert seen == {"reddit": "glossy lipstick", "youtube": "glossy lipstick"}
    assert "Reddit: 0 post(s) and 1 comment(s); 1 new" in out
    assert "YouTube failed, continuing: YouTube request failed: status 403" in out
    assert "Social sources: ran Reddit; skipped for missing keys none" in out
    assert "Foundation written." in out


def test_foundation_builds_personas_when_asked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """``--personas N`` runs persona generation after the document is written."""
    project = tmp_path / "demo"
    assert cli.main(["init", "-p", str(project)]) == 0
    _seed_evidence(project)
    responses = [
        "# Market Brief\n\n## Overview\nThe brand sells lipstick.",
        json.dumps({"markdown": "## Strengths\n- Loved shade range."}),
        json.dumps({"markdown": "## Political\n- Stable."}),
        json.dumps({"markdown": "## Brand identity\n- Playful."}),
        _competitive(),
        *_more_frameworks(),
    ]
    monkeypatch.setattr(cli, "build_llm", lambda config, conn: FakeLLM(responses))
    calls: list[object] = []

    def fake_personas(args: object) -> list[object]:
        calls.append(args)
        return []

    monkeypatch.setattr(cli, "_run_personas_stage", fake_personas)
    code = cli.main(
        [
            "foundation",
            "-p",
            str(project),
            "--company",
            "Glossy",
            "--goal",
            "Launch",
            "--no-gate",
            "--personas",
            "5",
        ]
    )
    out = capsys.readouterr().out
    assert code == 0, out
    assert "[5/5] Building 5 customer personas" in out
    assert len(calls) == 1
    assert calls[0].n == 5 and calls[0].segments == 3 and not calls[0].skip_calibration


def test_foundation_searches_several_angles() -> None:
    """Without --query, research covers finances, customers, rivals, marketing and more."""
    queries = cli.foundation_queries("Glossy")
    assert len(queries) == 11 and len(set(queries)) == 11
    assert all(q.startswith("Glossy ") for q in queries)
    assert any("regulation" in q for q in queries) and any("promotions" in q for q in queries)
    assert any("competitors" in q for q in queries) and any("reviews" in q for q in queries)


def test_foundation_searches_product_angles() -> None:
    """A product is researched as a product: reviews, rivals, price, who buys it."""
    queries = cli.foundation_queries("Big Mac", "product", "McDonald's")
    assert len(set(queries)) == 6 and all(q.startswith("Big Mac ") for q in queries)
    assert any("vs competitors" in q for q in queries)
    assert any("McDonald's" in q for q in queries)


def test_foundation_queries_follow_the_market() -> None:
    """A chosen market is part of every research angle."""
    queries = cli.foundation_queries("McDonald's", market="India")
    assert all(q.endswith(" in India") for q in queries)
