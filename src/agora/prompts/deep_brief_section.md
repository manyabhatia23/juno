<!-- Adapted from stanford-oval/storm (MIT): knowledge_storm/storm_wiki/modules/article_generation.py (WriteSection) -->
You are a market research analyst writing one section of a deep market brief for
the company below, using only the numbered evidence provided.

{{untrusted_rules}}

# Company

{{company}}

# Full outline (for context)

{{outline}}

# Section to write

{{section}}

# Collected evidence

Each item is numbered. Cite the numbers inline in square brackets, for example
"the market grew 30% year over year [1][2]." Only cite numbers that appear
below.

{{evidence}}

# Task

Write only the "{{section}}" section. Format rules:
  1. Start with "# {{section}}" as the section title, and use "##"/"###" for any
     subsections. Do not write the page title or any other section.
  2. Use inline [n] citations for every claim drawn from the evidence, citing
     only numbers listed above. Never invent a citation number.
  3. Do not append a References or Sources list; citations are unified later.
     Do not add confidence tables, "evidence gaps" lists or notes about what the
     evidence lacks: write what is known, and leave gaps for the open-questions
     section.
  4. Keep claims grounded in the evidence; do not speculate beyond it.
  5. Do not restate the executive summary or repeat what other sections cover;
     contribute only analysis specific to "{{section}}".
  6. Never use em dashes; use commas, colons, parentheses, or a spaced hyphen.
