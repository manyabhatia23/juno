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

## borghei-claude-skills (Commons Clause License Condition v1.0 + MIT)

Software: Claude Skills Library. License: MIT. Licensor: Amin Borghei
(borghei). The Commons Clause condition on top of the MIT grant withholds the
right to Sell the covered software (per the license, "Sell" includes hosting
or consulting/support services whose value derives substantially from the
software's functionality).

Adapted material: the battlecard template and tier structure in
deliverable_competitive_landscape.md (marketing-strategy-pmm/SKILL.md), the
2x2 positioning-map axis-selection guidance in
deliverable_competitive_landscape.md (marketing-strategy-pmm/references/
positioning-frameworks.md), the Porter's Five Forces lens in
deliverable_competitive_landscape.md, and the MECE industry-definition
discipline in deliverable_market_sizing.md (both from
project-management/strategy-frameworks/porters-five-forces/SKILL.md).

    Commons Clause License Condition v1.0 + MIT

    The Software is provided to you by the Licensor under the License, as
    defined below, subject to the following condition.

    Without limiting other conditions in the License, the grant of rights under
    the License will not include, and the License does not grant to you, the
    right to Sell the Software.

    For purposes of the foregoing, "Sell" means practicing any or all of the
    rights granted to you under the License to provide to third parties, for a
    fee or other consideration (including without limitation fees for hosting or
    consulting/support services related to the Software), a product or service
    whose value derives, entirely or substantially, from the functionality of
    the Software. Any license notice or attribution required by the License must
    also include this Commons Clause License Condition notice.

    Software: Claude Skills Library
    License: MIT
    Licensor: Amin Borghei (borghei)

    ---

    MIT License

    Copyright (c) 2025-2026 Amin Borghei

    Permission is hereby granted, free of charge, to any person obtaining a copy
    of this software and associated documentation files (the "Software"), to deal
    in the Software without restriction, including without limitation the rights
    to use, copy, modify, merge, publish, and distribute copies of the Software,
    and to permit persons to whom the Software is furnished to do so, subject to
    the following conditions:

    The above copyright notice, this permission notice, and the Commons Clause
    condition shall be included in all copies or substantial portions of the
    Software.

    THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
    IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
    FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
    AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
    LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
    OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
    SOFTWARE.

    ---

    PLAIN LANGUAGE SUMMARY (not a legal substitute):

      You CAN:
        - Use this software freely in open-source projects
        - Use this software for personal, educational, and internal business use
        - Modify, fork, and distribute the software
        - Use the Python tools and skills in your own workflows

      You CANNOT:
        - Sell this software or substantially similar copies of it
        - Repackage these skills as a paid product or service
        - Offer a commercial hosted service whose primary value comes from this software
        - Remove the license or attribution notices

      You MUST:
        - Include this license in any copies or distributions
        - Give attribution to the original project

Caveat: the Commons Clause condition restricts selling the covered software
itself (including hosting a paid service whose value derives substantially
from it). This is relevant if Agora is ever sold as a hosted service, since
the adapted battlecard, positioning-map, and MECE market-definition guidance
above would need to be re-derived from a non-Commons-Clause source, or the
Commons-Clause-covered prompt fragments would need to be excluded from the
distributed/sold product first.

Reference clones used during development live under .vendor/ and are not
distributed.
