# P6 seam 6 controller integration

Date: 2026-05-09

## Scope completed
- Replaced the active P5-specific recipe loop with a general `controller.run_control_loop(...)` that runs implemented lifecycle-backed recipe actions for the requested phase.
- Kept `run_phase5_control_loop(...)` and `run_phase6_control_loop(...)` as thin compatibility delegates at the bottom of `controller.py`; new code should call the general loop.
- Marked `replicate.clustered.small` and `replicate.clustered.medium` implemented at phase 6 with `RECIPE_CERTIFICATE` equivalence, while leaving later P7/P10 actions blocked.
- Wired clustered replication into the controller without phase-specific wrapper logic: preplan through `RWWorkerClient.plan_clustered_replication(...)`, compute same-run no-repeat from `(action_id, normalized_params, scope_digest)`, apply the exact plan through `ClusteredReplicationRecipe.execute_planned(...)`, write the replication certificate through `CandidateStore`, and pass that certificate to `run_promotion_gate(...)`.
- Preserved the P5.5 lifecycle contract for P6: replication uses the hybrid dirty/stale lifecycle path, records the repaired Vivado-current candidate, restores both engines after rejection or failed mutation, and promotes only through lifecycle/manager primitives.
- For P6 certificate validation, the promotion gate receives the lifecycle source checkpoint path as the current-best checkpoint because the certificate proves the worker-mutated `working_best_*.dcp` source identity; durable official output is still updated only by lifecycle promotion.
- Added controller integration coverage proving promotion, no-gain rejection, invalid-certificate rejection, worker apply failure restore, cleanup-failure raising, and same-run failed-scope suppression without blocking a different replication scope.
- Refreshed repo memory for controller, policy, clustered-replication, dependency, ownership, interface, and test surfaces.

## Files changed
- `src/fpl26_agent/controller.py`
- `src/fpl26_agent/recipes/clustered_replication.py`
- `src/fpl26_agent/policy/action_catalog.py`
- `src/fpl26_agent/policy/rules.py`
- `tests/integration/test_controller_phase6_replication.py`
- `tests/unit/test_policy_actions.py`
- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/repo_map.md`
- `docs/codex/module_ownership.md`
- `docs/codex/test_inventory.md`
- `docs/codex/handoffs/intra_phase/P6_seam6_controller_integration_2026-05-09.md`

## Tests and checks run
- `python -m py_compile src\fpl26_agent\controller.py src\fpl26_agent\recipes\clustered_replication.py src\fpl26_agent\policy\action_catalog.py src\fpl26_agent\policy\rules.py` -> passed
- `python -m pytest -p no:cacheprovider tests\unit -q` -> `395 passed, 115 subtests passed`
- `python -m pytest -p no:cacheprovider tests\golden -q` -> `43 passed, 16 subtests passed`
- `python -m pytest -p no:cacheprovider tests\integration -q` -> `49 passed, 10 skipped, 17 subtests passed`
- Post-review focused rerun: `python -m pytest -p no:cacheprovider tests\integration\test_controller_phase6_replication.py tests\integration\test_controller_phase5_physopt.py -q` -> `18 passed, 2 subtests passed`
- Post-review focused policy rerun: `python -m pytest -p no:cacheprovider tests\unit\test_policy_actions.py -q` -> `15 passed, 25 subtests passed`

## Notes for the next seam
- No real Vivado topology-changing smoke is claimed here; integration discovery still skips the opt-in real-tool smokes unless their environment variables are supplied.
- The controller deliberately preplans replication before mutation so the no-repeat key is known before any tool state becomes dirty.
- `ClusteredReplicationRecipe.execute_direct(...)` still owns direct-harness cleanup. `execute_planned(..., cleanup_on_failure=False)` is the controller-facing path, where lifecycle owns restore/promotion.
- Later controller work should extend `run_control_loop(...)` with new action families instead of adding new active phase-specific loops.
