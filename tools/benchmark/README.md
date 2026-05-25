# Control Loop Recipe Portfolio Benchmark

This directory contains the general benchmark harness used during Python control-loop restructuring. It is intentionally phase-neutral: new cleanup seams should keep this tool working while the production runtime moves away from phase-specific wrappers.

The current implementation still delegates real optimizer execution to the existing controller. Later seams will move that call behind runtime adapters and then into the final runtime loop. The output contract should remain stable throughout that migration.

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

## Planner Modes

The benchmark accepts `planner: scripted`, `planner: null`, and `planner: current-policy`.

- `scripted` records a final-shaped planner decision and uses the selected action as a compatibility filter for the legacy controller.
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
