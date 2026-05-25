# P7 seam 6 handoff: minimal Python movement recipe

## Scope Completed
- Added `DetourLocalMoveRecipe.execute_direct(...)` and `execute_planned(...)` in `src/fpl26_agent/recipes/detour_local_move.py`.
- The direct path normalizes P7 movement params, validates source checkpoint identity, calls read-only `detour_move_plan(...)` when no preplanned movement plan is supplied, and returns structured planner rejections before mutation.
- The planned path calls `detour_move_apply(...)` with the lifecycle-provided scratch candidate path, opens the candidate DCP in Vivado, runs `targeted_nets_delay` on declared repair nets only with empty pin scope, saves the candidate, finalizes the worker movement proof with post-repair candidate identity and physical-repair stage status, and writes the proof through `CandidateStore.write_movement_proof(...)` or an equivalent writer.
- `DetourLocalMoveExecutionResult` is exact-logical-hash only. Movement proof remains audit evidence and is not used as a recipe certificate.
- Direct-harness cleanup reloads RapidWright and, after Vivado has opened a candidate, Vivado from the source checkpoint for post-apply failures.

## Files Changed
- `src/fpl26_agent/recipes/detour_local_move.py`
- `tests/unit/test_detour_local_move.py`
- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/module_ownership.md`
- `docs/codex/repo_map.md`
- `docs/codex/test_inventory.md`
- `docs/codex/handoffs/intra_phase/P7_seam6_minimal_python_recipe_2026-05-16.md`

## Verification
- `python -m py_compile src/fpl26_agent/recipes/detour_local_move.py tests/unit/test_detour_local_move.py`
  - Result: passed
- `python -m pytest tests/unit/test_detour_local_move.py -q`
  - Result: `11 passed, 3 subtests passed`
- `python -m py_compile src/fpl26_agent/recipes/detour_local_move.py src/fpl26_agent/sessions/rw_worker_client.py`
  - Result: passed
- `python -m pytest tests/unit/test_detour_local_move.py tests/unit/test_rw_worker_client.py -k detour_move tests/unit/test_worker_feature_source.py -k detour_move tests/unit/test_history_artifacts.py -q`
  - Result: `22 passed, 161 deselected, 17 subtests passed`
- `python -m pytest tests/integration/test_controller_phase7_detour_move.py tests/integration/test_rw_worker_lifecycle.py -q`
  - Result: `6 passed, 6 subtests passed`
- `python -m pytest tests/unit/test_detour_local_move.py tests/unit/test_rw_worker_client.py tests/unit/test_worker_feature_source.py tests/unit/test_history_artifacts.py tests/unit/test_policy_actions.py -q`
  - Result: `200 passed, 77 subtests passed`

## Explicit Non-Goals
- No controller execution integration yet.
- No default catalog status change for P7 movement actions.
- No failed movement-scope suppression or P7 no-repeat key implementation.
- No benchmark changes or runs.
- No movement proof promotion shortcut; exact logical hash and Vivado signoff remain the authorities.

## Next Smallest Task
- P7 seam 7: wire the controller to preplan P7 movement actions, execute `DetourLocalMoveRecipe`, preserve exact-hash cache/lifecycle invariants, add failed movement-scope suppression/no-repeat keys, and enable forced full P7 controller attempts once tests pass.
