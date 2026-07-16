"""Render a persona into the first-person embodiment system prompt.

The interview engine imports :func:`render_persona_system` to build the
``system`` message that makes an LLM answer as the persona. The persona profile
(a nested dict following the TinyTroupe agent-spec shape) is serialized into a
readable outline rather than raw JSON, so the model reads it as a description of
a person.
"""

from __future__ import annotations

from typing import Any

from agora.prompting import UNTRUSTED_RULES, fence_data, render_prompt
from agora.types import Persona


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


def serialize_profile(profile: dict[str, Any]) -> str:
    """Serialize a persona profile into a readable outline.

    Parameters
    ----------
    profile : dict
        The persona profile following the TinyTroupe agent-spec shape.

    Returns
    -------
    str
        A multi-line outline describing the person, top-level keys as headings.
    """
    sections: list[str] = []
    for key, value in profile.items():
        label = _humanize_key(str(key))
        if isinstance(value, (dict, list, tuple)):
            body = "\n".join(_render_value(value, 1))
            sections.append(f"{label}:\n{body}" if body else f"{label}:")
        else:
            sections.append(f"{label}: {value}")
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
        untrusted_rules=UNTRUSTED_RULES,
    )
