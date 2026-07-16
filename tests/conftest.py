"""Shared fixtures: in-memory database and scripted FakeLLM."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator

import pytest

from agora.llm.base import FakeLLM
from agora.store.db import connect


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
