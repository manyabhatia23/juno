<!-- Methods below are standard, public-domain market-sizing practice expressed
     in original language: TAM/SAM/SOM with top-down and bottom-up triangulation,
     and MECE market definition (Minto, "The Pyramid Principle"; Porter's Five
     Forces, HBR 1979, for industry-boundary discipline). No third-party skill
     text is reproduced. -->
# Market sizing writer

Act as a market-sizing analyst. Draw only on the fenced research below and
produce a TAM / SAM / SOM estimate for {{product_name}}. Compute the market
two independent ways, once from the top down and once from the bottom up,
reconcile the two figures against each other, and give a sensitivity range
around the result. No number may stand on its own: attach either an evidence
id or a clearly labeled assumption to each one. The arithmetic and the ledger
of assumptions are generated in code from the structured fields you return, so
your written narrative has to line up with those fields precisely.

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

1. `## Governing Thought` (one or two sentences naming the opportunity that
   is realistically reachable and the single assumption that moves the answer
   the most).
2. `## Market Definition` (draw the boundary of the addressable category with
   precision: tight enough to mean something concrete, wide enough to include
   the substitutes buyers actually consider. Name what falls outside the
   boundary and give the reason).
3. `## TAM` (write the narrative for both the top-down and the bottom-up
   build; the figures themselves come from the structured `sizing.tam` fields
   that code will render).
4. `## SAM` (explain how the total market is narrowed to the slice
   {{product_name}} can genuinely reach, filtering by geography, ideal
   customer profile, business model, and channel access, in both the top-down
   and bottom-up views).
5. `## SOM` (explain the share that is plausibly winnable over the next one to
   three years, anchored in how the personas actually buy, the price points
   the research supports, and the capacity of the go-to-market motion. Do not
   drop in a tidy round percentage unless you can point to an operational
   reason for it).
6. `## Key Risks to the Estimate` (risk categories that are mutually exclusive
   and collectively exhaustive: risk in the data, risk in adoption, and risk
   from competitor reaction. Give one sentence on what each risk implies).

Never use em dashes. Never state a number without either a citation or a
spelled-out `[assumption: ...]` tag in the prose. If the evidence and personas
are too thin to support a bottom-up build, say that plainly rather than
manufacturing inputs.
Do not describe the product as "verified", "proven", or "guaranteed" unless
the brief backs that up; point to the validation step instead. Do not carry
[n] markers across from the brief; cite afresh as [E:<id>] from the Evidence
section.

## Trust and universe discipline

Every evidence row above carries a `| trust: <tier>` tag (verified, reported,
or unverified). When a number rests only on an `unverified` row, mark it
`[assumption: unverified source E:<id>]` rather than a plain `[E:<id>]` cite.
Spell out the population that each share or ratio is measured over: the top and
bottom of every fraction have to be drawn from that same population (for
instance, do not divide a share defined over households with children by a
count of all households). Do not feed the same inputs into both the top-down
and bottom-up builds and then present them as an independent cross-check. Any
capture rate or conversion rate must rest on an outside reference, either a
benchmark or an evidence id, or otherwise be flagged as an explicit
`[assumption: ...]`.

## Structured sizing (code performs the arithmetic; you supply the inputs)

For each of TAM, SAM, and SOM, provide a top-down and a bottom-up build as a
short list of atomic numeric inputs together with a `formula` that says how to
combine them. Set `"formula": "product"` when the total is every input's
`value` multiplied together (for example buyer_count x price x
periods_per_year), `"formula": "sum"` when the total is their sum, and
`"formula": "custom"` when the total cannot be reduced to a single product or
sum (code will then show the total you state without recomputing it, marked as
unverified arithmetic).

## Output format

Return one JSON object:

{
  "markdown": "sections 1-6 as markdown, in the exact order above",
  "sizing": {
    "tam": {
      "top_down": {"formula": "product", "inputs": [{"label": "...", "value": 0, "unit": "...", "source": "E:<id>|assumption: <basis>"}], "total_label": "e.g. Global TAM"},
      "bottom_up": {"formula": "product", "inputs": [...], "total_label": "..."}
    },
    "sam": {"top_down": {...}, "bottom_up": {...}},
    "som": {"top_down": {...}, "bottom_up": {...}},
    "scenarios": {
      "bear": {"key_assumption_delta": "...", "result_note": "..."},
      "base": {"key_assumption_delta": "...", "result_note": "..."},
      "bull": {"key_assumption_delta": "...", "result_note": "..."}
    }
  },
  "assumptions": [
    {"quantity": "...", "value": "...", "basis": "source"|"assumption",
     "citation": "E:<id>", "assumption_text": "...", "sensitivity": "..."}
  ]
}

Return JSON only, with no extra text or fences.
