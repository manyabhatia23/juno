"""Routes for the Agora: where a persona came from, and reworking the square.

- ``GET /api/personas/{id}/sources`` lists the evidence rows a persona was
  built from (title, domain, link, quality tier), in place of a bare count.
- ``POST /api/personas/rework`` rebuilds the customers as a background
  ``personas generate`` job, optionally around an angle the user gives
  ("students who skip breakfast"). The current active personas are retired
  only once a new one passes calibration (``--replace``).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from agora.pipeline.interview import persona_evidence_ids
from agora.pipeline.persona_poster import poster
from agora.sources.cite import label_sources
from agora.sources.quality import TIER_LABELS, domain_of, evidence_tier
from agora.store.db import connect
from agora.store.evidence import EvidenceStore
from agora.store.personas import PersonaStore
from agora.store.research import BriefStore

REWORK_DEFAULT_N = 5


class ReworkRequest(BaseModel):
    """Body for ``POST /api/personas/rework``."""

    angle: str | None = Field(default=None, max_length=400)
    n: int = Field(default=REWORK_DEFAULT_N, ge=1, le=8)


def rework_argv(angle: str | None, n: int) -> list[str]:
    """The job command for a rework: always replacing, angle when given."""
    argv = ["personas", "generate", "-n", str(n), "--replace"]
    angle = " ".join((angle or "").split())
    if angle:
        argv += ["--angle", angle]
    return argv


def _brand_names(path: Path, company: str | None) -> list[str]:
    """The company's spellings: its official name (from the picture hunt) first."""
    names = []
    try:
        meta = json.loads((path / "project.json").read_text(encoding="utf-8"))
        official = ((meta.get("visuals") or {}).get("portfolio") or {}).get("name")
        if official:
            names.append(str(official))
    except (OSError, ValueError):
        pass
    if company:
        names.append(company.split(":")[0].strip())
    return names


def register_persona_routes(app: FastAPI, jobs: Any) -> None:
    """Attach the Agora endpoints (uses ``app.state.config`` and ``jobs``)."""

    def project() -> Path:
        return Path(app.state.config.project_dir)

    @app.get("/api/personas/{persona_id}/sources")
    def persona_sources(persona_id: str) -> list[dict[str, Any]]:
        """The pages and files this persona was built from."""
        conn = connect(project() / "agora.db")
        try:
            persona = PersonaStore(conn).get(persona_id)
            if persona is None:
                raise HTTPException(status_code=404, detail=f"persona not found: {persona_id}")
            latest = BriefStore(conn).latest()
            brand = latest.company if latest is not None else None
            store = EvidenceStore(conn)
            rows = [r for r in map(store.get, persona_evidence_ids(persona)) if r is not None]
        finally:
            conn.close()
        return label_sources(
            [
                {
                    "id": row.id,
                    "title": row.title or "Untitled",
                    "domain": domain_of(row.url) or None,
                    "url": row.url,
                    "source_type": row.source_type,
                    "tier": TIER_LABELS.get(evidence_tier(row, brand=brand), "unrated"),
                }
                for row in rows
            ],
            _brand_names(project(), brand),
        )

    @app.get("/api/personas/{persona_id}/poster")
    def persona_poster(persona_id: str) -> dict[str, Any]:
        """The persona laid out as a poster: nickname, bio, strips and columns."""
        conn = connect(project() / "agora.db")
        try:
            persona = PersonaStore(conn).get(persona_id)
            if persona is None:
                raise HTTPException(status_code=404, detail=f"persona not found: {persona_id}")
            latest = BriefStore(conn).latest()
        finally:
            conn.close()
        names = _brand_names(project(), latest.company if latest is not None else None)
        profile = {"name": persona.name, **(persona.profile or {})}
        return poster(profile, names[0] if names else None)

    @app.post("/api/personas/rework")
    def personas_rework(body: ReworkRequest) -> dict[str, Any]:
        """Rebuild the customers in the background, around an angle if given."""
        for job in jobs.list():
            argv = job.get("argv") or []
            if job.get("status") == "running" and argv[:2] == ["personas", "generate"]:
                return {"job_id": job["id"], "already_running": True}
        record = jobs.create(rework_argv(body.angle, body.n), project())
        return {"job_id": record["id"], "already_running": False}
