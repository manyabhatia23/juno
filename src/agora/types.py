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
    # Aggregate profile of the segment's synthetic members, computed in code
    # (see ``agora.pipeline.audience``). Describes the synthetic composition,
    # never the real market share.
    profile: dict[str, Any] = field(default_factory=dict)
    # Intended share of the audience, when research states one.
    share: float | None = None


@dataclass
class Persona:
    """A versioned synthetic respondent.

    ``profile`` holds the rich persona sheet following the TinyTroupe persona
    specification shape (age, occupation, personality/OCEAN, preferences,
    beliefs, behaviors, backstory, ...). ``provenance`` lists
    brief/segment/evidence ids the profile was derived from. ``calibration``
    records gate results (persona adherence, self-consistency, sycophancy).
    ``status`` is ``draft`` until the calibration gate promotes it to
    ``active`` or demotes it to ``rejected``; ``sample`` marks respondents
    built for experiments, who stay out of the square until promoted.

    ``role`` says what the person is for: ``panel`` (the interactive square,
    chats, calls and round tables) or ``respondent`` (built for an experiment
    sample; promoted to the panel by setting status ``active``). ``origin``
    records what created them (``prime``, ``sample:<id>``, ``study:<id>`` or
    ``manual``). ``kind`` is always ``synthetic`` today; it exists so a real
    customer record can never be mistaken for a simulated one.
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
    role: str = "panel"
    origin: str = ""
    kind: str = "synthetic"


@dataclass
class Study:
    """A research study: a goal, research questions, a discussion guide, and personas."""

    id: str
    kind: StudyKind
    goal: str
    guide: list[str]
    persona_ids: list[str]
    research_questions: list[str] = field(default_factory=list)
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
    substring of the referenced turn. ``agreement`` is the internal storage field
    for coder reliability: the fraction of independent coding runs in which the
    theme appeared. ``research_question_ids`` lists the indices (into the owning
    study's ``research_questions``) that this theme addresses; an empty list
    means the theme maps to no stated research question.
    """

    id: str
    study_id: str
    label: str
    description: str
    quotes: list[dict[str, Any]] = field(default_factory=list)
    support: int = 0
    agreement: float = 0.0
    research_question_ids: list[int] = field(default_factory=list)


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


@dataclass
class Validation:
    """An empirical fidelity check of simulated personas against real data.

    Compares numeric responses elicited from the synthetic persona panel
    against a sample of real human responses on the same scaled question,
    using a t-test and a Kolmogorov-Smirnov test (see
    :func:`agora.validation.compare_distributions`).

    Unit of analysis. ``simulated_responses`` holds ONE representative value
    per distinct persona (the mean of ``draws_per_persona`` internal draws),
    so ``n_simulated`` is the number of DISTINCT personas, never
    persona x draws. Repeated draws from one persona are correlated LLM
    sampling noise, not independent market observations; treating them as
    independent would be pseudo-replication. Within-persona spread is kept
    separately under ``meta['response_stability']`` as a diagnostic, not as
    sample size.

    Honesty contract. ``same_distribution`` is the raw KS non-rejection
    boolean and MUST NEVER be read as "validated". At small n a
    non-significant result is absence of evidence, not evidence of a match.
    ``meta['verdict']`` and ``meta['interpretation']`` carry the honest,
    power-aware reading; ``meta['effect_size']`` (Cohen's d) and the sample
    sizes are surfaced alongside the boolean, never in place of it.
    """

    id: str
    question: str
    scale_min: int
    scale_max: int
    simulated_responses: list[float] = field(default_factory=list)
    real_responses: list[float] = field(default_factory=list)
    t_stat: float = 0.0
    t_pvalue: float = 0.0
    ks_stat: float = 0.0
    ks_pvalue: float = 0.0
    same_distribution: bool = False
    n_simulated: int = 0
    n_real: int = 0
    project_id: str = ""
    created_at: str = field(default_factory=utcnow)
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class Experiment:
    """One of Vera's experiments: objective, hypotheses, design, audience and result.

    The five steps of the workflow map onto the JSON fields. ``hypothesis``
    holds the research objective's statistical framing (null and alternative
    statements, the primary metric, alpha, the practical threshold, power and
    any custom KPIs with their monetary values). ``design`` holds the variants
    and whether every respondent sees every variant (``"paired"``) or one
    each (``"independent"``). ``audience`` says which synthetic respondents
    take part. ``execution`` records what the run did (calls, cost, vision),
    and ``result`` holds the analysis computed in code at the end of the run.

    Once the status leaves ``"draft"`` the hypothesis, design and audience are
    frozen: the store refuses to change them, so a result can never drift
    from the plan it was registered against.
    """

    id: str
    name: str
    objective: str
    status: str = "draft"
    hypothesis: dict[str, Any] = field(default_factory=dict)
    design: dict[str, Any] = field(default_factory=dict)
    audience: dict[str, Any] = field(default_factory=dict)
    execution: dict[str, Any] = field(default_factory=dict)
    result: dict[str, Any] = field(default_factory=dict)
    markdown: str = ""
    created_at: str = field(default_factory=utcnow)
    updated_at: str = field(default_factory=utcnow)
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class Sample:
    """A reusable synthetic audience: the respondents built for experiments.

    Sample personas are stored in ``personas`` with ``status="sample"`` so
    the square, panels and quick tests (which read ``"active"``) never see
    them. ``segments`` records the quota each segment was given,
    ``calibration`` the gate that was run (``"none"``, ``"light"`` or
    ``"full"``), and ``persona_ids`` the respondents that passed.
    """

    id: str
    label: str
    size: int
    persona_ids: list[str] = field(default_factory=list)
    segments: list[dict[str, Any]] = field(default_factory=list)
    calibration: str = "none"
    angle: str | None = None
    status: str = "building"
    created_at: str = field(default_factory=utcnow)
    meta: dict[str, Any] = field(default_factory=dict)
    # ``sample`` was built by the generator; ``saved`` was assembled by hand
    # from existing people. Both are editable: an experiment freezes its own
    # copy of the membership and profiles when it runs.
    kind: str = "sample"
    description: str = ""
    updated_at: str = field(default_factory=utcnow)
