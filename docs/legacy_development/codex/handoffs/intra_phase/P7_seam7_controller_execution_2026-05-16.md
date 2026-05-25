# P7 seam 7 handoff: controller movement execution

## Scope Completed
- Enabled `move.detour_guided` and `move.detour_guided_fence_aware` as Phase 7 `IMPLEMENTED` exact-logical-hash catalog actions.
- Added P7 movement preplanning in `run_control_loop(...)`: the controller now calls `detour_move_plan(...)` with lifecycle source checkpoint identity, current contest critical paths, current `FeatureSnapshot`, normalized action params, and same-run suppressed movement scope digests before scratch creation or lifecycle dirty marking.
- Stored accepted P7 plans on `PlannedControlAction.movement_plan` and executed them through `DetourLocalMoveRecipe.execute_planned(..., cleanup_on_failure=False)` so controller lifecycle restore/promotion owns dirty engines.
- Added P7 movement no-repeat and failed-scope suppression using `(action_id, normalized_params, detour-move-scope-sha256:<...>)`.
- Tracked movement proof artifact paths separately from P5 recipe provenance and P6 replication certificates.
- Kept movement proof audit-only: P7 promotion requests use `EquivalenceMode.EXACT_LOGICAL_HASH` and `certificate_path=None`.
- Updated repo-memory docs to describe the implemented controller contract and tests.

## Files Changed
- `src/fpl26_agent/controller.py`
- `src/fpl26_agent/policy/action_catalog.py`
- `src/fpl26_agent/policy/rules.py`
- `tests/integration/test_controller_phase7_detour_move.py`
- `tests/unit/test_policy_actions.py`
- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/module_ownership.md`
- `docs/codex/repo_map.md`
- `docs/codex/test_inventory.md`
- `docs/codex/handoffs/intra_phase/P7_seam7_controller_execution_2026-05-16.md`

## Verification
- `python -m py_compile src/fpl26_agent/controller.py src/fpl26_agent/policy/action_catalog.py src/fpl26_agent/policy/rules.py`
  - Result: passed
- `python -m pytest tests/unit/test_policy_actions.py -q`
  - Result: `17 passed, 37 subtests passed`
- `python -m pytest tests/unit/test_controller_phase7.py -q`
  - Result: `2 passed, 6 subtests passed`
- `python -m py_compile src/fpl26_agent/controller.py tests/integration/test_controller_phase7_detour_move.py`
  - Result: passed
- `python -m pytest tests/integration/test_controller_phase7_detour_move.py -q`
  - Result: `4 passed, 2 subtests passed`
- `python -m pytest tests/unit/test_controller_phase7.py tests/unit/test_policy_actions.py -q`
  - Result: `19 passed, 43 subtests passed`
- `python -m pytest tests/integration/test_controller_phase6_replication.py -q`
  - Result: `12 passed, 2 subtests passed`
- `python -m pytest tests/unit/test_detour_local_move.py tests/unit/test_rw_worker_client.py -k detour_move tests/unit/test_worker_feature_source.py -k detour_move -q`
  - Result: `22 passed, 152 deselected, 17 subtests passed`
- `python -m py_compile src/fpl26_agent/controller.py src/fpl26_agent/policy/action_catalog.py src/fpl26_agent/policy/rules.py src/fpl26_agent/recipes/detour_local_move.py src/fpl26_agent/sessions/rw_worker_client.py tests/integration/test_controller_phase7_detour_move.py`
  - Result: passed
- `python -m pytest tests/unit/test_controller_phase7.py tests/unit/test_policy_actions.py tests/unit/test_detour_local_move.py tests/unit/test_rw_worker_client.py -k detour_move tests/unit/test_worker_feature_source.py -k detour_move tests/unit/test_history_artifacts.py -q`
  - Result: `22 passed, 180 deselected, 17 subtests passed`
- `python -m pytest tests/integration/test_controller_phase7_detour_move.py tests/integration/test_controller_phase6_replication.py tests/integration/test_controller_phase5_physopt.py -q`
  - Result: `28 passed, 4 subtests passed`
- `python -m pytest tests/unit/test_controller_phase7.py tests/unit/test_policy_actions.py tests/unit/test_detour_local_move.py tests/unit/test_history_artifacts.py -q`
  - Result: `39 passed, 46 subtests passed`
- `python -m pytest tests/unit/test_rw_worker_client.py -k detour_move -q`
  - Result: `12 passed, 30 deselected, 4 subtests passed`
- `python -m pytest tests/unit/test_worker_feature_source.py -k detour_move -q`
  - Result: `10 passed, 111 deselected, 13 subtests passed`
- `python -m pytest tests/integration/test_rw_worker_lifecycle.py -q`
  - Result: `5 passed, 4 subtests passed`

## Explicit Non-Goals
- No P7 benchmark changes; seam 8 owns `tools/phase7/run_recipe_portfolio_benchmark.py`.
- No policy-mode tuning beyond the existing detour feature gate.
- No movement proof recipe-certificate path.
- No occupied-site/free-BEL movement enablement.
- No broad Vivado place/route, LLM behavior, clockopt behavior, or promotion-gate rewrite.

## Next Smallest Task
- P7 seam 8: adapt the Phase 7 benchmark into a full-run controller benchmark for forced `move.detour_guided`, forced `move.detour_guided_fence_aware`, and later policy-mode classification, including plan/apply/proof/equivalence artifact summaries.
