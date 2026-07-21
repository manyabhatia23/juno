"""Bounded thread-pool helpers for parallelizing independent LLM calls.

Every ``claude -p`` call is an independent OS subprocess, so the pipeline can
run independent calls (per-persona calibration, per-run thematic coding,
per-persona interviews, per-source social fetches) concurrently for a large
wall-clock win with no API key and no new dependencies. The project database
connection is opened with ``check_same_thread=False`` and cache access is
lock-guarded (see ``agora.llm.claude.ClaudeCLI``), so a single ``LLM`` instance
is safe to call from multiple worker threads.

Concurrency is bounded by ``AGORA_MAX_WORKERS`` (default 6) to respect local
memory (each Claude CLI process is a few hundred MB) and provider rate limits.
Set ``AGORA_MAX_WORKERS=1`` to force deterministic serial execution (used by
tests that script a shared ``FakeLLM``).
"""

from __future__ import annotations

import os
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from typing import TypeVar

T = TypeVar("T")
R = TypeVar("R")

DEFAULT_MAX_WORKERS = 6


def default_workers() -> int:
    """Return the configured worker ceiling from ``AGORA_MAX_WORKERS``.

    Returns
    -------
    int
        The parsed positive worker count, or :data:`DEFAULT_MAX_WORKERS` when
        the variable is unset or malformed.
    """
    raw = os.environ.get("AGORA_MAX_WORKERS")
    if raw is None:
        return DEFAULT_MAX_WORKERS
    try:
        value = int(raw)
    except ValueError:
        return DEFAULT_MAX_WORKERS
    return value if value >= 1 else 1


def parallel_map(
    func: Callable[[T], R],
    items: Sequence[T],
    *,
    workers: int | None = None,
) -> list[R]:
    """Apply ``func`` to each item concurrently, preserving input order.

    The first exception raised by any worker propagates once all submitted
    work settles, so a failure surfaces rather than being swallowed. With one
    effective worker (a single item, or ``workers=1``) execution is serial and
    order-identical to a plain loop, which keeps scripted-``FakeLLM`` tests
    deterministic.

    Parameters
    ----------
    func : Callable
        Function applied to each item. Must be safe to call from a worker
        thread (the LLM adapter's cache access is lock-guarded).
    items : Sequence
        Input items; results are returned in the same order.
    workers : int or None, optional
        Maximum concurrent workers. Defaults to :func:`default_workers`,
        clamped to the item count.

    Returns
    -------
    list
        Results aligned to ``items`` order.
    """
    items = list(items)
    if not items:
        return []
    limit = workers if workers is not None else default_workers()
    limit = max(1, min(limit, len(items)))
    if limit == 1:
        return [func(item) for item in items]
    with ThreadPoolExecutor(max_workers=limit) as executor:
        return list(executor.map(func, items))
