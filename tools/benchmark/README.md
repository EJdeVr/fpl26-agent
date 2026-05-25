# Control Loop Recipe Portfolio Benchmark

This directory contains the general benchmark harness used during Python control-loop restructuring. It is intentionally phase-neutral: new cleanup seams should keep this tool working while the production runtime moves away from phase-specific wrappers.

The current implementation supports two runtime engines:

- `runtime: compat` delegates real optimizer execution to the existing controller through `fpl26_agent.runtime.compat`.
- `runtime: loop` runs the new `fpl26_agent.runtime.loop.run_optimizer_loop(...)` skeleton for null-planner and scripted `physopt.runtime` smoke scenarios.

The output contract should remain stable throughout the migration.

Each benchmark invocation creates one timestamped run directory under the configured
output root, for example `tools/benchmark/outputs/20260525T132421941918Z/`.
The aggregate records and summary live in that same directory as
`control_loop_benchmark.json` and `control_loop_benchmark.md`; per-scenario
artifact directories are nested below it by benchmark ID and scenario ID.

## Quick dry run

Dry run mode validates manifest parsing and writes the benchmark artifact shape without launching Vivado or RapidWright:

```powershell
python tools/benchmark/run_recipe_portfolio_benchmark.py --manifest tools/benchmark/benchmark_manifest.example.yaml --dry-run
```

## Light real smoke

Use a one-iteration smoke on small DCPs when Vivado, RapidWright, and the benchmark inputs are available:

```powershell
python tools/benchmark/run_recipe_portfolio_benchmark.py --manifest tools/benchmark/benchmark_manifest.example.yaml --max-dcps 1
```

The manifest targets `vexriscv_re-place_2025.1` and `amd_mini-isp_2025.1` with a scripted `physopt.runtime` action plus a no-tool null-planner scenario for artifact-shape checks.

By default, real benchmark runs delete bulky DCP bundles after recording checkpoint identities and JSON/Markdown evidence. Use `--save-output-dcp` to keep per-scenario `official_output.dcp`; use `--save-scratch-dcps` to keep scratch, lifecycle working-best, and preserved forensic candidate DCPs. The manifest equivalents are `run.save_output_dcp` and `run.save_scratch_dcps`.

## Planner Modes

The benchmark accepts `planner: scripted`, `planner: null`, and `planner: current-policy`.
For ad hoc non-manifest runs, use `--planner scripted`, `--planner null`, or `--planner current-policy`.

- `scripted` records a final-shaped planner decision. In `runtime: compat`, the selected action is used as a compatibility filter for the legacy controller. In `runtime: loop`, supported actions are selected by the new runtime loop.
- `null` records a stop decision and writes the artifact contract without running FPGA tools.
- `current-policy` delegates selection to the legacy deterministic controller path and records that delegation in `planner_trace.jsonl`.

Scripted action `params` are preserved in planner traces. Until the final runtime loop owns execution, the legacy controller still executes the action through its current catalog preset.

## Per-scenario artifact contract

Each scenario output directory writes:

- `summary.json`
- `summary.md`
- `timeline.jsonl`
- `candidates.jsonl`
- `metrics_before.json`
- `metrics_after.json`
- `planner_trace.jsonl`
- `tool_calls.json`
- `artifacts/`

If a current compatibility path cannot expose a field yet, the file is still written with `available: false` and a reason.
