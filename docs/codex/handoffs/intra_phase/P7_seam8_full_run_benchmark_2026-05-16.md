# P7 Seam 8 Full-Run Benchmark Harness

## What Landed
- Converted `tools/phase7/run_recipe_portfolio_benchmark.py` from the copied Phase 6 replication benchmark into a Phase 7 movement benchmark.
- The script now imports and calls `run_phase7_control_loop(...)`.
- Supported scenarios are `move.detour_guided`, `move.detour_guided_fence_aware`, and movement-only `policy`; clustered-replication algorithm flags were removed.
- Added movement worker tracing:
  - `detour_move_plan_calls`
  - `detour_move_apply_calls`
  - `rw_detour_move_plan_0001.json`
  - `rw_detour_move_apply_0001.json`
- Benchmark records and summaries now use Phase 7 movement wording and report plan/apply counts, movement digests, moved/impacted/repair counts, target site/BEL, placement buckets, planner/apply rejection reasons, movement proof digests, and exact-hash outcomes when available.
- Safety classification now expects P7 movement actions, `EXACT_LOGICAL_HASH`, audit-only `detour_physical_move_v1` movement proofs, immutable input DCPs, lifecycle-owned `official_output.dcp`, and no surviving non-lifecycle scratch DCPs.

## Commands Run
- `python -m py_compile tools/phase7/run_recipe_portfolio_benchmark.py`
  - Passed.
- `python tools/phase7/run_recipe_portfolio_benchmark.py --help`
  - Passed. Help shows only P7 movement scenarios and no replication algorithm flags.
- `python tools/phase7/run_recipe_portfolio_benchmark.py --scenarios move.detour_guided --filter ispd16_example2_2025.1 --max-dcps 1 --compile-worker auto`
  - Failed before checkpoint load due local Vivado startup failure.
  - Records: `tools/phase7/outputs/phase7_recipe_benchmark_20260516T123405532249Z.json`
  - Timeline: `tools/phase7/outputs/20260516T123405532249Z/ispd16_example2_2025.1/move.detour_guided/logs/timeline.md`
- `python tools/phase7/run_recipe_portfolio_benchmark.py --scenarios move.detour_guided_fence_aware --filter ispd16_example2_2025.1 --max-dcps 1 --compile-worker auto`
  - Failed before checkpoint load due local Vivado startup failure.
  - Records: `tools/phase7/outputs/phase7_recipe_benchmark_20260516T123438572504Z.json`
  - Timeline: `tools/phase7/outputs/20260516T123438572504Z/ispd16_example2_2025.1/move.detour_guided_fence_aware/logs/timeline.md`
- `python -m pytest tests/integration/test_controller_phase7_detour_move.py -q`
  - `4 passed, 2 subtests passed`
- `python -m pytest tests/unit/test_controller_phase7.py tests/unit/test_policy_actions.py tests/unit/test_detour_local_move.py -q`
  - `30 passed, 46 subtests passed`
- `python -m pytest tests/unit/test_rw_worker_client.py -k detour_move -q`
  - `12 passed, 30 deselected, 4 subtests passed`
- `python -m pytest tests/unit/test_worker_feature_source.py -k detour_move -q`
  - `10 passed, 111 deselected, 13 subtests passed`
- `python -m pytest tests/integration/test_rw_worker_lifecycle.py -q`
  - `5 passed, 4 subtests passed`
- `python -m pytest tests/unit/test_history_artifacts.py -q`
  - `9 passed`

## Smoke Blocker
Both forced smoke runs reached the Phase 7 benchmark harness, loaded config, built the scenario catalog, and entered `controller.phase7.start`, but Vivado exited during startup before any checkpoint load:

`ERROR: [Common 17-356] Failed to install all user apps.`

`ERROR: [Common 17-39] 'load_features' failed due to earlier errors.`

Because the failure happened before Vivado checkpoint open, there were no RapidWright reloads, no `detour_move_plan` calls, no `detour_move_apply` calls, no candidate DCPs, and no movement proof artifacts. This is environment/tool availability evidence only, not P7 movement correctness evidence.

## Next Seam Notes
- Seam 9 should rerun the same forced commands once Vivado startup is healthy.
- First successful movement benchmark should inspect `timeline.md`, `timeline.json`, `rw_detour_move_plan_*.json`, `rw_detour_move_apply_*.json`, candidate JSON, movement proof JSON, equivalence JSON, and preserved candidate DCPs.
- Do not treat movement proof as a promotion substitute; exact logical hash plus Vivado signoff remains required.
