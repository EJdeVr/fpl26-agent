# P6 Timing Estimate Geometry Slack - 2026-05-13

## Scope
- Changed clustered replication TimingModel hard-prune margin from `250.0 ps` to `150.0 ps` in both small and medium action presets.
- Added `timing_estimate_geometry_slack_ratio` to clustered replication action params, schema/planner caps, Python normalization, RW worker validation, and Java `ReplicationActionParams`.
- Threaded geometry slack into FF and LUT pre-timing geometry checks so candidates that are only slightly worse by Manhattan/source-to-critical-sink distance can survive to RapidWright TimingModel ranking/pruning.

## Behavior
- Default slack is `0.10`, meaning the candidate may be up to 10% worse by the cheap normalized critical-sink distance proxy before the geometric `not closer` rejection fires.
- Slack is active only when `timing_estimate_enabled` is true. If TimingModel is disabled, the active slack ratio is zero and strict geometry behavior is restored.
- FF/LUT planner evidence now records:
  - `critical_sink_distance_reduction`
  - `critical_sink_driver_distance_reduction_signed`
  - `timing_estimate_geometry_slack_ratio`
  - `geometry_slack_active_ratio`
  - `geometry_slack_used`
  - `pre_timing_geometry_status`
- `rw_timing_thresholds` now includes `timing_estimate_geometry_slack_ratio`.

## Verification
- `python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_action_presets.py tests/unit/test_rw_worker_client.py tests/unit/test_worker_feature_source.py tests/unit/test_replication_certificates.py tests/golden/test_replication_certificate_schema.py -q`
  - Passed: 165 tests, 63 subtests.
- `.\gradlew -p java\rw_worker compileJava`
  - Could not run because this checkout has no root `gradlew`.
- `python -m pytest tests/integration/test_rw_worker_clustered_replication_contract.py -q`
  - Passed: 11 tests, 1 skipped, 13 subtests.
- `python -m pytest tests/integration/test_controller_phase6_replication.py -q`
  - Passed: 12 tests, 2 subtests.

## Benchmark
- Sandboxed run failed before optimization because Vivado failed during `load_features`:
  - Run ID: `20260513T145359853980Z`
- Outside-sandbox rerun succeeded:
  - Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm ff_driver_fanout_replication_v1 --filter vtr_mcml --max-dcps 1 --compile-worker always`
  - Run ID: `20260513T145415980473Z`
  - Result: succeeded, 1 candidate, 1 promoted, elapsed 235.389s, Vivado opens 2, RW reloads 2.
  - Plan/apply artifacts record `timing_estimate_strong_unfavorable_margin_ps=150.0`, `timing_estimate_geometry_slack_ratio=0.1`, `geometry_slack_active_ratio=0.1`, `pre_timing_geometry_status=closer_by_geometry`, and `rw_timing_pruned=false`.

## Notes
- TimingModel remains comparative planner evidence only. Vivado route/hold/pulse/equivalence/Fmax gates remain the promotion authority.
- Benchmark generated DCP/EDF artifacts were left in the run directories for now; JSON/Markdown evidence is the part used for this checkpoint.
