"""Ask the team: a short, cited answer about the active project's research.

Juno answers by default. Pass a ``room`` and that room's agent answers instead
(Athena in the library, the Agora for the customers, Nora in the scriptorium,
Vera in the observatory, Cleo in the archive), with what her room holds added
to the context. The model sees an inventory of what the team has made, an
excerpt of the latest brief and the evidence rows that best match the
question. Citations it returns are checked against those rows in code; unknown
ids are dropped, and the answer comes back with the cited sources resolved for
display. An agent may also offer one action her room can take (the Agora can
rework the customers around an angle; Nora can edit content); actions from
another room are dropped.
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
from agora.store.language import LanguageStore
from agora.store.personas import PersonaStore
from agora.store.research import BriefStore

ROOMS = {"library", "agora", "scriptorium", "observatory", "archive"}
# Who answers in each room, and what she is for.
AGENTS: dict[str, tuple[str, str]] = {
    "atrium": ("Juno", "the coordinator of the whole team"),
    "library": ("Athena", "the investigator, who did the desk research and built the presentation"),
    "agora": (
        "the Agora",
        "the keeper of the customers' square, who knows every persona and can rework them",
    ),
    "scriptorium": ("Nora", "the storyteller, who writes content in the customers' own words"),
    "observatory": ("Vera", "the evaluator, who runs A/B tests on the customer panel"),
    "archive": ("Cleo", "the analyst, who binds the deck and documents for the client"),
}
# The one action each room can offer, if any.
ACTIONS = {"agora": "rework_personas", "scriptorium": "edit_content"}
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


def _room_context(conn: sqlite3.Connection, room: str) -> str:
    """What the answering agent's room holds, as short plain lines."""
    lines: list[str] = []
    if room == "agora":
        for p in PersonaStore(conn).list():
            if p.status != "active":
                continue
            profile = p.profile or {}
            job = profile.get("occupation")
            title = job.get("title") if isinstance(job, dict) else job
            goals = profile.get("goals") or []
            goal = goals[0] if isinstance(goals, list) and goals else ""
            lines.append(f"- {p.name}, {profile.get('age', '?')}, {title or 'unknown job'}: {goal}")
    elif room == "scriptorium":
        for c in ConceptStore(conn).list()[:8]:
            lines.append(f"- [{c.get('format')}] {c.get('hook')}: {str(c.get('caption'))[:160]}")
        for phrase in LanguageStore(conn).list(limit=12):
            lines.append(f'- customer phrase: "{phrase.get("text")}"')
    elif room == "observatory":
        for test in ABTestStore(conn).list()[:5]:
            results = test.result.get("results") or []
            top = min(results, key=lambda r: r.get("rank") or 99) if results else {}
            lines.append(
                f"- {test.label}: {len(test.variants)} variants; "
                f"winner {top.get('letter', 'none')} (mean {top.get('mean', '?')})"
            )
    elif room in {"library", "archive"}:
        for d in DeliverableStore(conn).list():
            body = re.sub(r"^#+ .*$", "", d.markdown, flags=re.MULTILINE)
            summary = re.sub(r"\s+", " ", body).strip()
            lines.append(f"- {d.kind.replace('_', ' ')}: {summary[:300]}")
    return "\n".join(lines[:20]) or "Nothing yet."


def _action_rule(room: str) -> str:
    if room == "agora":
        return (
            "- If the marketer wants the customers changed or re-angled, add\n"
            '  `"action": {"kind": "rework_personas", "angle": "<the angle in a short phrase>"}`.'
        )
    if room == "scriptorium":
        return (
            "- If the marketer wants content written or changed, add\n"
            '  `"action": {"kind": "edit_content", "angle": "<what to change, briefly>"}`.'
        )
    return "- Do not include an action."


def ask_juno(
    llm: LLM, conn: sqlite3.Connection, question: str, room: str | None = None
) -> dict[str, Any]:
    """Answer ``question`` from the project's research, as ``room``'s agent.

    Returns
    -------
    dict
        ``answer`` (text with ``[E:<id>]`` tags kept only for known rows),
        ``room`` (a room id to go further, or None), ``agent`` (the room id of
        who answered), ``sources`` (title, url per cited row) and ``action``
        (``{"kind", "angle"}`` for an action her room allows, or None).

    Raises
    ------
    ValueError
        If there is no brief yet to answer from.
    """
    speaker = room if room in AGENTS else "atrium"
    agent, role = AGENTS[speaker]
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
        agent=agent,
        role=role,
        room_context=fence_data(_room_context(conn, speaker), "ROOM"),
        action_rule=_action_rule(speaker),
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
    action = None
    raw = written.get("action")
    if isinstance(raw, dict) and ACTIONS.get(speaker) and raw.get("kind") == ACTIONS[speaker]:
        angle = str(raw.get("angle") or question).strip()[:300]
        action = {"kind": ACTIONS[speaker], "angle": angle}
    return {
        "answer": answer,
        "room": room if room in ROOMS else None,
        "agent": speaker,
        "action": action,
        "sources": [
            {"id": key, "title": by_id[key].title or "Source", "url": by_id[key].url}
            for key in cited
        ],
    }
