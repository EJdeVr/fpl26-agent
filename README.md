# fpl26-agent

`fpl26-agent` is a contest-clock optimizer control plane for already implemented UltraScale+ `xcvu3p` design checkpoints. It coordinates persistent Vivado and RapidWright sessions, measures the current best design, asks a bounded planner for registered actions, executes deterministic recipes, and promotes only candidates that pass legality, timing, and equivalence gates.

The installed CLI and general benchmark harness both run `fpl26_agent.runtime.loop.run_optimizer_loop(...)`. The default CLI planner is a local scripted planner that attempts one `physopt.runtime` action; use `--planner null` or `--max-iterations 0` for measure-only startup.

## Repository Shape

- `src/fpl26_agent/runtime/` - final runtime loop, context, results, measurement, and tool-state tracking
- `src/fpl26_agent/features/` - evidence extraction, core feature types, compact feature views, and artifact contracts
- `src/fpl26_agent/planning/` - pure planner interfaces plus null/scripted planners
- `src/fpl26_agent/actions/` - action metadata registry and executable action objects
- `src/fpl26_agent/sessions/` - persistent Vivado and RapidWright process clients
- `src/fpl26_agent/validation/` - fast gate, promotion gate, equivalence, checkpoint lifecycle, certificates
- `src/fpl26_agent/recipes/` - deterministic tool-facing recipe implementations
- `java/rw_worker/` - RapidWright worker services for checkpoint loading, feature support, physical analysis, and local edit helpers
- `tools/benchmark/` - general control-loop benchmark and restructuring safety harness
- `docs/` - current architecture docs, API references, source material, and preserved legacy development docs

Historical development material is preserved under `docs/legacy_development/`. The old `tools/phase6` and `tools/phase7` directories are historical and are not part of current runtime cleanup.

## CLI Runtime Path

```powershell
python -m fpl26_agent.main --input-dcp <input.dcp> --output-dcp <output.dcp> --contest-clock clk_fpl26contest
```

Optional flags:

```powershell
--config configs/default.yaml
--log-level INFO
--json-logs
--max-iterations 1
--planner scripted
--action-id physopt.runtime
```

This path validates arguments, loads config, starts persistent Vivado and RapidWright sessions, builds a `RunContext`, measures the current best, asks the selected local planner for a bounded registered action, executes through the action registry, and promotes only through the promotion gate.

The current checkout still routes runtime measurement through `runtime.measurement.measure_current_best(...)`, which calls the production feature extractor directly. The Phase 1-3 feature core and view modules are present, but standalone `FeatureProvider`, `MeasurementProvider`, planner-boundary, and run-level diagnostics-policy packages are not implemented here.

## Benchmark Path

Dry run without FPGA tools:

```powershell
python tools/benchmark/run_recipe_portfolio_benchmark.py --manifest tools/benchmark/benchmark_manifest.example.yaml --dry-run
```

Feature-only controller smoke without FPGA tools:

```powershell
python tools/benchmark/run_recipe_portfolio_benchmark.py --runtime loop --planner null --filter vexriscv_re-place_2025.1 --scenarios feature_extraction --max-dcps 1 --max-iterations 0 --dry-run
```

Light real smoke, when Vivado, RapidWright, and DCP inputs are available:

```powershell
python tools/benchmark/run_recipe_portfolio_benchmark.py --runtime loop --planner scripted --filter vexriscv_re-place_2025.1 --scenarios physopt.runtime --max-dcps 1 --max-iterations 1
python tools/benchmark/run_recipe_portfolio_benchmark.py --runtime loop --planner scripted --filter amd_mini-isp_2025.1 --scenarios physopt.runtime --max-dcps 1 --max-iterations 1
```

Real benchmark runs should be launched outside restrictive sandboxes so Vivado and Java can start. By default the benchmark deletes bulky output and scratch DCP bundles after recording checkpoint identities and evidence. Use `--save-output-dcp` and `--save-scratch-dcps` only when forensic DCP retention is needed.

## Tests

```powershell
python -m compileall -q src\fpl26_agent tools\benchmark
python -m pytest tests\unit tests\golden -q
python -m pytest tests\integration -q
```

Real-tool tests and benchmark smokes require local Vivado, Java/RapidWright, and public benchmark DCPs. They should report environment blockers honestly rather than being hidden behind broad skips.

## Current Docs

- `docs/architecture.md`
- `docs/runtime_loop.md`
- `docs/action_registry.md`
- `docs/planning.md`
- `docs/benchmarking.md`
- `docs/testing.md`
- `docs/artifacts.md`
- `docs/codex/README.md`
