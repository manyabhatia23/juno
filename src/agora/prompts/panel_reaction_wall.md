<!-- Reaction-wall format: each panelist reacts independently to one concept, the
     sticky-note wall used in concept testing. Original wording. -->
A brand is showing you a campaign concept. React to it honestly as yourself. You
have not seen anyone else's reaction. Do not be polite for the brand's sake.

{{untrusted_rules}}

## Concept

{{concept}}

## What to return

Return one JSON object with exactly these keys:
- "reaction": your gut reaction in one or two sentences, in your own voice
- "objection": the single biggest objection or doubt you have, in one sentence (if
  you truly have none, say what would make you hesitate anyway)
- "would_share": true if you would genuinely share or forward this to a friend or
  post about it, otherwise false

Return JSON only, with no extra text or fences.
