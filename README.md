# Agora

Agent-based market research on the Claude CLI. No agent framework: plain Python plus `claude -p` subprocess calls (the headless Claude Code CLI). Every LLM call goes through one adapter (`agora.llm.claude.ClaudeCLI`), so the pipeline is a sequence of ordinary function calls, not a graph runtime.

## What it does

Agora runs a fixed research pipeline, storing every stage in a per-project SQLite database:

1. **Evidence ingestion**: pull source material (local files, Hacker News search, Reddit search, GitHub issues/repos search) into provenance-tracked, deduplicated evidence items, each carrying a green/yellow/red license tier. Reddit ingestion requires an approved OAuth app (see Social pulse below); the old unauthenticated JSON search path is dead.
2. **Cited market brief**: generate a structured brief from a company description plus up to 12 evidence snippets, each tagged `[E:<id>]`.
3. **Segment discovery**: derive candidate customer segments from the brief.
4. **Persona synthesis with provenance**: synthesize personas grounded in the brief, a target segment, and evidence snippets, with a mini-biography diversity loop so consecutive personas do not converge.
5. **Calibration gate**: an 8-call adherence and sycophancy check (4 probe Q&A pairs judged for adherence and self-consistency, plus a reaction to a deliberately flawed concept judged for pushback). A persona is promoted to `active` only if it passes; otherwise it is `rejected`.
6. **Synthetic interviews with adaptive probing**: walk a discussion guide with each active persona, letting a moderator model decide, per question, whether to probe deeper (bounded by `--max-probes`) or move on.
7. **Multi-run thematic coding**: code each transcript set several independent times, merge equivalent themes across runs to produce an agreement score, and drop any quote that is not a verbatim substring of the transcript it cites (the verbatim-quote guard).
8. **Research questions and consolidated report**: a study carries explicit research questions (supplied or derived from the goal and guide). After coding, each theme is mapped back to the questions it addresses, and the report assembles in code (roster, saturation curve, quotes, a per-finding decision-readiness tier, and a "Findings by research question" section that names which questions drew findings and flags the ones that drew none as evidence gaps). The LLM writes only connective prose, so every quote is code-injected with full claim-to-quote traceability.

## Requirements

- Python 3.11 or newer
- Claude Code CLI (`claude`) installed and logged in
- `uv` or `pip`

## Install

```bash
uv venv
uv pip install -e ".[dev]"
```

For distribution comparison against real survey data (`agora.validation.compare_distributions`, SciPy-backed), add the `validation` extra:

```bash
uv pip install -e ".[validation]"
```

## Running on API credits

By default Agora calls the Claude Code CLI (`claude -p`), which uses your Claude subscription. To use Anthropic API credits instead:

1. Install the API extra: `uv pip install -e ".[api]"`.
2. Create a file named `.env` in the repository root or in a project folder with one line: `ANTHROPIC_API_KEY=sk-ant-...`. A project `.env` takes priority over the root one, and a key already exported in your shell takes priority over both. `.env` is gitignored.
3. Run `agora doctor -p <project>` to confirm. It reports the backend, the model used per role, and whether a key was found (the key itself is never printed).

Optional: add `ELEVENLABS_API_KEY=...` to the same `.env` to give personas studio-quality voices on web UI calls (otherwise the browser's own voices are used); `ELEVENLABS_VOICE_<SLOT>` (for example `ELEVENLABS_VOICE_UK_FEMALE_YOUNGER`) overrides a default voice.

With a key present, every LLM call goes to the Messages API. Default routing keeps costs down: persona answers (`respondent`) and probe decisions (`moderator`) use Haiku (`claude-haiku-5-5`); analysis (`analyst`) and writing (`writer`) use Sonnet (`claude-sonnet-5-5`). Completions are cached in the project database, so re-running an unchanged stage is free. The test suite never reads `.env` or a real key.

## Quickstart

Every subcommand takes `-p/--project DIR` (default `./agora_project`); the project directory holds `agora.db` and an optional `agora.json` config override.

```bash
# Create the project (writes agora.json, initializes agora.db)
agora init -p ./agora_project

# Ingest evidence
agora ingest file -p ./agora_project docs/notes.md docs/interviews.csv docs/survey.xlsx docs/deck.pptx docs/report.pdf
agora ingest hn -p ./agora_project --query "project management for freelancers" --limit 30 --kind all
# Client exports (Instagram download, Meta Business Suite, Amazon reviews, Shopify, Zendesk/Intercom,
# Typeform/Google Forms) are recognised and tagged; see docs/WHAT_TO_UPLOAD.md for the client checklist
agora ingest file -p ./agora_project exports/comments.json exports/amazon_reviews.csv
agora ingest reddit -p ./agora_project --query "freelancer project management" --subreddit freelance --limit 30 --comments 10  # needs REDDIT_CLIENT_ID/SECRET
agora ingest youtube -p ./agora_project --query "freelancer project management" --limit 10 --comments 20  # needs YOUTUBE_API_KEY
agora ingest github -p ./agora_project --query "freelancer project management" --kind issues --limit 30
agora ingest web -p ./agora_project --query "freelancer project management tools" --limit 10  # needs ANTHROPIC_API_KEY

# Generate a cited market brief from the ingested evidence
agora brief -p ./agora_project --company "Acme Task Co" --goal "evaluate a freelancer PM tool"

# Or run the STORM-lite deep brief: multi-perspective research over the evidence store,
# with unified [n] citations and a Sources section
agora brief -p ./agora_project --company "Acme Task Co" --deep --perspectives 3 --turns 3 --dedupe

# Discover segments and synthesize + calibrate personas from the latest brief
agora personas generate -p ./agora_project -n 8 --segments 4
# (add --skip-calibration to bypass the 8-call gate during iteration)

# Inspect personas
agora personas list -p ./agora_project --status active
agora personas show -p ./agora_project per_1a2b3c4d5e

# Chat with one persona. Every exchange is saved; running it again resumes the
# last conversation. Add --fresh to start a new one.
agora chat -p ./agora_project per_1a2b3c4d5e

# Put the personas in a room: a round table (each sees earlier answers) or a
# reaction wall (independent reactions, share counts computed in code)
agora panel table -p ./agora_project --prompt "What makes you trust a beauty brand?" --rounds 2
agora panel wall -p ./agora_project --concept "Glow that lasts from class to club."

# Nora: a language bank of verbatim consumer phrases (5-20 words, guarded
# against their source evidence), then Instagram concepts aimed at one persona
agora language build -p ./agora_project
agora language list -p ./agora_project --sentiment negative
agora concepts generate -p ./agora_project --persona per_1a2b3c4d5e -n 5
agora abtest -p ./agora_project --concept cpt_aaa --concept cpt_bbb   # test concepts by id

# Vera: rank 2 to 5 message variants. Every persona scores each 1-5 with a
# reason, an objection, and would_share; mean, spread, rank, and "alienates"
# are computed in code and written to reports/abtest_<id>.md
agora abtest -p ./agora_project --variant "Glow that lasts" --variant "Shine on" --variant "Made for you"
agora abtest -p ./agora_project --file variants.txt --label "Launch caption"  # blank line between variants

# Run a study: interview every active persona against a discussion guide.
# Research questions are derived from the goal and guide unless you pass a file.
agora study run -p ./agora_project --goal "pricing sensitivity" --questions guide.txt \
    --personas active --max-probes 2 --kind interview
agora study run -p ./agora_project --goal "pricing sensitivity" --questions guide.txt \
    --research-questions rqs.txt

# Code transcripts (3 independent runs), map findings to research questions, and
# write the consolidated report. Safe to re-run: it replaces the prior coding set.
agora study report -p ./agora_project stu_9f8e7d6c5b --runs 3

# Follow up: a new study over only the research questions that drew no findings,
# with an open-ended interview guide derived from them.
agora study followup -p ./agora_project stu_9f8e7d6c5b --personas active

# Project-wide counts
agora status -p ./agora_project
```

`guide.txt` is one discussion-guide question per non-empty line; `rqs.txt` (optional) is one research question per line. `study run --kind` also accepts `focus_group` and `survey` as forward-looking values; only `interview` is implemented today (see `PLAN.md`).

## Research questions and decision-readiness

A study is anchored to explicit research questions: the analytical objectives it sets out to answer. You pass them with `--research-questions FILE`, or Agora derives 3 to 5 from the goal and guide. After coding, one call maps each theme back to the research questions it addresses; the mapping either completes or is recorded as unavailable, so a failed mapping is never presented as "every question is a gap." The report's `## Findings by research question` section then names, per question, the findings that answered it and flags any question that drew zero findings as an explicit evidence gap.

Every finding carries a `decision-readiness` tier: `Single panelist`, `Narrow`, `Moderate`, or `Broad`. It is computed in code from two panel-internal signals only, the breadth across distinct interviewed personas and the coder reliability across independent coding passes, and it is capped so a tiny panel cannot look strong (`Broad` requires at least three distinct personas). It is deliberately synthetic-panel language, never a confidence or validity claim: these are hypotheses to test, not market evidence. Small-n breadth is measured against personas actually interviewed, not the enrolled roster.

`agora study followup STUDY_ID` closes the loop: it starts a new study over only the research questions the prior study left unanswered, deriving an open-ended, non-leading interview guide from them (it fails closed rather than asking the raw analytical questions verbatim). It refuses when the prior mapping is unavailable or when every question already drew a finding.

## Deep brief

`agora brief --deep` upgrades the single-call brief into a STORM-lite multi-perspective research pipeline over the evidence store: perspective discovery, a perspective-guided question/answer conversation grounded in evidence search, a draft-then-refine outline, per-section drafting with positional `[n]` citations, and a code-assembled document ending in a unified `## Sources` list.

```bash
agora brief -p ./agora_project --company "Acme Task Co" --deep \
    --perspectives 3 --turns 3 --dedupe
```

`--perspectives N` sets the number of analyst perspectives discovered beyond the always-prepended Generalist (default 3, so K=4 perspectives total). `--turns N` bounds the question/answer turns per perspective (default 3). `--dedupe` runs an extra whole-document pass that merges near-duplicate sentences across sections before the brief is saved. Deep brief execution is strictly sequential (the Claude CLI adapter and the shared SQLite connection are not thread-safe), so it issues one LLM call per pipeline step rather than STORM's original per-persona and per-section thread-pool fan-out; see `agora.pipeline.deep_brief` for the exact call-count formula.

`agora brief --deep` needs at least 5 evidence rows; below that, `run_deep_brief` raises `InsufficientEvidenceError`, the CLI prints a notice, and execution falls through to a shallow brief instead of failing the command. A deep brief never overwrites its seed: it is saved under a fresh `new_id("brf")`, with `meta["seed_id"]` recording the shallow brief it deepened and `meta["mode"] = "deep"`. Any research question retrieval could not answer is listed, deterministically and without an extra LLM call, in a trailing `## Evidence Gaps` section.

## Social pulse

`agora social pulse` fetches, aggregates, and digests social mentions of a query across Hacker News, Bluesky, and Mastodon, with Reddit and YouTube available once credentialed:

```bash
agora social pulse -p proj --query "meal kit" --days 30
agora social pulse -p proj --query "meal kit" --days 30 --compare "meal kit delivery" \
    --subreddit cooking --mastodon-hashtag mealkit --mastodon-instance mastodon.social \
    --sources hackernews,bluesky,mastodon --limit 100 --no-digest

agora social list -p proj
```

`--query` is required. `--days` sets the window size (default 30). `--compare` names a second query used to compute share of voice against the primary query. `--subreddit` restricts Reddit to one subreddit. `--mastodon-hashtag`/`--mastodon-instance` scope the Mastodon fetch (instance defaults to `mastodon.social`). `--sources` is a comma-separated source list (default `hackernews,bluesky,mastodon`). `--limit` bounds mentions fetched per source (default 100). `--no-digest` skips the single LLM digest call entirely, so the run makes zero LLM calls. `agora social list` lists every saved pulse with its id, query, window, and deduped mention total.

Every number in the digest is code-computed; the LLM is called exactly once, and only to label per-post sentiment and extract themes on a bounded sample, never to compute a count. A mention is **relevant** only when it is both in-window (parsed creation time falls inside `[now - days, now]`) and on-topic (passes the query relevance filter); the stats table breaks out fetched, off-topic, and outside-window/undated counts per source separately from the relevant total, so an inflated "mentions" number can never hide behind a vague label. Below 25 deduped relevant mentions, the pulse is marked **DIRECTIONAL**: counts and engagement percentiles are indicative, not statistically robust. A **query-precision signal** reports what fraction of *fetched* (pre-filter) posts contain the query literally; below 50% the digest flags the query as ambiguous and suggests `--subreddit`/`--mastodon-hashtag` or quoting the query. Every quote the model proposes for a theme is verbatim-guarded against its source evidence text before it is rendered, and every sentiment count is tallied in code from the surviving labels, the same "never trust the model's arithmetic" discipline used elsewhere in the pipeline.

Connector status, stated honestly: Hacker News (Algolia search API), Bluesky (`api.bsky.app`, with a `public.api.bsky.app` fallback), and Mastodon (public hashtag timelines) are credential-free and live-verified against their real APIs as of this pass. Reddit now requires an approved OAuth app (`REDDIT_CLIENT_ID`/`REDDIT_CLIENT_SECRET`); Reddit killed unauthenticated `.json` search in 2026, and the OAuth path is implemented but **not yet verified against the live API** pending an approved app. YouTube requires a Google Cloud Console API key (`YOUTUBE_API_KEY`) and is likewise implemented but **not yet verified against the live API**. Naming `reddit` or `youtube` in `--sources` without its credentials raises a `CliError` immediately rather than silently skipping the source.

## Deliverables

After a project has a brief, personas, and themes, Agora can draft research-grounded deliverables and save them under the project's `deliverables/` directory. Two families of `kind` share one gate-and-export pipeline:

- **Marketing kinds** (5-dimension gate): `positioning`, `messaging`, `icp`, `gtm`, `context-pack`. The CLI normalizes `context-pack` to the internal `context_pack` prompt.
- **Consulting kinds** (7-dimension gate): `exec-memo` (a one-page Minto Pyramid Principle memo, answer first, with a code-rendered assumptions ledger), `market-sizing` (TAM/SAM/SOM with a top-down and bottom-up build triangulated against each other, arithmetic and the assumptions ledger rendered deterministically in code rather than trusted from the model), and `competitive-landscape` (a tiered competitive set, a mermaid 2x2 positioning map, a capability table, and a battlecard per Tier 1 competitor).

- **Strategy frameworks** (5-dimension marketing gate, need only a brief and evidence, so they run before any personas exist): `swot`, `pestle`, `bcg`, `perceptual-map`, `ansoff`, `brand-audit`. Every claim must carry an `[E:<id>]` citation; `bcg` quadrants and the `perceptual-map` chart and coordinates table are computed and rendered in code from a JSON block the model returns, never drawn by the model.

```bash
agora deliverable generate swot --product NAME -p proj
agora deliverable generate positioning --product NAME -p proj
agora deliverable generate exec-memo --product NAME -p proj
agora deliverable generate market-sizing --product NAME -p proj
agora deliverable generate competitive-landscape --product NAME -p proj
```

`--product NAME` names the product in the generated artifact, `--study STUDY_ID` can be repeated to restrict grounding themes to specific studies, `--personas active` uses active personas by default, `--evidence-query`/`--evidence-limit` control grounding evidence, and `--no-gate` skips the quality gate.

By default, generation runs the deliverable gate and prints `Gate: composite=N verdict=PASS|WARN|BLOCK`. Marketing kinds score five dimensions (grounding, specificity, differentiation_truth, actionability, internal_consistency); consulting kinds score seven (answer_first, mece_structure, quantification_coverage, so_what_discipline, assumption_transparency, grounding, internal_consistency), the extra dimensions checking that the artifact leads with its conclusion and that every quantity is either sourced or an explicit stated assumption. A quantity is credited toward `quantification_coverage` either by a citation tag (`[E:<id>]`, `(theme: LABEL)`, `(persona: NAME)`, or `[assumption: text]`) inside its enclosing sentence or list item, or by matching a value already documented in the code-rendered assumptions ledger, so a number does not need its own inline tag if the ledger already sources it. The composite is the rounded mean of known dimension scores; missing dimensions are recorded as `"unknown"` and excluded from the mean. A single veto caps the composite at 59, which prevents `PASS`; two or more vetoes force `BLOCK` regardless of scores. Otherwise, `PASS` means a composite of 80 or higher, `WARN` means 60 to 79, and `BLOCK` means below 60.

Every exported deliverable carries the gate verdict, composite, per-dimension scores, and veto reasons, but where that scorecard lands depends on the verdict. A `PASS` or `WARN` verdict gets a single one-line badge (`> Quality gate: PASS 84 (lowest: grounding 78). Full scorecard in the appendix.`) at the top of the file, with the full scorecard moved to a trailing `## Quality gate appendix` section, so an answer-first artifact does not open with QA telemetry. A `BLOCK` verdict keeps the full scorecard header at the top instead, since a `.BLOCKED.md` file is a workfile whose reader needs the vetoes first; it exports under a `<kind>_<id>.BLOCKED.md` filename instead of the normal `<kind>_<id>.md`, so a blocked draft cannot be mistaken for a shippable one. Pass `--force` to export a `BLOCK` verdict under the normal filename anyway.

To close the research loop, revise a prior deliverable against a fresh panel study's themes and the prior gate's veto reasons:

```bash
agora deliverable revise DELIVERABLE_ID --study stu_9f8e7d6c5b -p proj
```

`deliverable revise` regenerates the same kind with the prior markdown, the panel's themes, and the prior vetoes fenced into the writer prompt, records `revision_of` in the new deliverable's metadata, then gates and exports it exactly like `generate`.

Saved deliverables can be inspected with:

```bash
agora deliverable list -p proj
agora deliverable show DELIVERABLE_ID -p proj
```

To test copy with the synthetic panel, run:

```bash
agora test copy --file X.md -p proj
```

`agora test copy` reads the markdown artifact, fences it into a five-question reaction guide, interviews the selected personas, codes the reaction transcripts, and writes a themed report under the project's `reports/` directory. The loop is: research context -> deliverable or external copy -> synthetic panel reaction -> themed report.

The hardening layer makes those outputs auditable. Theme agreement is derived from quote anchors and clamped to `[0, 1]`; verbatim quotes must be long enough to be substantive and must match the cited transcript turn after whitespace normalization; untrusted evidence, briefs, persona profiles, themes, and artifacts are wrapped with `prompting.fence_data` and paired with the standing rule that data fences must never be treated as instructions; material persona edits are version-snapshotted in `persona_versions` before replacement.

## Campaign Foundation

`agora foundation` is the desk-research step, run before any personas exist:

```bash
agora foundation -p demo --company "Glossy" --goal "launch a Gen Z lip line" [--query "glossy lipstick reviews"]
```

It creates the project if needed, runs `ingest web` when `ANTHROPIC_API_KEY` is set (otherwise it uses evidence already ingested), writes a deep brief (shallow below 5 evidence rows), drafts `swot`, `pestle`, `brand-audit`, and `competitive-landscape` from the brief and evidence alone, and stitches everything into `deliverables/Campaign_Foundation.md` with a table of contents. Each framework is also exported and gated on its own; one failing framework is noted in the document and the run continues. `--no-gate` skips the four gate calls.

## One-command pipeline

`agora run` chains init through report and executive memo into a single command:

```bash
agora run -p ./agora_project --company "Acme Task Co" --questions guide.txt \
    -n 4 --deep --skip-calibration --runs 3 --max-probes 2
```

It runs the brief stage (`--deep` selects the deep-brief pipeline), persona synthesis (`-n` personas, `--skip-calibration` to bypass the 8-call gate), a study against `--questions` (`--max-probes` bounds adaptive probing), report coding (`--runs` independent coding runs), and a final `exec_memo` deliverable, reusing the same command handlers as the individual subcommands so behavior is identical either way.

## Web UI

`agora ui` serves a local dashboard over the pipeline (requires the UI extra: `uv pip install -e ".[ui]"`):

```bash
agora ui -p ./agora_project --port 8787
```

It starts a FastAPI server that exposes the SQLite stores as a read-oriented REST API and serves a built single-page app from `ui/dist`. Screens include Panel (a persona strip with round-table and reaction-wall modes) and Vera (variants side by side with the code-computed ranking table). Other screens: a dashboard (dusk-gradient hero, project stats, latest brief, recent deliverables), the brief with its deep-research trail, a persona gallery, a live persona interview chat, studies with transcripts / themes / report tabs, deliverables with a per-dimension gate scorecard, social pulse with a mentions chart and per-source table, and a run cockpit that launches pipeline jobs as background subprocesses. The Run screen and jobs API only accept the allowlisted `agora` subcommands and inject the project flag server-side.

The interface follows the "Portal" twilight-editorial design system documented in `ui/DESIGN.md`: Playfair Display serif headlines, Inter body, a single `#007aff` accent, full-pill controls, and soft `#f7f7f7` glow-ring elevation instead of drop shadows. The frontend is Vite + React + TypeScript + Tailwind v4; build it with `cd ui && bun install && bun run build`.


## Architecture

```
src/agora/
  llm/
    base.py      Protocol `LLM` (complete, complete_json), FakeLLM for tests
    claude.py     ClaudeCLI adapter: subprocess "claude -p", --output-format json,
                  --append-system-prompt for system text, --tools "" and
                  --strict-mcp-config for tool/MCP isolation, sha256-keyed
                  read-through cache in the llm_cache table, retry with backoff
  store/          SQLite persistence: db.py (schema, connect()), evidence.py,
                  research.py (briefs, segments), personas.py,
                  studies.py (studies, transcripts), insights.py
                  (themes, reports), deliverables.py (marketing + consulting
                  artifacts), social_pulse.py (saved social pulse digests)
  connectors/     Evidence sources: files.py (txt/md/csv), hackernews.py
                  (Algolia HN search API, no key required), reddit.py
                  (app-only OAuth via REDDIT_CLIENT_ID/REDDIT_CLIENT_SECRET,
                  yellow license tier, not yet verified against the live
                  API), github.py (search REST API, optional
                  GH_TOKEN/GITHUB_TOKEN, green license tier), bluesky.py
                  (api.bsky.app, no key required), mastodon.py (public
                  hashtag timelines, no key required), youtube.py (Data API
                  v3 via YOUTUBE_API_KEY, not yet verified against the live
                  API)
  pipeline/       brief.py, deep_brief.py (STORM-lite multi-perspective deep
                  brief: perspective discovery, per-perspective Q&A, outline
                  draft/refine, per-section drafting with [n] citations,
                  dedupe pass), factory.py (segments + persona synthesis),
                  calibration.py (8-call gate), persona_render.py (profile to
                  first-person system prompt), interview.py (guide walk +
                  free chat), analysis.py (multi-run coding, verbatim guard,
                  saturation curve), report.py (deterministic
                  pyramid-principle report assembly), deliverables.py
                  (marketing + consulting artifacts + panel test),
                  assumptions.py (deterministic assumptions ledger, sizing
                  table, positioning map, capability table, and battlecard
                  rendering, plus citation and quantification-coverage
                  lints), gates.py (5-dimension marketing and 7-dimension
                  consulting gate profiles, veto caps), social_pulse.py
                  (source fetch, code-computed stats, single-call sentiment
                  and theme digest with verbatim-quote guard)
  prompts/        Markdown templates with {{placeholder}} substitution
                  (agora.prompting.render_prompt); several adapted from
                  TinyTroupe, STORM, and open marketing-skill libraries, see
                  Attribution and Method lineage
  cli.py          argparse tree wiring the above into the `agora` command
```

Model routing selects a Claude CLI model alias per pipeline role: `respondent` (persona answers), `moderator` (probe decisions, calibration interviewer), `analyst` (coding, calibration judge), `writer` (brief, report prose). `Config.model_for(role)` falls back to `default` for unknown roles. Override per project in `agora.json` (`models` key) or per session with `AGORA_MODEL_<ROLE>` environment variables (for example `AGORA_MODEL_RESPONDENT=haiku`).

## Honesty

Synthetic respondents are hypothesis-generation tools, not a replacement for real participants. Known biases:

- **Compressed extreme opinions**: LLM-driven respondents tend to pull strong opinions toward the middle relative to real human variance.
- **Sycophancy risk**: a persona can drift toward agreeable, expected answers rather than in-character pushback. The calibration gate mitigates this directly: step 7 of calibration presents a deliberately flawed concept, and a persona that fails to object is rejected before it ever reaches an interview.

Every report generated by `agora study report` carries a `## Limitations` section by construction (`agora.pipeline.report.LIMITATIONS_MD`), restating both biases and recommending validation against real participants before any high-stakes decision.

## Method lineage

Agora's research methodology is a composite of three prior bodies of work, credited in full below and in `THIRD_PARTY_LICENSES.md`:

- **STORM** (Stanford OVAL): the deep-brief pipeline's five-stage shape (perspective discovery, perspective-guided Q&A, draft-then-refine outlining, per-section retrieval-grounded drafting, and unified citation bookkeeping) is ported from [stanford-oval/storm](https://github.com/stanford-oval/storm) (MIT License). The STORM project asks that users of the method cite its papers: Yijia Shao, Yucheng Jiang, Theodore Kanell, Peter Xu, Omar Khattab, and Monica Lam, "Assisting in Writing Wikipedia-like Articles From Scratch with Large Language Models," NAACL 2024; and Yucheng Jiang, Yijia Shao, Dekun Ma, Sina Semnani, and Monica Lam, "Into the Unknown Unknowns: Engaged Human Learning through Participation in Language Model Agent Conversations," EMNLP 2024.
- **TinyTroupe** (Microsoft): the persona factory's diversity loop, the first-person persona embodiment prompt, the calibration validator flow, and the extraction-then-reporting split are adapted from [microsoft/TinyTroupe](https://github.com/microsoft/TinyTroupe) (MIT License).
- **The Pyramid Principle** (Barbara Minto, McKinsey): the executive memo and the study report both lead with a governing thought or answer, group supporting findings into MECE pillars under a "Key Line," and end in a structured, ranked recommendations table rather than a narrative conclusion. This is public-domain consulting methodology, not verbatim text reproduced from any single source.

## Attribution

The persona factory diversity loop, first-person embodiment prompt, calibration validator flow, and thematic extraction and reporting split are adapted from [microsoft/TinyTroupe](https://github.com/microsoft/TinyTroupe) (MIT License). The STORM-lite deep-brief pipeline and its citation bookkeeping are adapted from [stanford-oval/storm](https://github.com/stanford-oval/storm) (MIT License); see Method lineage above for the requested paper citations. Marketing deliverable templates and gate mechanics are adapted from [coreyhaines31/marketingskills](https://github.com/coreyhaines31/marketingskills) (MIT License), [OpenClaudia/openclaudia-skills](https://github.com/OpenClaudia/openclaudia-skills) (MIT License), and [aaron-he-zhu/aaron-marketing-skills](https://github.com/aaron-he-zhu/aaron-marketing-skills) (Apache-2.0), whose gate mechanics now underlie both the marketing and consulting gate profiles. The consulting deliverable templates (market sizing, competitive landscape) express standard public business frameworks (TAM/SAM/SOM triangulation, MECE market definition, Porter's Five Forces, capability tables, battlecards, and 2x2 positioning maps) in clean-room original wording carrying no third-party lineage; see `THIRD_PARTY_LICENSES.md`. Each adapted prompt template in `src/agora/prompts/` carries an HTML comment citing its source, and the corresponding Python modules document source mappings in module docstrings. Reference clones used during development live under `.vendor/` (gitignored, not shipped).
