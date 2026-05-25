# P6 Cross-Tactic Ranker Timing Status Granularity Handoff - 2026-05-14

## Summary
- Fixed the mixed-mode `vtr_mcml_2025.1` ranking regression where a complete-but-bad LUT TimingModel estimate outranked the known-good FF candidate.
- `ReplicationCandidateEnvelope` now ranks by `cross_tactic_effective_rank_score` first; TimingModel completeness is only a tie-breaker after effective score, planner score, and critical-sink movement.
- Added bounded rank evidence:
  - `cross_tactic_effective_rank_score`
  - `cross_tactic_rank_score_source`
  - `cross_tactic_incomplete_timing_fallback_used`
  - `cross_tactic_rank_penalties`
  - `cross_tactic_rank_active_defaults`
- Split TimingModel status evidence into:
  - `rw_timing_output_model_status`
  - `rw_timing_boundary_model_status`
  - `rw_timing_baseline_status`
  - `rw_timing_confidence`
  - bounded `rw_timing_calc_failure_samples`
- Boundary input TimingModel failures no longer contaminate baseline status; baseline incompleteness is driven by original-source/original-sink evidence and original-delay failures.
- No equivalent-driver rewire logic was changed.

## Files Changed
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationCandidateEnvelope.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/TimingEstimateModels.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/TimingEstimateService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/TimingEstimatePruning.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfReplicationScoring.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/lut/LutReplicationScoring.java`
- `tests/unit/test_worker_feature_source.py`

## Verification
- Requested Python unit/source slice:
  - `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py tests/unit/test_action_presets.py -q`
  - Result: `196 passed, 61 subtests passed`.
- Direct Java worker compile:
  - Discovered RapidWright standalone jar with `fpl26_agent.config.discover_rapidwright_jar()`.
  - Compiled all `java/rw_worker/src/main/java/**/*.java` with `javac`.
  - Output: `java/rw_worker/build/classes/java/main`.
  - Sandbox run hit the known jar access problem; outside-sandbox compile passed.
- `git diff --check` passed with only existing CRLF warnings from Git.

## Benchmark Smoke
- Command run outside sandbox:
  - `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter vtr_mcml_2025.1 --max-dcps 1 --compile-worker always`
- Run ID: `20260514T131557108058Z`
- Summary:
  - Status: `succeeded`
  - Candidates: `1`
  - Promoted: `1`
  - Vivado opens: `2`
  - RW reloads: `2`
- Selected candidate:
  - `ff_driver_fanout_replication_v1`
  - Source: `u_calc/dropSpin/scattererReflector/squareRoot1_6/one__7_q_reg[16]`
  - Net: `u_calc/dropSpin/scattererReflector/squareRoot1_6/one__7_q[16]`
  - Fmax: `62.247121 -> 62.402496 MHz`
  - Delta: `+0.155375 MHz`
- Rank evidence on selected plan:
  - `cross_tactic_final_rank=1`
  - `cross_tactic_ranked_candidate_count=504`
  - `cross_tactic_ranker_policy=effective_timing_value_before_completeness_v2`
  - `cross_tactic_effective_rank_score=0.085526`
  - `cross_tactic_rank_score_source=planner_score_incomplete_timing_fallback`
  - `cross_tactic_incomplete_timing_fallback_used=true`
  - `rw_timing_model_status=incomplete`
  - `rw_timing_pruned=false`
  - `rw_timing_pruning_incomplete_estimate_not_pruned=true`

## Artifacts
- Benchmark summary:
  - `tools/phase6/outputs/phase6_recipe_benchmark_20260514T131557108058Z.json`
  - `tools/phase6/outputs/phase6_recipe_benchmark_20260514T131557108058Z.md`
- Per-design root:
  - `tools/phase6/outputs/20260514T131557108058Z/vtr_mcml_2025.1/replicate.clustered.medium/`
- Timeline:
  - `tools/phase6/outputs/20260514T131557108058Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/timeline.md`
- Plan:
  - `tools/phase6/outputs/20260514T131557108058Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Apply:
  - `tools/phase6/outputs/20260514T131557108058Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_apply_0001.json`

## Follow-Up Notes
- The selected FF candidate was `rw_timing_candidate_rank=9`, so it used the conservative incomplete TimingModel fallback rather than receiving one of the top-8 tactic-local TimingModel estimates.
- A later scoring seam could consider allocating TimingModel budget after cross-tactic pooling, but that was intentionally not changed here.
- RapidWright TimingModel remains planner-only evidence. Promotion still depended on Vivado route/hold/pulse, contest Fmax, equivalence, and certificate gates.
