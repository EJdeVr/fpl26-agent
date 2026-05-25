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
- Follow-up classifier fix: movement proof artifacts are required for applied/mutated movement attempts, not for pre-mutation planner rejections that never call `detour_move_apply`.

## Commands Run
- `python -m py_compile tools/phase7/run_recipe_portfolio_benchmark.py`
  - Passed.
- `python tools/phase7/run_recipe_portfolio_benchmark.py --help`
  - Passed. Help shows only P7 movement scenarios and no replication algorithm flags.
- `python tools/phase7/run_recipe_portfolio_benchmark.py --scenarios move.detour_guided --filter ispd16_example2_2025.1 --max-dcps 1 --compile-worker auto`
  - First outside-sandbox rerun reached Vivado/RapidWright and exposed a benchmark classifier bug: pre-mutation planner rejection was incorrectly classified as `missing_movement_proof_for_candidate`.
  - After classifier fix, passed.
  - Result: `succeeded`, 1 candidate record, 1 `detour_move_plan` call, 0 `detour_move_apply` calls, 0 promoted.
  - Planner artifact: `tools/phase7/outputs/20260516T124729665955Z/ispd16_example2_2025.1/move.detour_guided/logs/rw_detour_move_plan_0001.json`
  - Records: `tools/phase7/outputs/phase7_recipe_benchmark_20260516T124729665955Z.json`
  - Timeline: `tools/phase7/outputs/20260516T124729665955Z/ispd16_example2_2025.1/move.detour_guided/logs/timeline.md`
- `python tools/phase7/run_recipe_portfolio_benchmark.py --scenarios move.detour_guided_fence_aware --filter ispd16_example2_2025.1 --max-dcps 1 --compile-worker auto`
  - Passed outside the sandbox.
  - Result: `succeeded`, 1 candidate record, 1 `detour_move_plan` call, 0 `detour_move_apply` calls, 0 promoted.
  - Planner artifact: `tools/phase7/outputs/20260516T125112198041Z/ispd16_example2_2025.1/move.detour_guided_fence_aware/logs/rw_detour_move_plan_0001.json`
  - Records: `tools/phase7/outputs/phase7_recipe_benchmark_20260516T125112198041Z.json`
  - Timeline: `tools/phase7/outputs/20260516T125112198041Z/ispd16_example2_2025.1/move.detour_guided_fence_aware/logs/timeline.md`
- `python tools/phase7/run_recipe_portfolio_benchmark.py --scenarios policy --filter ispd16_example2_2025.1 --max-dcps 1 --compile-worker auto`
  - Passed outside the sandbox.
  - Result: `succeeded`, 0 candidates, 0 plan calls, 0 apply calls, stop reason `no_executable_action`.
  - Records: `tools/phase7/outputs/phase7_recipe_benchmark_20260516T125513814477Z.json`
  - Timeline: `tools/phase7/outputs/20260516T125513814477Z/ispd16_example2_2025.1/policy/logs/timeline.md`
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

## Smoke Evidence
The outside-sandbox smokes reached the full controller loop. Forced guided and fence-aware both opened Vivado, reloaded RapidWright, queried contest timing/features, called `detour_move_plan`, wrote `rw_detour_move_plan_0001.json`, and safely rejected before mutation with `detour_move_planning_no_supported_candidate`.

The planner artifacts report read-only `detour_local_move_v1` contracts with `no_candidate_dcp_written=true`. On this DCP, all considered movement opportunities were rejected by `detour_ratio_below_minimum` (`48` for guided, `80` for fence-aware). There were no apply calls, candidate DCP writes, route repairs, exact-hash exports, promotions, or movement proof writes. That is expected for a pre-mutation planner rejection and is not a proof/signoff result for a successful movement.

## Next Seam Notes
- Seam 9 should use these outputs to tune planner quality; `ispd16_example2_2025.1` currently rejects because its planner detour evidence is below the conservative minimum.
- First benchmark with a passing movement plan should inspect `timeline.md`, `timeline.json`, `rw_detour_move_plan_*.json`, `rw_detour_move_apply_*.json`, candidate JSON, movement proof JSON, equivalence JSON, and preserved candidate DCPs.
- Do not treat movement proof as a promotion substitute; exact logical hash plus Vivado signoff remains required.
