# P7 seam 3 handoff: worker plan API shell

## Scope Completed
- Added `RWWorkerClient.detour_move_plan(...)` for the P7 read-only movement planning boundary.
- Added Python request validation for required source checkpoint identity and P7 movement action params without importing recipe modules into `rw_worker_client.py`.
- Added Python response validation for structured planning errors and successful `movement_plan` payloads, including P7 digest prefixes, plan kind, normalized params, selected planner caps, timing evidence, moved cells, target placements, impacted nets, repair scope subset checks, caps checks, and recomputed `detour-move-plan-sha256`.
- Added Java `detour_move_plan` dispatch in `RwWorkerServer` and `EditService`.
- Added `java/rw_worker/src/main/java/com/fpl26/rw/edit/DetourMoveService.java` as a read-only service shell. It validates action id, source checkpoint identity, action params, contest critical paths, and feature snapshot presence, requires the loaded checkpoint identity through `DcpStore.requireCurrentForIdentity(...)`, and returns `detour_move_planning_no_supported_candidate` with a `planner_contract`.
- Kept P7 mutation impossible in this seam: no apply endpoint, no candidate DCP write, no unplace/place calls, and no controller execution change.

## Files Changed
- `src/fpl26_agent/sessions/rw_worker_client.py`
- `java/rw_worker/src/main/java/com/fpl26/rw/RwWorkerServer.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/EditService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/DetourMoveService.java`
- `tests/unit/test_rw_worker_client.py`
- `tests/unit/test_worker_feature_source.py`
- `tests/integration/test_rw_worker_lifecycle.py`
- `docs/codex/repo_map.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/module_ownership.md`
- `docs/codex/test_inventory.md`

## Verification
- `python -m py_compile src\fpl26_agent\sessions\rw_worker_client.py`
- `python -m pytest tests\unit\test_rw_worker_client.py tests\unit\test_worker_feature_source.py -q`
  - Result: `145 passed, 22 subtests passed`
- `python -m pytest tests\integration\test_rw_worker_lifecycle.py -q`
  - Result: `5 passed`
- `python -m pytest tests\unit\test_detour_local_move.py tests\unit\test_controller_phase7.py tests\integration\test_controller_phase7_detour_move.py tests\unit\test_rw_worker_client.py tests\unit\test_worker_feature_source.py tests\integration\test_rw_worker_lifecycle.py -q`
  - Result: `160 passed, 30 subtests passed`
- `python -m pytest tests\unit -q`
  - Result: `520 passed, 135 subtests passed`
- `python -m pytest tests\integration -q`
  - Result: `57 passed, 10 skipped, 19 subtests passed`

## Explicit Non-Goals
- No real movement candidate search.
- No `detour_move_apply` worker endpoint.
- No controller preplanning through the worker yet.
- No movement recipe execution or movement proof writing from a mutated attempt.
- No benchmark run before the benchmark seam.

## Next Smallest Task
- P7 seam 4: implement the minimal conservative planner behind `detour_move_plan`, initially returning either a deterministic safe `movement_plan` or a richer structured rejection without mutating the loaded design.
