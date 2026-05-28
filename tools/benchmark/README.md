# Control Loop Recipe Portfolio Benchmark

This directory contains the general benchmark harness used to prove the Python runtime loop during restructuring and cleanup. It is intentionally final-shaped: new cleanup seams should keep this tool working.

The current implementation supports two runtime engine labels:

- `runtime: loop` runs `fpl26_agent.runtime.loop.run_optimizer_loop(...)` for null-planner and scripted physopt smoke scenarios.
- `runtime: compat` preserves older benchmark manifests by routing through `fpl26_agent.runtime.compat`, which now builds a final `RunContext` and executes the runtime loop.

The output contract should remain stable throughout the migration.

The `feature_extraction` scenario is the controller-compatible feature-only path. It requires `runtime: loop`, `planner: null`, and `max_iterations: 0`; the runtime measures the design and stops without attempting a candidate. The focused `tools/feature_extraction/feature_extraction_benchmark.py` harness is developer/stage tooling rather than the controller proof path.

Each benchmark invocation creates one timestamped run directory under the configured
output root, for example `tools/benchmark/outputs/20260525T132421941918Z/`.
The aggregate records and summary live in that same directory as
`control_loop_benchmark.json` and `control_loop_benchmark.md`; per-scenario
artifact directories are nested below it by benchmark ID and scenario ID.

## Module map

Keep `run_recipe_portfolio_benchmark.py` as the thin CLI. Add behavior to the focused modules instead:

- `manifest.py` - manifest loading, overrides, specs, validation.
- `discovery.py` - DCP discovery and benchmark filtering.
- `paths.py` - run/scenario path construction.
- `runner.py` - benchmark and scenario orchestration.
- `runtime_bridge.py` - runtime context construction and execution calls.
- `dry_run.py` - fake records for no-tool checks.
- `artifacts.py` - per-scenario files and serialization.
- `dcp_retention.py` - DCP cleanup and opt-in retention.
- `tool_tracing.py` - tool-call counters and summaries.
- `summary.py` - aggregate JSON/Markdown summaries.

## Quick dry run

Dry run mode validates manifest parsing and writes the benchmark artifact shape without launching Vivado or RapidWright:

```powershell
python tools/benchmark/run_recipe_portfolio_benchmark.py --manifest tools/benchmark/benchmark_manifest.example.yaml --dry-run
```

Feature-only dry run:

```powershell
python tools/benchmark/run_recipe_portfolio_benchmark.py --runtime loop --planner null --filter vexriscv_re-place_2025.1 --scenarios feature_extraction --max-dcps 1 --max-iterations 0 --dry-run
```

## Light real smoke

Use a one-iteration smoke on small DCPs when Vivado, RapidWright, and the benchmark inputs are available:

```powershell
python tools/benchmark/run_recipe_portfolio_benchmark.py --manifest tools/benchmark/benchmark_manifest.example.yaml --max-dcps 1
```

The manifest targets `vexriscv_re-place_2025.1` and `amd_mini-isp_2025.1` with scripted `physopt.runtime` actions plus no-action/null-planner scenarios for artifact-shape checks. Ad hoc CLI scenarios may use `feature_extraction`, `policy`, or any executable physopt action, including `physopt.routing_opt`, `physopt.hold_fix`, and the other directive-specific presets.

By default, real benchmark runs delete bulky DCP bundles after recording checkpoint identities and JSON/Markdown evidence. Use `--save-output-dcp` to keep per-scenario `official_output.dcp`; use `--save-scratch-dcps` to keep scratch, lifecycle working-best, and preserved forensic candidate DCPs. The manifest equivalents are `run.save_output_dcp` and `run.save_scratch_dcps`.

## Planner Modes

The benchmark accepts `planner: scripted`, `planner: null`, and `planner: current-policy`.
For ad hoc non-manifest runs, use `--planner scripted`, `--planner null`, or `--planner current-policy`.

- `scripted` records a final-shaped planner decision. Supported actions are selected by the runtime loop.
- `null` records a stop decision and writes the artifact contract without running FPGA tools.
- `current-policy` is a compatibility label. Forced runtime-loop scenarios are translated into scripted action choices and recorded in `planner_trace.jsonl`.

Scripted action `params` are preserved in planner traces and validated against the action registry before tool startup. Physopt actions run globally when params omit path groups; use `target_path_group_ids` for generated candidate groups or `vivado_path_groups` for existing Vivado path group names.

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
