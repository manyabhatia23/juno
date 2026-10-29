"""Render a persona into the first-person embodiment system prompt.

The interview engine imports :func:`render_persona_system` to build the
``system`` message that makes an LLM answer as the persona. The persona profile
(a nested dict following the TinyTroupe agent-spec shape) is serialized into a
readable outline rather than raw JSON, so the model reads it as a description of
a person.
"""

from __future__ import annotations

from typing import Any

from agora.prompting import RESPONDENT_RULES, fence_data, render_prompt
from agora.types import Persona

# The six consumer-insight sections every persona carries, in display order.
# They are rendered as labelled sections ahead of the rest of the profile, both
# in the embodiment prompt and in ``agora personas show``.
CONSUMER_PROFILE_KEYS: tuple[str, ...] = (
    "context",
    "motivation",
    "behavior",
    "barrier",
    "decision_style",
    "opportunity",
)
CONSUMER_PROFILE_LABELS: dict[str, str] = {
    "context": "Context",
    "motivation": "Motivation",
    "behavior": "Behavior",
    "barrier": "Barrier",
    "decision_style": "Decision style",
    "opportunity": "Opportunity",
}


def _humanize_key(key: str) -> str:
    """Turn a snake_case profile key into a readable label.

    Parameters
    ----------
    key : str
        Profile dictionary key, e.g. ``"buying_behavior"``.

    Returns
    -------
    str
        Title-cased label, e.g. ``"Buying Behavior"``.
    """
    return key.replace("_", " ").strip().title()


def _render_value(value: Any, indent: int) -> list[str]:
    """Render one profile value into indented outline lines.

    Parameters
    ----------
    value : Any
        A scalar, list, or nested mapping from the profile.
    indent : int
        Current indentation depth (in levels of two spaces).

    Returns
    -------
    list of str
        Outline lines for this value.
    """
    pad = "  " * indent
    lines: list[str] = []
    if isinstance(value, dict):
        for key, sub in value.items():
            label = _humanize_key(str(key))
            if isinstance(sub, (dict, list)):
                lines.append(f"{pad}- {label}:")
                lines.extend(_render_value(sub, indent + 1))
            else:
                lines.append(f"{pad}- {label}: {sub}")
    elif isinstance(value, (list, tuple)):
        for item in value:
            if isinstance(item, (dict, list)):
                lines.extend(_render_value(item, indent))
            else:
                lines.append(f"{pad}- {item}")
    else:
        lines.append(f"{pad}{value}")
    return lines


def _render_section(label: str, value: Any) -> str:
    """Render one labelled top-level section of the outline."""
    if isinstance(value, (dict, list, tuple)):
        body = "\n".join(_render_value(value, 1))
        return f"{label}:\n{body}" if body else f"{label}:"
    return f"{label}: {value}"


def render_consumer_sections(profile: dict[str, Any]) -> list[str]:
    """Render the six consumer-insight sections present in ``profile``.

    Parameters
    ----------
    profile : dict
        A persona profile; personas synthesized before these keys existed
        simply have none, and render nothing here.

    Returns
    -------
    list of str
        One labelled block per present, non-empty key, in display order.
    """
    sections: list[str] = []
    for key in CONSUMER_PROFILE_KEYS:
        value = profile.get(key)
        if value in (None, "", [], {}):
            continue
        sections.append(_render_section(CONSUMER_PROFILE_LABELS[key], value))
    return sections


def serialize_profile(profile: dict[str, Any]) -> str:
    """Serialize a persona profile into a readable outline.

    The six consumer-insight sections (:data:`CONSUMER_PROFILE_KEYS`) come
    first, under their fixed labels; every other key follows in profile order.

    Parameters
    ----------
    profile : dict
        The persona profile following the TinyTroupe agent-spec shape.

    Returns
    -------
    str
        A multi-line outline describing the person, top-level keys as headings.
    """
    sections: list[str] = render_consumer_sections(profile)
    for key, value in profile.items():
        if key in CONSUMER_PROFILE_KEYS:
            continue
        sections.append(_render_section(_humanize_key(str(key)), value))
    return "\n\n".join(sections)


def render_persona_system(persona: Persona) -> str:
    """Render the first-person embodiment system prompt for a persona.

    Parameters
    ----------
    persona : Persona
        The persona to embody; its ``profile`` is serialized into the prompt.

    Returns
    -------
    str
        The rendered system prompt instructing the model to answer as the
        persona.
    """
    return render_prompt(
        "persona_system",
        profile=fence_data(serialize_profile(persona.profile), "PERSONA_PROFILE"),
        untrusted_rules=RESPONDENT_RULES,
    )
