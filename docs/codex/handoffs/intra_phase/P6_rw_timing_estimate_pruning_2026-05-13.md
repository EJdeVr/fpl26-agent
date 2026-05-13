# P6 RW Timing Estimate Pruning - 2026-05-13

## Scope
- Added conservative, config-gated RapidWright `TimingModel` pruning for already-legal FF/LUT clustered-replication candidates.
- Pruning is a planner budget decision only. It is not signoff timing, certificate proof, route legality proof, hold/pulse evidence, equivalence evidence, or a Vivado Fmax/WNS claim.
- Incomplete timing estimates are not pruned by timing alone; they remain eligible if no complete candidate survives.

## Files Changed
- `configs/action_presets.yaml`
  - Enables `timing_estimate_use_for_pruning: true` for `replicate.clustered.small` and `.medium`.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/TimingEstimatePruning.java`
  - Adds shared pruning decisions and evidence for:
    - `rw_timing_estimate_strongly_unfavorable`
    - `rw_timing_estimate_boundary_cost_exceeds_output_savings`
    - `rw_timing_estimate_no_marginal_replica_benefit`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfReplicationScoring.java`
  - Emits pruning fields after complete timing metrics exist.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfDriverFanoutReplication.java`
  - Skips timing-pruned candidates before Vivado roundtrip and records diagnostic evidence.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/lut/LutReplicationScoring.java`
  - Emits the same pruning fields for LUT candidate evidence.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/lut/LutCellReplicationPlanner.java`
  - Skips timing-pruned LUT candidates and carries pruning samples into search summary.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
  - Records timing-pruning reasons in rejected candidate summaries and final planning diagnostics.
- `tests/unit/test_worker_feature_source.py`, `tests/unit/test_action_presets.py`
  - Cover source-level pruning gates, explicit reason names, incomplete-estimate non-pruning, promotion/certificate absence, and preset enablement.
- `docs/codex/dependency_map.md`, `docs/codex/interface_inventory.md`, `docs/codex/repo_map.md`, `docs/codex/test_inventory.md`
  - Record the new bounded pruning surface.

## Validation
- Requested Gradle command:
  - `.\gradlew -p java\rw_worker compileJava`
  - Result: failed because this checkout has no repo-root `gradlew`.
- Worker `javac` compile path:
  - `python -c "from pathlib import Path; from tests.integration.test_rw_worker_lifecycle import compile_worker; p=Path('tools/phase6/tmp/timing_pruning_compile/rw_worker_classes'); p.mkdir(parents=True, exist_ok=True); compile_worker(p); print('javac_compile_ok', p.resolve())"`
  - Result: passed.
- Requested unit slice:
  - `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_promotion_gate.py -q`
  - Result: `118 passed, 20 subtests passed`.
- Extra config/client slice:
  - `python -m pytest tests/unit/test_action_presets.py tests/unit/test_rw_worker_client.py -q`
  - Result: `32 passed, 16 subtests passed`.

## Benchmark Smoke
- Sandbox Vivado runs still failed to start with the known `load_features` user-app error; outside-sandbox reruns succeeded.
- FF command:
  - `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm ff_driver_fanout_replication_v1 --filter vtr_mcml --max-dcps 1 --compile-worker always`
  - Result artifact: `tools/phase6/outputs/phase6_recipe_benchmark_20260513T113747796138Z.json`.
  - Selected FF candidate remained geometry/timing/final rank 1. Its timing estimate was `incomplete`, so `rw_timing_used_for_pruning=false` and `rw_timing_pruned=false`.
- LUT command:
  - `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm lut_cell_replication_v1 --filter vtr_mcml --max-dcps 1 --compile-worker always`
  - Result artifact: `tools/phase6/outputs/phase6_recipe_benchmark_20260513T114058377968Z.json`.
  - Search summary recorded `rw_timing_pruned_candidate_count=8` with reason `rw_timing_estimate_boundary_cost_exceeds_output_savings`; the selected candidate was rank 9 with an incomplete estimate and was not timing-pruned.

## Cleanup
- Generated `.dcp` files from the regenerated smoke output directories were removed.
- JSON/markdown/timeline benchmark artifacts were kept for review.

## Open Notes
- The LUT smoke demonstrates the intended conservative fallback: complete candidates with no output savings and boundary cost were skipped, then the first incomplete estimate remained eligible.
- Timing-pruning reasons are intentionally not included in `ReplicationContracts.replicationProofFailureReason(...)` and do not appear in `promotion_gate.py`.
