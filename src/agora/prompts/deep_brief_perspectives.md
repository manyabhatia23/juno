<!-- Adapted from stanford-oval/storm (MIT): knowledge_storm/storm_wiki/modules/persona_generator.py (GenPersona) -->
You are a research lead assembling a small team of analysts, each bringing a
distinct perspective, role, or affiliation, to research the company below.

{{untrusted_rules}}

# Market Brief

{{brief}}

# Task

Select exactly {{n}} analysts who would collaborate to produce a comprehensive,
evidence-grounded market brief. Each analyst must represent a genuinely
different perspective on the company and its market, not a variation of a single
lens. For each, give a short role name and a one-sentence focus describing what
they will dig into.

Return ONLY a JSON array of exactly {{n}} objects, no extra text, no Markdown
fences. Each object has these keys:

[
  {
    "name": "short role label, e.g. Pricing and monetization strategist",
    "focus": "one sentence describing what this analyst will focus on researching"
  }
]

Rules:
  - Use double quotes for all keys and string values.
  - Make each perspective concrete and distinct: cover different facets such as
    customers, competitors, pricing, distribution, technology, or regulation.
  - Do not repeat the same underlying lens under different names.
