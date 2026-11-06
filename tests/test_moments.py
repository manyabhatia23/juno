"""Tests for the dates worked out in :mod:`agora.moments`."""

from __future__ import annotations

from datetime import date

from agora.moments import moments_line, moments_query, upcoming_moments


def test_us_dates_from_early_november() -> None:
    found = upcoming_moments("United States", date(2026, 11, 6))
    names = [m["name"] for m in found]
    assert names[:4] == ["Thanksgiving", "Black Friday", "Cyber Monday", "Christmas"]
    assert found[0]["date"] == "2026-11-26" and found[0]["days_away"] == 20


def test_other_markets_skip_us_only_dates() -> None:
    names = [m["name"] for m in upcoming_moments("India", date(2026, 11, 6))]
    assert "Thanksgiving" not in names and "Christmas" in names
    uk = [m["name"] for m in upcoming_moments("UK", date(2026, 11, 6))]
    assert "Boxing Day" in uk and "Thanksgiving" not in uk


def test_dates_cross_the_new_year_and_read_as_text() -> None:
    names = [m["name"] for m in upcoming_moments(None, date(2026, 12, 28))]
    assert names[0] == "New Year's Eve" and "Valentine's Day" in names
    assert "Thanksgiving (2026-11-26, 20 days away)" in moments_line(None, date(2026, 11, 6))
    query = moments_query("Downy", None, date(2026, 11, 6))
    assert query.startswith("Downy Thanksgiving and Black Friday 2026")
