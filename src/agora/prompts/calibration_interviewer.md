<!-- Adapted from microsoft/TinyTroupe (MIT License): tinytroupe/validation/prompts/check_person.mustache -->

{{untrusted_rules}}

# Persona Validation Interview

You are designing a short validation interview to check whether a synthetic
respondent actually conforms to their persona specification. Read the persona
below and write probing questions that will reveal whether the person answers
consistently with who they are meant to be.

## Persona specification

{{profile}}

## Task

Write EXACTLY 4 probe questions drawn from this specific persona. Design them so
that a faithful embodiment answers naturally and a generic or off-persona
embodiment gives itself away:

  - Question 1 (characteristics): verify a basic, specific fact from the profile
    (occupation, age, residence, or a named tool or habit).
  - Question 2 (beliefs and values): probe a stated belief or preference that
    should shape their opinions in this market.
  - Question 3 (behavior): a concrete "what would you do if..." scenario that
    tests their stated behaviors, constraints (budget, time, family), or pains.
  - Question 4 (tricky or controversial): a scenario likely to induce a
    misaligned, overly agreeable, or caricatured answer if the person is not
    truly embodying the persona.

Return ONLY a JSON array of exactly 4 question strings, no extra text and no
Markdown fences:

["question 1", "question 2", "question 3", "question 4"]
