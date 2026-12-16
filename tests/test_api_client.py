"""Tests for the Anthropic API adapter and the make_llm selector.

The ``anthropic`` package is never required: a fake module is injected into
``sys.modules`` so the lazy import inside ``AnthropicClient.__init__`` resolves
to it. This mirrors how the real client would be constructed without touching
a live API.
"""

from __future__ import annotations

import sqlite3
import sys
import types
from typing import Any

import pytest

from agora.config import Config
from agora.llm import AnthropicClient, ClaudeCLI, make_llm
from agora.llm.api_client import LLMTruncatedError
from agora.llm.base import LLM, LLMError


class _TextBlock:
    """Minimal stand-in for an Anthropic text content block."""

    def __init__(self, text: str) -> None:
        self.type = "text"
        self.text = text


class _Response:
    """Minimal stand-in for a Messages.create response object."""

    def __init__(self, text: str, stop_reason: str = "end_turn") -> None:
        self.content = [_TextBlock(text)]
        self.stop_reason = stop_reason


def _make_fake_anthropic(
    responses: list[str] | None = None,
    errors: list[Exception] | None = None,
) -> types.ModuleType:
    """Build a fake ``anthropic`` module scripted with canned responses.

    Parameters
    ----------
    responses : list of str or None
        Texts returned by successive ``messages.create`` calls.
    errors : list of Exception or None
        Optional per-call exceptions; a non-None entry raises instead of
        returning the corresponding response.

    Returns
    -------
    types.ModuleType
        A module exposing ``Anthropic`` and a ``_state`` dict recording calls.
    """
    module = types.ModuleType("anthropic")
    state: dict[str, Any] = {
        "responses": list(responses or []),
        "errors": list(errors or []),
        "calls": [],
        "init_kwargs": [],
    }

    class _Messages:
        def create(self, **kwargs: Any) -> _Response:
            state["calls"].append(kwargs)
            if state["errors"]:
                err = state["errors"].pop(0)
                if err is not None:
                    raise err
            response = state["responses"].pop(0)
            if isinstance(response, _Response):
                return response
            return _Response(response)

        def stream(self, **kwargs: Any) -> Any:
            messages = self

            class _Stream:
                def __enter__(self) -> Any:
                    return self

                def __exit__(self, *exc: Any) -> None:
                    return None

                def get_final_message(self) -> _Response:
                    return messages.create(**kwargs)

            return _Stream()

    class Anthropic:
        def __init__(self, **kwargs: Any) -> None:
            state["init_kwargs"].append(kwargs)
            self.messages = _Messages()

    module.Anthropic = Anthropic  # type: ignore[attr-defined]
    module._state = state  # type: ignore[attr-defined]
    return module


def _config(tmp_path, cache: bool = True) -> Config:
    """Build a minimal Config pointed at a scratch project directory."""
    return Config(project_dir=tmp_path, claude_bin="claude", timeout=5.0, cache=cache)


def _install_fake(monkeypatch: pytest.MonkeyPatch, module: types.ModuleType) -> None:
    """Register a fake ``anthropic`` module for the duration of a test."""
    monkeypatch.setitem(sys.modules, "anthropic", module)


def test_make_llm_defaults_to_claude_without_key(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """With no ANTHROPIC_API_KEY, make_llm returns the CLI adapter unchanged."""
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    llm = make_llm(_config(tmp_path))
    assert isinstance(llm, ClaudeCLI)


def test_make_llm_selects_api_client_with_key_and_package(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With a key set and anthropic importable, make_llm returns the API client."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    _install_fake(monkeypatch, _make_fake_anthropic())
    llm = make_llm(_config(tmp_path))
    assert isinstance(llm, AnthropicClient)


def test_make_llm_falls_back_when_key_but_no_package(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A key without an importable anthropic package still yields ClaudeCLI."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    monkeypatch.setitem(sys.modules, "anthropic", None)
    llm = make_llm(_config(tmp_path))
    assert isinstance(llm, ClaudeCLI)


def test_protocol_compatible(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """AnthropicClient structurally satisfies the LLM protocol."""
    _install_fake(monkeypatch, _make_fake_anthropic())
    client = AnthropicClient(_config(tmp_path))
    assert isinstance(client, LLM)


def test_missing_package_raises_actionable_error(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Constructing the client without the package names the install extra and key."""
    monkeypatch.setitem(sys.modules, "anthropic", None)
    with pytest.raises(LLMError) as excinfo:
        AnthropicClient(_config(tmp_path))
    message = str(excinfo.value)
    assert 'pip install "agora[api]"' in message
    assert "ANTHROPIC_API_KEY" in message


def test_complete_returns_text_and_writes_cache(
    tmp_path, monkeypatch: pytest.MonkeyPatch, conn: sqlite3.Connection
) -> None:
    """complete returns the response text and stores it in llm_cache."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    module = _make_fake_anthropic(responses=["hello world"])
    _install_fake(monkeypatch, module)

    client = AnthropicClient(_config(tmp_path), conn=conn)
    result = client.complete("say hi", system="be terse", role="analyst")

    assert result == "hello world"
    row = conn.execute("SELECT model, response FROM llm_cache").fetchone()
    assert row["response"] == "hello world"
    assert row["model"] == "claude-sonnet-5-5"

    # System prompt is sent as a cached ephemeral block.
    system_blocks = module._state["calls"][0]["system"]  # type: ignore[attr-defined]
    assert system_blocks == [
        {"type": "text", "text": "be terse", "cache_control": {"type": "ephemeral"}}
    ]

    # A second identical call is served from cache without a new API call.
    again = client.complete("say hi", system="be terse", role="analyst")
    assert again == "hello world"
    assert len(module._state["calls"]) == 1  # type: ignore[attr-defined]


def test_alias_maps_to_api_model_id(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Role -> CLI alias -> full API model id mapping is applied per call."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    module = _make_fake_anthropic(responses=["a", "b", "c"])
    _install_fake(monkeypatch, module)

    config = _config(tmp_path, cache=False)
    config.models.update({"writer": "opus", "moderator": "haiku"})
    client = AnthropicClient(config)

    client.complete("p1", role="analyst")  # sonnet
    client.complete("p2", role="writer")  # opus
    client.complete("p3", role="moderator")  # haiku

    models = [call["model"] for call in module._state["calls"]]  # type: ignore[attr-defined]
    assert models == ["claude-sonnet-5-5", "claude-opus-5-5", "claude-haiku-5-5"]


def test_api_model_override_from_config(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """An api_models override changes the resolved API model id."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    module = _make_fake_anthropic(responses=["x"])
    _install_fake(monkeypatch, module)

    config = _config(tmp_path, cache=False)
    config.api_models["sonnet"] = "claude-sonnet-9-override"
    client = AnthropicClient(config)
    client.complete("p", role="analyst")

    assert module._state["calls"][0]["model"] == "claude-sonnet-9-override"  # type: ignore[attr-defined]


def test_complete_json_parses_and_corrective_retry(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Invalid JSON triggers one corrective retry, then parses successfully."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    module = _make_fake_anthropic(responses=["not json at all", '{"ok": true}'])
    _install_fake(monkeypatch, module)

    client = AnthropicClient(_config(tmp_path, cache=False))
    value = client.complete_json("give me json", required_keys=("ok",))

    assert value == {"ok": True}
    assert len(module._state["calls"]) == 2  # type: ignore[attr-defined]


def test_complete_json_raises_when_still_invalid(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A retry that is also invalid raises LLMError."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    module = _make_fake_anthropic(responses=["nope", "still nope"])
    _install_fake(monkeypatch, module)

    client = AnthropicClient(_config(tmp_path, cache=False))
    with pytest.raises(LLMError):
        client.complete_json("give me json")
    assert len(module._state["calls"]) == 2  # type: ignore[attr-defined]


def test_complete_retries_transient_api_error(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A transient API exception is retried and a later success is returned."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    module = _make_fake_anthropic(
        responses=["recovered"], errors=[RuntimeError("rate limit"), None]
    )
    _install_fake(monkeypatch, module)

    sleeps: list[float] = []
    monkeypatch.setattr("agora.llm.api_client.time.sleep", lambda s: sleeps.append(s))

    client = AnthropicClient(_config(tmp_path, cache=False))
    assert client.complete("p") == "recovered"
    assert len(module._state["calls"]) == 2  # type: ignore[attr-defined]
    assert sleeps == [1.0]


def test_empty_response_raises_after_retries(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A response with no text content raises LLMError after exhausting retries."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    module = _make_fake_anthropic(responses=["", "", ""])
    _install_fake(monkeypatch, module)
    monkeypatch.setattr("agora.llm.api_client.time.sleep", lambda s: None)

    client = AnthropicClient(_config(tmp_path, cache=False))
    with pytest.raises(LLMError):
        client.complete("p")
    assert len(module._state["calls"]) == 3  # type: ignore[attr-defined]


def test_requests_leave_room_for_thinking(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """max_tokens leaves headroom: thinking tokens share the output budget."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    module = _make_fake_anthropic(responses=["ok"])
    _install_fake(monkeypatch, module)

    AnthropicClient(_config(tmp_path, cache=False)).complete("p")
    assert module._state["calls"][0]["max_tokens"] == 32000  # type: ignore[attr-defined]


def test_truncated_response_fails_fast_and_is_not_cached(
    tmp_path, monkeypatch: pytest.MonkeyPatch, conn: sqlite3.Connection
) -> None:
    """A max_tokens stop raises a clear error with no retry and no cache row."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    cut_off = _Response('{"markdown":"## Governing Thought\\n\\nDyson', stop_reason="max_tokens")
    module = _make_fake_anthropic(responses=[cut_off, "never reached"])
    _install_fake(monkeypatch, module)
    monkeypatch.setattr("agora.llm.api_client.time.sleep", lambda s: None)

    client = AnthropicClient(_config(tmp_path), conn=conn)
    with pytest.raises(LLMTruncatedError, match="cut off"):
        client.complete_json("write a long deliverable", role="writer")
    assert len(module._state["calls"]) == 1  # type: ignore[attr-defined]
    assert conn.execute("SELECT COUNT(*) FROM llm_cache").fetchone()[0] == 0


def test_complete_with_images_sends_image_blocks_and_caches(
    tmp_path, monkeypatch: pytest.MonkeyPatch, conn: sqlite3.Connection
) -> None:
    """Images go first as base64 blocks, the text last, and the reply is cached by image too."""
    from agora.llm.base import supports_vision

    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    module = _make_fake_anthropic(responses=['{"answers": {"rating": 4}}', "second"])
    _install_fake(monkeypatch, module)
    client = AnthropicClient(_config(tmp_path), conn=conn)
    assert supports_vision(client)
    assert not supports_vision(ClaudeCLI(_config(tmp_path), conn=conn))

    image = {"media_type": "image/png", "data": "QUJD"}
    result = client.complete_with_images("rate it", [image], system="be you", role="respondent")
    assert result == '{"answers": {"rating": 4}}'
    content = module._state["calls"][0]["messages"][0]["content"]  # type: ignore[attr-defined]
    assert content[0] == {
        "type": "image",
        "source": {"type": "base64", "media_type": "image/png", "data": "QUJD"},
    }
    assert content[1] == {"type": "text", "text": "rate it"}
    assert module._state["calls"][0]["model"] == "claude-haiku-5-5"  # type: ignore[attr-defined]

    # Same prompt with the same image is a cache hit; a different image is not.
    again = client.complete_with_images("rate it", [image], system="be you", role="respondent")
    assert again == result
    assert len(module._state["calls"]) == 1  # type: ignore[attr-defined]
    other = client.complete_with_images(
        "rate it", [{"media_type": "image/png", "data": "REVG"}], system="be you", role="respondent"
    )
    assert other == "second"
    assert len(module._state["calls"]) == 2  # type: ignore[attr-defined]
