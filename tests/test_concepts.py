"""Tests for Nora's concepts: code-enforced format and phrase use, CLI, abtest hand-off."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from agora import cli
from agora.llm.base import FakeLLM
from agora.pipeline.creative import concept_variant_text, generate_concepts, pick_phrases
from agora.store.ab_tests import ABTestStore
from agora.store.concepts import ConceptStore
from agora.store.db import connect
from agora.store.language import LanguageStore
from agora.store.personas import PersonaStore
from agora.store.research import BriefStore
from agora.types import Brief
from conftest import make_persona

PHRASES = [
    {"id": "lph_1", "text": "stays on through coffee and lunch", "sentiment": "positive",
     "segment_id": "seg_2"},
    {"id": "lph_2", "text": "the cap pops off in my bag", "sentiment": "negative",
     "segment_id": "seg_1"},
]


def _brief() -> Brief:
    return Brief(id="brf_1", company="Glossy", markdown="# Market Brief\n\nLipstick.")


def _concepts_json() -> str:
    return json.dumps(
        {
            "concepts": [
                {"hook": "Stays on through coffee and lunch.", "caption": "Then dinner too.",
                 "visual": "Mug rims, no marks.", "format": "Reel",
                 "phrase_ids": ["lph_1", "lph_2", "lph_999"]},
                {"hook": "Click.", "caption": "A cap that stays shut.", "visual": "Bag chaos.",
                 "format": "story", "phrase_ids": []},
                {"hook": "", "caption": "No hook, dropped."},
            ]
        }
    )


def test_generate_concepts_validates_format_and_phrase_claims() -> None:
    llm = FakeLLM([_concepts_json()])
    persona = make_persona("per_1", "Dana", segment_id="seg_1")
    concepts = generate_concepts(llm, persona, _brief(), PHRASES, n=3)

    assert len(concepts) == 2
    assert concepts[0]["format"] == "reel"
    assert concepts[0]["phrase_ids"] == ["lph_1"]  # lph_2 not in text, lph_999 not offered
    assert concepts[1]["format"] == "unspecified"
    call = llm.calls[0]
    assert call["role"] == "writer"
    assert 'lph_2 (negative): "the cap pops off in my bag"' in call["prompt"]
    assert "Dana" in call["prompt"]


def test_pick_phrases_puts_persona_segment_first() -> None:
    persona = make_persona("per_1", "Dana", segment_id="seg_1")
    assert [p["id"] for p in pick_phrases(PHRASES, persona)] == ["lph_2", "lph_1"]


def test_generate_concepts_rejects_bad_n() -> None:
    with pytest.raises(ValueError):
        generate_concepts(FakeLLM(), make_persona(), _brief(), n=0)


def test_concept_variant_text() -> None:
    assert concept_variant_text({"hook": "H", "caption": "C"}) == "H\n\nC"


def _project(tmp_path: Path) -> Path:
    project = tmp_path / "proj"
    assert cli.main(["init", "-p", str(project)]) == 0
    conn = connect(project / "agora.db")
    BriefStore(conn).save(_brief())
    PersonaStore(conn).save(make_persona("per_1", "Dana"))
    PersonaStore(conn).save(make_persona("per_2", "Omar"))
    conn.close()
    return project


def test_cli_concepts_generate_then_abtest_by_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    project = _project(tmp_path)
    conn = connect(project / "agora.db")
    LanguageStore(conn).add_many(
        [{"evidence_id": "ev_1", "text": "stays on through coffee and lunch",
          "sentiment": "positive", "word_count": 6}]
    )
    [bank_phrase] = LanguageStore(conn).list()
    conn.close()
    concepts_json = _concepts_json().replace("lph_1", bank_phrase["id"])
    rating = json.dumps(
        {"ratings": [{"variant": "A", "score": 4, "reason": "r", "objection": "o",
                      "would_share": True},
                     {"variant": "B", "score": 2, "reason": "r", "objection": "o",
                      "would_share": False}]}
    )
    llm = FakeLLM([concepts_json, rating, rating])
    monkeypatch.setattr(cli, "build_llm", lambda config, conn: llm)

    assert cli.main(["concepts", "generate", "-p", str(project), "--persona", "per_1",
                     "-n", "3"]) == 0
    out = capsys.readouterr().out
    assert "[reel]" in out
    assert 'Uses consumer phrase: "stays on through coffee and lunch"' in out
    assert "agora abtest -p" in out and "--concept cpt_" in out

    conn = connect(project / "agora.db")
    saved = ConceptStore(conn).list("per_1")
    assert len(saved) == 2
    ids = [c["id"] for c in reversed(saved)]

    assert cli.main(["abtest", "-p", str(project), "--concept", ids[0],
                     "--concept", ids[1]]) == 0
    [test] = ABTestStore(conn).list()
    assert test.variants[0] == "Stays on through coffee and lunch.\n\nThen dinner too."

    assert cli.main(["concepts", "list", "-p", str(project)]) == 0
    assert "2 concept(s)." in capsys.readouterr().out


def test_cli_abtest_unknown_concept_and_concepts_unknown_persona(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = _project(tmp_path)
    assert cli.main(["abtest", "-p", str(project), "--concept", "cpt_x", "--variant", "y"]) == 1
    assert "agora concepts list" in capsys.readouterr().err
    assert cli.main(["concepts", "generate", "-p", str(project), "--persona", "nope"]) == 1
    assert "agora personas list" in capsys.readouterr().err
