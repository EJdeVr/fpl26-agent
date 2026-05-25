# P7 seam 4 handoff: minimal conservative planner

## Scope Completed
- Replaced the seam-3 shell-only `detour_move_plan` response with a read-only minimal conservative planner in `DetourMoveService`.
- The planner parses Vivado contest critical paths, extracts RapidWright detour evidence, filters to already placed supported LUT/FF cells in slice sites, rejects locked/fixed cells via reflective guards when available, and keeps hard/dedicated resources unsupported.
- Target search remains empty-site only through existing `PlacementSearch` helpers. The planner records placement bucket evidence, same-clock-region checks, minimal fence-window evidence for `move.detour_guided_fence_aware`, impacted-net and repair-net caps, score components, rejection counts/summaries, `detour-move-scope-sha256`, and `detour-move-plan-sha256`.
- Structured no-candidate rejection now carries `planner_contract`, rejection diagnostics, and placement bucket summary.
- P7 mutation remains impossible in this seam: no apply endpoint, no candidate DCP write, no unplace/place calls, no unroute, no controller execution change, and no movement proof writing.

## Files Changed
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/DetourMoveService.java`
- `tests/unit/test_worker_feature_source.py`
- `docs/codex/repo_map.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/module_ownership.md`
- `docs/codex/test_inventory.md`

## Verification
- `python -m pytest tests\unit\test_worker_feature_source.py::WorkerFeatureSourceTests::test_detour_move_plan_endpoint_is_read_only_minimal_planner tests\unit\test_worker_feature_source.py::WorkerFeatureSourceTests::test_detour_move_minimal_planner_filters_scores_and_fences -q`
  - Result: `2 passed`
- `python -m pytest tests\integration\test_rw_worker_lifecycle.py::RwWorkerLifecycleIntegrationTests::test_detour_move_plan_endpoint_rejects_missing_identity_and_bad_params -q`
  - Result: `1 passed`
- `python -m pytest tests\unit\test_rw_worker_client.py -q`
  - Result: `33 passed, 16 subtests passed`
- `python -m pytest tests\unit\test_worker_feature_source.py -q`
  - Result: `113 passed, 6 subtests passed`
- `python -m pytest tests\integration\test_rw_worker_lifecycle.py -q`
  - Result: `5 passed`
- `python -m pytest tests\unit\test_detour_local_move.py tests\unit\test_controller_phase7.py tests\integration\test_controller_phase7_detour_move.py tests\unit\test_rw_worker_client.py tests\unit\test_worker_feature_source.py tests\integration\test_rw_worker_lifecycle.py -q`
  - Result: `162 passed, 33 subtests passed`

## Post-Review Hardening - 2026-05-16
- `detour_move_plan` now rejects worker requests whose P7 detour params exceed recipe hard caps instead of silently accepting direct over-cap callers.
- `feature_snapshot` is now a schema-backed planner contract. Python rejects `None`, `{}`, and partial malformed payloads before `_request`; Java direct callers must provide the expected FeatureSnapshot fields and scoring fields or receive `detour_move_feature_snapshot_invalid`. If the snapshot carries checkpoint SHA or nested checkpoint identity, Python and Java reject stale snapshots before planning; when the current top-level `FeatureSnapshot` omits identity, Java records `snapshot_identity_status=not_declared` and still uses detour/fragility/headroom fields as scoring evidence after contract validation.
- The planner no longer associates every contest-path cell with every detoured branch net. A candidate cell is considered only when the selected branch net is incident to that cell, with `detour_move_branch_net_not_incident_to_cell` diagnostics when it is not.
- The planner now rejects missing, static, clock, fixed-route, and control-like impacted nets before target search and `MoveCandidate` creation. Apply keeps the same safety helper as a stale/tampered-plan guard.
- Added focused coverage in `tests/unit/test_rw_worker_client.py`, `tests/unit/test_worker_feature_source.py`, and `tests/integration/test_rw_worker_lifecycle.py`.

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
- Java raw `detour_move_plan` now rejects schema-significant malformed FeatureSnapshot payloads: fractional integer counts, malformed nested `contest`, and invalid `block_endpoint_mix` keys/ranges all return `detour_move_feature_snapshot_invalid`.
- Accepted P7 movement plans now require `feature_snapshot_evidence`; Python plan validation and Java apply-plan parsing both reject plans that omit it or carry non-finite detour-pressure evidence.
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
- No `detour_move_apply` worker endpoint.
- No RapidWright placement mutation, unroute, route repair, or candidate DCP writing.
- No controller preplanning or recipe execution.
- No movement proof artifact from a mutated attempt.
- No benchmark run before the benchmark seam.

## Next Smallest Task
- P7 seam 5: implement the bounded RapidWright apply primitive that revalidates a precomputed movement plan, explicitly unroutes only declared impacted nets, moves existing cells, writes one candidate DCP, and returns changed-object/repair-scope/proof-shaped evidence.
