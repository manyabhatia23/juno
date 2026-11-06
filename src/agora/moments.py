"""The dates coming up that marketers plan around, worked out in code.

No model and no network: fixed dates and calendar rules for the markets listed
here. Anywhere else gets the worldwide dates, and the research searches the web
for that market's own holidays (see :func:`moments_query`).
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

_US = {"united states", "usa", "us", "america", "north america"}
_UK = {"united kingdom", "uk", "britain", "england", "ireland"}


def _nth_weekday(year: int, month: int, weekday: int, nth: int) -> date:
    """The nth (1-based) weekday of a month; Monday is 0."""
    first = date(year, month, 1)
    return first + timedelta(days=(weekday - first.weekday()) % 7 + 7 * (nth - 1))


def _last_weekday(year: int, month: int, weekday: int) -> date:
    end = date(year + (month == 12), month % 12 + 1, 1) - timedelta(days=1)
    return end - timedelta(days=(end.weekday() - weekday) % 7)


def _easter(year: int) -> date:
    """Western Easter Sunday (anonymous Gregorian algorithm)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    m = (32 + 2 * e + 2 * i - h - k) % 7
    n = (a + 11 * h + 19 * m) // 433
    month = (h + m - 7 * n + 90) // 25
    return date(year, month, (h + m - 7 * n + 33 * month + 19) % 32)


def _calendar(year: int, market: str) -> list[tuple[str, date]]:
    days = [
        ("Valentine's Day", date(year, 2, 14)),
        ("Christmas", date(year, 12, 25)),
        ("New Year's Eve", date(year, 12, 31)),
    ]
    # Thanksgiving's Friday: the US date that retailers elsewhere also use.
    black_friday = _nth_weekday(year, 11, 3, 4) + timedelta(days=1)
    days += [
        ("Black Friday", black_friday),
        ("Cyber Monday", black_friday + timedelta(days=3)),
    ]
    if market in _US:
        days += [
            ("Thanksgiving", _nth_weekday(year, 11, 3, 4)),
            ("The Super Bowl", _nth_weekday(year, 2, 6, 2)),
            ("Easter", _easter(year)),
            ("Mother's Day", _nth_weekday(year, 5, 6, 2)),
            ("Memorial Day", _last_weekday(year, 5, 0)),
            ("Father's Day", _nth_weekday(year, 6, 6, 3)),
            ("Fourth of July", date(year, 7, 4)),
            ("Labor Day", _nth_weekday(year, 9, 0, 1)),
            ("Halloween", date(year, 10, 31)),
        ]
    elif market in _UK:
        days += [
            ("Boxing Day", date(year, 12, 26)),
            ("Mothering Sunday", _easter(year) - timedelta(days=21)),
            ("Easter", _easter(year)),
            ("Father's Day", _nth_weekday(year, 6, 6, 3)),
            ("Halloween", date(year, 10, 31)),
        ]
    return days


def upcoming_moments(
    market: str | None = None, today: date | None = None, days: int = 90, limit: int = 6
) -> list[dict[str, Any]]:
    """The next dates worth planning around, soonest first."""
    now = today or date.today()
    key = (market or "united states").strip().lower()
    found = [
        {"name": name, "date": when.isoformat(), "days_away": (when - now).days}
        for year in (now.year, now.year + 1)
        for name, when in _calendar(year, key)
        if 0 <= (when - now).days <= days
    ]
    return sorted(found, key=lambda m: m["days_away"])[:limit]


def moments_line(market: str | None = None, today: date | None = None) -> str:
    """The upcoming dates as one line for a prompt."""
    return "; ".join(
        f"{m['name']} ({m['date']}, {m['days_away']} days away)"
        for m in upcoming_moments(market, today)
    )


def moments_query(company: str, market: str | None, today: date | None = None) -> str:
    """A web search for what this company and its rivals do around the coming dates."""
    now = today or date.today()
    names = [m["name"] for m in upcoming_moments(market, now, limit=2)]
    when = " and ".join(names) if names else f"holidays {now:%B %Y}"
    return f"{company} {when} {now.year} promotions campaigns offers"
