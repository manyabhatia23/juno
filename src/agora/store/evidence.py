"""SQLite-backed store for :class:`agora.types.Evidence` rows.

Evidence is deduplicated on ingest using a sha1 content hash of
``(source_type, url, text)`` stashed in ``meta["content_hash"]``, so repeated
ingestion of the same source material is a no-op.
"""

from __future__ import annotations

import hashlib
import sqlite3
from collections.abc import Iterable

from agora.store.db import json_dumps, json_loads
from agora.types import Evidence, new_id


def _content_hash(source_type: str, url: str | None, text: str) -> str:
    """Compute a stable dedupe hash for one piece of evidence.

    Parameters
    ----------
    source_type : str
        The evidence source type, e.g. ``"upload"`` or ``"hackernews"``.
    url : str or None
        The source URL, if any.
    text : str
        The evidence body text.

    Returns
    -------
    str
        Hex-encoded sha1 digest of ``source_type``, ``url`` (or empty
        string), and ``text``.
    """
    payload = "\x1f".join([source_type, url or "", text])
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()


def _row_to_evidence(row: sqlite3.Row) -> Evidence:
    """Convert a raw ``evidence`` table row into an :class:`Evidence`.

    Parameters
    ----------
    row : sqlite3.Row
        A row from the ``evidence`` table.

    Returns
    -------
    Evidence
        The reconstructed evidence item.
    """
    return Evidence(
        id=row["id"],
        source_type=row["source_type"],
        text=row["text"],
        url=row["url"],
        title=row["title"],
        author_kind=row["author_kind"],
        license_tier=row["license_tier"],
        captured_at=row["captured_at"],
        meta=json_loads(row["meta"], {}),
    )


class EvidenceStore:
    """CRUD and search access to the ``evidence`` table.

    Parameters
    ----------
    conn : sqlite3.Connection
        An open connection with the Agora schema applied.
    """

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def _existing_hashes(self) -> set[str]:
        """Load the content hashes of every row already stored.

        Returns
        -------
        set of str
            Content hashes found in each row's ``meta["content_hash"]``.
        """
        hashes: set[str] = set()
        rows = self._conn.execute("SELECT meta FROM evidence").fetchall()
        for row in rows:
            meta = json_loads(row["meta"], {})
            content_hash = meta.get("content_hash")
            if content_hash:
                hashes.add(content_hash)
        return hashes

    def add(self, items: Iterable[Evidence]) -> int:
        """Insert evidence items, skipping duplicates by content hash.

        Parameters
        ----------
        items : iterable of Evidence
            Items to insert. Items with an empty ``id`` are assigned a new
            id with the ``"ev"`` prefix.

        Returns
        -------
        int
            The number of items actually inserted.
        """
        existing_hashes = self._existing_hashes()
        inserted = 0
        for item in items:
            content_hash = _content_hash(item.source_type, item.url, item.text)
            if content_hash in existing_hashes:
                continue
            existing_hashes.add(content_hash)

            item_id = item.id or new_id("ev")
            meta = dict(item.meta)
            meta["content_hash"] = content_hash

            self._conn.execute(
                """
                INSERT INTO evidence
                    (id, source_type, url, title, author_kind, license_tier,
                     captured_at, text, meta)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item_id,
                    item.source_type,
                    item.url,
                    item.title,
                    item.author_kind,
                    item.license_tier,
                    item.captured_at,
                    item.text,
                    json_dumps(meta),
                ),
            )
            inserted += 1

        self._conn.commit()
        return inserted

    def get(self, evidence_id: str) -> Evidence | None:
        """Fetch a single evidence item by id.

        Parameters
        ----------
        evidence_id : str
            The evidence id to look up.

        Returns
        -------
        Evidence or None
            The matching item, or ``None`` if no row has that id.
        """
        row = self._conn.execute("SELECT * FROM evidence WHERE id = ?", (evidence_id,)).fetchone()
        if row is None:
            return None
        return _row_to_evidence(row)

    def search(self, query: str, limit: int = 20) -> list[Evidence]:
        """Search evidence by whitespace-separated terms, ranked by matches.

        Each term is matched case-insensitively against ``text`` and
        ``title``. Results are ranked by the number of terms that matched,
        descending, then by ``captured_at`` descending.

        Parameters
        ----------
        query : str
            Whitespace-separated search terms.
        limit : int, optional
            Maximum number of results to return, by default 20.

        Returns
        -------
        list of Evidence
            Matching evidence items, best matches first.
        """
        terms = query.split()
        if not terms:
            return []

        rows = self._conn.execute("SELECT * FROM evidence").fetchall()
        scored: list[tuple[int, str, sqlite3.Row]] = []
        for row in rows:
            text = (row["text"] or "").lower()
            title = (row["title"] or "").lower()
            score = sum(1 for term in terms if term.lower() in text or term.lower() in title)
            if score > 0:
                scored.append((score, row["captured_at"] or "", row))

        scored.sort(key=lambda entry: (entry[0], entry[1]), reverse=True)
        return [_row_to_evidence(row) for _, _, row in scored[:limit]]

    def recent(self, limit: int = 20) -> list[Evidence]:
        """Fetch the most recently captured evidence items.

        Parameters
        ----------
        limit : int, optional
            Maximum number of results to return, by default 20.

        Returns
        -------
        list of Evidence
            Items ordered by ``captured_at`` descending.
        """
        rows = self._conn.execute(
            "SELECT * FROM evidence ORDER BY captured_at DESC LIMIT ?", (limit,)
        ).fetchall()
        return [_row_to_evidence(row) for row in rows]

    def count(self) -> int:
        """Count all stored evidence items.

        Returns
        -------
        int
            The total number of rows in the ``evidence`` table.
        """
        row = self._conn.execute("SELECT COUNT(*) AS n FROM evidence").fetchone()
        return int(row["n"])
