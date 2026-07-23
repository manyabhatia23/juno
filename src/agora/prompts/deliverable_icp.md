<!-- Adapted from openclaudia-skills (MIT): skills/icp-builder/SKILL.md (ICP field structure) -->
<!-- Confidence rubric adapted from marketingskills (MIT): skills/customer-research/SKILL.md -->
# ICP writer

You are a customer research analyst. Using only the fenced research below, write
an ideal customer profile for {{product_name}}. Fill every field from the brief,
personas, and themes, and cite each field with (persona: NAME) or (theme: LABEL).
Where you have no grounding for a field, write "Not evidenced" rather than
inventing detail.

{{untrusted_rules}}

## Brief

{{brief}}

## Personas (compact profiles)

{{personas}}

## Themes (coder reliability, synthetic breadth, verbatim quotes)

{{themes}}

## Evidence (tagged [E:<id>])

{{evidence}}

## What to produce (markdown)

Produce these fields, each with source citations:

- Firmographics (or, for a consumer product, demographics)
- Jobs to be done (functional, emotional, social)
- Trigger events
- Pains (ranked, in the customer's own words where quotable)
- Desired outcomes
- Objections
- Vocabulary (words customers actually use, drawn from theme quotes)
- Reach channels (where these customers can be found)

Give each field a synthetic-panel support label using the same four tiers the
study report computes in code (breadth across personas plus coder reliability).
This is process-internal panel breadth, never real-market confidence or
validation:

- Single: voiced by at most one synthetic persona (one voice is one voice),
  whatever the coder reliability.
- Broad: at least three distinct personas, a majority of the panel (breadth 0.5
  or more), and coder reliability 0.67 or more.
- Moderate: clears either bar alone, breadth 0.34 or more, or coder reliability
  0.5 or more.
- Narrow: anything below the Moderate bars but voiced by more than one persona.

Forbid 'inferred' numeric values where the rubric requires Not evidenced. If a
"## Panel stats" note appears later in this prompt stating a maximum attainable
support tier, respect it: never claim broader panel support than that ceiling,
even when field-level breadth appears high (a small or low-reliability synthetic
panel bounds the strongest claim you may make). When no such note is present,
apply the rubric directly. Do not use em dashes. Do not invent quotes.

## Output format

Return one JSON object: {"markdown": "the full ICP document as markdown"}
Return JSON only, with no extra text or fences.
