"""Audience intelligence computed in code: who the synthetic customers are, as a whole.

Everything here reads stored rows and counts. No model is called, so the
Customers hub can describe a thousand people as cheaply as ten.

Three questions are answered:

- :func:`segment_profile` turns a segment's members into an aggregate sheet:
  demographics (age, gender, residence, income, education), psychographics
  (traits, and motivations and barriers read into behavioural categories),
  buying behaviour (decision style, price sensitivity, time to buy, purchase
  triggers as categories), media diet and preferences. Each
  figure says how many people it rests on. The ``composition`` share is the
  share of the synthetic audience, never a claim about the real market.
- :func:`query_people` filters, searches, sorts and pages the people with
  facet counts for the explorer.
- :func:`history` lists everything one person took part in: studies, round
  tables, quick A/B tests, experiments and saved audiences. It is read for
  display only. Nothing from it is ever rendered into a respondent prompt.
"""

from __future__ import annotations

import re
import sqlite3
import statistics
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from agora.store.ab_tests import ABTestStore
from agora.store.db import json_loads
from agora.store.experiments import ExperimentPersonaStore, ExperimentStore, ResponseStore
from agora.store.panels import PanelStore
from agora.store.personas import PersonaStore
from agora.store.research import BriefStore, SegmentStore
from agora.store.samples import SampleStore
from agora.store.studies import StudyStore
from agora.types import Persona, Segment

AGE_BANDS: tuple[tuple[str, int, int], ...] = (
    ("Under 18", 0, 17),
    ("18 to 24", 18, 24),
    ("25 to 34", 25, 34),
    ("35 to 44", 35, 44),
    ("45 to 54", 45, 54),
    ("55 to 64", 55, 64),
    ("65 and over", 65, 200),
)
TOP_N = 6
_STOPWORDS = set(
    """a an and are as at be been being but by for from has have her hers him his i if in
    into is it its of on or she so than that the their them then there these they this
    those to was were what when where which while who will with would you your he we
    our us not no nor do does did can could should may might just also very more most
    much many some any each other such only own same too about after before again
    further once here all both few over under up down out off between through during
    because until against once already still ever never around rather really quite
    even one two three first new get gets got go goes going make makes made keep keeps
    take takes buy buys buying bought product products brand brands something things
    thing like likes wants want wanted need needs feel feels day week month year years
    time money price prices pay paying""".split()
)
_PRICE_SENSITIVE = (
    "budget",
    "deal",
    "deals",
    "discount",
    "discounts",
    "coupon",
    "sale",
    "cheap",
    "cheaper",
    "afford",
    "affordable",
    "expensive",
    "overpriced",
    "price-aware",
    "price aware",
    "thrifty",
    "frugal",
    "cost",
    "compares prices",
    "compare prices",
    "value for money",
    "dupe",
    "dupes",
    "save money",
    "saving",
    "waits for",
    "wait for a sale",
)
_PRICE_INSENSITIVE = (
    "impulsive",
    "impulse",
    "does not compare",
    "doesn't compare",
    "rarely compares",
    "splurge",
    "premium",
    "luxury",
    "treat",
    "price is not",
    "not price",
    "whatever it costs",
    "money is no",
    "spends freely",
    "buys fast",
    "pays full price",
)
_DECISION_STYLES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Impulsive", ("impulsive", "impulse", "buys fast", "on the spot", "minutes")),
    (
        "Research-led",
        (
            "research",
            "reviews",
            "compares",
            "compare",
            "reads",
            "methodical",
            "analytical",
            "deliberate",
            "weeks",
        ),
    ),
    (
        "Social proof",
        (
            "friends",
            "creator",
            "creators",
            "influencer",
            "trending",
            "recommend",
            "word of mouth",
            "socially",
        ),
    ),
    ("Loyal", ("loyal", "sticks with", "trusts", "habit", "repurchase", "same brand")),
    ("Deal-driven", ("deal", "discount", "sale", "coupon", "bundle", "offer")),
)


# ----------------------------------------------------------------- parsing


def _text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, Mapping):
        return " ".join(_text(v) for v in value.values())
    if isinstance(value, list | tuple):
        return " ".join(_text(v) for v in value)
    return "" if value is None else str(value)


def occupation_title(profile: Mapping[str, Any]) -> str | None:
    """The job title from a profile, whichever shape it was stored in."""
    occupation = profile.get("occupation")
    if isinstance(occupation, Mapping):
        title = occupation.get("title")
        return str(title) if title else None
    return str(occupation) if occupation else None


def age_band(age: Any) -> str | None:
    """The band an age falls in, or ``None`` when the age is unusable."""
    if not isinstance(age, int | float):
        return None
    for label, low, high in AGE_BANDS:
        if low <= age <= high:
            return label
    return None


def income_midpoint(value: Any) -> float | None:
    """A yearly income figure parsed from free text such as ``$48,000–$55,000 a year``."""
    if not isinstance(value, str):
        return None
    numbers = [float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", value)]
    numbers = [n * 1000 if ("k" in value.lower() and n < 1000) else n for n in numbers]
    numbers = [n for n in numbers if n >= 1000]
    if not numbers:
        return None
    if re.search(r"\b(month|monthly|mo)\b", value.lower()):
        numbers = [n * 12 for n in numbers]
    return sum(numbers[:2]) / len(numbers[:2])


def residence_region(value: Any) -> str | None:
    """The broadest place named in a residence string: the last comma-separated part."""
    if not isinstance(value, str) or not value.strip():
        return None
    parts = [p.strip() for p in value.split(",") if p.strip()]
    return parts[-1] if parts else None


def price_sensitivity(profile: Mapping[str, Any]) -> str:
    """``high``, ``medium`` or ``low``, read from what the profile says about money.

    A heuristic on the profile's own words (buying behaviour, decision style,
    barrier, traits), not a measured attribute. The dashboard says so.
    """
    text = " ".join(
        _text(profile.get(key))
        for key in ("buying_behavior", "decision_style", "barrier", "context", "personality")
    ).lower()
    sensitive = sum(text.count(word) for word in _PRICE_SENSITIVE)
    insensitive = sum(text.count(word) for word in _PRICE_INSENSITIVE)
    if sensitive >= 2 and sensitive > insensitive:
        return "high"
    if insensitive >= 1 and insensitive >= sensitive:
        return "low"
    return "medium"


def decision_styles(profile: Mapping[str, Any]) -> list[str]:
    """The decision styles a profile's words match, in a fixed order."""
    text = " ".join(
        _text(profile.get(key)) for key in ("decision_style", "buying_behavior", "time_to_buy")
    ).lower()
    return [label for label, words in _DECISION_STYLES if any(w in text for w in words)]


def _content_words(text: str) -> list[str]:
    words = re.findall(r"[a-z][a-z'-]{2,}", text.lower())
    return [w for w in words if w not in _STOPWORDS]


def _top(counter: Counter[str], n: int = TOP_N) -> list[dict[str, Any]]:
    return [{"label": label, "count": count} for label, count in counter.most_common(n)]


def _items(values: Iterable[Any]) -> Counter[str]:
    counter: Counter[str] = Counter()
    for value in values:
        if isinstance(value, list):
            for item in value:
                if isinstance(item, str) and item.strip():
                    counter[item.strip().lower()] += 1
        elif isinstance(value, str) and value.strip():
            counter[value.strip().lower()] += 1
    return counter


def _themes(texts: Iterable[str], n: int = TOP_N) -> list[dict[str, Any]]:
    """The words most people use when they describe something, with how many use each."""
    per_person: Counter[str] = Counter()
    for text in texts:
        per_person.update(set(_content_words(text)))
    return _top(per_person, n)


# Behavioural categories read from what each profile says, in a fixed order.
# A person can fall into several; one who matches none is counted under
# nothing rather than invented. The words are deliberately plain so that a
# category only fires when the profile actually says so.
Category = tuple[str, tuple[str, ...]]
MOTIVATION_CATEGORIES: tuple[Category, ...] = (
    (
        "Results and quality",
        ("perform", "works", "result", "effective", "quality", "ingredient", "honest about"),
    ),
    (
        "Belonging and sharing",
        ("social", "friend", "community", "recommend", "share", "belong", "being the"),
    ),
    (
        "Identity and taste",
        ("identity", "express", "aesthetic", "style", "taste", "curate", "look", "design"),
    ),
    (
        "Confidence and self-care",
        ("confiden", "self-care", "ritual", "calm", "feel good", "feel better", "care for"),
    ),
    (
        "Value and control",
        ("value", "worth", "afford", "budget", "waste", "control", "manipulat", "overpay"),
    ),
    (
        "Being first and in the know",
        ("trend", "first", "early", "launch", "drop", "hype", "in the know", "cultur", "viral"),
    ),
    (
        "Ease and routine",
        ("easy", "simple", "quick", "convenien", "routine", "effort", "low-maintenance"),
    ),
)
BARRIER_CATEGORIES: tuple[Category, ...] = (
    (
        "Price and value doubts",
        ("price", "expensive", "overpriced", "cost", "value", "worth", "sale", "budget", "afford"),
    ),
    (
        "Hype and trust",
        ("hype", "trust", "sceptic", "skeptic", "marketing", "influencer", "claim", "manipulat"),
    ),
    (
        "Skin fit and reactions",
        ("skin", "reaction", "sensitiv", "breakout", "irritat", "allerg", "greasy", "formula"),
    ),
    (
        "Availability and sell-outs",
        (
            "sold out",
            "sell out",
            "sells out",
            "stock",
            "availab",
            "waitlist",
            "restock",
            "shipping",
            "deliver",
        ),
    ),
    ("Too much choice", ("overwhelm", "too many", "choice", "dozens", "confus", "noise")),
    (
        "Habit and switching",
        (
            "already",
            "switch",
            "loyal",
            "current",
            "routine",
            "replace",
            "existing",
            "what she uses",
        ),
    ),
    ("Time and attention", ("time", "busy", "attention", "scroll", "effort", "forget")),
)
TRIGGER_CATEGORIES: tuple[Category, ...] = (
    (
        "Reviews and proof",
        ("review", "proof", "evidence", "test", "before and after", "rating", "result", "critical"),
    ),
    (
        "Friends and creators",
        (
            "friend",
            "creator",
            "influencer",
            "recommend",
            "word of mouth",
            "roommate",
            "sister",
            "coworker",
            "fans",
        ),
    ),
    ("Launches and drops", ("launch", "drop", "new ", "limited", "trending", "viral", "sell out")),
    (
        "Deals and bundles",
        ("sale", "deal", "discount", "bundle", "offer", "promo", "coupon", "free shipping", "set"),
    ),
    (
        "Running out",
        ("run out", "running out", "empty", "replenish", "restock", "refill", "finished"),
    ),
    ("Gifts and occasions", ("gift", "holiday", "birthday", "occasion", "season", "treat")),
    (
        "Seeing it in person",
        ("store", "in person", "sephora trip", "shelf", "sample", "tester", "swatch", "try it"),
    ),
)


def categorise(text: str, table: Sequence[Category]) -> list[str]:
    """The categories a piece of profile text falls into, in the table's order."""
    lowered = text.lower()
    return [label for label, words in table if any(w in lowered for w in words)]


def _categories(texts: Iterable[str], table: Sequence[Category]) -> list[dict[str, Any]]:
    """How many people fall into each behavioural category, in the table's order."""
    counts: Counter[str] = Counter()
    for text in texts:
        counts.update(categorise(text, table))
    return [{"label": label, "count": counts[label]} for label, _ in table if counts[label]]


# --------------------------------------------------------------- aggregate


def segment_profile(members: Sequence[Persona], *, total: int | None = None) -> dict[str, Any]:
    """Aggregate a group of synthetic people into one analytical sheet.

    Parameters
    ----------
    members : sequence of Persona
        The people in the segment (or any group).
    total : int or None, optional
        Size of the whole synthetic audience, for the composition share.

    Returns
    -------
    dict
        ``size``, ``composition`` (share of the synthetic audience, with a
        note that it is not market share), ``demographics``,
        ``psychographics``, ``buying``, ``media``, ``preferences``,
        ``calibration`` and ``coverage`` (how many members had each field).
    """
    profiles = [p.profile or {} for p in members]
    size = len(profiles)
    ages = [p.get("age") for p in profiles if isinstance(p.get("age"), int | float)]
    incomes = [i for i in (income_midpoint(p.get("income")) for p in profiles) if i is not None]
    genders = Counter(str(p.get("gender")).strip().title() for p in profiles if p.get("gender"))
    regions = Counter(r for r in (residence_region(p.get("residence")) for p in profiles) if r)
    cities = Counter(
        str(p.get("residence")).split(",")[0].strip() for p in profiles if p.get("residence")
    )
    education = Counter(
        _education_level(str(p.get("education"))) for p in profiles if p.get("education")
    )
    occupations = Counter(t for t in (occupation_title(p) for p in profiles) if t)
    traits: Counter[str] = Counter()
    for p in profiles:
        personality = p.get("personality")
        if isinstance(personality, Mapping) and isinstance(personality.get("traits"), list):
            traits.update(
                str(t).strip().lower() for t in personality["traits"] if isinstance(t, str)
            )
    sensitivity = Counter(price_sensitivity(p) for p in profiles)
    styles: Counter[str] = Counter()
    for p in profiles:
        styles.update(decision_styles(p))
    calibration = Counter(
        "passed"
        if (m.calibration or {}).get("passed") is True
        else "failed"
        if (m.calibration or {}).get("passed") is False
        else "not run"
        for m in members
    )
    coverage = {
        key: sum(1 for p in profiles if p.get(key))
        for key in (
            "age",
            "gender",
            "residence",
            "income",
            "education",
            "occupation",
            "personality",
            "motivation",
            "barrier",
            "buying_behavior",
            "decision_style",
            "time_to_buy",
            "purchase_trigger",
            "media_diet",
            "preferences",
            "favorite_brands",
            "hobbies",
        )
    }
    return {
        "size": size,
        "composition": {
            "share": (size / total) if total else None,
            "note": "Share of the synthetic audience Juno built, not a market share.",
        },
        "demographics": {
            "age": {
                "n": len(ages),
                "min": min(ages) if ages else None,
                "median": statistics.median(ages) if ages else None,
                "max": max(ages) if ages else None,
                "bands": [
                    {"label": label, "count": sum(1 for a in ages if low <= a <= high)}
                    for label, low, high in AGE_BANDS
                    if any(low <= a <= high for a in ages)
                ],
            },
            "gender": _top(genders),
            "regions": _top(regions),
            "cities": _top(cities),
            "income": {
                "n": len(incomes),
                "median": statistics.median(incomes) if incomes else None,
                "min": min(incomes) if incomes else None,
                "max": max(incomes) if incomes else None,
                "currency_note": "Parsed from each profile's own income text.",
            },
            "education": _top(education),
            "occupations": _top(occupations),
        },
        "psychographics": {
            "traits": _top(traits, 8),
            "motivations": _categories(
                (_text(p.get("motivation")) for p in profiles), MOTIVATION_CATEGORIES
            ),
            "barriers": _categories(
                (_text(p.get("barrier")) for p in profiles), BARRIER_CATEGORIES
            ),
            "goals": _top(_items(p.get("goals") for p in profiles)),
            "pains": _top(_items(p.get("pains") for p in profiles)),
            "beliefs": _top(_items(p.get("beliefs") for p in profiles)),
        },
        "buying": {
            "price_sensitivity": {
                "high": sensitivity["high"],
                "medium": sensitivity["medium"],
                "low": sensitivity["low"],
                "note": "A reading of each profile's own words about money, not a measured score.",
            },
            "decision_styles": _top(styles),
            "triggers": _categories(
                (_text(p.get("purchase_trigger")) for p in profiles), TRIGGER_CATEGORIES
            ),
            "time_to_buy": _themes((_text(p.get("time_to_buy")) for p in profiles), 4),
            "behaviours": _themes(_text(p.get("buying_behavior")) for p in profiles),
        },
        "media": {
            "channels": _top(_items(p.get("media_diet") for p in profiles), 8),
            "follows": _top(_items(p.get("follows") for p in profiles)),
            "favorite_brands": _top(_items(p.get("favorite_brands") for p in profiles), 8),
            "hobbies": _top(_items(p.get("hobbies") for p in profiles)),
        },
        "preferences": {
            "likes": _top(_items(_prefs(p, "likes") for p in profiles)),
            "dislikes": _top(_items(_prefs(p, "dislikes") for p in profiles)),
        },
        "calibration": dict(calibration),
        "coverage": coverage,
    }


def _prefs(profile: Mapping[str, Any], key: str) -> Any:
    prefs = profile.get("preferences")
    if isinstance(prefs, Mapping):
        return prefs.get(key)
    return profile.get(key)


def _education_level(text: str) -> str:
    lowered = text.lower()
    if any(w in lowered for w in ("phd", "doctor", "doctorate", "md ", "jd ")):
        return "Doctorate or professional"
    if any(w in lowered for w in ("master", "msc", "mba", "ma ", "m.s")):
        return "Master's"
    if any(w in lowered for w in ("bachelor", "ba ", "bs ", "b.a", "b.s", "undergraduate")):
        return "Bachelor's"
    if any(w in lowered for w in ("associate", "diploma", "certificate", "trade", "vocational")):
        return "Associate or vocational"
    if any(w in lowered for w in ("high school", "secondary", "ged")):
        return "High school"
    if any(w in lowered for w in ("student", "studying", "college")):
        return "Studying"
    return "Other"


# ----------------------------------------------------------- participation


def participation(conn: sqlite3.Connection) -> dict[str, dict[str, int]]:
    """Counts of what every person took part in: ``{persona_id: {kind: n}}``."""
    counts: dict[str, dict[str, int]] = {}

    def bump(persona_id: str, kind: str) -> None:
        counts.setdefault(persona_id, {})
        counts[persona_id][kind] = counts[persona_id].get(kind, 0) + 1

    # Runs made before snapshots existed have responses but no frozen rows,
    # so both tables count, each experiment once.
    for row in conn.execute(
        "SELECT persona_id, COUNT(DISTINCT experiment_id) AS n FROM ("
        "SELECT persona_id, experiment_id FROM experiment_personas "
        "UNION SELECT persona_id, experiment_id FROM experiment_responses) "
        "GROUP BY persona_id"
    ).fetchall():
        counts.setdefault(row["persona_id"], {})["experiments"] = row["n"]
    for row in conn.execute(
        "SELECT persona_id, COUNT(DISTINCT study_id) AS n FROM transcripts GROUP BY persona_id"
    ).fetchall():
        counts.setdefault(row["persona_id"], {})["studies"] = row["n"]
    for row in conn.execute("SELECT persona_ids FROM panels").fetchall():
        for persona_id in json_loads(row["persona_ids"], []):
            bump(persona_id, "panels")
    for row in conn.execute("SELECT persona_ids FROM ab_tests").fetchall():
        for persona_id in json_loads(row["persona_ids"], []):
            bump(persona_id, "ab_tests")
    for row in conn.execute("SELECT persona_ids FROM samples").fetchall():
        for persona_id in json_loads(row["persona_ids"], []):
            bump(persona_id, "audiences")
    for row in conn.execute(
        "SELECT persona_id, COUNT(DISTINCT chat_id) AS n FROM chats GROUP BY persona_id"
    ).fetchall():
        counts.setdefault(row["persona_id"], {})["chats"] = row["n"]
    return counts


def origin_label(origin: str, sample_names: Mapping[str, str] | None = None) -> str:
    """A readable name for where a person came from."""
    if origin.startswith("sample:"):
        sample_id = origin.split(":", 1)[1]
        name = (sample_names or {}).get(sample_id)
        return f"Audience sample: {name}" if name else "Audience sample"
    if origin.startswith("study:"):
        return "Built for a study"
    if origin == "manual":
        return "Added by hand"
    return "Built from the research"


def person_summary(
    persona: Persona,
    *,
    segment_names: Mapping[str, str],
    sample_names: Mapping[str, str],
    counts: Mapping[str, int] | None = None,
) -> dict[str, Any]:
    """The explorer's row for one person: enough to filter, sort and recognise them."""
    profile = persona.profile or {}
    took_part = counts or {}
    return {
        "id": persona.id,
        "name": persona.name,
        "kind": persona.kind,
        "role": persona.role,
        "status": persona.status,
        "origin": persona.origin,
        "origin_label": origin_label(persona.origin, sample_names),
        "version": persona.version,
        "segment_id": persona.segment_id,
        "segment_name": segment_names.get(persona.segment_id or "") if persona.segment_id else None,
        "age": profile.get("age") if isinstance(profile.get("age"), int | float) else None,
        "age_band": age_band(profile.get("age")),
        "gender": profile.get("gender"),
        "residence": profile.get("residence"),
        "occupation": occupation_title(profile),
        "income": income_midpoint(profile.get("income")),
        "price_sensitivity": price_sensitivity(profile),
        "decision_styles": decision_styles(profile),
        "quote": profile.get("quote"),
        "calibration": persona.calibration or {},
        "in_panel": persona.status == "active",
        "participation": dict(took_part),
        "participation_total": sum(
            took_part.get(k, 0) for k in ("experiments", "studies", "panels", "ab_tests")
        ),
        "created_at": persona.created_at,
    }


def _sample_names(conn: sqlite3.Connection) -> dict[str, str]:
    return {s.id: s.label for s in SampleStore(conn).list()}


def _segment_names(conn: sqlite3.Connection) -> dict[str, str]:
    names: dict[str, str] = {}
    segments = SegmentStore(conn)
    for brief in BriefStore(conn).list():
        for segment in segments.list_by_brief(brief.id):
            names[segment.id] = segment.name
    return names


# ------------------------------------------------------------------ query

SORTS = ("name", "age", "segment", "participation", "newest")


def query_people(
    conn: sqlite3.Connection,
    *,
    q: str = "",
    segment_ids: Sequence[str] = (),
    roles: Sequence[str] = (),
    statuses: Sequence[str] = (),
    origins: Sequence[str] = (),
    age_bands: Sequence[str] = (),
    price: Sequence[str] = (),
    calibration: str | None = None,
    took_part: str | None = None,
    audience_id: str | None = None,
    sort: str = "name",
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    """Filter, search, sort and page the synthetic customers.

    ``origins`` match the origin prefix (``prime``, ``sample``, ``study``,
    ``manual``), ``took_part`` is ``any`` or ``none``, ``calibration`` is
    ``passed``, ``failed`` or ``not_run``, and ``audience_id`` keeps only the
    members of one sample or saved set. Retired and rejected people are left
    out unless their status is asked for.
    """
    segment_names = _segment_names(conn)
    sample_names = _sample_names(conn)
    counts = participation(conn)
    people = PersonaStore(conn).list()
    wanted_status = set(statuses) if statuses else {"active", "draft", "sample"}
    members: set[str] | None = None
    if audience_id:
        sample = next((s for s in SampleStore(conn).list() if s.id == audience_id), None)
        members = set(sample.persona_ids) if sample else set()
    needle = q.strip().lower()
    rows = []
    for persona in people:
        if persona.status not in wanted_status:
            continue
        if members is not None and persona.id not in members:
            continue
        if roles and persona.role not in roles:
            continue
        if segment_ids and (persona.segment_id or "none") not in segment_ids:
            continue
        if origins and _origin_kind(persona.origin) not in origins:
            continue
        summary = person_summary(
            persona,
            segment_names=segment_names,
            sample_names=sample_names,
            counts=counts.get(persona.id),
        )
        if age_bands and summary["age_band"] not in age_bands:
            continue
        if price and summary["price_sensitivity"] not in price:
            continue
        if calibration:
            passed = (persona.calibration or {}).get("passed")
            state = "passed" if passed is True else "failed" if passed is False else "not_run"
            if state != calibration:
                continue
        if took_part == "any" and summary["participation_total"] == 0:
            continue
        if took_part == "none" and summary["participation_total"] > 0:
            continue
        if needle and needle not in _haystack(persona, summary):
            continue
        rows.append(summary)
    rows.sort(key=_sort_key(sort))
    facets = {
        "segments": _facet(rows, "segment_id", labels=segment_names, none_label="No segment"),
        "roles": _facet(rows, "role"),
        "statuses": _facet(rows, "status"),
        "origins": _facet(
            [{"origin_kind": _origin_kind(r["origin"])} for r in rows], "origin_kind"
        ),
        "age_bands": _facet(rows, "age_band", order=[b[0] for b in AGE_BANDS]),
        "price_sensitivity": _facet(rows, "price_sensitivity", order=["high", "medium", "low"]),
        "in_panel": sum(1 for r in rows if r["in_panel"]),
        "took_part": sum(1 for r in rows if r["participation_total"] > 0),
    }
    return {
        "total": len(rows),
        "offset": offset,
        "limit": limit,
        "items": rows[offset : offset + limit],
        "facets": facets,
    }


def _origin_kind(origin: str) -> str:
    return origin.split(":", 1)[0] if origin else "prime"


def _haystack(persona: Persona, summary: Mapping[str, Any]) -> str:
    profile = persona.profile or {}
    return " ".join(
        str(x)
        for x in (
            persona.name,
            summary.get("occupation"),
            summary.get("residence"),
            summary.get("segment_name"),
            profile.get("quote"),
            _text(profile.get("hobbies")),
            _text(profile.get("favorite_brands")),
            _text(profile.get("personality")),
            _text(profile.get("motivation")),
        )
        if x
    ).lower()


def _sort_key(sort: str):  # noqa: ANN202 - a key function
    if sort == "age":
        return lambda r: (r["age"] is None, r["age"] or 0, r["name"])
    if sort == "segment":
        return lambda r: (r["segment_name"] or "~", r["name"])
    if sort == "participation":
        return lambda r: (-r["participation_total"], r["name"])
    if sort == "newest":
        return lambda r: (r["created_at"], r["id"])
    return lambda r: (r["name"].lower(), r["id"])


def _facet(
    rows: Sequence[Mapping[str, Any]],
    key: str,
    *,
    labels: Mapping[str, str] | None = None,
    order: Sequence[str] | None = None,
    none_label: str = "Unknown",
) -> list[dict[str, Any]]:
    counter: Counter[str] = Counter(str(r.get(key) or "none") for r in rows)
    keys = list(order) if order else sorted(counter, key=lambda k: (-counter[k], k))
    keys = [k for k in keys if counter.get(k)] + [k for k in counter if order and k not in keys]
    return [
        {
            "key": k,
            "label": none_label if k == "none" else (labels or {}).get(k, k),
            "count": counter[k],
        }
        for k in keys
    ]


# ------------------------------------------------------------- archetypes


def archetypes(conn: sqlite3.Connection, *, persist: bool = True) -> list[dict[str, Any]]:
    """Every segment with its computed profile and member counts, plus the unsegmented.

    With ``persist``, the computed profile is stored on the segment row so
    other screens can read it without recomputing.
    """
    people = [p for p in PersonaStore(conn).list() if p.status in ("active", "draft", "sample")]
    total = len(people)
    by_segment: dict[str | None, list[Persona]] = {}
    for persona in people:
        by_segment.setdefault(persona.segment_id, []).append(persona)
    experiments = ExperimentStore(conn).list()
    exp_segments: dict[str | None, set[str]] = {}
    for experiment in experiments:
        for frozen in ExperimentPersonaStore(conn).list(experiment.id):
            exp_segments.setdefault(frozen.segment_id, set()).add(experiment.id)
    segments: list[Segment] = []
    segment_store = SegmentStore(conn)
    for brief in BriefStore(conn).list():
        segments.extend(segment_store.list_by_brief(brief.id))
    out = []
    changed: list[Segment] = []
    for segment in segments:
        members = by_segment.get(segment.id, [])
        profile = segment_profile(members, total=total)
        if persist and profile != segment.profile:
            segment.profile = profile
            changed.append(segment)
        out.append(_archetype_payload(segment, members, profile, exp_segments))
    if changed:
        segment_store.save_many(changed)
    unsegmented = by_segment.get(None, [])
    if unsegmented:
        profile = segment_profile(unsegmented, total=total)
        out.append(
            _archetype_payload(
                Segment(
                    id="none",
                    brief_id="",
                    name="No segment",
                    description="People whose segment was never set.",
                    jtbd="",
                ),
                unsegmented,
                profile,
                exp_segments,
            )
        )
    return out


def _archetype_payload(
    segment: Segment,
    members: Sequence[Persona],
    profile: Mapping[str, Any],
    exp_segments: Mapping[str | None, set[str]],
) -> dict[str, Any]:
    key = None if segment.id == "none" else segment.id
    return {
        "id": segment.id,
        "name": segment.name,
        "description": segment.description,
        "jtbd": segment.jtbd,
        "share": segment.share,
        "share_note": (
            "Intended share from the research, when known; composition is what was built."
        ),
        "size": len(members),
        "in_panel": sum(1 for m in members if m.status == "active"),
        "respondents": sum(1 for m in members if m.role == "respondent"),
        "experiments": sorted(exp_segments.get(key, set())),
        "profile": dict(profile),
    }


# ---------------------------------------------------------------- history


def history(conn: sqlite3.Connection, persona_id: str) -> dict[str, Any]:
    """Everything one person took part in, newest first, for display only."""
    events: list[dict[str, Any]] = []
    studies = {s.id: s for s in StudyStore(conn).list()}
    for row in conn.execute(
        "SELECT id, study_id, created_at, status FROM transcripts WHERE persona_id = ?",
        (persona_id,),
    ).fetchall():
        study = studies.get(row["study_id"])
        events.append(
            {
                "kind": "study",
                "id": row["study_id"],
                "title": study.goal if study else row["study_id"],
                "subtitle": f"{study.kind} interview" if study else "interview",
                "at": row["created_at"],
                "link": f"/studies/{row['study_id']}",
            }
        )
    for panel in PanelStore(conn).list():
        if persona_id in panel.persona_ids:
            events.append(
                {
                    "kind": "panel",
                    "id": panel.id,
                    "title": panel.prompt,
                    "subtitle": "Round table" if panel.kind == "table" else "Reaction wall",
                    "at": panel.created_at,
                    "link": "/panel",
                }
            )
    for test in ABTestStore(conn).list():
        if persona_id in test.persona_ids:
            events.append(
                {
                    "kind": "ab_test",
                    "id": test.id,
                    "title": test.label,
                    "subtitle": f"Quick test of {len(test.variants)} options",
                    "at": test.created_at,
                    "link": f"/vera?test={test.id}",
                }
            )
    experiments = {e.id: e for e in ExperimentStore(conn).list()}
    responses = ResponseStore(conn)
    took_part = list(ExperimentPersonaStore(conn).experiments_for(persona_id))
    for row in conn.execute(
        "SELECT DISTINCT experiment_id FROM experiment_responses WHERE persona_id = ?",
        (persona_id,),
    ).fetchall():
        if row["experiment_id"] not in took_part:
            took_part.append(row["experiment_id"])
    for experiment_id in took_part:
        experiment = experiments.get(experiment_id)
        if experiment is None:
            continue
        answers = []
        primary = (experiment.hypothesis or {}).get("primary_metric")
        names = {
            v["letter"]: v.get("name") or v["letter"]
            for v in (experiment.design or {}).get("variants", [])
        }
        for response in responses.list(experiment_id):
            if response.persona_id != persona_id or response.error:
                continue
            answers.append(
                {
                    "variant": response.variant,
                    "variant_name": names.get(response.variant, response.variant),
                    "primary_metric": primary,
                    "value": response.measures.get(primary) if primary else None,
                    "measures": response.measures,
                    "reason": response.reason,
                }
            )
        events.append(
            {
                "kind": "experiment",
                "id": experiment.id,
                "title": experiment.name,
                "subtitle": (
                    f"{experiment.status}, {len(answers)} session"
                    + ("s" if len(answers) != 1 else "")
                ),
                "at": (experiment.execution or {}).get("started_at") or experiment.created_at,
                "link": f"/vera/experiments/{experiment.id}",
                "answers": answers,
            }
        )
    audiences = [
        {
            "id": s.id,
            "label": s.label,
            "kind": s.kind,
            "size": len(s.persona_ids),
            "status": s.status,
        }
        for s in SampleStore(conn).containing(persona_id)
    ]
    events.sort(key=lambda e: e["at"] or "", reverse=True)
    return {
        "persona_id": persona_id,
        "events": events,
        "audiences": audiences,
        "note": (
            "History is shown for your reference only. It is never included in a "
            "respondent's prompt, so earlier answers cannot shape later ones."
        ),
    }


__all__ = [
    "AGE_BANDS",
    "age_band",
    "archetypes",
    "decision_styles",
    "history",
    "income_midpoint",
    "occupation_title",
    "origin_label",
    "participation",
    "person_summary",
    "price_sensitivity",
    "query_people",
    "segment_profile",
]
