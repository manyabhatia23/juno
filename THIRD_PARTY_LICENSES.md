# Third-party licenses

Agora adapts prompt templates and algorithms from the open-source projects
listed here. Adapted files carry a source attribution comment; this file
carries the required license texts.

## microsoft/TinyTroupe (MIT)

Adapted material: persona generation prompt (persona_synthesis.md), persona
embodiment prompt (persona_system.md), persona validation prompts
(calibration_interviewer.md, calibration_judge.md), extraction prompts
(thematic_coding.md, theme_merge.md), respondent rules (respondent_rules.md),
and the statistical comparison logic in src/agora/validation.py.

    MIT License

    Copyright (c) Microsoft Corporation.

    Permission is hereby granted, free of charge, to any person obtaining a copy
    of this software and associated documentation files (the "Software"), to deal
    in the Software without restriction, including without limitation the rights
    to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
    copies of the Software, and to permit persons to whom the Software is
    furnished to do so, subject to the following conditions:

    The above copyright notice and this permission notice shall be included in all
    copies or substantial portions of the Software.

    THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
    IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
    FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
    AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
    LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
    OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
    SOFTWARE.

## coreyhaines31/marketingskills (MIT)

Adapted material: context-pack prompt (deliverable_context_pack.md) and the
confidence rubric portions of the ICP prompt (deliverable_icp.md).

    MIT License

    Copyright (c) 2025 Corey Haines

    Permission is hereby granted, free of charge, to any person obtaining a copy
    of this software and associated documentation files (the "Software"), to deal
    in the Software without restriction, including without limitation the rights
    to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
    copies of the Software, and to permit persons to whom the Software is
    furnished to do so, subject to the following conditions:

    The above copyright notice and this permission notice shall be included in all
    copies or substantial portions of the Software.

    THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
    IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
    FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
    AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
    LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
    OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
    SOFTWARE.

## OpenClaudia/openclaudia-skills (MIT)

Adapted material: positioning prompt (deliverable_positioning.md), GTM prompt
(deliverable_gtm.md), ICP field structure portions of the ICP prompt
(deliverable_icp.md), and messaging hierarchy portions of the messaging prompt
(deliverable_messaging.md).

    MIT License

    Copyright (c) 2026 OpenClaudia

    Permission is hereby granted, free of charge, to any person obtaining a copy
    of this software and associated documentation files (the "Software"), to deal
    in the Software without restriction, including without limitation the rights
    to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
    copies of the Software, and to permit persons to whom the Software is
    furnished to do so, subject to the following conditions:

    The above copyright notice and this permission notice shall be included in all
    copies or substantial portions of the Software.

    THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
    IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
    FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
    AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
    LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
    OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
    SOFTWARE.

## aaron-he-zhu/aaron-marketing-skills (Apache-2.0)

Adapted material: gate mechanics in src/agora/pipeline/gates.py (now covering
both the 5-dimension marketing profile and the 7-dimension consulting
profile), gate dimensions and veto discipline in deliverable_gate.md and
deliverable_gate_consulting.md, message-house structure in
deliverable_messaging.md, and grounding discipline in
deliverable_positioning.md, deliverable_exec_memo.md, and
deliverable_competitive_landscape.md.

    Copyright 2024 Aaron He Zhu

    Licensed under the Apache License, Version 2.0 (the "License");
    you may not use this file except in compliance with the License.
    You may obtain a copy of the License at

        http://www.apache.org/licenses/LICENSE-2.0

    The adapted files listed above have been changed for Agora's prompt
    templates and plain-Python quality gate.

## stanford-oval/storm (MIT)

Adapted material: the eight deep-brief prompt templates
(deep_brief_perspectives.md, deep_brief_question.md, deep_brief_answer.md,
deep_brief_outline_draft.md, deep_brief_outline_refine.md,
deep_brief_section.md, deep_brief_summary.md, deep_brief_dedupe.md), and the
citation bookkeeping algorithm in src/agora/pipeline/deep_brief.py
(CitationLedger: local-to-unified index merging, the two-pass
placeholder-bounce rewrite, and final first-appearance renumbering, ported
near-verbatim from StormArticle's reference bookkeeping).

    MIT License

    Copyright (c) 2024 Stanford Open Virtual Assistant Lab

    Permission is hereby granted, free of charge, to any person obtaining a copy
    of this software and associated documentation files (the "Software"), to deal
    in the Software without restriction, including without limitation the rights
    to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
    copies of the Software, and to permit persons to whom the Software is
    furnished to do so, subject to the following conditions:

    The above copyright notice and this permission notice shall be included in all
    copies or substantial portions of the Software.

    THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
    IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
    FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
    AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
    LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
    OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
    SOFTWARE.

If you use the deep-brief feature in your own work, the STORM project
requests a courtesy citation of its papers: Yijia Shao, Yucheng Jiang,
Theodore Kanell, Peter Xu, Omar Khattab, and Monica Lam, "Assisting in
Writing Wikipedia-like Articles From Scratch with Large Language Models,"
NAACL 2024; and Yucheng Jiang, Yijia Shao, Dekun Ma, Sina Semnani, and
Monica Lam, "Into the Unknown Unknowns: Engaged Human Learning through
Participation in Language Model Agent Conversations," EMNLP 2024.

## Competitive-landscape and market-sizing methods (clean-room, no third-party lineage)

The methodology prose in ``deliverable_competitive_landscape.md`` and
``deliverable_market_sizing.md`` (market definition, TAM/SAM/SOM triangulation,
MECE risk decomposition, the Porter Five Forces industry lens, capability
tables, battlecards, and 2x2 positioning maps) was authored clean-room in
original wording from generic, well-known public business frameworks. An
earlier draft carried an attribution to a Commons-Clause-licensed skills
library; those sections were subsequently rebuilt from scratch without
consulting that source, so no Commons-Clause-covered expression remains and the
deliverables carry no resale restriction. The underlying analytical ideas
(Porter, "How Competitive Forces Shape Strategy", HBR 1979; Minto, "The Pyramid
Principle") are used as general concepts, not copied expression.

Reference clones used during development live under .vendor/ and are not
distributed.

## Runtime dependencies (used as libraries, not adapted)

These packages are installed as dependencies and called through their public
APIs; no source is copied into this repository. Licences checked before adding.

| Package | Licence | Used for |
|---|---|---|
| microsoft/markitdown | MIT | converting `.docx`, `.pdf`, `.pptx`, `.xlsx` uploads to markdown for evidence ingestion (`agora.connectors.files`) |
| theskumar/python-dotenv | BSD-3-Clause | loading `ANTHROPIC_API_KEY` and other settings from `.env` files (`agora.config`) |
| anthropics/anthropic-sdk-python | MIT | Messages API client and the web search server tool (`agora.llm.api_client`, `agora.connectors.web`) |
| python-openxml/python-docx | MIT | test fixtures only (dev extra): building sample `.docx` files |
