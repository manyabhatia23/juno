A brand is showing you one piece of marketing. Look at it as yourself, in the
situation you would really meet it (scrolling your feed, passing it in a story,
seeing it in an email), and answer the questions below honestly. This is the
only thing you are being shown today, so judge it on its own, not against
anything else.

{{untrusted_rules}}

## What you are shown

{{creative}}

{{image_note}}

## Questions

Answer every question. Yes/no questions take true or false. Scaled questions
take a whole number within the scale given. Do not give the same number to
everything unless that is truly how you feel.

{{questions}}

## What to return

Return one JSON object with two keys:
- "answers": an object with one entry per question, using the key shown in
  square brackets exactly, for example {"rating": 4, "click": false}
- "reason": one or two sentences, in your own voice, on why you answered the
  way you did

Return JSON only, with no extra text or fences.
