"""The persona poster: nickname, strips and columns from the profile alone."""

from __future__ import annotations

from agora.pipeline.persona_poster import income, key_phrase, nickname, poster
from conftest import make_profile


def test_nickname_needs_a_descriptor_the_profile_earns() -> None:
    profile = make_profile("Denise Carver", decision_style="Deliberate and budget-driven.")
    assert nickname(profile, "Denise Carver") == "Deliberate Denise"
    # Nothing in the profile starts with Q: just the name, no invented label.
    assert nickname(make_profile("Quinn"), "Quinn") is None


def test_income_from_field_or_job_description() -> None:
    assert income({"income": "$70,000–$110,000 a year"}) == "$70,000–$110,000 a year"
    job = {"occupation": {"title": "x", "description": "She earns about $52,000 a year."}}
    assert income(job) == "$52,000 a year"
    assert income({"occupation": {"description": "He earns about €1,850 net per month."}}) == (
        "€1,850 a month"
    )
    assert income({}) is None


def test_key_phrase_bolds_the_lead_not_the_subject() -> None:
    assert key_phrase("Save €200 a month toward a deposit on a flat") == {
        "bold": "Save €200 a month",
        "rest": "toward a deposit on a flat",
    }
    assert key_phrase("She needs a fast meal that fits a tight week")["bold"] == "A fast meal"
    # Marks in the middle are dropped rather than shown as asterisks.
    mid = key_phrase("Build a **consistent routine** at home")
    assert "**" not in mid["bold"] + mid["rest"]
    assert key_phrase("**Reduce food waste** and impulse spending") == {
        "bold": "Reduce food waste",
        "rest": "and impulse spending",
    }


def test_poster_keeps_only_sections_the_profile_has() -> None:
    profile = make_profile(
        "Priya Raman",
        residence="Austin, Texas, United States",
        media_diet=["Instagram food accounts", "Podcasts on tech", "@halfbakedharvest"],
        favorite_brands=["Trader Joe's", "Stanley"],
        purchase_trigger="A meeting runs over lunch.",
        brand_opinion="Thinks the app is clumsy but the fries are reliable.",
    )
    body = poster(profile, "McDonald's")
    assert body["demographics"][3] == {"label": "Education", "value": "—"}
    assert body["demographics"][4]["value"] == "Austin, Texas"
    assert body["opinion"] == {
        "title": "Current opinion of McDonald's",
        "text": "Thinks the app is clumsy but the fries are reliable.",
    }
    assert [d["label"] for d in body["decision"]] == ["Decides", "Trigger", "Deal-breaker"]
    assert body["platforms"] == ["Instagram", "Podcasts"]
    assert body["follows"] == ["@halfbakedharvest"]
    assert body["brands"] == ["Trader Joe's", "Stanley"]
    assert "Priya matters to McDonald's" in body["bio"]


def test_prompt_asks_for_the_poster_fields() -> None:
    from agora.prompting import load_prompt

    text = load_prompt("persona_synthesis")
    for key in ("income", "education", "brand_opinion", "purchase_trigger", "time_to_buy"):
        assert f'"{key}"' in text
    assert '"favorite_brands"' in text and '"follows"' in text
