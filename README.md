<h1 align="center">Juno</h1>

<p align="center"><strong>Hear what your customers think before you spend a dollar.</strong></p>

<p align="center">
  <img alt="Python 3.11+" src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white">
  <img alt="React + TypeScript" src="https://img.shields.io/badge/React-TypeScript-3178C6?logo=react&logoColor=white">
  <img alt="Built with Claude" src="https://img.shields.io/badge/AI-Claude-D97757">
  <img alt="901 tests" src="https://img.shields.io/badge/tests-901%20passing-2e7d32">
</p>

## Meet Juno

Juno is an AI marketing team. Give it any company and a market, and six agents research the brand, write a client-ready strategy deck, build synthetic customers you can interview, turn the strategy into content, and test ideas on those customers with real statistics before anything is spent on them. It has been run on brands as different as Rhode and McDonald's.

<p align="center"><img src="docs/juno-dashboard.png" alt="A finished experiment in Vera's Observatory: the verdict, one tile per metric, the chart with its filters and the three readings" width="900"></p>

<p align="center">
  <img src="docs/juno-tour.gif" alt="A tour of Juno: the atrium, the rooms, the deck, the customers and an experiment" width="900"><br>
  <a href="https://github.com/manyabhatia23/juno/releases/tag/promo-v1">Watch the full tour (1:43)</a>
</p>

## Meet the Agents

Each agent has her own room in the app. In The Group Chat you @mention one to give her work, and she pings you when it is done.

**Juno** runs the team. The Notice Board on the home page shows what is ready, and the team strip shows what each agent has gathered, drafted or tested.

<p align="center"><img src="docs/room-juno.png" alt="Juno's atrium: the Notice Board, the team strip and The Group Chat" width="900"></p>

**Athena** researches the brand and writes the strategy deck: the argument, a positioning map, SWOT, PESTLE, Porter's Five Forces and a calendar of dates to plan around. Every number on a slide points at a source.

<p align="center"><img src="docs/room-athena.png" alt="A slide from Athena's deck, with its source line" width="900"></p>

**Agora** builds customer personas from the research. They walk around a town square, and you can chat or call them one on one. Below the square, the Customers hub keeps every synthetic person the project has built: archetype sheets computed from their members, with motivations, barriers and purchase triggers read into behavioural categories; a searchable explorer where each person opens on Overview, Consumer behaviour and Research history; and the audiences that experiments draw from, with their make-up by segment.

<p align="center"><img src="docs/room-agora.png" alt="The square: four personas you can walk over to and interview" width="900"></p>
<p align="center"><img src="docs/customers-archetype.png" alt="An archetype sheet: the people in the segment, five figures, age and gender splits, and what drives them, holds them back and triggers a purchase as behavioural categories" width="900"></p>
<p align="center"><img src="docs/customers-hub.png" alt="The Customers hub: search, filters folded into menus and a card for every synthetic person" width="900"></p>

**Nora** turns the strategy into carousel posts, reel storyboards and a shortlist of real creators, with a budget split by creator tier.

<p align="center"><img src="docs/room-nora.png" alt="Nora's ideas for the feed: reels and carousels sketched from the research" width="900"></p>

**Vera** tests ideas. Quick A/B tests rank two to five ideas in a minute. Full experiments are pre-registered: an objective and hypothesis, variants with images, a synthetic audience of thirty or more, isolated sessions, and a dashboard of KPIs, confidence intervals, segment heat maps and profitability. Every metric and setting carries an eye icon that explains it in business language, and a sample experiment on demonstration data shows the whole dashboard before you run one of your own.

<table align="center"><tr>
<td><img src="docs/room-vera-wizard.png" alt="Step one of the experiment wizard: objective cards, the primary metric, alpha and the smallest difference that matters" width="450"></td>
<td><img src="docs/room-vera-explain.png" alt="The sample dashboard with the answer distribution and an eye icon opened" width="450"></td>
</tr></table>

**Cleo** binds the finished work: the deck as PowerPoint with editable charts, the brief and every framework as Word documents, persona reports and experiment reports, each with a preview.

<p align="center"><img src="docs/room-cleo.png" alt="Cleo's Archive: every deck, document and report with a preview" width="900"></p>

## System Architecture & Methodology

**Stack.** A Python 3.11+ engine (FastAPI, SQLite, SciPy) with a React 18 + TypeScript app on top (Vite, Tailwind, Recharts). The agents are powered by Claude: Sonnet for writing and analysis, Haiku for persona answers and quick decisions. Every model response is cached, so rerunning an unchanged step costs nothing.

```mermaid
flowchart LR
    subgraph Sources
        W[Web search]
        S[Reddit, YouTube,<br/>Bluesky, Mastodon]
        F[Your own files<br/>and client exports]
        B[Brand website]
    end

    subgraph Engine["Python engine"]
        E[(Evidence store<br/>graded by source)]
        A[Athena<br/>brief, then plan, search, write]
        P[Agora<br/>persona factory and<br/>calibration gate]
        H[(Customer database<br/>people with roles, versions<br/>and history; segments;<br/>saved audiences)]
        N[Nora<br/>posts, reels, creators]
        V[Vera<br/>quick tests and experiments:<br/>wizard, isolated sessions,<br/>frozen audience snapshot]
        T{{Statistics engine<br/>tests, intervals, effect sizes,<br/>power, profitability}}
        C[Cleo<br/>reports and exports]
        G{{Checks in code<br/>sources, quotes,<br/>quality gate}}
    end

    subgraph App["React app"]
        R[Six rooms, The Group Chat,<br/>deck, square and Customers hub,<br/>experiment dashboard]
    end

    W & S & F --> E
    B --> R
    E --> A --> P --> H
    H --> N
    H --> V --> T --> C
    N --> V
    A & N & V --> G
    G --> R
    H --> R
    T --> R
    C --> R
```

**How a run works.** Starting a company runs `foundation`: web research across six angles, a cited brief and the frameworks. Then `storyline`: Athena plans the deck, searches for the facts the plan is missing and writes the slides. The other agents build on that research, and every stage is saved, so the app shows results as they arrive. The model does the thinking; code does the checking.

**Evidence verification.** Each figure on a slide must point to an evidence row, and code removes any number without one. Sources are graded: filings, press releases and trade press rank highest, forum posts count for what customers say and not for statistics, and coupon sites and content farms stay out. A quote has to appear word for word in its source or it is dropped. Brand colours, fonts and logo are read from the company's own site, and dates are calculated, not guessed.

**Synthetic customers.** Personas are built from the brief and pass a calibration check before entering the square: they have to stay in character and push back on a deliberately bad idea. Every person lives in one customer database per company with a role, an origin, a profile version and a history of what they took part in. Respondents built for an experiment stay out of interviews and calls until you promote them.

**Statistical methodology.** An experiment is pre-registered: objective, primary metric, direction, alpha and the smallest difference that matters are frozen when the run starts. Each respondent judges each variant in an isolated session. The test follows the design: McNemar's and Cochran's Q, or paired t and Wilcoxon, when everyone judged every variant; Fisher's exact, a two-proportion z, Welch's t or Mann-Whitney when people were split. Pairwise p-values are Holm-corrected, intervals are Wilson or t-based, effect sizes are Cohen's h, d or dz for the parametric tests and rank-based ones for the rest, and profitability multiplies each variant's rate by the value of an outcome less its cost per thousand, with an interval that follows the rate's. Every filter applied after the run is recomputed from the stored answers and labelled exploratory. A highest-scoring variant is never called a winner unless the statistics support it. All of this is computed in code, never by the model.

**Reproducibility.** A run freezes its own copy of each respondent's profile, calibration record and segment, so later edits to an audience never change a finished result. Seeds fix the shuffle and assignment, the written report is generated from the stored answers, and the sample experiment ships as a fixture so the dashboard can be inspected without a model call. 901 tests run against a fake model and never spend credits.

**Limitations.** The personas are simulated customers. They are useful for testing ideas and finding the questions to ask real people, not a substitute for asking them. Experiment statistics say whether the synthetic sample could have produced a difference by chance, not whether real customers would behave the same way, and nothing is validated against real data unless a validation study says so. The cost comparison with panel research is about money and time, not evidence quality.

**Main parts.** `src/agora/pipeline/` holds the agents' work (research, deck, personas and calibration, posts and creators, quick tests, experiments, statistics, the Customers hub and the sample experiment); `connectors/` the evidence sources; `store/` one SQLite database per company; `llm/` the model adapter with caching and a fake model for tests; `server.py` the API and `cli.py` the `agora` command. `ui/src/` has one page per room, the rooms and the deck in `world/`, and the eye-icon explanations in `lib/explanations.ts`.

## Getting Started

You need Python 3.11 or newer, [Bun](https://bun.sh) to build the app, and either an Anthropic API key or the Claude Code CLI.

```bash
uv venv
uv pip install -e ".[dev,ui,api]"
cd ui && bun install && bun run build && cd ..
```

Add your key to a `.env` file in the repository root (`ELEVENLABS_API_KEY` is optional and gives personas more natural voices on calls):

```
ANTHROPIC_API_KEY=sk-ant-...
```

Run `agora doctor` to check which models and keys will be used, then start the app:

```bash
agora ui
```

Open http://127.0.0.1:8787 and start a company from the home page. Each company is saved under `~/agora-projects`. Starting a company runs real web searches and model calls; opening finished work, the sample experiment and chatting with existing personas cost little or nothing.

Everything in the app can also be run from the terminal: see [docs/cli.md](docs/cli.md).

## Acknowledgements & Licence

Parts of the research method are adapted from open-source work, with full licence texts in `THIRD_PARTY_LICENSES.md`:

- **STORM** by Stanford OVAL ([stanford-oval/storm](https://github.com/stanford-oval/storm), MIT). The deep research brief is adapted from it. The project asks that its papers be cited: Shao et al., "Assisting in Writing Wikipedia-like Articles From Scratch with Large Language Models," NAACL 2024; and Jiang et al., "Into the Unknown Unknowns: Engaged Human Learning through Participation in Language Model Agent Conversations," EMNLP 2024.
- **TinyTroupe** by Microsoft ([microsoft/TinyTroupe](https://github.com/microsoft/TinyTroupe), MIT). The persona building, the in-character prompt and the calibration check are adapted from it.
- **Marketing skill libraries** ([coreyhaines31/marketingskills](https://github.com/coreyhaines31/marketingskills), MIT; [OpenClaudia/openclaudia-skills](https://github.com/OpenClaudia/openclaudia-skills), MIT; [aaron-he-zhu/aaron-marketing-skills](https://github.com/aaron-he-zhu/aaron-marketing-skills), Apache-2.0). Deliverable templates and quality gate rules are adapted from them.

Each adapted prompt in `src/agora/prompts/` notes its source.

Copyright © 2026 Manya. All rights reserved. The code is published for reading and reference; please ask before reusing it.
