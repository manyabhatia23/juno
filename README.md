# Agora

Agent-based market research on the Claude CLI. No agent framework: plain Python plus `claude -p` subprocess calls (the headless Claude Code CLI). Every LLM call goes through one adapter (`agora.llm.claude.ClaudeCLI`), so the pipeline is a sequence of ordinary function calls, not a graph runtime.

## What it does

Agora runs a fixed research pipeline, storing every stage in a per-project SQLite database:

1. **Evidence ingestion**: pull source material (local files, Hacker News search) into provenance-tracked, deduplicated evidence items.
2. **Cited market brief**: generate a structured brief from a company description plus up to 12 evidence snippets, each tagged `[E:<id>]`.
3. **Segment discovery**: derive candidate customer segments from the brief.
4. **Persona synthesis with provenance**: synthesize personas grounded in the brief, a target segment, and evidence snippets, with a mini-biography diversity loop so consecutive personas do not converge.
5. **Calibration gate**: an 8-call adherence and sycophancy check (4 probe Q&A pairs judged for adherence and self-consistency, plus a reaction to a deliberately flawed concept judged for pushback). A persona is promoted to `active` only if it passes; otherwise it is `rejected`.
6. **Synthetic interviews with adaptive probing**: walk a discussion guide with each active persona, letting a moderator model decide, per question, whether to probe deeper (bounded by `--max-probes`) or move on.
7. **Multi-run thematic coding**: code each transcript set several independent times, merge equivalent themes across runs to produce an agreement score, and drop any quote that is not a verbatim substring of the transcript it cites (the verbatim-quote guard).
8. **Consolidated report**: assemble a markdown report in code (roster, saturation curve, quotes) and let the LLM write only connective prose, so every quote a reader sees is code-injected, never model-generated, with full claim-to-quote traceability back to a transcript and turn index.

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

## Quickstart

Every subcommand takes `-p/--project DIR` (default `./agora_project`); the project directory holds `agora.db` and an optional `agora.json` config override.

```bash
# Create the project (writes agora.json, initializes agora.db)
agora init -p ./agora_project

# Ingest evidence
agora ingest file -p ./agora_project docs/notes.md docs/interviews.csv
agora ingest hn -p ./agora_project --query "project management for freelancers" --limit 30 --kind all

# Generate a cited market brief from the ingested evidence
agora brief -p ./agora_project --company "Acme Task Co" --goal "evaluate a freelancer PM tool"

# Discover segments and synthesize + calibrate personas from the latest brief
agora personas generate -p ./agora_project -n 8 --segments 4
# (add --skip-calibration to bypass the 8-call gate during iteration)

# Inspect personas
agora personas list -p ./agora_project --status active
agora personas show -p ./agora_project per_1a2b3c4d5e

# Free-form chat with one persona (not persisted)
agora chat -p ./agora_project per_1a2b3c4d5e

# Run a study: interview every active persona against a discussion guide
agora study run -p ./agora_project --goal "pricing sensitivity" --questions guide.txt \
    --personas active --max-probes 2 --kind interview

# Code transcripts (3 independent runs) and write the consolidated report
agora study report -p ./agora_project stu_9f8e7d6c5b --runs 3

# Project-wide counts
agora status -p ./agora_project
```

`guide.txt` is one discussion-guide question per non-empty line. `study run --kind` also accepts `focus_group` and `survey` as forward-looking values; only `interview` is implemented today (see `PLAN.md`).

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
                  research.py (briefs, segments), personas.py, studies.py
                  (studies, transcripts), insights.py (themes, reports)
  connectors/     Evidence sources: files.py (txt/md/csv), hackernews.py
                  (Algolia HN search API, no key required)
  pipeline/       brief.py, factory.py (segments + persona synthesis),
                  calibration.py (8-call gate), persona_render.py (profile to
                  first-person system prompt), interview.py (guide walk +
                  free chat), analysis.py (multi-run coding, verbatim guard,
                  saturation curve), report.py (deterministic report assembly)
  prompts/        Markdown templates with {{placeholder}} substitution
                  (agora.prompting.render_prompt); several adapted from
                  TinyTroupe, see Attribution
  cli.py          argparse tree wiring the above into the `agora` command
```

Model routing selects a Claude CLI model alias per pipeline role: `respondent` (persona answers), `moderator` (probe decisions, calibration interviewer), `analyst` (coding, calibration judge), `writer` (brief, report prose). `Config.model_for(role)` falls back to `default` for unknown roles. Override per project in `agora.json` (`models` key) or per session with `AGORA_MODEL_<ROLE>` environment variables (for example `AGORA_MODEL_RESPONDENT=haiku`).

## Honesty

Synthetic respondents are hypothesis-generation tools, not a replacement for real participants. Known biases:

- **Compressed extreme opinions**: LLM-driven respondents tend to pull strong opinions toward the middle relative to real human variance.
- **Sycophancy risk**: a persona can drift toward agreeable, expected answers rather than in-character pushback. The calibration gate mitigates this directly: step 7 of calibration presents a deliberately flawed concept, and a persona that fails to object is rejected before it ever reaches an interview.

Every report generated by `agora study report` carries a `## Limitations` section by construction (`agora.pipeline.report.LIMITATIONS_MD`), restating both biases and recommending validation against real participants before any high-stakes decision.

## Attribution

The persona factory diversity loop, first-person embodiment prompt, calibration validator flow, and thematic extraction and reporting split are adapted from [microsoft/TinyTroupe](https://github.com/microsoft/TinyTroupe) (MIT License). Each adapted prompt template in `src/agora/prompts/` carries an HTML comment citing its TinyTroupe source file, and the corresponding Python modules (`pipeline/factory.py`, `pipeline/calibration.py`, `pipeline/persona_render.py`, `pipeline/analysis.py`, `pipeline/report.py`, `validation.py`) document the mapping in their module docstrings. A reference clone used during development lives at `.vendor/TinyTroupe` (gitignored, not shipped).
