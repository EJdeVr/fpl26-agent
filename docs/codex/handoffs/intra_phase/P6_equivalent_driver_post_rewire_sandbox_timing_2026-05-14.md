# P6 Equivalent-Driver Post-Rewire Sandbox Timing Handoff - 2026-05-14

## Summary
- Added the single config/action parameter `equivalent_driver_post_rewire_sandbox_enabled`.
- Added `EquivalentDriverPostRewireSandboxTiming`, a planner-only RapidWright sandbox evidence helper for equivalent-driver candidates.
- The helper:
  - revalidates the current best checkpoint identity with `DcpStore.requireCurrentForIdentity(...)`,
  - loads an isolated in-memory `Design` with `Design.readCheckpoint(checkpointPath)`,
  - applies the existing design-local equivalent-driver rewire helper to that isolated design,
  - unroutes and timing-driven RWRoute repairs the affected source and alternative nets,
  - estimates post-rewire affected-set TimingModel deltas without mutating `DcpStore.currentDesign` or writing a lifecycle scratch DCP.
- Equivalent-driver timing evidence now records bounded sandbox diagnostics, including:
  - `equivalent_driver_sandbox_design_state = pre_vivado_planner_sandbox`,
  - `equivalent_driver_sandbox_mutated_store_design = false`,
  - `equivalent_driver_sandbox_written_checkpoint = false`,
  - affected nets, RWRoute mode, route repair evidence,
  - primary benefit, victim regression, effective benefit, and regression flag.
- This seam does not change equivalent-driver ranking or selection; sandbox evidence is attached only where the existing timing allocation requests equivalent-driver timing.

## Files Changed
- `configs/action_presets.yaml`
- `schemas/replication_certificate.schema.json`
- `src/fpl26_agent/recipes/clustered_replication.py`
- `src/fpl26_agent/sessions/rw_worker_client.py`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationModels.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/RouteRepair.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/equivalent/EquivalentDriverPostRewireSandboxTiming.java`
- `tests/p6_replication_fixtures.py`
- `tests/integration/test_rw_worker_clustered_replication_contract.py`
- `tests/unit/test_action_presets.py`
- `tests/unit/test_clustered_replication.py`
- `tests/unit/test_rw_worker_client.py`
- `tests/unit/test_worker_feature_source.py`

## Verification
- Unit/source/schema slice:
  - `python -m pytest tests/unit/test_action_presets.py tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py -q`
  - Result: `207 passed, 63 subtests passed`.
- Direct Java worker compile:
  - Discovered RapidWright standalone jar with `fpl26_agent.config.discover_rapidwright_jar()`.
  - Compiled all `java/rw_worker/src/main/java/**/*.java` with `javac`.
  - Output directory: `java/rw_worker/build/classes/java/main`.
  - Sandboxed compile hit the known RapidWright jar `AccessDeniedException`; rerun outside sandbox succeeded.
- `git diff --check` passed with only CRLF normalization warnings.

## Lifecycle Notes
- Sandbox timing never calls `DcpStore.loadCurrent(...)`, `DcpStore.reloadFrom(...)`, `DcpStore.writeCurrent(...)`, or `cloneToScratch(...)`.
- Sandbox timing never writes `scratch_<iteration>.dcp`.
- `equivalent_driver_sandbox_written_checkpoint` is emitted as `false`.
- RWRoute and TimingModel evidence remain planner-only and non-signoff.

## Open Risks
- This seam only attaches post-rewire sandbox evidence. The next seam should decide how to use `equivalent_driver_sandbox_regression_detected` in equivalent-driver-only and mixed-mode selection.
- The sandbox estimate still depends on RapidWright TimingModel coverage; incomplete sandbox evidence is surfaced but not yet used to demote/prune candidates.

## Next
- Integrate the sandbox result into equivalent-driver selection policy:
  - if the single best equivalent-driver candidate shows complete sandbox regression, prune all equivalent-driver rewire candidates for that planning call and fail cleanly in forced mode if no non-equivalent candidates are allowed,
  - keep mixed-mode FF/LUT/short-cone ranking unchanged.
