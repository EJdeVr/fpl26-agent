# Control Loop Recipe Portfolio Benchmark

This directory contains the general benchmark harness used to prove the Python runtime loop during restructuring and cleanup. It is intentionally final-shaped: new cleanup seams should keep this tool working.

The current implementation supports one runtime engine label:

- `runtime: loop` builds a production `RunContext` and calls `fpl26_agent.runtime.loop.run_optimizer_loop(...)` for feature-only, null-planner, scripted physopt, current-policy, and planner-boundary scenarios.

Manifests that specify any other runtime are rejected.

The `feature_extraction` scenario is the controller feature-only path. It requires `runtime: loop`, `planner: null`, and `max_iterations: 0`; the runtime measures the design and stops without attempting a candidate. When a manifest sets `controller: planner_boundary`, its feature requests are decoded into planner-boundary request objects and dispatched through `FeatureProvider` after the measure-only runtime pass. The focused `tools/feature_extraction/feature_extraction_benchmark.py` harness is developer/stage tooling rather than the controller proof path.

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
python tools/benchmark/run_recipe_portfolio_benchmark.py --runtime loop --planner scripted --filter vexriscv_re-place_2025.1 --scenarios physopt.design --max-dcps 1 --max-iterations 1 --compile-worker always
```

Use the manifest for controller-boundary proof:

```powershell
python tools/benchmark/run_recipe_portfolio_benchmark.py --manifest tools/benchmark/benchmark_manifest.example.yaml --filter vexriscv_re-place_2025.1 --scenarios feature_extraction,physopt_design_most_critical --max-dcps 1 --compile-worker always
```

Use the manifest directive scenario for controller-boundary `physopt.directive` proof:

```powershell
python tools/benchmark/run_recipe_portfolio_benchmark.py --manifest tools/benchmark/benchmark_manifest.example.yaml --filter vexriscv_re-place_2025.1 --scenarios physopt_directive_explore --max-dcps 1 --max-iterations 1 --compile-worker always
```

The manifest targets `vexriscv_re-place_2025.1` and `amd_mini-isp_2025.1` with scripted `physopt.design` actions, planner-boundary physopt requests, planner-boundary `physopt.directive` requests, and no-action/null-planner scenarios for artifact-shape checks. Ad hoc CLI scenarios may use `feature_extraction`, `policy`, `physopt.design`, or `physopt.directive`.

By default, real benchmark runs delete bulky DCP bundles after recording checkpoint identities and JSON/Markdown evidence. Use `--save-output-dcp` to keep per-scenario `official_output.dcp`; use `--save-scratch-dcps` to keep scratch, lifecycle working-best, and preserved forensic candidate DCPs. The manifest equivalents are `run.save_output_dcp` and `run.save_scratch_dcps`.

## Planner Modes

The benchmark accepts `planner: scripted`, `planner: null`, `planner: boundary`, and `planner: current-policy`.
For ad hoc non-manifest runs, use `--planner scripted`, `--planner null`, or `--planner current-policy`. `planner: boundary` is manifest-only because it needs explicit `controller: planner_boundary` request records.

- `scripted` records a final-shaped planner decision. Supported actions are selected by the runtime loop.
- `null` records a stop decision and writes the artifact contract without running FPGA tools.
- `boundary` decodes manifest requests, dispatches them through `PlannerBoundaryDispatcher`, and prepares physopt actions only through `ActionGateway` and `ActionRegistry`.
- `current-policy` delegates action selection to the production runtime loop unless the scenario forces a specific action ID, in which case the forced action is recorded in `planner_trace.jsonl`.

Scripted action `params` are preserved in planner traces and validated against the action registry before tool startup. `physopt.design` runs globally when params omit path groups; use `physopt_options` for any unique option combination and `target_path_group_ids` for generated candidate groups.

Planner-boundary manifest scenarios use structured requests instead of raw action params:

```yaml
scenarios:
  - id: physopt_design_most_critical
    runtime: loop
    planner: boundary
    controller: planner_boundary
    requests:
      - type: get_global_features
      - type: list_path_groups
      - type: get_most_critical_group
      - type: propose_physopt
        action_id: physopt.design
        options:
          - routing_opt
        target:
          mode: most_critical_group
  - id: physopt_directive_explore
    runtime: loop
    planner: boundary
    controller: planner_boundary
    requests:
      - type: get_global_features
      - type: propose_physopt_directive
        action_id: physopt.directive
        directive: Explore
```

Boundary scenarios reject raw Tcl, generated Tcl text, direct recipe params, checkpoint paths, and arbitrary Vivado path-group names as planner input.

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

If the production runtime loop cannot expose a field for a scenario, the file is still written with `available: false` and a reason.

Planner-boundary scenarios add compact `controller` and `boundary_request_trace` fields to `summary.json`, `summary.md`, and `planner_trace.jsonl`. The trace records request class, dispatcher/gateway, FeatureProvider group provenance, ActionGateway/ActionRegistry validation, and the planned action params used by the normal runtime loop.
