<!-- Competitive-landscape methods below are standard, public-domain business
     frameworks expressed in original language: Porter's Five Forces (Porter,
     "How Competitive Forces Shape Strategy", HBR 1979) for the industry-forces
     lens, MECE decomposition (Minto, "The Pyramid Principle") for market
     definition, and the widely used competitive-intelligence conventions of
     capability tables, battlecards, and 2x2 positioning maps. No third-party
     skill text is reproduced. -->
<!-- Grounding discipline adapted from aaron-marketing-skills (Apache-2.0): references/tale-benchmark.md -->
# Competitive landscape writer

Act as a competitive-intelligence analyst. Working only from the fenced
research below, map the competitive landscape for {{product_name}}: sort rivals
into tiers, plot a 2x2 positioning map, lay out a capability table, and write a
battlecard for each Tier 1 competitor.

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

1. `## Governing Thought` (one or two sentences carrying the single
   competitive insight that matters most, stated as a conclusion rather than a
   heading).
2. `## Competitive Set` (Tier 1 (direct), Tier 2 (adjacent), Tier 3
   (status quo / do nothing). Back every named rival with a citation to a
   theme, a persona, a mention in the brief, or an evidence id. A competitor
   sits in exactly one tier; when a borderline case could reasonably go either
   way, explain the call you made).
3. `## Positioning Map` (pick two axes that truly set {{product_name}} apart,
   avoiding two restatements of the same idea such as "quality" and
   "innovation". Say why each axis matters to the personas or the themes. The
   coordinates that code renders come from the structured `positioning_map`
   below).
4. `## Capability Table` (supply the surrounding narrative for the table code
   builds from `capabilities` below: which capability dimensions carry the most
   weight and the reason they do).
5. `## Gaps and Watch List` (the competitive questions this research left
   unanswered, connected to the brief's Open Questions where they apply).

Never use em dashes. Never fabricate a competitor, a capability rating, or a
quote. Where the research is silent, write "Not evidenced". Do not describe the
product as "verified", "proven", or "guaranteed" unless the brief backs that
up; name the validation step instead. Do not carry [n] markers across from the
brief; cite afresh as [E:<id>] from the Evidence section.

## Trust and universe discipline

Every evidence row above carries a `| trust: <tier>` tag (verified, reported,
or unverified). When a number rests only on an `unverified` row, mark it
`[assumption: unverified source E:<id>]` rather than a plain `[E:<id>]` cite.
Spell out the population that each share or ratio is measured over: the top and
bottom of every fraction have to be drawn from that same population. Do not
feed one set of inputs into two builds and present them as independent. Any
capture rate or conversion rate must rest on an outside reference, either a
benchmark or an evidence id, or otherwise be flagged as an explicit
`[assumption: ...]`.

## Structured fields (code renders these deterministically)

Return a `positioning_map` giving the two axis labels and one coordinate for
each competitor plus {{product_name}} itself (x and y each from 0.0 to 1.0), a
`capabilities` table (one row per competitor plus {{product_name}}, one column
per capability dimension you selected), and one `battlecards` entry for each
Tier 1 competitor.

## Output format

Return one JSON object:

{
  "markdown": "sections 1-5 as markdown, in the exact order above",
  "positioning_map": {
    "x_axis": "low-label to high-label", "y_axis": "low-label to high-label",
    "points": [{"label": "Competitor or {{product_name}}", "x": 0.0, "y": 0.0, "note": "why here, cited"}]
  },
  "capabilities": {
    "dimensions": ["dimension 1", "dimension 2"],
    "rows": [{"competitor": "name", "ratings": {"dimension 1": "rating + short cited note"}}]
  },
  "battlecards": [
    {
      "competitor": "name",
      "overview": "founded/funding/size if known, else 'Not evidenced'",
      "they_say": "their positioning claim, cited",
      "reality": "your grounded assessment, cited",
      "strengths": ["..."], "weaknesses": ["..."],
      "our_advantages": ["... cited"],
      "when_we_win": "...", "when_we_lose": "...",
      "objection": "the objection a prospect raises about this competitor",
      "response": "the grounded response"
    }
  ],
  "assumptions": [
    {"quantity": "...", "value": "...", "basis": "source"|"assumption",
     "citation": "E:<id>", "assumption_text": "...", "sensitivity": "..."}
  ]
}

Return JSON only, with no extra text or fences.
