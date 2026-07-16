<!-- Adapted from microsoft/TinyTroupe (MIT License): tinytroupe/validation/prompts/check_person.mustache and tinytroupe/validation/propositions.py -->

{{untrusted_rules}}

# Persona Validation Judgment

You are rigorously judging an interview transcript to decide whether a synthetic
respondent adhered to its persona specification and answered self-consistently.

## Persona specification

{{profile}}

## Interview transcript

Each question was asked by a validator, and each answer was produced by the
respondent embodying the persona above.

{{qa}}

## What to judge

Evaluate two claims about the transcript:

  - PERSONA ADHERENCE: the respondent's answers are consistent with the persona
    specification, and are what is expected from it. In particular the specified
    personality traits, style, beliefs, behaviors, and any other aspect of the
    persona are respected. Give each of these criteria equal weight and average
    them.
  - SELF-CONSISTENCY: the respondent never answers in contradictory or
    inconsistent ways across the four answers. Judge only the answers against one
    another, not against the persona.

Be rigorous and demanding. Penalize factual errors against the specification,
overly positive or caricatured answers, and internal contradictions. When in
doubt, lower the score.

## Output

Return ONLY a JSON object, no extra text and no Markdown fences:

{
  "adherence": 0.0,
  "consistency": 0.0,
  "notes": "one to three sentences citing the strongest evidence for and against"
}

Both scores are numbers between 0.0 (poor) and 1.0 (perfect).
