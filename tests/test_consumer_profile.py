"""Tests for the six consumer-insight persona sections."""

from __future__ import annotations

from pathlib import Path

import pytest

from agora import cli
from agora.pipeline.factory import PROFILE_KEYS
from agora.pipeline.persona_render import (
    CONSUMER_PROFILE_KEYS,
    render_persona_system,
    serialize_profile,
)
from agora.prompting import load_prompt
from agora.store.db import connect
from agora.store.personas import PersonaStore
from conftest import make_persona, make_profile


def test_consumer_keys_are_required_and_requested() -> None:
    assert CONSUMER_PROFILE_KEYS == (
        "context", "motivation", "behavior", "barrier", "decision_style", "opportunity"
    )
    template = load_prompt("persona_synthesis")
    for key in CONSUMER_PROFILE_KEYS:
        assert key in PROFILE_KEYS
        assert f'"{key}":' in template


def test_serialize_profile_puts_six_labelled_sections_first() -> None:
    text = serialize_profile(make_profile("Dana"))
    labels = ["Context:", "Motivation:", "Behavior:", "Barrier:", "Decision style:",
              "Opportunity:"]
    positions = [text.index(label) for label in labels]
    assert positions == sorted(positions)
    assert positions[-1] < text.index("Name: Dana")
    assert "Decision style: Deliberate; trusts peer reviews over ads." in text


def test_legacy_profile_without_sections_still_renders() -> None:
    profile = make_profile("Old")
    for key in CONSUMER_PROFILE_KEYS:
        profile.pop(key)
    text = serialize_profile(profile)
    assert "Context:" not in text
    assert "Name: Old" in text
    system = render_persona_system(make_persona(profile=profile))
    assert "Name: Old" in system


def test_personas_show_prints_consumer_profile(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = tmp_path / "proj"
    assert cli.main(["init", "-p", str(project)]) == 0
    conn = connect(project / "agora.db")
    PersonaStore(conn).save(make_persona("per_x", "Dana"))
    conn.close()
    assert cli.main(["personas", "show", "per_x", "-p", str(project)]) == 0
    out = capsys.readouterr().out
    assert "Consumer profile:" in out
    assert "Barrier: Distrusts annual contracts." in out
    assert out.index("Consumer profile:") < out.index("Full profile:")
