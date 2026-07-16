"""Core domain types shared across every Agora module.

Every store and pipeline module builds against these dataclasses. JSON-valued
fields (dicts and lists) are serialized with ``json.dumps`` at the SQLite
boundary by the store modules, never here.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

Role = Literal["moderator", "persona"]

StudyKind = Literal["interview", "focus_group", "survey"]


def new_id(prefix: str) -> str:
    """Return a short unique id with a type prefix, e.g. ``per_1a2b3c4d5e``.

    Parameters
    ----------
    prefix : str
        Short type tag such as ``ev``, ``per``, ``stu``.

    Returns
    -------
    str
        Prefixed 10-hex-char identifier.
    """
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def utcnow() -> str:
    """Return the current UTC time as an ISO-8601 string with seconds precision."""
    return datetime.now(UTC).isoformat(timespec="seconds")


@dataclass
class Evidence:
    """One provenance-tracked piece of source material.

    ``license_tier`` is ``green`` (first-party, open API, gov data),
    ``yellow`` (public scraping with care), or ``red`` (ToS-restricted).
    """

    id: str
    source_type: str
    text: str
    url: str | None = None
    title: str | None = None
    author_kind: str = "unknown"
    license_tier: str = "green"
    captured_at: str = field(default_factory=utcnow)
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class Brief:
    """A cited market brief generated from company inputs plus evidence."""

    id: str
    company: str
    markdown: str
    created_at: str = field(default_factory=utcnow)
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class Segment:
    """A candidate market segment discovered from a brief."""

    id: str
    brief_id: str
    name: str
    description: str
    jtbd: str
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class Persona:
    """A versioned synthetic respondent.

    ``profile`` holds the rich persona sheet following the TinyTroupe persona
    specification shape (age, occupation, personality/OCEAN, preferences,
    beliefs, behaviors, backstory, ...). ``provenance`` lists
    brief/segment/evidence ids the profile was derived from. ``calibration``
    records gate results (persona adherence, self-consistency, sycophancy).
    ``status`` is ``draft`` until the calibration gate promotes it to
    ``active`` or demotes it to ``rejected``.
    """

    id: str
    name: str
    profile: dict[str, Any]
    segment_id: str | None = None
    version: int = 1
    provenance: list[str] = field(default_factory=list)
    calibration: dict[str, Any] = field(default_factory=dict)
    status: str = "draft"
    created_at: str = field(default_factory=utcnow)


@dataclass
class Study:
    """A research study: a goal, a discussion guide, and enrolled personas."""

    id: str
    kind: StudyKind
    goal: str
    guide: list[str]
    persona_ids: list[str]
    status: str = "created"
    created_at: str = field(default_factory=utcnow)
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class Transcript:
    """One persona's full conversation within a study.

    ``turns`` is a list of ``{"role": "moderator" | "persona", "text": str}``.
    Turn indices are the citation anchors used by themes and reports.
    """

    id: str
    study_id: str
    persona_id: str
    turns: list[dict[str, Any]] = field(default_factory=list)
    status: str = "running"
    created_at: str = field(default_factory=utcnow)


@dataclass
class Theme:
    """A coded theme with verbatim, transcript-anchored quotes.

    ``quotes`` is a list of ``{"persona_id": str, "transcript_id": str,
    "turn_idx": int, "text": str}`` where ``text`` MUST be a verbatim
    substring of the referenced turn. ``agreement`` is the fraction of
    independent coding runs in which the theme appeared.
    """

    id: str
    study_id: str
    label: str
    description: str
    quotes: list[dict[str, Any]] = field(default_factory=list)
    support: int = 0
    agreement: float = 0.0


@dataclass
class Report:
    """A consolidated markdown report for one study."""

    id: str
    study_id: str
    markdown: str
    created_at: str = field(default_factory=utcnow)


@dataclass
class Deliverable:
    """A downstream marketing artifact grounded in research objects.

    ``kind`` is one of ``positioning``, ``messaging``, ``icp``, ``gtm``, or
    ``context_pack``. ``gate`` holds the quality-gate verdict
    (score, dimension results, veto flags). ``meta`` records grounding inputs
    (brief id, persona ids, theme ids) for provenance.
    """

    id: str
    kind: str
    markdown: str
    study_id: str | None = None
    gate: dict[str, Any] = field(default_factory=dict)
    meta: dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=utcnow)


@dataclass
class SocialPulse:
    """A quantified social-signal snapshot for one query.

    ``stats`` holds the code-computed aggregation (mention counts by source
    and time bucket, engagement percentiles, top threads, cross-source
    dedup totals, share of voice, query-precision signal). ``markdown`` is
    the rendered digest; ``evidence_ids`` lists the persisted Evidence rows
    backing it.
    """

    id: str
    query: str
    markdown: str
    stats: dict[str, Any] = field(default_factory=dict)
    compare_query: str | None = None
    window_days: int = 30
    evidence_ids: list[str] = field(default_factory=list)
    created_at: str = field(default_factory=utcnow)
    meta: dict[str, Any] = field(default_factory=dict)
