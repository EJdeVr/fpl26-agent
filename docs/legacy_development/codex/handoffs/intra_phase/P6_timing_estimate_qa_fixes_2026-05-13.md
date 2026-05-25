# P6 Timing Estimate QA Fixes - 2026-05-13

## Scope
- Fixed timing-estimate pruning/ranking QA findings for FF and LUT clustered replication.
- Removed unused `timing_estimate_probe_after_rwroute` from presets, Python normalization/client contracts, Java action params, certificate schema, and tests.
- Moved `TimingEstimateService` ownership to `ClusteredReplicationService` so FF/LUT planner selection shares one per-worker device-model cache.

## Code Changes
- `TimingEstimatePruning` now derives `rw_timing_effective_benefit_ps` as the max of output improvement, critical-sink improvement, and marginal replica benefit. Boundary-cost pruning now uses `rw_timing_boundary_to_effective_benefit_ratio`.
- `FfReplicationScoring` and `LutReplicationScoring` now emit effective-benefit fields and use effective benefit for boundary pressure in ordering.
- `FfDriverFanoutReplication` and `LutCellReplicationPlanner` only timing-score sort complete estimates; incomplete estimates remain eligible and keep geometry order within the estimated prefix.
- Controller integration tests now match the current more specific clean-topology no-gain reason, `clean_topology_no_fmax_gain`.

## Verification
- Java compile:
  - `.\gradlew -p java\rw_worker compileJava` could not run because the repo has no root `gradlew`.
  - Direct `javac` worker compile succeeded outside the sandbox after the sandboxed attempt hit RapidWright jar access denial.
- Tests:
  - `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_action_presets.py tests/unit/test_rw_worker_client.py tests/unit/test_replication_certificates.py tests/golden/test_replication_certificate_schema.py -q`
    - Passed: 165 tests, 63 subtests.
  - `python -m pytest tests/integration/test_rw_worker_clustered_replication_contract.py -q`
    - Passed: 11 tests, 13 subtests; 1 skipped.
  - `python -m pytest tests/integration/test_controller_phase6_replication.py -q`
    - Passed: 12 tests, 2 subtests.

## Benchmark
- Sandboxed run failed before optimization because Vivado could not load features:
  - `20260513T142438042432Z`, error `Failed to install all user apps` / `load_features`.
- Rerun outside sandbox succeeded:
  - Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm ff_driver_fanout_replication_v1 --filter vtr_mcml --max-dcps 1 --compile-worker always`
  - Run ID: `20260513T142457196637Z`
  - Result: succeeded, 1 candidate, 1 promoted, elapsed 237.245s, Vivado opens 2, RW reloads 2.
  - Plan artifact recorded `rw_timing_model_status=incomplete`, `rw_timing_effective_benefit_ps=0.0`, `rw_timing_pruned=false`; the single candidate remained eligible and promoted after Vivado gates.

## Cleanup
- Removed generated `.dcp`/`.edf` files from the two benchmark run output directories and the successful run work directory. JSON/Markdown logs were retained.

## Open Notes
- TimingModel remains comparative planner evidence only. Vivado route/hold/pulse/equivalence/Fmax gates remain the promotion authority.
