# P6 LUT RW Timing Estimate Evidence - 2026-05-13

## Scope
- Emitted RapidWright `TimingModel` evidence into LUT clustered-replication `planner_score_components`.
- Kept LUT selection behavior unchanged: `LutCandidateScore.score` and `LutReplicationPlanCandidate.ranked()` still use the existing geometry/boundary score and tie-breakers only.
- Timing estimate artifacts remain comparative, approximate, and pre-Vivado only. They are not signoff truth, Vivado Fmax/WNS, certificate proof, route legality, hold/pulse evidence, promotion authority, or rejection criteria.

## Files Changed
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
  - Passes the already-proven LUT source/design/net, recovered sinks, critical sink, action params, and boundary evidence into the ranked LUT plan candidate.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/lut/LutCellReplicationPlanner.java`
  - Lazily annotates ranked LUT candidates with timing evidence before plan JSON emission.
  - Applies `timing_estimate_max_candidates` as the visible estimate budget and records skipped candidates as incomplete evidence instead of changing selection.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/lut/LutReplicationScoring.java`
  - Builds `DriverSplitTimingRequest` for LUT candidates after hard source/sink/boundary checks have already accepted the candidate.
  - Estimates output before/after, connected LUT input-boundary nets to replica targets, critical moved sink evidence, unresolved counts, and per-replica marginal timing benefit summaries.
  - Persists active timing-estimate thresholds under `rw_timing_thresholds` plus explicit `rw_timing_used_for_ranking=false` and `rw_timing_used_for_pruning=false`.
- `tests/unit/test_worker_feature_source.py`
  - Updates the shared timing foundation assertions and adds LUT evidence/ordering source tests.
- `docs/codex/dependency_map.md`, `docs/codex/repo_map.md`
  - Records that FF/LUT timing estimates are now plan-artifact evidence only, not scoring/promotion/certificate inputs.

## Validation
- Requested Gradle command:
  - `.\gradlew -p java\rw_worker compileJava`
  - Result: failed because this checkout has no repo-root `gradlew`.
- Worker `javac` compile path:
  - Command used the RapidWright standalone jar from the installed Python package and compiled all worker Java sources successfully.
  - `javac 21.0.2` still printed the known compiler jar-close `AccessDeniedException` warning on the RapidWright jar, but returned success.
- Requested unit slice:
  - `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py -q`
  - Result: `124 passed, 43 subtests passed`.
- Benchmark smoke:
  - Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm lut_cell_replication_v1 --filter vtr_mcml --max-dcps 1 --compile-worker always`
  - First sandbox run: Vivado startup failed at `load_features`; rerun outside sandbox succeeded.
  - Final outside-sandbox result: `tools/phase6/outputs/phase6_recipe_benchmark_20260513T104526286864Z.json`.
  - Confirmed timing evidence in `tools/phase6/outputs/20260513T104526286864Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`.
  - Timeline ordering shows `rapidwright.clustered_replication.plan.end` at event 18 with `rw_timing_*` evidence before `rapidwright.clustered_replication.apply.start` at event 19 and before the later Vivado rollback reopen.

## Notes
- The final smoke plan reports `rw_timing_model_status: complete`, `rw_timing_unresolved_count: 0`, `rw_timing_boundary_added_ps: 296.0`, and ranking/pruning flags false.
- The smoke candidate was rejected later by apply proof with `post_apply_replica_q_net_mismatch`; no certificate was emitted and no promotion occurred.
- Generated DCP/EDF/EDIF artifacts from the local smoke runs were removed; JSON/markdown/timeline logs remain for evidence.
