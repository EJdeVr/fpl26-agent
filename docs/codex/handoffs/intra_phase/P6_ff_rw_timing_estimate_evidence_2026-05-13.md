# P6 FF RW Timing Estimate Evidence - 2026-05-13

## Scope
- Emitted RapidWright `TimingModel` evidence into FF clustered-replication `planner_score_components`.
- Kept FF selection behavior unchanged: `FfCandidateScore.score` and `FfReplicationPlanCandidate.ranked()` still use the existing geometry/boundary score and tie-breakers only.
- Timing estimate artifacts remain comparative, approximate, and pre-Vivado only. They are not signoff truth, Vivado Fmax/WNS, certificate proof, route legality, hold/pulse evidence, promotion authority, or rejection criteria.

## Files Changed
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfDriverFanoutReplication.java`
  - Lazily annotates ranked FF candidates with timing evidence before plan JSON emission.
  - Applies `timing_estimate_max_candidates` as the visible estimate budget and records skipped candidates as incomplete evidence instead of changing selection.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfReplicationScoring.java`
  - Builds `DriverSplitTimingRequest` for FF candidates and adds `rw_timing_*` fields beside existing score components.
  - Persists active timing-estimate thresholds under `rw_timing_thresholds`.
  - Adds explicit `rw_timing_used_for_ranking=false` and `rw_timing_used_for_pruning=false`.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/TimingEstimateModels.java`
  - Adds boundary-input delay estimate records and delay summary fields.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/TimingEstimateService.java`
  - Estimates D/C/CE/SR boundary inputs to replica targets when boundary evidence exists.
  - Reuses existing site pins when RapidWright has already materialized them and reports missing/failed pins as incomplete model evidence.
- `tests/unit/test_worker_feature_source.py`
  - Updates the timing foundation source assertions and adds FF evidence/ordering source tests.

## Validation
- Requested Gradle command:
  - `.\gradlew -p java\rw_worker compileJava`
  - Result: failed because this checkout has no repo-root `gradlew`.
- Local Gradle binary fallback:
  - `C:\fpl26\THESIS\tools\gradle-9.5.0\bin\gradle.bat -p java\rw_worker compileJava`
  - Result: failed before compile because the Gradle project requests a Java 17 toolchain and only JDK 21 is visible to Gradle.
- Worker `javac` compile path:
  - The benchmark `--compile-worker always` path compiled the worker sources successfully with `javac 21.0.2`.
- Requested unit slice:
  - `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py -q`
  - Result: `123 passed, 43 subtests passed`.
- Benchmark smoke:
  - Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm ff_driver_fanout_replication_v1 --filter ispd16_example2 --max-dcps 1 --compile-worker always`
  - First sandbox run: Vivado startup failed at `load_features`; rerun outside sandbox succeeded.
  - Final outside-sandbox rerun after pin-wrapper fix succeeded: `tools/phase6/outputs/phase6_recipe_benchmark_20260513T102946987832Z.json`.
  - Confirmed selected plan fields in `tools/phase6/outputs/20260513T102946987832Z/ispd16_example2_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`.

## Notes
- The final smoke plan reports `rw_timing_model_status: incomplete`, with output before/after values, boundary delay evidence, and unresolved counts. The candidate remained eligible and no rejection reason was added.
- Generated DCP/EDF artifacts from the local benchmark smoke runs were removed; JSON/markdown/timeline logs remain for evidence.
