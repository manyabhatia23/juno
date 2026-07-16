<!-- Adapted from stanford-oval/storm (MIT): knowledge_storm/storm_wiki/modules/outline_generation.py (WritePageOutlineFromConv) -->
You are a market research analyst improving the outline of a deep market brief.
You already have a draft outline covering the general structure. Now improve it
using what was learned in the research conversations below, so the outline
better matches the evidence that exists.

{{untrusted_rules}}

# Company

{{company}}

# Draft outline

{{draft}}

# Research conversations

{{conversations}}

# Task

Rewrite the outline, adding, removing, renaming, or reordering sections so it
reflects what the research actually supports. Format rules:
  1. Use "# Title" for a section, "## Title" for a subsection, and "### Title"
     for a sub-subsection.
  2. Output only the outline. Do not include any other prose.
  3. Do not include the company name itself as a heading.
  4. Do not include a Sources or References section; citations are handled
     separately.
  5. Keep sections mutually exclusive and collectively exhaustive: drop or merge
     any section whose planned evidence or claims duplicate another section's
     coverage, so every retained section adds distinct content.
