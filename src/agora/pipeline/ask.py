"""Ask Juno: a short, cited answer about the active project's research.

The model sees an inventory of what the team has made, an excerpt of the latest
brief and the evidence rows that best match the question. Citations it returns
are checked against those rows in code; unknown ids are dropped, and the
answer comes back with the cited sources resolved for display.
"""

from __future__ import annotations

import re
import sqlite3
from typing import Any

from agora.llm.base import LLM
from agora.prompting import UNTRUSTED_RULES, fence_data, render_prompt
from agora.store.ab_tests import ABTestStore
from agora.store.concepts import ConceptStore
from agora.store.deliverables import DeliverableStore
from agora.store.evidence import EvidenceStore
from agora.store.personas import PersonaStore
from agora.store.research import BriefStore

ROOMS = {"library", "agora", "scriptorium", "observatory", "archive"}
_E_RE = re.compile(r"\[E:\s*([A-Za-z0-9_]+)\]")
_BRIEF_CHARS = 9000
_EVIDENCE_ROWS = 12


def _inventory(conn: sqlite3.Connection) -> str:
    personas = [p for p in PersonaStore(conn).list() if p.status == "active"]
    kinds = sorted({d.kind.replace("_", " ") for d in DeliverableStore(conn).list()})
    lines = [
        f"- {len(personas)} customer personas: "
        + ", ".join(
            f"{p.name} ({(p.profile or {}).get('occupation', {}).get('title', 'unknown job')})"
            if isinstance((p.profile or {}).get("occupation"), dict)
            else p.name
            for p in personas
        ),
        f"- Frameworks and documents: {', '.join(kinds) or 'none yet'}",
        f"- {len(ConceptStore(conn).list())} Instagram concepts",
        f"- {len(ABTestStore(conn).list())} A/B tests",
        f"- {EvidenceStore(conn).count()} evidence rows",
    ]
    return "\n".join(lines)


def ask_juno(llm: LLM, conn: sqlite3.Connection, question: str) -> dict[str, Any]:
    """Answer ``question`` from the project's research.

    Returns
    -------
    dict
        ``answer`` (text with ``[E:<id>]`` tags kept only for known rows),
        ``room`` (a room id or None) and ``sources`` (title, url per cited row).

    Raises
    ------
    ValueError
        If there is no brief yet to answer from.
    """
    brief = BriefStore(conn).latest()
    if brief is None:
        raise ValueError("there is no research yet; start a company first")
    store = EvidenceStore(conn)
    rows = store.search(question, limit=_EVIDENCE_ROWS) or store.recent(_EVIDENCE_ROWS)
    by_id = {row.id: row for row in rows}
    evidence = "\n\n".join(f"[E:{row.id}] {row.title or ''}\n{row.text[:900]}" for row in rows)
    prompt = render_prompt(
        "juno_ask",
        company=brief.company,
        untrusted_rules=UNTRUSTED_RULES,
        inventory=_inventory(conn),
        brief=fence_data(brief.markdown[:_BRIEF_CHARS], "BRIEF"),
        evidence=fence_data(evidence, "EVIDENCE"),
    )
    prompt += f"\n\n## The question\n\n{fence_data(question.strip()[:600], 'QUESTION')}\n"
    written = llm.complete_json(prompt, role="analyst", required_keys=("answer",))
    answer = str(written.get("answer", "")).strip()
    cited = [key for key in dict.fromkeys(_E_RE.findall(answer)) if key in by_id]
    answer = _E_RE.sub(lambda m: m.group(0) if m.group(1) in by_id else "", answer).strip()
    room = written.get("room")
    return {
        "answer": answer,
        "room": room if room in ROOMS else None,
        "sources": [
            {"id": key, "title": by_id[key].title or "Source", "url": by_id[key].url}
            for key in cited
        ],
    }
