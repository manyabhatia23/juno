"""A silent connection must end in an error, never a frozen run."""

from __future__ import annotations

import threading
from types import SimpleNamespace

import pytest

from agora.llm.api_client import AnthropicClient
from agora.llm.base import LLMError


def test_a_call_that_never_answers_raises_instead_of_hanging() -> None:
    release = threading.Event()
    client = AnthropicClient.__new__(AnthropicClient)
    client.config = SimpleNamespace(timeout=0.05)
    client._client = SimpleNamespace(messages=SimpleNamespace(stream=lambda **kw: release.wait(5)))
    try:
        with pytest.raises(LLMError):
            client._create_with_deadline({})
    finally:
        release.set()
