# Restructure Prompt 06 - Runtime Context And Result Objects

## Scope Completed
- Added `src/fpl26_agent/runtime/context.py`.
- Added `RunIdentity`, `RunPaths`, `RunBudget`, and `RunContext` as explicit runtime-state dataclasses.
- Added `src/fpl26_agent/runtime/results.py`.
- Added `RuntimeRunResult`, `RuntimeIteration`, `RuntimeArtifactIndex`, `PromotionSummary`, `ToolCallSummary`, and `ActionAttemptRecord`.
- Updated `runtime.compat` so `BenchmarkRunRequest` can build a `RunContext` for real benchmark/controller runs.
- Updated `runtime.compat.RunSummary` to alias `RuntimeRunResult`, preserving benchmark-facing properties and JSON output while avoiding a divergent compatibility-only result model.
- Updated `runtime/__init__.py` exports.
- Added focused unit tests for context and result serialization.

## Files Changed
- `src/fpl26_agent/runtime/context.py`
- `src/fpl26_agent/runtime/results.py`
- `src/fpl26_agent/runtime/compat.py`
- `src/fpl26_agent/runtime/__init__.py`
- `tests/unit/test_runtime_context.py`
- `tests/unit/test_runtime_results.py`
- `docs/codex/repo_map.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/test_inventory.md`

## Verification
- `python -m py_compile src\fpl26_agent\runtime\context.py src\fpl26_agent\runtime\results.py src\fpl26_agent\runtime\compat.py src\fpl26_agent\runtime\__init__.py tests\unit\test_runtime_context.py tests\unit\test_runtime_results.py`
- `python -m pytest tests\unit\test_runtime_context.py tests\unit\test_runtime_results.py tests\unit\test_runtime_compat.py -q` -> `7 passed`
- `python -m pytest tests\unit\test_runtime_context.py tests\unit\test_runtime_results.py tests\unit\test_runtime_compat.py tests\unit\test_measurement.py tests\unit\test_action_registry.py tests\unit\test_planning.py tests\unit\test_benchmark_tool.py -q` -> `26 passed`
- `python -m pytest tests\integration\test_controller_baseline.py tests\integration\test_controller_phase5_physopt.py tests\integration\test_controller_phase6_replication.py tests\integration\test_controller_phase7_detour_move.py -q` -> `37 passed, 4 subtests passed`
- Dry benchmark:
  `python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --dry-run` -> passed, run `20260525T120424479410Z`, all required per-scenario files present.
- Outside-sandbox real benchmark:
  `python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml` -> passed, run `20260525T120442670743Z`.
  - `vexriscv_re-place_2025.1 / physopt_runtime_smoke`: succeeded, 1 candidate, 1 promoted.
  - `amd_mini-isp_2025.1 / physopt_runtime_smoke`: succeeded, 1 candidate, 1 promoted.
  - Both null-planner `no_action` scenarios succeeded without tool startup.
  - All required per-scenario benchmark files were present.

## External Tool Notes
- Real benchmark runs must be executed outside the sandbox so Vivado can start.

## Open Risks
- `RunContext` is now built in `runtime.compat` when possible, but the old controller still receives individual arguments. Later runtime-loop prompts should consume `RunContext` directly.
- `RuntimeRunResult` carries compatibility fields needed by the current benchmark. Later prompts can simplify it once the benchmark and CLI use the final runtime loop directly.

## Next Smallest Task
- Prompt 07 should introduce phase-free tool-state/lifecycle names while preserving existing lifecycle behavior and benchmark proof gates.
