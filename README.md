<h1 align="center">Juno</h1>

<p align="center"><strong>Hear what your customers think before you spend a dollar.</strong></p>

<p align="center">
  <img src="docs/juno-tour.gif" alt="A tour of Juno: the atrium, the rooms, Athena's deck and the Agora" width="900">
</p>

<p align="center">
  <a href="https://github.com/manyabhatia23/juno/releases/tag/promo-v1">Watch the one-minute tour</a>
  &nbsp;·&nbsp;
  <img alt="Python 3.11+" src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white">
  <img alt="React + TypeScript" src="https://img.shields.io/badge/React-TypeScript-3178C6?logo=react&logoColor=white">
  <img alt="Built with Claude" src="https://img.shields.io/badge/AI-Claude-D97757">
</p>

Juno is an AI marketing team that does the early research and planning an agency would do for a brand. Enter any company and choose a market, and a team of six AI agents researches it, builds a client-ready strategy deck, creates customer personas you can talk to, and turns the strategy into content.

It works for any company. It has been run on brands as different as Rhode and McDonald's.

## The team

Each agent has its own room in the app.

| Agent | Room | What she does |
|---|---|---|
| **Juno** | Home | Runs the team. The Notice Board shows what's ready, and The Group Chat is where you give the team work. |
| **Athena** | Research | Researches the brand and writes the strategy deck: the argument, a positioning map, SWOT, PESTLE, Porter's Five Forces and a calendar of dates to plan around. |
| **Agora** | Customers | Builds customer personas from the research. They walk around a town square, look up when you hover, and you can chat or call them one on one. Below the square, the Customers hub shows every synthetic person on three levels: archetypes (each segment with an aggregate profile computed from its members), people (a searchable, filterable explorer with each person's history across studies, round tables, quick tests and experiments) and audiences (built samples and saved sets that experiments draw from). |
| **Nora** | Content | Turns the strategy into carousel posts, reel storyboards and a shortlist of real creators, with a budget split by creator tier. |
| **Vera** | Testing | Quick A/B tests that rank two to five ideas, and full experiments: an objective and hypothesis, variants with images, a synthetic audience of at least 30, isolated sessions, and statistics computed in code with a dashboard that separates what the respondents said, whether it could be chance, and whether it matters. |
| **Cleo** | Reports | Collects every deck, persona report and test result in one place. |

In The Group Chat you can @mention an agent to ask for a change. She updates her page and you get a ping when the work is done.

## The Customers hub

Agora's room is where customer intelligence lives between experiments. Above, the square: the active personas you can walk over to, interview or call. Below it, every synthetic person the project has ever built, on three levels.

**Archetypes.** Each segment from the brief, with an aggregate sheet computed in code from the people built into it: age bands, gender, where they live, education, occupations, traits, motivations, barriers, price sensitivity, how they decide, what triggers a purchase and media diet. Every share is a share of the synthetic audience Juno built, never of the market. From a sheet you can jump to its people or save them as an audience.

<p align="center"><img src="docs/customers-archetypes.png" alt="The Archetypes tab: three segments and the aggregate sheet of one of them" width="900"></p>

**People.** A searchable, filterable explorer built for thousands: search by name, job, place, brand or pastime, filter by panel status, segment, age band, price sensitivity and whether the person has taken part in anything, sort, and page through 48 at a time. Each card says whether the person is in the interactive panel. Opening one shows the full profile, its origin and calibration, and a history of every study, round table, quick test and experiment the person answered in. History is for reading only; it never enters a prompt.

<p align="center"><img src="docs/customers-people.png" alt="The People tab with search, filters and cards" width="900"></p>
<p align="center"><img src="docs/customers-person.png" alt="A person opened from the explorer, with profile, origin, calibration and history" width="900"></p>

**Audiences.** Built samples come from the generator; saved sets are picked by hand. Both can be named, described, edited, duplicated, deleted and reused across experiments. A run never locks an audience, because each run keeps its own frozen copy of who took part.

<p align="center"><img src="docs/customers-audiences.png" alt="The Audiences tab with a saved set" width="900"></p>

**Experiments draw from the hub.** The audience step of Vera's wizard offers three routes: build a synthetic sample (everyone fresh, reuse then top up, or existing people only, with the call count and cost shown before anything runs), pick a saved audience, or use the active personas. At run time the experiment freezes each respondent's profile version, calibration record and segment into its own snapshot, and the result page links back to the people who answered. Respondents built for a sample stay out of the square, interviews and calls until you add them to the interactive panel from Customers; a promoted respondent can step back out.

<p align="center"><img src="docs/experiment-audience.png" alt="The audience step of the experiment wizard" width="900"></p>

## How it keeps the research honest

- **Every number has a source.** Each figure on a slide must point to a real evidence row. Code removes any number without one before the deck is shown.
- **Sources are graded.** Company filings, press releases, established news and trade press rank highest. Forum posts are used for what customers say, not for statistics. Coupon sites, content farms and gossip sites are kept out of the deck.
- **Quotes are checked.** A quote has to appear word for word in the source it cites, or it is dropped.
- **Personas have to pass a test first.** Before a persona goes into the square it is checked for staying in character and for pushing back on a deliberately bad idea. Personas that just agree are rejected.
- **The brand looks like itself.** Colours, fonts and the logo are read from the company's own website, and product images only come from the brand's own site.
- **Dates are worked out in code.** Holidays and cultural moments for the plan are calculated, not guessed.
- **Respondents stay out of the square until you let them in.** People built for an experiment sample are respondents, not panel members. They appear in Customers with their origin, but the square, chats, calls and round tables only see them once you add them to the interactive panel. A promoted respondent can step back out.
- **Every run freezes its own audience.** When an experiment runs, a copy of each respondent's profile version, calibration record and segment is stored with the run. Later edits to a saved audience, reworks or promotions never change what a finished run says, and a person's earlier answers are never fed into a later prompt.
- **Segment profiles describe what was built, not the market.** The aggregate sheet of an archetype counts the synthetic people in it; its share is the share of the synthetic audience Juno built, and price sensitivity is a reading of each profile's own words, labelled as such.
- **Experiments are pre-registered.** The objective, primary metric, alpha and practical threshold are frozen when a run starts. Every filter or metric change afterwards is recomputed from the stored answers and labelled exploratory, a highest-scoring variant is never called a winner unless the statistics support it, and an inconclusive result stays inconclusive.

## Architecture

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
        N[Nora<br/>posts, reels, creators]
        V[Vera<br/>idea testing]
        C[Cleo<br/>reports]
        G{{Checks in code<br/>sources, quotes,<br/>quality gate}}
    end

    subgraph App["React app"]
        R[Six rooms,<br/>The Group Chat,<br/>deck and square]
    end

    W & S & F --> E
    B --> R
    E --> A --> P --> N --> V --> C
    A & N & V --> G
    G --> R
    P --> R
    C --> R
```

**How a run works.** Starting a company in the app runs `foundation`: web research across six angles, a cited brief, and the frameworks. Next comes `storyline`, where Athena plans the deck, searches for the facts the plan is missing, then writes the slides. The other agents build on that research, and every stage is saved, so the app shows results as they arrive.

**The model does the thinking, code does the checking.** The model writes briefs, slides, personas and posts. Code does everything that must be exact: matching numbers to sources, checking quotes, grading sources, ranking test results, laying out slides and calculating dates.

**Main parts**

```
src/agora/
  pipeline/     The agents' work: deep_brief.py (multi-perspective research),
                storyline.py (Athena's deck), factory.py and calibration.py
                (personas), posts.py, collabs.py, collab_plan.py (Nora),
                ab_test.py, objectives.py, sample.py, experiment.py,
                experiment_report.py and stats.py (Vera), audience.py
                (the Customers hub: segment aggregates, explorer query and
                participation history, all computed in code), persona_report.py
                (Cleo), ask.py (The Group Chat), gates.py (quality gate)
  connectors/   Where evidence comes from: web search, Reddit, YouTube,
                Bluesky, Mastodon, Instagram, GitHub, Hacker News, files,
                client exports
  sources/      Source grading and short citations ("Form 8-K, McDonald's
                Corp (sec.gov)")
  store/        One SQLite database per company
  llm/          One adapter for the Anthropic API or the Claude Code CLI,
                with response caching, plus a fake model for tests
  prompts/      The agents' instructions, as Markdown templates
  brand.py      Reads a brand's colours, fonts and logo from its site
  moments.py    The dates marketers plan around
  server.py     FastAPI server for the app
  cli.py        The `agora` command
ui/src/
  world/        The rooms, the deck, the square, The Group Chat, posts and
                creators
  pages/        One page per room
```

**Models.** Writing and analysis use Claude Sonnet. Persona answers and quick decisions use Claude Haiku to keep costs down. Every response is cached, so rerunning an unchanged step costs nothing.

**Tests.** 763 tests run against a fake model, so they never spend API credits.

## Getting started

You need Python 3.11 or newer, [Bun](https://bun.sh) to build the app, and either an Anthropic API key or the Claude Code CLI.

```bash
uv venv
uv pip install -e ".[dev,ui,api]"
cd ui && bun install && bun run build && cd ..
```

Add your API key to a `.env` file in the repository root:

```
ANTHROPIC_API_KEY=sk-ant-...
```

Optional: `ELEVENLABS_API_KEY=...` gives personas more natural voices on calls. Run `agora doctor` to check which models and keys will be used. The key itself is never printed.

Start the app:

```bash
agora ui
```

Open http://127.0.0.1:8787 and start a company from the home page. Each company you start is saved under `~/agora-projects`.

**Research uses API credits.** Starting a company runs real web searches and model calls. Opening finished work, and chatting with personas that already exist, costs little or nothing.

## Command line

Everything in the app can also be run from the terminal. Run `agora --help` to see every command.

```bash
# Research a brand: web search, brief, SWOT, PESTLE, brand audit, competitors
agora foundation -p ~/agora-projects/rhode-skin --company "Rhode" \
    --goal "grow in the US" --market "United States"

# Athena's deck: plan, search for missing facts, write
agora storyline -p ~/agora-projects/rhode-skin --horizon immediate

# Find evidence for the positioning map and redraw it
agora map-research -p ~/agora-projects/rhode-skin

# Build personas, then talk to one
agora personas generate -p ~/agora-projects/rhode-skin
agora chat -p ~/agora-projects/rhode-skin <persona_id>

# Vera: rank message variants with the personas
agora abtest -p ~/agora-projects/rhode-skin --variant "First idea" --variant "Second idea"

# Vera: build an audience sample, then run an experiment designed in the app.
# Both print the number of model calls and the estimated cost before they start.
agora experiment sample -p ~/agora-projects/rhode-skin --size 30 --calibration none
# --reuse prefer fills from compatible people already in the project and builds only
# the shortfall; --reuse only generates nobody and costs no model calls.
agora experiment sample -p ~/agora-projects/rhode-skin --size 30 --reuse prefer
agora experiment run -p ~/agora-projects/rhode-skin --experiment-id <experiment_id>
```

## Limitations

The personas are simulated customers. They're useful for testing ideas and spotting questions to ask, but they don't replace talking to real people. AI personas tend to soften strong opinions and drift towards agreeing. The calibration test catches the worst cases, and every study report states these limits. Experiment results are simulated outcomes with real statistics on top: the tests say whether the synthetic sample could have produced a difference by chance, not whether real customers would behave the same way. Nothing is validated against real data unless a validation study says so, and the cost comparison against panel research is about money and time, not evidence quality.

## Credits

Parts of the research method are adapted from open-source work, with full licence texts in `THIRD_PARTY_LICENSES.md`:

- **STORM** by Stanford OVAL ([stanford-oval/storm](https://github.com/stanford-oval/storm), MIT). The deep research brief is adapted from it. The project asks that its papers be cited: Shao et al., "Assisting in Writing Wikipedia-like Articles From Scratch with Large Language Models," NAACL 2024; and Jiang et al., "Into the Unknown Unknowns: Engaged Human Learning through Participation in Language Model Agent Conversations," EMNLP 2024.
- **TinyTroupe** by Microsoft ([microsoft/TinyTroupe](https://github.com/microsoft/TinyTroupe), MIT). The persona building, the in-character prompt and the calibration check are adapted from it.
- **Marketing skill libraries** ([coreyhaines31/marketingskills](https://github.com/coreyhaines31/marketingskills), MIT; [OpenClaudia/openclaudia-skills](https://github.com/OpenClaudia/openclaudia-skills), MIT; [aaron-he-zhu/aaron-marketing-skills](https://github.com/aaron-he-zhu/aaron-marketing-skills), Apache-2.0). Deliverable templates and quality gate rules are adapted from them.

Each adapted prompt in `src/agora/prompts/` notes its source.

## Licence

Copyright © 2026 Manya. All rights reserved. The code is published for reading and reference; please ask before reusing it.
