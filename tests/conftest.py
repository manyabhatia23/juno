"""Shared fixtures: in-memory database and scripted FakeLLM."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator

import pytest

from agora.llm.base import FakeLLM
from agora.sources.keys import SOURCE_KEY_VARS
from agora.store.db import connect
from agora.types import Persona, Theme


@pytest.fixture(autouse=True)
def _no_real_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep every test offline: never read .env files or a real API key.

    Without this, a developer's ``.env`` (or an exported key) would make
    ``make_llm`` pick the paid API client during the test run.
    """
    monkeypatch.setenv("AGORA_NO_DOTENV", "1")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    for var in SOURCE_KEY_VARS:
        monkeypatch.delenv(var, raising=False)


@pytest.fixture()
def conn() -> Iterator[sqlite3.Connection]:
    """In-memory project database with the full schema applied."""
    connection = connect(":memory:")
    yield connection
    connection.close()


@pytest.fixture()
def fake_llm() -> FakeLLM:
    """Empty FakeLLM; tests queue responses with ``fake_llm.push(...)``."""
    return FakeLLM()


def make_profile(name: str = "Alex", **overrides: object) -> dict:
    """Build a complete persona profile with every required synthesis key.

    Parameters
    ----------
    name : str, optional
        Persona name, embedded under the ``name`` key.
    **overrides : object
        Top-level keys to override in the returned profile.

    Returns
    -------
    dict
        A profile dict covering every key in
        ``agora.pipeline.factory.PROFILE_KEYS``.
    """
    profile: dict[str, object] = {
        "name": name,
        "age": 34,
        "gender": "Female",
        "nationality": "Canadian",
        "residence": "Toronto, Canada",
        "occupation": {"title": "Freelance designer", "description": "Runs a solo studio."},
        "personality": {
            "traits": ["pragmatic", "skeptical", "budget-conscious"],
            "big_five": {"openness": "High", "conscientiousness": "High"},
        },
        "preferences": {"likes": ["clear pricing"], "dislikes": ["lock-in"]},
        "beliefs": ["privacy matters", "tools should earn their keep"],
        "behaviors": ["compares prices carefully", "reads reviews"],
        "goals": ["grow the studio"],
        "pains": ["cash flow swings"],
        "media_diet": ["design newsletters", "a podcast"],
        "buying_behavior": "Researches thoroughly and hates subscriptions.",
        "quote": "I will not pay for something I cannot control.",
        "context": "Buys tools between client projects, usually late at night.",
        "motivation": "Wants to look professional to bigger clients.",
        "behavior": "Trials three tools a year and keeps one.",
        "barrier": "Distrusts annual contracts.",
        "decision_style": "Deliberate; trusts peer reviews over ads.",
        "opportunity": "A month-to-month plan with export-anywhere data.",
    }
    profile.update(overrides)
    return profile


def make_persona(persona_id: str = "per_1", name: str = "Alex", **overrides: object) -> Persona:
    """Build a Persona with an active status and a full synthesis profile.

    Parameters
    ----------
    persona_id : str, optional
        Persona id.
    name : str, optional
        Persona name; also seeds the default profile via ``make_profile``.
    **overrides : object
        Extra ``Persona`` fields (``profile``, ``status``, ``segment_id``,
        ``calibration``, ...) that override the defaults.

    Returns
    -------
    Persona
        A persona with ``status="active"`` and a complete profile unless
        overridden.
    """
    fields: dict[str, object] = {"status": "active", "profile": make_profile(name)}
    fields.update(overrides)
    return Persona(id=persona_id, name=name, **fields)


def make_theme(theme_id: str = "thm_1", **overrides: object) -> Theme:
    """Build a Theme grounded in one verbatim persona quote.

    Parameters
    ----------
    theme_id : str, optional
        Theme id.
    **overrides : object
        Extra ``Theme`` fields (``description``, ``quotes``, ``support``,
        ...) that override the defaults.

    Returns
    -------
    Theme
        A theme dataclass instance.
    """
    fields: dict[str, object] = {
        "study_id": "stu_1",
        "label": "Price sensitivity",
        "description": "Buyers worry about price.",
        "quotes": [
            {
                "persona_id": "per_1",
                "transcript_id": "tra_1",
                "turn_idx": 1,
                "text": "too expensive",
            }
        ],
        "support": 2,
        "agreement": 1.0,
    }
    fields.update(overrides)
    return Theme(id=theme_id, **fields)


@pytest.fixture(autouse=True)
def _no_picture_hunt(monkeypatch: pytest.MonkeyPatch) -> None:
    """The deck's background picture hunt never touches the network in tests."""
    import agora.server

    monkeypatch.setattr(agora.server, "brand_portfolio", lambda company: {})
    monkeypatch.setattr(agora.server, "logo_colours", lambda files: [])
    monkeypatch.setattr(agora.server, "slide_pictures", lambda slides, company, url_of: {})
    monkeypatch.setattr(
        agora.server,
        "hunt_brand_images",
        lambda company, urls=None, competitors=None: {
            "portfolio": {},
            "photos": [],
            "articles": [],
        },
    )


@pytest.fixture(autouse=True)
def _no_creator_photo_lookups(monkeypatch: pytest.MonkeyPatch) -> None:
    """Creator photo lookups (their own pages) never touch the network in tests."""
    import agora.pipeline.collabs

    monkeypatch.setattr(agora.pipeline.collabs, "find_own_photo", lambda creator, project_dir: None)
