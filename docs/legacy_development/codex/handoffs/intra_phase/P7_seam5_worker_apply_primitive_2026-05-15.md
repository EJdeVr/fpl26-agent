# P7 seam 5 handoff: worker apply primitive

## Scope Completed
- Added the explicit `detour_move_apply` worker boundary in Python and Java.
- `RWWorkerClient.detour_move_apply(...)` now validates source checkpoint identity, normalized movement params, embedded movement-plan digest, plan/request source/action/params agreement, and successful apply responses.
- Apply response validation checks candidate checkpoint identity, movement plan/proof digests, empty logical changed-object arrays, repair-scope subset, proof logical immutability, and exact logical hash plus Vivado signoff authority.
- `RwWorkerServer` and `EditService` route `detour_move_apply` to `DetourMoveService.apply(...)`.
- `DetourMoveService.apply(...)` revalidates source identity, plan digest, scope digest, action/cap contract, original placement, target empty-site legality, same-clock-region constraints, current incident-net coverage, impacted-net safety, and repair-scope subset before mutation.
- Mutation is bounded to one existing-cell move: unroute only declared impacted nets, move the cell through RapidWright placement APIs, write the requested candidate DCP, return changed physical objects, repair scope, candidate checkpoint identity, and schema-shaped movement proof.
- If mutation has started and apply fails, the worker reloads the original source checkpoint and reports recovery failure separately if the reload identity does not match.

## Files Changed
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/DetourMoveService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/EditService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/RwWorkerServer.java`
- `src/fpl26_agent/sessions/rw_worker_client.py`
- `tests/unit/test_rw_worker_client.py`
- `tests/unit/test_worker_feature_source.py`
- `docs/codex/repo_map.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/test_inventory.md`

## Verification
- `python -m py_compile src/fpl26_agent/sessions/rw_worker_client.py src/fpl26_agent/recipes/detour_local_move.py`
  - Result: passed
- `python -m pytest tests/unit/test_rw_worker_client.py -k detour_move -q`
  - Result: `6 passed, 30 deselected`
- `python -m pytest tests/unit/test_worker_feature_source.py -k detour_move -q`
  - Result: `3 passed, 111 deselected`
- `python -m pytest tests/unit/test_detour_local_move.py -q`
  - Result: `8 passed, 3 subtests passed`
- `python -m pytest tests/unit/test_history_artifacts.py -q`
  - Result: `9 passed`
- `python -m pytest tests/unit/test_rw_worker_client.py -q`
  - Result: `36 passed, 16 subtests passed`
- `python -m pytest tests/unit/test_worker_feature_source.py -q`
  - Result: `114 passed, 6 subtests passed`
- `python -m pytest tests/integration/test_rw_worker_lifecycle.py -q`
  - Result: `5 passed`

## Post-Review Hardening - 2026-05-16
- Python and Java now reject P7 detour plan/apply params above hard caps at worker boundaries; bad direct callers are visible instead of silently clamped.
- Apply now requires the branch net and declared impacted nets to match the current moved-cell incident net set exactly before any unroute/write, closing the unrelated-branch-net association bug.
- Apply rejects control-like reset/enable/valid/ready-style impacted nets with `detour_move_impacted_net_control_like` before they can enter P7 repair scope.
- Apply target legality now replays `PlacementSearch.belLocalPlacementQualityEvidence(...)` and fails closed on missing BEL type, occupied/conflicting BEL, site-wire conflict, FF control-set conflict, or existing placed-cell conflict. Empty BEL alone is no longer sufficient.
- Python response validation and Java `MovementApplyPlan.fromPayload(...)` now reject non-empty `repair_scope.pin_names` for `targeted_nets_delay` before any source mutation; successful movement proof/repair-scope payloads continue to emit `pin_names: []`.
- The planner also rejects unsafe/control-like impacted nets before target search, so apply-impossible repair scopes are no longer emitted as successful plans.
- These checks remain pre-mutation guards only; exact logical hash and Vivado route/hold/pulse/timing signoff remain the promotion authorities.

## Review Follow-up Verification - 2026-05-16
- `python -m py_compile src/fpl26_agent/sessions/rw_worker_client.py src/fpl26_agent/recipes/detour_local_move.py`
  - Result: passed
- `python -m pytest tests/unit/test_rw_worker_client.py -k detour_move -q`
  - Result: `11 passed, 30 deselected, 2 subtests passed`
- `python -m pytest tests/unit/test_worker_feature_source.py -k detour_move -q`
  - Result: `8 passed, 111 deselected, 13 subtests passed`
- `python -m pytest tests/integration/test_rw_worker_lifecycle.py -q`
  - Result: `5 passed`
- `python -m pytest tests/unit/test_rw_worker_client.py -q`
  - Result: `41 passed, 18 subtests passed`
- `python -m pytest tests/unit/test_worker_feature_source.py -q`
  - Result: `119 passed, 19 subtests passed`
- `python -m pytest tests/unit/test_detour_local_move.py -q`
  - Result: `8 passed, 3 subtests passed`
- No opt-in real Vivado/RapidWright benchmark smoke was run or claimed in this review pass.

## QA Follow-up Verification - 2026-05-16
- `RWWorkerClient.detour_move_apply(...)` and Java `DetourMoveService.apply(...)` now reject apply candidate paths that equal the source checkpoint path or end in `official_output.dcp`; Java returns `detour_move_candidate_path_unsafe` before any loaded-DCP dependency or `store.writeCurrent(...)`.
- Apply-plan validation now requires `feature_snapshot_evidence`, keeping accepted preplanned movement payloads tied to the schema-backed FeatureSnapshot contract.
- `python -m py_compile src/fpl26_agent/sessions/rw_worker_client.py src/fpl26_agent/recipes/detour_local_move.py`
  - Result: passed
- `python -m pytest tests/unit/test_rw_worker_client.py -k detour_move -q`
  - Result: `12 passed, 30 deselected, 4 subtests passed`
- `python -m pytest tests/unit/test_worker_feature_source.py -k detour_move -q`
  - Result: `10 passed, 111 deselected, 13 subtests passed`
- `python -m pytest tests/unit/test_detour_local_move.py -q`
  - Result: `8 passed, 3 subtests passed`
- `python -m pytest tests/integration/test_rw_worker_lifecycle.py -q`
  - Result: `5 passed, 3 subtests passed`
- `python -m pytest tests/unit/test_history_artifacts.py -q`
  - Result: `9 passed`
- No opt-in real Vivado/RapidWright benchmark smoke was run or claimed in this QA follow-up.

## Explicit Non-Goals
- No controller execution or recipe orchestration changes.
- No Vivado route repair, no promotion-gate changes, and no movement proof promotion shortcut.
- No benchmark run before the benchmark seam.

## Next Smallest Task
- P7 seam 6: connect the recipe/controller execution path to preplanning/apply, run targeted Vivado repair/signoff, and write movement proof artifacts through `CandidateStore`.
