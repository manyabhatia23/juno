"""Tests for Nora's language bank: verbatim guard, store, and CLI."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from agora import cli
from agora.llm.base import FakeLLM
from agora.pipeline.language_bank import extract_language, guard_phrases
from agora.store.db import connect
from agora.store.evidence import EvidenceStore
from agora.store.language import LanguageStore
from agora.store.research import BriefStore, SegmentStore
from agora.types import Brief, Evidence, Segment

REVIEW = (
    "Honestly this lipstick   stays on through coffee, lunch and a full shift. "
    "But the tube feels cheap and the cap pops off in my bag."
)


def _segments() -> list[Segment]:
    return [Segment(id="seg_1", brief_id="brf_1", name="Busy Commuters", description="d", jtbd="j")]


def _evidence() -> dict[str, Evidence]:
    return {"ev_1": Evidence(id="ev_1", source_type="upload", text=REVIEW)}


def test_guard_keeps_exact_source_span_and_tags() -> None:
    kept = guard_phrases(
        [
            {"evidence_id": "ev_1", "text": "stays on through coffee, lunch and a full shift",
             "sentiment": "Positive", "segment": "busy commuters"},
            {"evidence_id": "E:ev_1", "text": "the cap pops off in my bag", "sentiment": "angry",
             "segment": "Nobody"},
        ],
        _evidence(),
        _segments(),
    )
    assert kept[0]["text"] == "stays on through coffee, lunch and a full shift"
    assert kept[0]["sentiment"] == "positive"
    assert kept[0]["segment_id"] == "seg_1"
    assert kept[1]["sentiment"] == "unlabelled"
    assert kept[1]["segment_id"] is None


def test_guard_preserves_source_whitespace_normalized_text() -> None:
    [kept] = guard_phrases(
        [{"evidence_id": "ev_1", "text": "this lipstick stays on through coffee",
          "sentiment": "positive", "segment": "none"}],
        _evidence(),
        [],
    )
    assert kept["text"] == "this lipstick stays on through coffee"


@pytest.mark.parametrize(
    "proposal",
    [
        {"evidence_id": "ev_1", "text": "stays on all day long through coffee"},  # paraphrase
        {"evidence_id": "ev_1", "text": "feels cheap"},  # too short
        {"evidence_id": "ev_404", "text": "the cap pops off in my bag"},  # unknown row
        {"evidence_id": "ev_1", "text": REVIEW},  # longer than 20 words
    ],
)
def test_guard_drops_paraphrase_short_long_and_unknown(proposal: dict) -> None:
    assert guard_phrases([proposal], _evidence(), _segments()) == []


def test_guard_dedupes_case_insensitively() -> None:
    phrase = {"evidence_id": "ev_1", "text": "the cap pops off in my bag", "sentiment": "negative"}
    upper = {**phrase, "text": "The cap pops off in my bag"}
    assert len(guard_phrases([phrase, upper], _evidence(), [])) == 1


def test_extract_language_batches_and_counts_failures() -> None:
    rows = [Evidence(id=f"ev_{i}", source_type="upload", text=REVIEW) for i in range(3)]
    llm = FakeLLM(
        [
            json.dumps({"phrases": [{"evidence_id": "ev_0", "text": "the cap pops off in my bag",
                                     "sentiment": "negative", "segment": "none"}]}),
            "garbage",
        ]
    )
    phrases, failed = extract_language(llm, rows, [], batch_size=2)
    assert [p["evidence_id"] for p in phrases] == ["ev_0"]
    assert failed == 1
    assert all(call["role"] == "analyst" for call in llm.calls)


def test_cli_language_build_and_list(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    project = tmp_path / "proj"
    assert cli.main(["init", "-p", str(project)]) == 0
    conn = connect(project / "agora.db")
    EvidenceStore(conn).add([Evidence(id="ev_1", source_type="upload", text=REVIEW)])
    BriefStore(conn).save(Brief(id="brf_1", company="Glossy", markdown="# Market Brief"))
    SegmentStore(conn).save_many(_segments())
    conn.close()
    proposal = {"phrases": [{"evidence_id": "ev_1", "text": "the cap pops off in my bag",
                             "sentiment": "negative", "segment": "Busy Commuters"}]}
    monkeypatch.setattr(cli, "build_llm", lambda config, conn: FakeLLM([json.dumps(proposal)] * 2))

    assert cli.main(["language", "build", "-p", str(project)]) == 0
    assert "Kept 1 verbatim phrase(s) (1 new)" in capsys.readouterr().out
    assert cli.main(["language", "build", "-p", str(project)]) == 0
    assert "(0 new)" in capsys.readouterr().out

    assert cli.main(["language", "list", "-p", str(project), "--sentiment", "negative"]) == 0
    out = capsys.readouterr().out
    assert '"the cap pops off in my bag"  (from ev_1)' in out
    assert "[negative, Busy Commuters]" in out
    conn = connect(project / "agora.db")
    assert LanguageStore(conn).count() == 1


def test_cli_language_build_without_evidence_explains(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = tmp_path / "proj"
    assert cli.main(["init", "-p", str(project)]) == 0
    assert cli.main(["language", "build", "-p", str(project)]) == 1
    assert "agora ingest file" in capsys.readouterr().err
