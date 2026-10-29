"""LLM adapters: protocol, Claude CLI implementation, API client, and test fake."""

from __future__ import annotations

import os
import sqlite3

from agora.config import Config
from agora.llm.api_client import AnthropicClient
from agora.llm.base import LLM, FakeLLM, LLMError, check_required_keys, extract_json
from agora.llm.claude import ClaudeCLI

__all__ = [
    "LLM",
    "AnthropicClient",
    "ClaudeCLI",
    "FakeLLM",
    "LLMError",
    "check_required_keys",
    "extract_json",
    "backend_name",
    "make_llm",
]


def _anthropic_importable() -> bool:
    """Return True if the ``anthropic`` package can be imported."""
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return False
    return True


def backend_name() -> str:
    """Return which adapter :func:`make_llm` would pick, without building it.

    Returns
    -------
    str
        ``"anthropic-api"`` when ``ANTHROPIC_API_KEY`` is set and the
        ``anthropic`` package imports, else ``"claude-cli"``.
    """
    if os.environ.get("ANTHROPIC_API_KEY") and _anthropic_importable():
        return "anthropic-api"
    return "claude-cli"


def make_llm(config: Config, conn: sqlite3.Connection | None = None) -> LLM:
    """Return the best available LLM adapter for the environment.

    Selects :class:`AnthropicClient` when ``ANTHROPIC_API_KEY`` is set and the
    ``anthropic`` package is importable; otherwise falls back to
    :class:`ClaudeCLI`, preserving current CLI-based behaviour. The API client
    is a drop-in replacement but is **not verified against a live API** (it is
    unit-tested with mocks only).

    Parameters
    ----------
    config : agora.config.Config
        Project configuration passed through to the chosen adapter.
    conn : sqlite3.Connection or None, optional
        Project database connection for the shared read-through cache.

    Returns
    -------
    LLM
        An :class:`AnthropicClient` when an API key and the ``anthropic``
        package are both present, else a :class:`ClaudeCLI`.
    """
    if backend_name() == "anthropic-api":
        return AnthropicClient(config, conn)
    return ClaudeCLI(config, conn)
