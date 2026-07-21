"""Claude Code CLI adapter implementing the ``agora.llm.base.LLM`` protocol.

Wraps ``claude -p`` (headless / print mode) in a subprocess, requesting JSON
envelopes via ``--output-format json`` and parsing the ``result`` field
(confirmed against a live probe on claude 2.1.211: the envelope has
``type: "result"``, ``is_error: bool``, and ``result: str``).

Flag choices, confirmed against ``claude --help`` / ``claude -p --help`` on
this install:

- System prompt: ``--append-system-prompt <text>`` exists, so the system
  text is passed there rather than being prepended to the user prompt.
- No-tools, no-MCP isolation: this install has no ``--max-turns`` flag, so
  two flags are combined instead: ``--tools ""`` (disables the entire
  built-in tool set) and ``--strict-mcp-config`` with no ``--mcp-config``
  argument (so zero MCP servers are loaded, and no ambient MCP config from
  the user's settings leaks in). Together these guarantee the call cannot
  read files, run shell commands, or reach any MCP server; it is a pure
  text completion.
- Positional-argument safety: a literal ``--`` is inserted immediately
  before the prompt, as the last argv token before it, so a prompt whose
  first character is ``-`` can never be parsed as an option. Verified live
  on claude 2.1.211: ``claude -p --output-format json --model haiku
  --strict-mcp-config --tools "" -- '--not-a-flag say OK and nothing
  else'`` returns ``{"result": "OK", ...}`` instead of an "unknown option"
  error, confirming every other flag may precede ``--`` as long as it is
  the final argv token before the (now unambiguously positional) prompt.

Failures (nonzero exit, timeout, ``is_error: true``, or an empty result) are
retried up to two more times with 1s then 3s backoff before raising
``LLMError`` with a trimmed stderr excerpt.

When a project database connection is supplied and ``config.cache`` is
enabled, successful raw completions are stored read-through in the
``llm_cache`` table, keyed by the sha256 of ``model + NUL + system + NUL +
prompt``. ``complete_json`` shares this cache since it caches the raw text
returned by ``complete``, not the parsed JSON.
"""

from __future__ import annotations

import hashlib
import sqlite3
import subprocess
import threading
import time
from typing import Any

from agora.config import Config
from agora.llm.base import LLMError, check_required_keys, extract_json
from agora.types import utcnow

_JSON_INSTRUCTION = "Respond with ONLY valid JSON, no prose, no code fences."
_RETRY_DELAYS_S = (1.0, 3.0)


def _cache_key(model: str, system: str | None, prompt: str) -> str:
    """Compute the sha256 cache key for a completion request.

    Parameters
    ----------
    model : str
        Resolved Claude CLI model alias.
    system : str or None
        System prompt text, if any.
    prompt : str
        User prompt text.

    Returns
    -------
    str
        Hex sha256 digest used as the ``llm_cache.key`` primary key.
    """
    payload = f"{model}\x00{system or ''}\x00{prompt}".encode()
    return hashlib.sha256(payload).hexdigest()


class ClaudeCLI:
    """LLM adapter backed by the Claude Code CLI in headless print mode.

    Parameters
    ----------
    config : agora.config.Config
        Project configuration: binary path, timeout, model routing, and
        whether the read-through cache is enabled.
    conn : sqlite3.Connection or None, optional
        Project database connection. Required for caching; if omitted, or
        if ``config.cache`` is False, every call invokes the CLI directly.
    """

    def __init__(self, config: Config, conn: sqlite3.Connection | None = None) -> None:
        self.config = config
        self.conn = conn
        self._cache_enabled = bool(config.cache and conn is not None)
        self._cache_lock = threading.Lock()

    def _cache_get(self, key: str) -> str | None:
        """Look up a cached raw response by key, or return None on a miss."""
        if not self._cache_enabled:
            return None
        assert self.conn is not None
        with self._cache_lock:
            row = self.conn.execute(
                "SELECT response FROM llm_cache WHERE key = ?", (key,)
            ).fetchone()
        return row["response"] if row is not None else None

    def _cache_put(self, key: str, model: str, response: str) -> None:
        """Store a raw response in the cache, replacing any existing entry."""
        if not self._cache_enabled:
            return
        assert self.conn is not None
        with self._cache_lock:
            self.conn.execute(
                "INSERT OR REPLACE INTO llm_cache (key, model, response, created_at) "
                "VALUES (?, ?, ?, ?)",
                (key, model, response, utcnow()),
            )
            self.conn.commit()

    def _invoke(self, prompt: str, system: str | None, model: str) -> str:
        """Run one ``claude -p`` subprocess call and return the result text.

        Parameters
        ----------
        prompt : str
            User prompt text.
        system : str or None
            System prompt text, passed via ``--append-system-prompt``.
        model : str
            Claude CLI model alias to request.

        Returns
        -------
        str
            The ``result`` field of the parsed JSON envelope.

        Raises
        ------
        LLMError
            If the subprocess exits nonzero, times out, reports
            ``is_error: true``, returns an unparseable envelope, or an
            empty result.
        """
        args = [
            self.config.claude_bin,
            "-p",
            "--output-format",
            "json",
            "--model",
            model,
            "--strict-mcp-config",
            "--tools",
            "",
        ]
        if system:
            args += ["--append-system-prompt", system]
        args += ["--", prompt]
        try:
            proc = subprocess.run(
                args,
                capture_output=True,
                text=True,
                timeout=self.config.timeout,
            )
        except subprocess.TimeoutExpired as exc:
            raise LLMError(f"claude CLI timed out after {self.config.timeout}s") from exc

        if proc.returncode != 0:
            raise LLMError(f"claude CLI exited {proc.returncode}: {proc.stderr[:500]}")

        try:
            envelope = extract_json(proc.stdout)
        except LLMError as exc:
            raise LLMError(f"claude CLI returned unparseable output: {proc.stdout[:500]}") from exc

        if isinstance(envelope, dict) and envelope.get("is_error"):
            raise LLMError(f"claude CLI reported an error: {str(envelope)[:500]}")

        result = envelope.get("result") if isinstance(envelope, dict) else None
        if not result:
            raise LLMError(f"claude CLI returned an empty result: {proc.stdout[:500]}")
        return result

    def complete(self, prompt: str, *, system: str | None = None, role: str = "default") -> str:
        """Return the raw text completion for ``prompt``.

        Parameters
        ----------
        prompt : str
            User prompt text.
        system : str or None, optional
            System prompt text, appended via ``--append-system-prompt``.
        role : str, optional
            Role used to resolve the model via ``Config.model_for``.

        Returns
        -------
        str
            The completion text.

        Raises
        ------
        LLMError
            If the call fails after retries.
        """
        model = self.config.model_for(role)
        key = _cache_key(model, system, prompt)
        cached = self._cache_get(key)
        if cached is not None:
            return cached

        last_error: LLMError | None = None
        attempts = 1 + len(_RETRY_DELAYS_S)
        for attempt in range(attempts):
            try:
                result = self._invoke(prompt, system, model)
            except LLMError as exc:
                last_error = exc
                if attempt < len(_RETRY_DELAYS_S):
                    time.sleep(_RETRY_DELAYS_S[attempt])
                continue
            self._cache_put(key, model, result)
            return result

        assert last_error is not None
        raise last_error

    def complete_json(
        self,
        prompt: str,
        *,
        system: str | None = None,
        role: str = "default",
        required_keys: tuple[str, ...] = (),
    ) -> Any:
        """Return parsed JSON output, validating ``required_keys`` on dicts.

        Parameters
        ----------
        prompt : str
            User prompt text; a strict JSON-only instruction is appended.
        system : str or None, optional
            System prompt text.
        role : str, optional
            Role used to resolve the model via ``Config.model_for``.
        required_keys : tuple of str, optional
            Keys that must be present if the parsed value is a dict.

        Returns
        -------
        Any
            The parsed JSON value.

        Raises
        ------
        LLMError
            If the response is not valid JSON, or is missing required keys,
            even after one corrective retry.
        """
        json_prompt = f"{prompt}\n\n{_JSON_INSTRUCTION}"
        raw = self.complete(json_prompt, system=system, role=role)
        try:
            value = extract_json(raw)
            check_required_keys(value, required_keys)
        except LLMError as exc:
            retry_prompt = (
                f"{json_prompt}\n\nYour previous response was invalid: {exc}. "
                "Return only corrected JSON."
            )
            raw = self.complete(retry_prompt, system=system, role=role)
            value = extract_json(raw)
            check_required_keys(value, required_keys)
        return value
