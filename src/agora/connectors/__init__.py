"""Evidence connectors: pull raw source material into Evidence items.

Each connector maps external content into :class:`agora.types.Evidence`
without touching the database; callers pass the results to
:class:`agora.store.evidence.EvidenceStore.add`.
"""

from __future__ import annotations

from agora.connectors.files import ingest_paths
from agora.connectors.github import search_github
from agora.connectors.hackernews import search_hn
from agora.connectors.reddit import search_reddit

__all__ = ["ingest_paths", "search_hn", "search_reddit", "search_github"]
