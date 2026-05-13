# P6 RW Timing Estimate Candidate Ranking - 2026-05-13

## Scope
- Enabled bounded RapidWright `TimingModel` ranking for already-legal FF and LUT clustered-replication candidates.
- Kept the existing geometry score as the cheap prefilter and preserved hard source/sink/boundary/certificate proof gates.
- Timing estimates remain comparative only: they are not Vivado Fmax/WNS, signoff truth, route legality, hold/pulse evidence, promotion authority, or certificate proof.

## Files Changed
- `configs/action_presets.yaml`
  - Sets `timing_estimate_use_for_ranking: true` for `replicate.clustered.small` and `.medium`; pruning remains false.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfDriverFanoutReplication.java`
  - Geometry-ranks legal FF candidates first, estimates only the bounded prefix, optionally reorders that prefix by timing, and logs `geometry_rank`, `rw_timing_rank`, and `final_selected_rank`.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfReplicationScoring.java`
  - Adds `rw_timing_candidate_ordering_score`, critical-sink timing deltas, output improvement, and per-replica marginal timing summaries.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/lut/LutCellReplicationPlanner.java`
  - Mirrors the bounded timing-ranking flow for LUT clone candidates.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/lut/LutReplicationScoring.java`
  - Penalizes LUT candidates whose input-boundary estimate overwhelms output improvement in the timing ordering score.
- `tests/unit/test_worker_feature_source.py`, `tests/unit/test_clustered_replication.py`, `tests/unit/test_rw_worker_client.py`, `tests/unit/test_action_presets.py`
  - Cover ranking config visibility, source ordering gates, bounded timing ranking, rank fields, and incomplete-estimate fail-closed behavior.
- `docs/codex/dependency_map.md`, `docs/codex/repo_map.md`, `docs/codex/interface_inventory.md`, `docs/codex/test_inventory.md`
  - Record that timing estimates now drive bounded secondary candidate ordering, not proof/signoff/pruning.

## Validation
- Requested Gradle command:
  - `.\gradlew -p java\rw_worker compileJava`
  - Result: failed because this checkout has no repo-root `gradlew`.
- Worker `javac` compile path:
  - Compiled all worker sources against the installed RapidWright standalone jar successfully.
  - `javac 21.0.2` still printed the known RapidWright jar-close `AccessDeniedException` warning, but returned success.
- Requested unit slice:
  - `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py -q`
  - Result: `115 passed, 33 subtests passed`.
- Extra config-focused unit check:
  - `python -m pytest tests/unit/test_action_presets.py -q`
  - Result: `2 passed`.

## Benchmark Smoke
- FF command:
  - `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm ff_driver_fanout_replication_v1 --filter ispd16_example2 --max-dcps 1 --compile-worker always`
  - First sandbox run failed at Vivado `load_features`; outside-sandbox rerun succeeded.
  - Result artifact: `tools/phase6/outputs/phase6_recipe_benchmark_20260513T110638623225Z.json`.
  - Selected candidate matched the prior FF timing-evidence smoke (`inst_672` / `net_519`) but now logs `geometry_rank=1`, `rw_timing_rank=1`, `final_selected_rank=1`, `rw_timing_candidate_ordering_score=-0.4405`, `model_status=incomplete`, and ranking/pruning flags true/false.
- LUT command:
  - `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm lut_cell_replication_v1 --filter vtr_mcml --max-dcps 1 --compile-worker always`
  - First sandbox run failed at Vivado `load_features`; outside-sandbox rerun succeeded.
  - Result artifact: `tools/phase6/outputs/phase6_recipe_benchmark_20260513T111404801309Z.json`.
  - Selected candidate matched the prior LUT timing-evidence smoke (`denom0[31]_i_3`) but now logs `geometry_rank=1`, `rw_timing_rank=1`, `final_selected_rank=1`, `rw_timing_candidate_ordering_score=-0.546`, `model_status=complete`, and ranking/pruning flags true/false.

## Notes
- The two smoke cases did not select a different candidate; the selected candidates were already both geometry rank 1 and timing rank 1. The new fields explain the choice and expose boundary pressure/no-output-improvement concerns without pruning.
- Incomplete timing estimates rank after complete estimates inside the bounded prefix, but planning still emits a candidate if no complete estimate is available.
- Generated DCP/EDF/EDIF artifacts from the new local smoke runs were removed; JSON/markdown/timeline logs remain.
