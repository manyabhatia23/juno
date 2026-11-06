"""A persona as a one-page poster, laid out the way marketers present them.

:func:`poster` turns a persona profile into the sections of a persona poster:
an alliterative nickname ("Deliberate Denise"), a short bio ending with why
they matter to the brand, a demographic strip, their quote, motivations and
frustrations with the key phrase picked out, their current view of the brand,
how they decide, the media they use and the brands they like.

Everything comes from the profile in code: a section the profile has nothing
for is left out, never filled in. The nickname is only used when one of the
profile's own words supports it.
"""

from __future__ import annotations

import re
from typing import Any

# Descriptors a profile can earn, with the words that earn them. A nickname
# needs the descriptor to share the first letter of the person's first name.
DESCRIPTORS: tuple[tuple[str, str], ...] = (
    ("Accuracy-First", r"accura|wrong order|missing item"),
    ("App-Savvy", r"\bapps?\b|delivery apps|digital"),
    ("Budget-Minded", r"budget|price-sensitive|cap\b|limit"),
    ("Busy", r"busy|between meetings|short (lunch )?breaks?"),
    ("Careful", r"careful|counts|checks the total|deliberate"),
    ("Cash-Only", r"pays cash|cash\b"),
    ("Convenience-Seeking", r"convenien|quick|fast meal"),
    ("Deliberate", r"deliberate"),
    ("Deal-Hunting", r"deals?\b|discount|offers?\b|coupon"),
    ("Drive-Thru", r"drive-thru|drive-through"),
    ("Exacting", r"accuracy|reliab|baseline"),
    ("Efficient", r"efficien|time is worth|my time"),
    ("Family-First", r"\bkids\b|family|children"),
    ("Frugal", r"frugal|saving|thrift|cut back|cutting back"),
    ("Fixed-Income", r"fixed income|pension"),
    ("Generous", r"pays for (his|her|their)|buying for"),
    ("Grab-and-Go", r"grab|on the go|on the road"),
    ("Health-Conscious", r"health|nutrition|calori|fitness"),
    ("Habit-Driven", r"habit|routine"),
    ("Hustling", r"side hustle|second job|freelanc"),
    ("Informed", r"reviews?|ratings?|research"),
    ("Independent", r"independen|self-employed|own business"),
    ("Juggling", r"juggl|between work|school pickup"),
    ("Keen", r"keen|enthusias"),
    ("Lunch-Break", r"lunch break|lunch breaks"),
    ("Loyal", r"\bloyal\b|\bgo-to\b"),
    ("Mindful", r"mindful"),
    ("Money-Wise", r"money|spend|ledger|spreadsheet"),
    ("Night-Shift", r"night shift|late shift"),
    ("No-Nonsense", r"blunt|no-nonsense|straightforward"),
    ("Organised", r"organi[sz]ed|planned|plans ahead"),
    ("On-the-Go", r"on the go|commut|in (his|her|their) van"),
    ("Practical", r"practical|sensible"),
    ("Precise", r"precise|accuracy|checks the bag"),
    ("Price-Checking", r"checks prices|compares (prices|fees|total)|price first"),
    ("Quality-Seeking", r"quality|worth it|worth the"),
    ("Quick-Decision", r"decides quickly|quick and practical|fast but"),
    ("Reliability-Seeking", r"reliab|dependable"),
    ("Routine-Loving", r"routine|saturday|every week"),
    ("Social", r"friends|teammates|social|with colleagues"),
    ("Saturday", r"saturday"),
    ("Sceptical", r"sceptic|skeptic|distrust"),
    ("Thrifty", r"thrift|frugal|saving"),
    ("Time-Strapped", r"time-strapped|no time|short of time|between meetings|busy"),
    ("Tech-Savvy", r"\btech\b|software|app"),
    ("Value-Seeking", r"value|worth"),
    ("Weekly-Treat", r"once a week|weekly|treat"),
    ("Watchful", r"checks|counts|watch"),
    ("Young-Professional", r"young professional|graduate"),
    ("Zero-Waste", r"waste"),
)

_INCOME_RE = re.compile(
    r"(?:earns?|income of|makes?|salary of|on)\s+(?:about|around|roughly)?\s*"
    r"((?:[$€£]|aud\s?|usd\s?|cad\s?)\s?\d[\d,.]*\d(?:k\b)?(?:\s?(?:to|-|–)\s?[$€£]?\d[\d,.]*\d(?:k\b)?)?)"
    r"(?:\s+(?:net\s+)?(?:a|per)\s+(year|month|week)|\s+(annually|monthly))?",
    re.IGNORECASE,
)
_BOLD_STOP = re.compile(
    r"\s(?:without|while|so|because|by|when|after|before|and|but|to|in|at|on|for|under|toward|"
    r"towards|with|that|than|instead|rather|near|from)\s"
)
_SUBJECT_RE = re.compile(r"^(?:he|she|they)\s+(?:needs?|wants?|is|are|hopes?)\s+(?:to\s+)?", re.I)
_PLATFORMS: tuple[tuple[str, str], ...] = (
    ("Instagram", r"instagram"),
    ("TikTok", r"tiktok"),
    ("YouTube", r"youtube"),
    ("Facebook", r"facebook"),
    ("Reddit", r"reddit|r/\w+"),
    ("LinkedIn", r"linkedin"),
    ("Pinterest", r"pinterest"),
    ("X", r"\btwitter\b|\bx\.com\b|\bon x\b"),
    ("Snapchat", r"snapchat"),
    ("WhatsApp", r"whatsapp|group chats?"),
    ("Podcasts", r"podcast"),
    ("Newsletters", r"newsletter|substack"),
    ("TV", r"\btv\b|television"),
    ("Radio", r"radio"),
    ("News", r"news\b|gazette|times|post\b|journal|headlines"),
    ("Reviews", r"yelp|google maps|trustpilot|reviews"),
)


def _text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return " ".join(_text(v) for v in value)
    if isinstance(value, dict):
        return " ".join(_text(v) for v in value.values())
    return "" if value is None else str(value)


def _strings(value: Any) -> list[str]:
    if isinstance(value, list):
        return [
            str(v).strip() for v in value if isinstance(v, str | int | float) and str(v).strip()
        ]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def _first_sentence(text: str) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    match = re.match(r"(.+?[.!?])(?:\s|$)", text)
    return match.group(1) if match else text


def nickname(profile: dict[str, Any], name: str) -> str | None:
    """'Deliberate Denise', when a descriptor the profile earns shares her initial."""
    first = name.split()[0] if name.split() else ""
    if not first:
        return None
    words = _text(
        [
            profile.get("personality"),
            profile.get("decision_style"),
            profile.get("buying_behavior"),
            profile.get("behavior"),
            profile.get("behaviors"),
            profile.get("context"),
            profile.get("beliefs"),
        ]
    ).lower()
    for descriptor, pattern in DESCRIPTORS:
        if descriptor[0].lower() == first[0].lower() and re.search(pattern, words):
            return f"{descriptor} {first}"
    return None


def income(profile: dict[str, Any]) -> str | None:
    """Their stated income, or one written into their job description."""
    stated = profile.get("income")
    if isinstance(stated, str | int | float) and str(stated).strip():
        return str(stated).strip()
    occupation = profile.get("occupation")
    text = _text([occupation, profile.get("context")])
    match = _INCOME_RE.search(text)
    if not match:
        return None
    amount = match.group(1).strip().upper().replace("AUD", "AUD ").replace("  ", " ")
    period = (match.group(2) or match.group(3) or "").lower()
    period = {"annually": "year", "monthly": "month"}.get(period, period)
    return f"{amount} a {period}" if period else amount


def key_phrase(item: str) -> dict[str, str]:
    """Split a bullet into a bold lead (its key phrase) and the rest."""
    item = re.sub(r"\s+", " ", item).strip().rstrip(".")
    explicit = re.match(r"\*\*(.+?)\*\*\s*(.*)", item)
    if explicit:
        return {"bold": explicit.group(1), "rest": explicit.group(2)}
    item = _SUBJECT_RE.sub("", item.replace("**", ""))
    item = item[:1].upper() + item[1:]
    words = item.split()
    if len(words) <= 4:
        return {"bold": item, "rest": ""}
    # Bold up to the first linking word after at least three words.
    lead_words = 3
    for index in range(3, min(len(words), 7)):
        if _BOLD_STOP.fullmatch(f" {words[index].lower()} "):
            lead_words = index
            break
    else:
        lead_words = 4 if len(words) > 6 else len(words)
    bold = " ".join(words[:lead_words]).rstrip(",;:")
    return {"bold": bold, "rest": " ".join(words[lead_words:])}


def platforms(profile: dict[str, Any]) -> list[str]:
    media = _text(profile.get("media_diet")).lower()
    return [label for label, pattern in _PLATFORMS if re.search(pattern, media)]


def follows(profile: dict[str, Any]) -> list[str]:
    """Accounts they follow: a ``follows`` list, plus any @handles in their media."""
    found = _strings(profile.get("follows"))
    found += re.findall(r"@[A-Za-z0-9_.]{2,30}", _text(profile.get("media_diet")))
    return list(dict.fromkeys(found))[:6]


def poster(profile: dict[str, Any], brand: str | None = None) -> dict[str, Any]:
    """The poster sections for one persona (absent sections are omitted)."""
    name = str(profile.get("name") or "").strip()
    first = name.split()[0] if name else "They"
    occupation = profile.get("occupation")
    title = occupation.get("title") if isinstance(occupation, dict) else occupation
    age = profile.get("age")
    residence = str(profile.get("residence") or "").strip()

    lead = ", ".join(part for part in (f"{age}" if age else "", str(title or "").strip()) if part)
    bio_parts = []
    if lead:
        bio_parts.append(f"{lead}{f', {residence}' if residence else ''}.")
    context = _first_sentence(str(profile.get("context") or ""))
    if context:
        bio_parts.append(context)
    opportunity = _first_sentence(str(profile.get("opportunity") or ""))
    if opportunity:
        who = f"{first} matters to {brand}" if brand else f"Why {first} matters"
        bio_parts.append(f"{who}: {opportunity[:1].lower() + opportunity[1:]}")

    demographics = [
        {"label": "Age", "value": str(age) if age else "—"},
        {"label": "Gender", "value": str(profile.get("gender") or "—")},
        {"label": "Income", "value": income(profile) or "—"},
        {"label": "Education", "value": str(profile.get("education") or "—")},
        # "Austin, Texas, United States" → "Austin, Texas": the strip is narrow.
        {"label": "City", "value": ", ".join(residence.split(", ")[:2]) or "—"},
    ]

    motivations = [*_strings(profile.get("goals"))]
    if profile.get("motivation"):
        motivations.insert(0, _first_sentence(str(profile["motivation"])))
    frustrations = [*_strings(profile.get("pains"))]

    opinion_text = str(profile.get("brand_opinion") or "").strip()
    opinion = (
        {
            "title": f"Current opinion of {brand}" if brand else "Current opinion",
            "text": opinion_text,
        }
        if opinion_text
        else (
            {"title": "What they do today", "text": str(profile["behavior"]).strip()}
            if profile.get("behavior")
            else None
        )
    )

    decision = [
        {"label": label, "value": _first_sentence(str(profile.get(key) or ""))}
        for label, key in (
            ("Decides", "decision_style"),
            ("Trigger", "purchase_trigger"),
            ("Deal-breaker", "barrier"),
            ("Time to buy", "time_to_buy"),
        )
        if str(profile.get(key) or "").strip()
    ]

    return {
        "name": name,
        "nickname": nickname(profile, name),
        "bio": " ".join(bio_parts),
        "demographics": demographics,
        "quote": str(profile.get("quote") or "").strip() or None,
        "motivations": [key_phrase(m) for m in motivations[:4]],
        "frustrations": [key_phrase(p) for p in frustrations[:4]],
        "opinion": opinion,
        "decision": decision,
        "platforms": platforms(profile),
        "follows": follows(profile),
        "media": _strings(profile.get("media_diet"))[:5],
        "brands": _strings(profile.get("favorite_brands"))[:6],
        "hobbies": _strings(profile.get("hobbies"))[:5],
    }
