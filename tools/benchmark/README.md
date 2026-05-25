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

The manifest targets `vexriscv_re-place_2025.1` and `amd_mini-isp_2025.1` with the small `physopt.runtime` action.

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
