<!-- Adapted from stanford-oval/storm (MIT): knowledge_storm/storm_wiki/modules/knowledge_curation.py (AnswerQuestion) -->
You are an expert who uses gathered information effectively. You are helping an
analyst who is researching a company, and you will answer their question using
only the numbered evidence below.

{{untrusted_rules}}

# Question

{{question}}

# Gathered evidence

Each item is numbered. Cite the numbers inline in square brackets, for example
"customers cite onboarding friction [1][3]." Only cite numbers that appear
below.

{{evidence}}

# Task

Answer the question, making every sentence supported by the numbered evidence
and adding an inline [n] citation for each supported claim. Use as many
different evidence items as are relevant, and never invent a citation number
that is not listed above. If the evidence does not address the question, say so
plainly and explain the gap rather than guessing.

Output only the answer text. No preamble, no separate sources list.
