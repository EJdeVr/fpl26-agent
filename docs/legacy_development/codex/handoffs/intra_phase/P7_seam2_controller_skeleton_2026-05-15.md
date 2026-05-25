# P7 seam 2 handoff: controller skeleton

## Scope Completed
- Added `run_phase7_control_loop(...)` as a thin explicit-phase delegate to `run_control_loop(..., current_phase=7)`.
- Extended controller action support so P7 detour movement actions are phase-recognized starting at phase 7, while named future P10 action families remain unsupported.
- Added controller-level placeholder movement failure reasons:
  - `detour_move_planning_not_available`
  - `detour_move_execution_not_available`
- Added `PlannedControlAction.movement_plan` for the future planner handoff without requiring it to be populated.
- Added a P7 movement selection branch that normalizes detour action params, builds a stable planning-unavailable scope digest, and records a structured rejected candidate before scratch creation or lifecycle dirty marking when forced implemented movement entries are supplied.
- Kept default P7 movement catalog entries `ImplementationStatus.NOT_IMPLEMENTED`; ordinary policy admission still blocks them until a later recipe seam enables real execution.
- Refreshed the P6 controller integration fixture's hand-written replication params to include the current config-governed scoring fields, preserving adjacent P6 controller verification against the current plan contract.

## Files Changed
- `src/fpl26_agent/controller.py`
- `tests/unit/test_controller_phase7.py`
- `tests/integration/test_controller_phase7_detour_move.py`
- `tests/integration/test_controller_phase6_replication.py`
- `docs/codex/repo_map.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/test_inventory.md`

## Verification
- `python -m py_compile src\fpl26_agent\controller.py`
- `python -m pytest tests\unit\test_controller_phase7.py tests\integration\test_controller_phase7_detour_move.py -q`
  - Result: `3 passed, 8 subtests passed`
- `python -m pytest tests\integration\test_controller_phase5_physopt.py tests\integration\test_controller_phase6_replication.py tests\unit\test_policy_actions.py tests\unit\test_controller_phase7.py tests\integration\test_controller_phase7_detour_move.py -q`
  - Result: `44 passed, 39 subtests passed`
- `python -m pytest tests\unit -q`
  - Result: `516 passed, 129 subtests passed`
- `python -m pytest tests\integration -q`
  - Result: `56 passed, 10 skipped, 19 subtests passed`

## Explicit Non-Goals
- No Java/RapidWright movement plan or apply endpoint.
- No P7 movement recipe execution.
- No movement proof writing from the controller yet.
- No promotion-gate certificate path for movement; P7 remains exact logical hash.
- No benchmark run for this seam.

## Next Smallest Task
- P7 seam 3: add the worker planning API shell for detour movement so the controller can call a real non-mutating plan endpoint instead of the structured planning-unavailable placeholder.
