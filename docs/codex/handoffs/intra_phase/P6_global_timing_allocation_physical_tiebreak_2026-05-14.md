# P6 Global Timing Allocation And Physical Tie-Break Handoff - 2026-05-14

## Summary
- Diagnosed another ranking issue after the cross-tactic ranker fix: mixed `vtr_mcml_2025.1` selected the right FF source but could drift among same-site FF BEL targets with identical planner/fallback scores.
- Added config-governed cross-tactic rank penalties to action params, schemas, Python client validation, Java DTOs, and emitted planner caps:
  - `cross_tactic_incomplete_timing_fallback_penalty`
  - `cross_tactic_model_eligible_rank_penalty`
  - `cross_tactic_changed_cell_rank_penalty`
  - `cross_tactic_changed_net_rank_penalty`
- Moved TimingModel allocation from per-tactic top-N loops into the shared `ReplicationCandidateEnvelope` selector:
  - global pool allocation uses cross-tactic rank order,
  - strongly pruned candidates remain excluded,
  - bounded extra leader estimates are allowed before final skip evidence is assigned,
  - selected plans mark `cross_tactic_timing_estimate_allocation=global_pool_v1`.
- Fixed physical target tie handling by adding `ReplicationCandidateEnvelope.placementTieBreaker(...)` and using it for FF/LUT/short-cone envelopes.
- Did not change equivalent-driver rewire logic.
- Explicitly left the lower-priority path-impact-proof and short-cone changed-cell-cap items untouched per user instruction.

## Files Changed
- `configs/action_presets.yaml`
- `schemas/replication_certificate.schema.json`
- `src/fpl26_agent/recipes/clustered_replication.py`
- `src/fpl26_agent/sessions/rw_worker_client.py`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationCandidateEnvelope.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationModels.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfDriverFanoutReplication.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/lut/LutCellReplicationPlanner.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/shortcone/ShortConeReplicationPlanner.java`
- `tests/integration/test_rw_worker_clustered_replication_contract.py`
- `tests/p6_replication_fixtures.py`
- `tests/unit/test_action_presets.py`
- `tests/unit/test_clustered_replication.py`
- `tests/unit/test_rw_worker_client.py`
- `tests/unit/test_worker_feature_source.py`

## Verification
- Unit/source slice:
  - `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py tests/unit/test_action_presets.py -q`
  - Result: `196 passed, 61 subtests passed`.
- Direct Java worker compile:
  - Discovered RapidWright standalone jar with `fpl26_agent.config.discover_rapidwright_jar()`.
  - Compiled all `java/rw_worker/src/main/java/**/*.java` with `javac`.
  - Output: `java/rw_worker/build/classes/java/main`.
  - Sandbox compile hit the known RapidWright jar `AccessDeniedException`; outside-sandbox compile passed.
- `git diff --check` passed with only CRLF normalization warnings.

## Benchmark Smoke
- Command run outside sandbox:
  - `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter vtr_mcml_2025.1 --max-dcps 1 --compile-worker always`
- Final run ID: `20260514T140154464046Z`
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
  - Target: `SLICE_X57Y81/AFF2`
  - Fmax: `62.247121 -> 62.379140 MHz`
  - Delta: `+0.132019 MHz`
- Safety gates:
  - route clean,
  - hold clean,
  - pulse-width clean,
  - recipe-certificate equivalence passed,
  - promotion remained Vivado/certificate gated, not RW TimingModel gated.

## Artifact Paths
- Benchmark summary:
  - `tools/phase6/outputs/phase6_recipe_benchmark_20260514T140154464046Z.json`
  - `tools/phase6/outputs/phase6_recipe_benchmark_20260514T140154464046Z.md`
- Per-design root:
  - `tools/phase6/outputs/20260514T140154464046Z/vtr_mcml_2025.1/replicate.clustered.medium/`
- Timeline:
  - `tools/phase6/outputs/20260514T140154464046Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/timeline.md`
- Plan:
  - `tools/phase6/outputs/20260514T140154464046Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Apply:
  - `tools/phase6/outputs/20260514T140154464046Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_apply_0001.json`

## Notes
- An intermediate run `20260514T135303645605Z` selected the same FF source but target `SLICE_X57Y81/CFF`, opened Vivado three times because the candidate was rejected and rollback reopened `working_best_0.dcp`, and lost `-0.019367 MHz`. The exact issue was insufficient placement-target tie evidence, not unsafe topology.
- The final promoted run still selected via conservative incomplete TimingModel fallback because RapidWright TimingModel did not complete for this FF boundary shape. That is acceptable planner evidence only; Vivado promotion remained final truth.
