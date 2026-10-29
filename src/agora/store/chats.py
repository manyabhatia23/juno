"""SQLite persistence for free-form persona chats.

Each row of the ``chats`` table is one turn: ``(chat_id, turn_index)`` is the
key, ``role`` is ``"moderator"`` (the person asking) or ``"persona"``, and
``evidence_ids`` records the evidence a persona reply was grounded in. A
persona can have many conversations; the newest one (by its first turn) is the
one ``agora chat`` resumes. Every write commits immediately so a chat that is
interrupted mid-way keeps every turn already exchanged.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from agora.store.db import json_dumps, json_loads
from agora.store.evidence import EvidenceStore
from agora.types import new_id, utcnow


def reply_evidence_ids(conn: sqlite3.Connection, basis: dict[str, list[str]]) -> list[str]:
    """Merge a reply's grounding and cited ids, keeping only stored evidence.

    Parameters
    ----------
    conn : sqlite3.Connection
        Project connection used to check each id exists.
    basis : dict
        ``{"grounding": [...], "cited": [...]}`` from
        :func:`agora.pipeline.interview.chat_reply`.

    Returns
    -------
    list of str
        Grounding ids then cited ids, deduplicated, unknown ids dropped so a
        hallucinated ``[E:...]`` tag is never shown as a source.
    """
    store = EvidenceStore(conn)
    merged = dict.fromkeys([*basis.get("grounding", []), *basis.get("cited", [])])
    return [evidence_id for evidence_id in merged if store.get(evidence_id) is not None]


class ChatStore:
    """Append and read persisted persona chat turns."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        """Bind the store to an open connection with the schema applied."""
        self.conn = conn

    def new_chat_id(self) -> str:
        """Return a fresh conversation id (no row is written until a turn is)."""
        return new_id("cht")

    def latest_chat_id(self, persona_id: str) -> str | None:
        """Return the id of the persona's most recently started chat, or None.

        Parameters
        ----------
        persona_id : str
            Persona whose chats are searched.

        Returns
        -------
        str or None
            The chat whose first turn is newest, or ``None`` if none exist.
        """
        row = self.conn.execute(
            "SELECT chat_id FROM chats WHERE persona_id = ? AND turn_index = 0 "
            "ORDER BY created_at DESC, rowid DESC LIMIT 1",
            (persona_id,),
        ).fetchone()
        return row["chat_id"] if row is not None else None

    def turns(self, chat_id: str) -> list[dict[str, Any]]:
        """Return a chat's turns in order as ``{role, text, evidence_ids, ...}``.

        Parameters
        ----------
        chat_id : str
            Conversation id.

        Returns
        -------
        list of dict
            Turns shaped like :func:`agora.pipeline.interview.chat_turn` turns
            (``role`` and ``text``) plus ``turn_index``, ``evidence_ids``, and
            ``created_at``.
        """
        rows = self.conn.execute(
            "SELECT * FROM chats WHERE chat_id = ? ORDER BY turn_index", (chat_id,)
        ).fetchall()
        return [
            {
                "turn_index": row["turn_index"],
                "role": row["role"],
                "text": row["content"],
                "evidence_ids": json_loads(row["evidence_ids"], []),
                "created_at": row["created_at"],
            }
            for row in rows
        ]

    def persona_id(self, chat_id: str) -> str | None:
        """Return the persona a chat belongs to, or None if the chat is unknown."""
        row = self.conn.execute(
            "SELECT persona_id FROM chats WHERE chat_id = ? LIMIT 1", (chat_id,)
        ).fetchone()
        return row["persona_id"] if row is not None else None

    def append(
        self,
        chat_id: str,
        persona_id: str,
        role: str,
        content: str,
        evidence_ids: list[str] | None = None,
    ) -> int:
        """Append one turn at the next index and commit; return its index.

        Parameters
        ----------
        chat_id : str
            Conversation id (from :meth:`new_chat_id` or :meth:`latest_chat_id`).
        persona_id : str
            Persona the conversation is with.
        role : str
            ``"moderator"`` or ``"persona"``.
        content : str
            Turn text.
        evidence_ids : list of str or None, optional
            Evidence the turn is grounded in (persona replies only).

        Returns
        -------
        int
            The ``turn_index`` written.
        """
        row = self.conn.execute(
            "SELECT COALESCE(MAX(turn_index), -1) + 1 AS n FROM chats WHERE chat_id = ?",
            (chat_id,),
        ).fetchone()
        index = int(row["n"])
        self.conn.execute(
            "INSERT INTO chats (chat_id, persona_id, turn_index, role, content, evidence_ids, "
            "created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (chat_id, persona_id, index, role, content, json_dumps(evidence_ids or []), utcnow()),
        )
        self.conn.commit()
        return index
