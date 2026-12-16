"""Anthropic Messages API adapter implementing the ``agora.llm.base.LLM`` protocol.

This is a drop-in alternative to :class:`agora.llm.claude.ClaudeCLI` that talks
to the Anthropic Messages API directly instead of shelling out to ``claude -p``.
It exists to remove per-call CLI cold-start latency when an API key is present.

.. warning::

   This adapter is **not verified against a live Anthropic API**. The
   environment it was written in has no ``ANTHROPIC_API_KEY`` and the
   ``anthropic`` package is not installed, so it is exercised only through
   unit tests with a mocked client. Treat live behaviour as unconfirmed.

Activation and requirements
---------------------------
- Requires the ``anthropic`` package: ``pip install "agora[api]"``.
- Requires ``ANTHROPIC_API_KEY`` to be set in the environment.
- Selected automatically by :func:`agora.llm.make_llm` when both conditions
  hold; otherwise ``make_llm`` returns the CLI adapter, so default behaviour
  is unchanged.

Model routing reuses the CLI aliases (``haiku`` / ``sonnet`` / ``opus``) that
``Config.model_for(role)`` returns and maps them to full API model ids via
``Config.api_model_for(role)`` (see ``DEFAULT_API_MODEL_IDS`` and the optional
``api_models`` override in :mod:`agora.config`).

The read-through ``llm_cache`` is shared with the CLI adapter: it uses the same
``_cache_key`` scheme (``sha256(model + NUL + system + NUL + prompt)``) and the
same table, so cache semantics and thread-safety match ClaudeCLI. Retry and
corrective-JSON-retry behaviour also mirror ClaudeCLI. Prompt caching is applied
by tagging the system prompt block with ``cache_control: {type: 'ephemeral'}``
so repeated calls sharing a system prefix earn the cached-read discount.
"""

from __future__ import annotations

import hashlib
import os
import sqlite3
import threading
import time
from typing import Any

from agora.config import Config
from agora.llm.base import LLMError, check_required_keys, extract_json
from agora.llm.claude import _JSON_INSTRUCTION, _RETRY_DELAYS_S, _cache_key
from agora.types import utcnow

_MISSING_PACKAGE_MSG = (
    "AnthropicClient requires the 'anthropic' package and ANTHROPIC_API_KEY. "
    'Install it with pip install "agora[api]" and set ANTHROPIC_API_KEY.'
)
# Current models think before answering by default, and thinking tokens count
# against max_tokens, so long JSON deliverables need headroom. Calls are streamed,
# so this can be well above what a plain request could wait for.
_MAX_TOKENS = 32000


class LLMTruncatedError(LLMError):
    """Raised when a response stopped at ``max_tokens``; retrying will not help."""


class AnthropicClient:
    """LLM adapter backed by the Anthropic Messages API.

    Not verified against a live API: unit-tested only, with the ``anthropic``
    client mocked. Requires ``ANTHROPIC_API_KEY`` and the ``anthropic`` package
    (``pip install "agora[api]"``); it is normally activated via
    :func:`agora.llm.make_llm`.

    Parameters
    ----------
    config : agora.config.Config
        Project configuration: model routing, timeout, and cache toggle.
    conn : sqlite3.Connection or None, optional
        Project database connection. Required for caching; if omitted, or if
        ``config.cache`` is False, every call hits the API directly.

    Raises
    ------
    LLMError
        If the ``anthropic`` package cannot be imported, naming the
        ``pip install "agora[api]"`` and ANTHROPIC_API_KEY requirement.
    """

    def __init__(self, config: Config, conn: sqlite3.Connection | None = None) -> None:
        try:
            import anthropic
        except ImportError as exc:
            raise LLMError(_MISSING_PACKAGE_MSG) from exc

        self.config = config
        self.conn = conn
        self._cache_enabled = bool(config.cache and conn is not None)
        self._cache_lock = threading.Lock()
        self._client = anthropic.Anthropic(
            api_key=os.environ.get("ANTHROPIC_API_KEY"), timeout=config.timeout, max_retries=1
        )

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

    def _create_with_deadline(self, kwargs: dict[str, Any]) -> Any:
        """Make the call, giving up at a hard deadline.

        A connection can go silent and leave a read waiting forever, which once
        froze a whole research run. The call runs in a daemon thread so a dead
        socket can never hold the pipeline; callers see an ordinary LLMError.
        """
        outcome: dict[str, Any] = {}

        def call() -> None:
            try:
                # Streamed: a long, silent wait while the model thinks is what
                # lets a connection die unnoticed. Data keeps it alive.
                with self._client.messages.stream(**kwargs) as stream:
                    outcome["response"] = stream.get_final_message()
            except Exception as exc:  # noqa: BLE001 - reported to the caller below
                outcome["error"] = exc

        worker = threading.Thread(target=call, daemon=True, name="agora-llm-call")
        worker.start()
        # Room for the client's own timeout and its one retry.
        worker.join(self.config.timeout * 2 + (30 if self.config.timeout > 1 else 0))
        if worker.is_alive():
            raise LLMError(f"anthropic API call gave no answer in {self.config.timeout * 2:.0f}s")
        if "error" in outcome:
            raise LLMError(f"anthropic API call failed: {outcome['error']}") from outcome["error"]
        return outcome["response"]

    def _invoke(self, prompt: str | list[dict[str, Any]], system: str | None, model: str) -> str:
        """Run one Anthropic Messages API call and return the response text.

        Parameters
        ----------
        prompt : str or list of dict
            User prompt text, or a list of content blocks (images then text).
        system : str or None
            System prompt text. When present it is sent as a single text block
            tagged ``cache_control: {type: 'ephemeral'}`` for prompt caching.
        model : str
            Full Anthropic API model id to request.

        Returns
        -------
        str
            The concatenated text of the response content blocks.

        Raises
        ------
        LLMTruncatedError
            If the response stopped at ``max_tokens`` (cut off mid-answer).
        LLMError
            If the API call raises, or the response has no text content.
        """
        kwargs: dict[str, Any] = {
            "model": model,
            "max_tokens": _MAX_TOKENS,
            "messages": [{"role": "user", "content": prompt}],
        }
        if system:
            kwargs["system"] = [
                {"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}
            ]
        response = self._create_with_deadline(kwargs)

        if getattr(response, "stop_reason", None) == "max_tokens":
            raise LLMTruncatedError(
                f"the model's answer was cut off at the {_MAX_TOKENS}-token output limit; "
                "the request was too large for one call"
            )
        parts = [
            block.text
            for block in getattr(response, "content", [])
            if getattr(block, "type", None) == "text"
        ]
        text = "".join(parts).strip()
        if not text:
            raise LLMError(f"anthropic API returned an empty result: {response!r}")
        return text

    def complete(self, prompt: str, *, system: str | None = None, role: str = "default") -> str:
        """Return the raw text completion for ``prompt``.

        Parameters
        ----------
        prompt : str
            User prompt text.
        system : str or None, optional
            System prompt text, sent as a cached system block.
        role : str, optional
            Role used to resolve the API model via ``Config.api_model_for``.

        Returns
        -------
        str
            The completion text.

        Raises
        ------
        LLMError
            If the call fails after retries.
        """
        model = self.config.api_model_for(role)
        key = _cache_key(model, system, prompt)
        cached = self._cache_get(key)
        if cached is not None:
            return cached

        last_error: LLMError | None = None
        attempts = 1 + len(_RETRY_DELAYS_S)
        for attempt in range(attempts):
            try:
                result = self._invoke(prompt, system, model)
            except LLMTruncatedError:
                raise  # the same request would be cut off again; never cached
            except LLMError as exc:
                last_error = exc
                if attempt < len(_RETRY_DELAYS_S):
                    time.sleep(_RETRY_DELAYS_S[attempt])
                continue
            self._cache_put(key, model, result)
            return result

        assert last_error is not None
        raise last_error

    def complete_with_images(
        self,
        prompt: str,
        images: list[dict[str, str]],
        *,
        system: str | None = None,
        role: str = "default",
    ) -> str:
        """Return the text completion for ``prompt`` shown alongside images.

        Parameters
        ----------
        prompt : str
            User prompt text, sent after the images.
        images : list of dict
            Each ``{"media_type": "image/png", "data": "<base64>"}``. Sent
            as image content blocks so the model sees the pictures.
        system : str or None, optional
            System prompt text, sent as a cached system block.
        role : str, optional
            Role used to resolve the API model via ``Config.api_model_for``.

        Returns
        -------
        str
            The completion text. Cached like a text call, with the image
            bytes folded into the cache key.
        """
        model = self.config.api_model_for(role)
        digest = hashlib.sha256()
        for image in images:
            digest.update(image.get("media_type", "").encode("utf-8"))
            digest.update(image.get("data", "").encode("utf-8"))
        key = _cache_key(model, system, f"{prompt}\n<<images {digest.hexdigest()}>>")
        cached = self._cache_get(key)
        if cached is not None:
            return cached
        content: list[dict[str, Any]] = [
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": image["media_type"],
                    "data": image["data"],
                },
            }
            for image in images
        ]
        content.append({"type": "text", "text": prompt})
        last_error: LLMError | None = None
        attempts = 1 + len(_RETRY_DELAYS_S)
        for attempt in range(attempts):
            try:
                result = self._invoke(content, system, model)
            except LLMTruncatedError:
                raise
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
            Role used to resolve the API model via ``Config.api_model_for``.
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
