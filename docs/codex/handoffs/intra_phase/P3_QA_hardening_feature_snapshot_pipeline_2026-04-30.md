# P3 QA hardening handoff: feature snapshot pipeline

## Scope completed
- Added the final P3 Python `FeatureSnapshot` assembly boundary in `features/snapshot.py`.
- Wired `controller.run_baseline_harness(...)` to build and return a schema-valid, classified `FeatureSnapshot` after the official checkpoint is loaded in both Vivado and the RW worker.
- Expanded the worker-side `FeatureResponse` support subset to include deterministic fanout/path-signature, detour, spread, congestion, endpoint-mix, and fragility support fields needed by the admitted P3 snapshot schema.
- Kept contest timing authoritative in Vivado: worker timing-like or contest-shaped fields are ignored by the final snapshot builder.
- Updated `GeometryService` wording so P3 owns analysis support only; future movement phases own ranking.
- Updated repo memory for the final snapshot boundary, worker DTO shape, test coverage, and phase-exit evidence.
- Restored `docs/setup/phase0_windows.md` so repo memory no longer points at a deleted setup document.
- Added `.ignore` coverage for `tests/integration/work/**` so recursive searches do not descend into stale integration scratch output.

## Scope exceptions used
- The user approved intra-phase cross-seam work when needed. This hardening pass touched P3 seams 2 through 4 together because the final snapshot boundary requires synchronized worker support fields, Python DTO validation, controller assembly, classifier output, tests, and repo memory.
- No cross-phase runtime behavior was added. There is still no policy admission/ranking, recipe execution, promotion gate, benchmark override, or LLM code.

## Files changed
- `.ignore`
- `src/fpl26_agent/features/snapshot.py`
- `src/fpl26_agent/controller.py`
- `src/fpl26_agent/sessions/rw_worker_client.py`
- `src/fpl26_agent/types.py`
- `java/rw_worker/src/main/java/com/fpl26/rw/FeatureService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/GeometryService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/TimingGraphService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/dto/FeatureResponse.java`
- `tests/unit/test_feature_snapshot_pipeline.py`
- `tests/unit/test_rw_worker_client.py`
- `tests/unit/test_p2_dto_mirrors.py`
- `tests/unit/test_main.py`
- `tests/integration/test_controller_baseline.py`
- `tests/integration/test_rw_worker_feature_snapshot.py`
- `docs/codex/dependency_map.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/module_ownership.md`
- `docs/codex/repo_map.md`
- `docs/codex/test_inventory.md`
- `docs/codex/handoffs/signoffs/P3_phase_exit_signoff_2026-04-30.md`

## Tests run
- `$env:PYTHONPATH='src'; python -m unittest tests.unit.test_feature_snapshot_pipeline tests.unit.test_rw_worker_client tests.unit.test_p2_dto_mirrors tests.unit.test_main` -> passed, 16 tests.
- `$env:PYTHONPATH='src'; python -m py_compile src\fpl26_agent\features\snapshot.py src\fpl26_agent\controller.py src\fpl26_agent\sessions\rw_worker_client.py src\fpl26_agent\types.py` -> passed.
- `$env:PYTHONPATH='src'; python -m unittest tests.integration.test_rw_worker_feature_snapshot` -> passed, 2 tests.
- `$env:PYTHONPATH='src'; python -m unittest tests.integration.test_controller_baseline` -> passed, 2 tests.
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/unit` -> passed, 58 tests.
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/golden` -> passed, 6 tests.
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/integration` -> passed, 13 tests, 2 skipped.

## Boundary notes
- The server transport architecture is unchanged: `RwWorkerServer.java` still uses the existing line-delimited JSON stdio boundary and the pre-existing minimal `get_feature_snapshot` dispatch path.
- `RWWorkerClient.get_feature_snapshot(...)` still returns the validated worker response mapping. The final P3 dataclass assembly happens at the Python feature boundary, where Vivado contest metrics and worker support data are combined and schema-validated.
- The repeated full-snapshot integration test now uses two available public DCPs: `vexriscv_re-place_2025.1.dcp` and `amd_mini-isp_2025.1.dcp`.
- The stale access-denied scratch directory was not deleted because escalation was rejected in the interrupted run; `.ignore` prevents future search noise without destructive cleanup.

## Open risks / next phase
- The broader worktree still contains unrelated, pre-existing modified files outside this P3 QA patch. Those should be reviewed or committed separately before treating the overall checkout as clean.
- Phase 4 should not start until the QA hardening commit is reviewed and the remaining unrelated worktree drift is resolved.
