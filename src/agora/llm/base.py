"""LLM protocol, JSON extraction, and the scripted FakeLLM used in tests.

Every pipeline function takes an ``LLM`` (protocol) so tests never touch the
Claude CLI. ``role`` selects a model via ``Config.models`` routing; adapters
map unknown roles to ``default``.
"""

from __future__ import annotations

import json
import re
import threading
from collections.abc import Sequence
from typing import Any, Protocol, runtime_checkable


class LLMError(RuntimeError):
    """Raised when an LLM call fails or returns unusable output."""


@runtime_checkable
class LLM(Protocol):
    """Minimal completion interface used by every pipeline module."""

    def complete(self, prompt: str, *, system: str | None = None, role: str = "default") -> str:
        """Return the raw text completion for ``prompt``."""
        ...

    def complete_json(
        self,
        prompt: str,
        *,
        system: str | None = None,
        role: str = "default",
        required_keys: Sequence[str] = (),
    ) -> Any:
        """Return parsed JSON output, validating ``required_keys`` on dicts."""
        ...


_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL)


def extract_json(text: str) -> Any:
    """Parse JSON out of an LLM response, tolerating fences and prose.

    Parameters
    ----------
    text : str
        Raw model output that should contain one JSON value.

    Returns
    -------
    Any
        The parsed JSON value.

    Raises
    ------
    LLMError
        If no parseable JSON value is found.
    """
    candidates: list[str] = [text.strip()]
    candidates.extend(m.group(1).strip() for m in _FENCE_RE.finditer(text))
    for opener, closer in (("{", "}"), ("[", "]")):
        start, end = text.find(opener), text.rfind(closer)
        if start != -1 and end > start:
            candidates.append(text[start : end + 1])
    for candidate in candidates:
        try:
            return json.loads(candidate)
        except (json.JSONDecodeError, ValueError):
            continue
    raise LLMError(f"no parseable JSON in response: {text[:200]!r}")


def check_required_keys(value: Any, required_keys: Sequence[str]) -> None:
    """Raise ``LLMError`` if ``value`` is a dict missing any required key."""
    if required_keys and isinstance(value, dict):
        missing = [k for k in required_keys if k not in value]
        if missing:
            raise LLMError(f"JSON response missing keys {missing}")


class FakeLLM:
    """Scripted LLM for tests: returns queued responses in FIFO order.

    Every call is recorded in ``calls`` as
    ``{"prompt": ..., "system": ..., "role": ...}`` for assertions.
    """

    def __init__(self, responses: Sequence[str] | None = None) -> None:
        self.responses: list[str] = list(responses or [])
        self.calls: list[dict[str, Any]] = []
        self._lock = threading.Lock()

    def push(self, *responses: str) -> None:
        """Queue additional canned responses."""
        self.responses.extend(responses)

    def complete(self, prompt: str, *, system: str | None = None, role: str = "default") -> str:
        with self._lock:
            self.calls.append({"prompt": prompt, "system": system, "role": role})
            if not self.responses:
                raise AssertionError(f"FakeLLM exhausted; last prompt: {prompt[:120]!r}")
            return self.responses.pop(0)

    def complete_with_images(
        self,
        prompt: str,
        images: list[dict[str, str]],
        *,
        system: str | None = None,
        role: str = "default",
    ) -> str:
        """Record the images on the call, then answer like ``complete``."""
        text = self.complete(prompt, system=system, role=role)
        self.calls[-1]["images"] = [dict(image) for image in images]
        return text

    def complete_json(
        self,
        prompt: str,
        *,
        system: str | None = None,
        role: str = "default",
        required_keys: Sequence[str] = (),
    ) -> Any:
        value = extract_json(self.complete(prompt, system=system, role=role))
        check_required_keys(value, required_keys)
        return value


def supports_vision(llm: Any) -> bool:
    """True when the backend can show images to the model (the API client can; the CLI cannot)."""
    return callable(getattr(llm, "complete_with_images", None))
