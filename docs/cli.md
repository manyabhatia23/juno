# The `juno` command line

Everything in the app can also be run from the terminal. `juno --help` lists every command and `juno <command> --help` explains its options. Every command takes `-p` (the project folder) and prints the number of model calls and the estimated cost before anything that spends credits starts.

## Research and strategy

```bash
# Research a brand: web search, brief, SWOT, PESTLE, brand audit, competitors
juno foundation -p ~/juno-projects/rhode-skin --company "Rhode" \
    --goal "grow in the US" --market "United States"

# Athena's deck: plan, search for missing facts, write
juno storyline -p ~/juno-projects/rhode-skin --horizon immediate

# Find evidence for the positioning map and redraw it
juno map-research -p ~/juno-projects/rhode-skin
```

## Customers

```bash
# Build personas, then talk to one
juno personas generate -p ~/juno-projects/rhode-skin
juno chat -p ~/juno-projects/rhode-skin <persona_id>

# Build an audience sample for experiments (at least 30 people).
# --calibration none|light|full; --reuse fresh|prefer|only
juno experiment sample -p ~/juno-projects/rhode-skin --size 30 --calibration none
juno experiment sample -p ~/juno-projects/rhode-skin --size 30 --reuse prefer
```

`--reuse prefer` fills the sample from compatible people already in the project and builds only the shortfall. `--reuse only` generates nobody and costs no model calls.

## Testing

```bash
# Vera: rank message variants with the panel personas (quick test)
juno abtest -p ~/juno-projects/rhode-skin --variant "First idea" --variant "Second idea"

# Vera: run an experiment designed in the app
juno experiment run -p ~/juno-projects/rhode-skin --experiment-id <experiment_id>
```

## The app and checks

```bash
juno ui                       # start the app on http://127.0.0.1:8787
juno ui -p <project> --port 8765 --no-prime   # one project, no background work
juno doctor                   # which models and keys will be used; the key is never printed
```

## Development

```bash
uv venv && uv pip install -e ".[dev,ui,api]"
cd ui && bun install && bun run build && cd ..
pytest                         # runs against a fake model; never spends credits
cd ui && bun run typecheck
```
