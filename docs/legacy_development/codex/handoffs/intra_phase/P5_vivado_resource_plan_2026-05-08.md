# P5 Vivado Resource Plan and Thread Budget

Date: 2026-05-08

## Scope
- Added a single-run runtime resource resolver for Phase 5 and controller Vivado startup.
- Added config-governed Vivado thread budgeting with optimizer-side `auto` resolution.
- Logged requested, effective, and Vivado-accepted thread values into Phase 5 benchmark evidence.
- Kept the design explicitly single-run only: no multi-job scheduling, candidate parallelism, process affinity, RapidWright worker pools, or per-action thread tuning.

## Files
- `configs/default.yaml`
- `src/fpl26_agent/config.py`
- `src/fpl26_agent/resources.py`
- `src/fpl26_agent/controller.py`
- `src/fpl26_agent/sessions/vivado_session.py`
- `tools/phase5/run_recipe_portfolio_benchmark.py`
- `tests/unit/fixtures/valid_config.yaml`
- `tests/unit/fixtures/invalid_config_bad_resources.yaml`
- `tests/unit/fixtures/invalid_config_bad_vivado_threads.yaml`
- `tests/unit/test_config.py`
- `tests/unit/test_resources.py`
- `tests/unit/test_vivado_session.py`
- `tests/unit/test_phase5_benchmark_tool.py`
- `docs/api_refs/vivado/session_and_checkpointing.md`
- `docs/codex/dependency_map.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/module_ownership.md`
- `docs/codex/repo_map.md`
- `docs/codex/test_inventory.md`

## Behavior
- New config keys:
  - `resources.logical_cores: auto | positive integer`
  - `resources.reserve_cores: nonnegative integer`
  - `vivado.max_threads: auto | positive integer`
- `auto` is resolved by Python at optimizer startup, not delegated to Vivado.
- `ResourcePlan` computes:
  - visible logical cores from `os.cpu_count()` or explicit config,
  - usable logical cores after reserve,
  - effective Vivado max threads.
- The resolver rejects `reserve_cores >= logical_cores` and explicit Vivado thread budgets above usable cores.
- `VivadoSession.start()` now sets `general.maxThreads` once per persistent session, immediately queries `get_param general.maxThreads`, parses `FPL26_VIVADO_THREADS`, and stores the accepted value as `session.thread_budget`.
- Phase 5 benchmark records now include `resources` with `vivado_max_threads_requested`, `vivado_max_threads_effective`, and `vivado_max_threads_actual`.

## Verification
- `python -m unittest tests.unit.test_config tests.unit.test_resources tests.unit.test_vivado_session tests.unit.test_phase5_benchmark_tool` -> passed, 58 tests.
- `python -m py_compile src\fpl26_agent\config.py src\fpl26_agent\resources.py src\fpl26_agent\sessions\vivado_session.py src\fpl26_agent\controller.py tools\phase5\run_recipe_portfolio_benchmark.py` -> passed.
- `python -m unittest discover tests/unit` -> failed with 3 pre-existing timeout expectation mismatches caused by dirty `configs/action_presets.yaml` values changing Phase 5 runtime estimates to `1800`; this resource-thread change does not edit that file.
- `python -m unittest tests.integration.test_controller_phase5_physopt tests.integration.test_controller_baseline` -> failed with 1 matching pre-existing timeout expectation mismatch from dirty `configs/action_presets.yaml`.

## Real Benchmark
- Initial sandboxed command:
  - `python tools\phase5\run_recipe_portfolio_benchmark.py --filter amd_mini-isp_2025.1 --scenarios physopt.explore --max-dcps 1`
  - Failed in `8.320s` during Vivado startup before the thread-budget Tcl ran.
  - Vivado error: `Failed to install all user apps` followed by `load_features` failure.
- Outside-sandbox rerun of the same command succeeded:
  - Run ID: `20260508T130706Z`
  - Records: `tools/phase5/outputs/phase5_recipe_benchmark_20260508T130706Z.json`
  - Timeline: `tools/phase5/outputs/20260508T130706Z/amd_mini-isp_2025.1/physopt.explore/logs/timeline.md`
  - Status: `succeeded`
  - Total elapsed: `102.081s`
  - Candidates: `1`
  - Promoted: `1`
  - Stop reason: `iteration_bound`
  - Vivado opens: `1`
  - RapidWright reloads: `2`
  - Resource evidence: visible logical cores `6`, reserve cores `0`, effective Vivado threads `6`, Vivado actual threads `6`.

## Notes
- `configs/action_presets.yaml` was already dirty before this work and remains user-owned.
- The Vivado thread setting is session-level. This matches the persistent-session architecture and avoids per-`phys_opt_design` command drift.
- RapidWright thread tuning remains intentionally absent because the current Java worker is a serial request handler and no parallel read-only compute pool exists yet.
- The benchmark output confirms the new resource fields are written in the final scenario record. The startup timeline currently records tool startup success but not the thread budget in the compact markdown details unless the JSON detail view is inspected.
