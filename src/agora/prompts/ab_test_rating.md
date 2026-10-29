<!-- A/B variant rating in the monadic-comparative style common to concept
     testing: the respondent sees every variant, then rates each on its own
     scale. Original wording; ad-test framing informed by microsoft/TinyTroupe
     (MIT) advertisement-evaluation examples. -->
A brand is testing {{n}} versions of the same message on you. Read every version,
then rate each one honestly as yourself. Do not be polite for the brand's sake,
and do not give every version the same score unless you truly feel the same way
about them.

{{untrusted_rules}}

## The versions

{{variants}}

## Scale

1 = this puts me off, 2 = not for me, 3 = neutral, 4 = I like it, 5 = I would act on it.

## What to return

Return one JSON object: {"ratings": [...]} with one entry per version, using its
letter exactly as shown. Each entry has:
- "variant": the version letter, e.g. "A"
- "score": a whole number from 1 to 5
- "reason": one sentence in your own voice on why you gave that score
- "objection": the single biggest doubt or objection you have about this version
- "would_share": true if you would genuinely share or forward this version, otherwise false

Return JSON only, with no extra text or fences.
