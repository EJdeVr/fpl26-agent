# Restructure Prompt 05 - Measurement Runtime Module

## Scope Completed
- Added `src/fpl26_agent/runtime/measurement.py`.
- Added `CurrentMeasurement` and `measure_current_best(...)` as the phase-free current-best measurement boundary.
- Moved the old `_measure_loaded_best` tool-query sequence out of `controller.py` while preserving behavior:
  - Vivado contest-clock metrics and critical paths.
  - Vivado fast gate.
  - RapidWright feature-support request with the current checkpoint identity and Vivado critical-path context.
  - Python `FeatureSnapshot` assembly.
- Kept controller result shapes unchanged by making `_measure_baseline(...)` and `_measure_loaded_best(...)` thin wrappers around the runtime module.
- Exported measurement helpers from `src/fpl26_agent/runtime/__init__.py`.
- Added direct unit coverage for the measurement boundary.

## Files Changed
- `src/fpl26_agent/runtime/measurement.py`
- `src/fpl26_agent/runtime/__init__.py`
- `src/fpl26_agent/controller.py`
- `tests/unit/test_measurement.py`
- `docs/codex/repo_map.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/test_inventory.md`

## Verification
- `python -m py_compile src\fpl26_agent\runtime\measurement.py src\fpl26_agent\runtime\__init__.py src\fpl26_agent\controller.py tests\unit\test_measurement.py`
- `python -m pytest tests\unit\test_measurement.py -q` -> `2 passed`
- `python -m pytest tests\integration\test_controller_baseline.py -q` -> `8 passed`
- `python -m pytest tests\unit\test_action_registry.py tests\unit\test_planning.py tests\unit\test_runtime_compat.py tests\unit\test_benchmark_tool.py -q` -> `19 passed`
- `python -m pytest tests\integration\test_controller_phase5_physopt.py -q` -> `12 passed`
- `python -m pytest tests\integration\test_controller_phase6_replication.py tests\integration\test_controller_phase7_detour_move.py -q` -> `17 passed, 4 subtests passed`
- Dry benchmark:
  `python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --dry-run` -> passed, run `20260525T115409770020Z`, all required per-scenario files present.
- Outside-sandbox real benchmark:
  `python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml` -> passed, run `20260525T115427186759Z`.
  - `vexriscv_re-place_2025.1 / physopt_runtime_smoke`: succeeded, 1 candidate, 1 promoted.
  - `amd_mini-isp_2025.1 / physopt_runtime_smoke`: succeeded, 1 candidate, 1 promoted.
  - Both null-planner `no_action` scenarios succeeded without tool startup.
  - All required per-scenario benchmark files were present.

## External Tool Notes
- Real benchmark runs must be executed outside the sandbox. Vivado startup is not reliable inside the sandbox.

## Open Risks
- `runtime.measurement` still accepts `PolicyThresholds` because `build_feature_snapshot(...)` currently needs classification thresholds. No policy admission/ranking, action catalog, planner, recipe, or benchmark dependency was introduced.
- Benchmark output shape did not need changes in this seam because `runtime.compat` continues to normalize the unchanged controller result shape.

## Next Smallest Task
- Prompt 06 should introduce explicit runtime context/results objects while preserving the controller and benchmark behavior proven here.
