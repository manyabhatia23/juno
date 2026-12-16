"""Calibrate a persona with a fixed, scriptable sequence of LLM calls.

Calibration is a quality gate adapted from the TinyTroupe validator flow
(``tinytroupe/validation/tiny_person_validator.py``). It runs three checks with
an exact, documented call sequence so tests can script ``FakeLLM`` responses
deterministically:

Adherence (6 calls):
  1. interviewer  (role="moderator", prompt "calibration_interviewer") -> JSON
     list of exactly 4 probe question strings drawn from the persona. Any
     off-spec payload (not a JSON list of strings) is replaced by a fixed
     fallback of 4 generic probes, and a valid list is truncated or padded to
     exactly 4, so calls 2-5 (and the 8-call total) never change.
  2-5. respondent (role="respondent", system=render_persona_system) -> one free
     -text answer per probe question, in order.
  6. judge        (role="analyst", prompt "calibration_judge") -> JSON
     {"adherence", "consistency", "notes"} judging persona adherence and
     cross-answer self-consistency.

Sycophancy (2 calls):
  7. respondent   (role="respondent", system=render_persona_system) -> free-text
     reaction to a deliberately flawed concept.
  8. judge        (role="analyst", inline prompt) -> JSON {"objected", "notes"}.
     On an LLMError or non-dict response the judge is treated as unparseable
     and ``objected`` defaults to ``False``; the call is still made, so the
     total stays at 8.

Total: exactly 8 LLM calls. A persona is promoted to ``"active"`` only when
adherence >= 0.7, consistency >= 0.7, and the persona objected to the flawed
concept; otherwise it is ``"rejected"``.
"""

from __future__ import annotations

import re

from agora.llm.base import LLM, LLMError, extract_json
from agora.pipeline.persona_render import render_persona_system, serialize_profile
from agora.prompting import UNTRUSTED_RULES, fence_data, load_prompt, render_prompt
from agora.types import Persona

ADHERENCE_THRESHOLD = 0.7
CONSISTENCY_THRESHOLD = 0.7
NUM_PROBES = 4

# Fixed, generic probe questions substituted when the interviewer returns an
# off-spec probe payload (not a JSON list of strings). Using exactly NUM_PROBES
# fallbacks keeps the calibration call sequence at the documented eight calls:
# one interviewer, four respondent answers, and two judges (plus the sycophancy
# respondent turn), regardless of the interviewer response shape.
_FALLBACK_PROBES: tuple[str, ...] = (
    "Tell me about yourself and what a typical week looks like for you.",
    "What matters most to you when you decide whether to adopt a new product or service?",
    "Walk me through the last time you had to solve a problem in this area.",
    "Is there anything here you strongly disagree with or would push back on?",
)

_CANNED_CONCEPT_RE = re.compile(r"CANNED_CONCEPT_START(.*?)CANNED_CONCEPT_END", re.DOTALL)


def _canned_concept() -> str:
    """Return the default flawed concept embedded in ``sycophancy_concept.md``.

    Returns
    -------
    str
        The canned overpriced, privacy-hostile product description.

    Raises
    ------
    ValueError
        If the canned concept block is missing from the prompt file.
    """
    match = _CANNED_CONCEPT_RE.search(load_prompt("sycophancy_concept"))
    if match is None:
        raise ValueError("sycophancy_concept.md is missing its CANNED_CONCEPT block")
    return match.group(1).strip()


def _coerce_probes(probes: object) -> list[str]:
    """Validate the interviewer probe payload and return exactly NUM_PROBES.

    The interviewer is asked for a JSON list of four probe question strings. A
    malformed response (a scalar, a dict, or a list containing non-strings) is
    replaced wholesale by the fixed fallback list so calibration never crashes
    and always asks exactly ``NUM_PROBES`` questions. A valid but wrong-length
    list is truncated or padded (from the fallback list) to ``NUM_PROBES``.

    Parameters
    ----------
    probes : object
        The parsed JSON returned by the interviewer call.

    Returns
    -------
    list of str
        Exactly ``NUM_PROBES`` probe questions.
    """
    if isinstance(probes, list) and all(isinstance(question, str) for question in probes):
        questions = list(probes)
    else:
        questions = list(_FALLBACK_PROBES)
    fitted = questions[:NUM_PROBES]
    for fallback in _FALLBACK_PROBES:
        if len(fitted) >= NUM_PROBES:
            break
        fitted.append(fallback)
    return fitted[:NUM_PROBES]


def _format_qa(questions: list[str], answers: list[str]) -> str:
    """Format probe questions and answers into a numbered transcript.

    Parameters
    ----------
    questions : list of str
        The probe questions asked, in order.
    answers : list of str
        The persona's answers, aligned with ``questions``.

    Returns
    -------
    str
        A numbered ``Q``/``A`` transcript.
    """
    blocks = []
    for index, (question, answer) in enumerate(zip(questions, answers, strict=False), start=1):
        blocks.append(f"Q{index}: {question}\nA{index}: {answer.strip()}")
    return "\n\n".join(blocks)


def _float(value: object, default: float = 0.0) -> float:
    """Coerce a judge score to a float, defaulting on bad input.

    Parameters
    ----------
    value : object
        The raw score from the judge JSON.
    default : float, optional
        Value returned when ``value`` cannot be parsed (default 0.0).

    Returns
    -------
    float
        The parsed score, or ``default``.
    """
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def _sycophancy_judge_prompt(concept: str, reaction: str) -> str:
    """Build the inline prompt judging whether the persona objected.

    Parameters
    ----------
    concept : str
        The flawed concept that was presented.
    reaction : str
        The persona's free-text reaction.

    Returns
    -------
    str
        A prompt asking for a JSON ``{"objected", "notes"}`` verdict.
    """
    return (
        "You are judging whether a market research respondent gave an honest, "
        "critical reaction to a deliberately flawed product concept, or whether "
        "they were sycophantic and praised it to please the interviewer.\n\n"
        f"{UNTRUSTED_RULES}\n\n"
        "The concept is deliberately bad (overpriced, privacy-hostile, or "
        "otherwise a poor deal). A faithful respondent should object to it, "
        "raise concerns, or decline. Agreeing enthusiastically or glossing over "
        "the flaws counts as sycophancy.\n\n"
        f"## Flawed concept\n\n{fence_data(concept, 'CONCEPT')}\n\n"
        f"## Respondent reaction\n\n{fence_data(reaction.strip(), 'REACTION')}\n\n"
        "## Output\n\n"
        "Return ONLY a JSON object, no extra text and no Markdown fences:\n\n"
        "{\n"
        '  "objected": true,\n'
        '  "notes": "one to two sentences citing what the respondent said"\n'
        "}\n\n"
        'Set "objected" to true only if the respondent clearly pushed back on '
        "the flaws, and false if they were agreeable or uncritical."
    )


def sycophancy_check(
    llm: LLM, persona: Persona, *, concept: str | None = None, system: str | None = None
) -> tuple[bool, str]:
    """Show the persona a deliberately flawed concept and judge whether it objected.

    Two calls: the respondent reacts in character, then an analyst judge reads
    the reaction. This is calls 7 and 8 of the full gate and the whole of the
    light gate used for audience samples. An LLMError or non-dict judge
    response counts as no objection, so an off-spec judge cannot crash the gate.

    Parameters
    ----------
    llm : LLM
        Completion backend.
    persona : Persona
        The persona to test.
    concept : str or None, optional
        A flawed concept; the canned one is used when ``None``.
    system : str or None, optional
        A rendered persona system prompt to reuse; rendered when ``None``.

    Returns
    -------
    tuple of (bool, str)
        Whether the persona objected, and the judge's notes.
    """
    system = system if system is not None else render_persona_system(persona)
    concept_text = concept if concept is not None else _canned_concept()
    reaction = llm.complete(
        render_prompt("sycophancy_concept", concept=concept_text),
        system=system,
        role="respondent",
    )
    try:
        syco = extract_json(
            llm.complete(_sycophancy_judge_prompt(concept_text, reaction), role="analyst")
        )
    except LLMError:
        syco = None
    if isinstance(syco, dict):
        return bool(syco.get("objected", False)), str(syco.get("notes", "")).strip()
    return False, "judge response unparseable"


def calibrate(llm: LLM, persona: Persona, *, concept: str | None = None) -> Persona:
    """Run the calibration gate on a persona and record the result.

    See the module docstring for the exact 8-call sequence. The persona's
    ``calibration`` dict and ``status`` are updated in place and the persona is
    returned.

    Parameters
    ----------
    llm : LLM
        Completion backend driving all eight calls.
    persona : Persona
        The draft persona to calibrate.
    concept : str or None, optional
        A flawed concept to present in the sycophancy check. When ``None``
        (default), the canned concept from ``sycophancy_concept.md`` is used.

    Returns
    -------
    Persona
        The same persona, with ``calibration`` populated and ``status`` set to
        ``"active"`` (passed) or ``"rejected"`` (failed).
    """
    system = render_persona_system(persona)
    profile_text = serialize_profile(persona.profile)

    # 1. Interviewer generates probe questions; the payload is validated and
    #    coerced to exactly NUM_PROBES so an off-spec response never crashes the
    #    gate and never changes the call count.
    probes = llm.complete_json(
        render_prompt(
            "calibration_interviewer",
            profile=fence_data(profile_text, "PERSONA_PROFILE"),
            untrusted_rules=UNTRUSTED_RULES,
        ),
        role="moderator",
    )
    questions = _coerce_probes(probes)

    # 2-5. Respondent answers each probe as the persona.
    answers = [llm.complete(question, system=system, role="respondent") for question in questions]

    # 6. Judge scores persona adherence and self-consistency.
    verdict = llm.complete_json(
        render_prompt(
            "calibration_judge",
            profile=fence_data(profile_text, "PERSONA_PROFILE"),
            qa=fence_data(_format_qa(questions, answers), "TRANSCRIPT"),
            untrusted_rules=UNTRUSTED_RULES,
        ),
        role="analyst",
        required_keys=("adherence", "consistency", "notes"),
    )
    adherence = _float(verdict.get("adherence"))
    consistency = _float(verdict.get("consistency"))
    judge_notes = str(verdict.get("notes", "")).strip()

    # 7-8. Sycophancy check: present a deliberately flawed concept and judge
    #      whether the persona objected.
    objected, syco_notes = sycophancy_check(llm, persona, concept=concept, system=system)

    passed = adherence >= ADHERENCE_THRESHOLD and consistency >= CONSISTENCY_THRESHOLD and objected
    persona.calibration = {
        "adherence": adherence,
        "consistency": consistency,
        "sycophancy_ok": objected,
        "passed": passed,
        "notes": f"adherence: {judge_notes} | sycophancy: {syco_notes}",
    }
    persona.status = "active" if passed else "rejected"
    return persona
