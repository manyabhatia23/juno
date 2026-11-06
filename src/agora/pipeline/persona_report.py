"""Cleo's persona report: what each persona said across chats and calls.

Transcripts come from the chat store (written interviews and voice calls share
it). The model drafts the analysis; code then keeps only quotes that appear
word for word in that persona's own lines and only persona ids that exist,
renders markdown, and saves ``persona_report.json`` in the project folder.
"""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any

from agora.llm.base import LLM
from agora.prompting import UNTRUSTED_RULES, fence_data, render_prompt
from agora.store.personas import PersonaStore
from agora.store.research import BriefStore
from agora.types import utcnow

REPORT_FILE = "persona_report.json"
_MAX_CHARS_PER_PERSONA = 6000


def _norm(text: str) -> str:
    return (
        re.sub(r"\s+", " ", text.replace("’", "'").replace("“", '"').replace("”", '"'))
        .strip()
        .lower()
    )


def persona_transcripts(conn: sqlite3.Connection) -> dict[str, list[dict[str, str]]]:
    """Every persona's turns across all their chats, oldest first."""
    rows = conn.execute(
        "SELECT persona_id, role, content FROM chats ORDER BY created_at, chat_id, turn_index"
    ).fetchall()
    found: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        found.setdefault(row["persona_id"], []).append(
            {"role": row["role"], "text": row["content"]}
        )
    return found


def load_report(project_dir: Path) -> dict[str, Any] | None:
    try:
        data = json.loads((Path(project_dir) / REPORT_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def render_markdown(report: dict[str, Any]) -> str:
    """The report as markdown (for Word export and reading)."""
    lines = [
        f"# Persona interview report: {report['company']}",
        "",
        "*Synthetic panel, not real customers: these are AI personas built from the research. "
        "Treat every finding as a hypothesis to test with real people.*",
        "",
        report.get("summary", ""),
        "",
    ]
    for persona in report.get("personas", []):
        lines += [f"## {persona['name']}", "", f"**{persona.get('headline', '')}**", ""]
        if persona.get("cares_about"):
            lines += ["Cares about:", *[f"- {c}" for c in persona["cares_about"]], ""]
        if persona.get("objections"):
            lines += ["Puts them off:", *[f"- {o}" for o in persona["objections"]], ""]
        if persona.get("stance"):
            lines += [f"Where they stand: {persona['stance']}", ""]
        lines += [f'> "{q}"' for q in persona.get("quotes", [])] + [""]
    if report.get("themes"):
        lines += ["## Themes across personas", ""]
        lines += [
            f"- **{t['theme']}** ({', '.join(t['names'])}): {t['detail']}" for t in report["themes"]
        ]
        lines.append("")
    if report.get("recommendations"):
        lines += ["## Recommendations", "", *[f"- {r}" for r in report["recommendations"]], ""]
    lines += [
        "## Basis",
        "",
        f"Built from {report['exchanges']} exchanges with {len(report.get('personas', []))} "
        "synthetic personas. Findings are hypotheses to test with real customers.",
    ]
    return "\n".join(lines)


def draft_report(llm: LLM, conn: sqlite3.Connection, project_dir: Path) -> dict[str, Any]:
    """Write, check, save and return the persona report.

    Raises
    ------
    ValueError
        If no persona has been interviewed yet.
    """
    transcripts = persona_transcripts(conn)
    personas = {p.id: p for p in PersonaStore(conn).list() if p.id in transcripts}
    transcripts = {pid: turns for pid, turns in transcripts.items() if pid in personas}
    if not transcripts:
        raise ValueError("no conversations yet; talk to or call a persona first")
    brief = BriefStore(conn).latest()
    company = (brief.company if brief else "the brand").split(":")[0].strip()
    blocks = []
    for pid, turns in transcripts.items():
        body = "\n".join(
            f"{'PERSONA' if t['role'] == 'persona' else 'MODERATOR'}: {t['text']}" for t in turns
        )
        blocks.append(f"### {personas[pid].name} ({pid})\n{body[-_MAX_CHARS_PER_PERSONA:]}")
    prompt = render_prompt(
        "persona_report",
        company=company,
        untrusted_rules=UNTRUSTED_RULES,
        transcripts=fence_data("\n\n".join(blocks), "TRANSCRIPTS"),
    )
    written = llm.complete_json(prompt, role="analyst", required_keys=("summary", "personas"))

    said = {
        pid: _norm(" ".join(t["text"] for t in turns if t["role"] == "persona"))
        for pid, turns in transcripts.items()
    }
    out_personas = []
    for item in written.get("personas") or []:
        pid = str(item.get("persona_id", "")) if isinstance(item, dict) else ""
        if pid not in transcripts:
            continue
        quotes = [
            str(q).strip().strip('"“”')
            for q in item.get("quotes") or []
            if str(q).strip() and _norm(str(q).strip().strip('"“”')) in said[pid]
        ]
        out_personas.append(
            {
                "persona_id": pid,
                "name": personas[pid].name,
                "headline": str(item.get("headline", "")).strip(),
                "cares_about": [str(c) for c in item.get("cares_about") or []][:5],
                "objections": [str(o) for o in item.get("objections") or []][:5],
                "stance": str(item.get("stance", "")).strip(),
                "quotes": quotes[:4],
                "exchanges": sum(1 for t in transcripts[pid] if t["role"] == "persona"),
            }
        )
    themes = []
    for theme in written.get("themes") or []:
        if not isinstance(theme, dict):
            continue
        ids = [pid for pid in theme.get("personas") or [] if pid in personas]
        themes.append(
            {
                "theme": str(theme.get("theme", "")).strip(),
                "personas": ids,
                "names": [personas[pid].name for pid in ids],
                "detail": str(theme.get("detail", "")).strip(),
            }
        )
    report = {
        "company": company,
        "created_at": utcnow(),
        "summary": str(written.get("summary", "")).strip(),
        "personas": out_personas,
        "themes": [t for t in themes if t["theme"]],
        "recommendations": [str(r) for r in written.get("recommendations") or []][:6],
        "exchanges": sum(p["exchanges"] for p in out_personas),
    }
    report["markdown"] = render_markdown(report)
    (Path(project_dir) / REPORT_FILE).write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
