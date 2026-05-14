# P6 LUT Benefit Admission Tiers Handoff - 2026-05-14

## Summary
- Converted LUT clone benefit-only rejection rules into admission-tier evidence so legal, proof-clean LUT candidates can reach bounded pre-apply TimingModel ranking.
- Kept LUT hard rejects for safety/proof failures only: no moved sinks, no legal placement, unresolved/control/fixed/unsafe boundary evidence, nonzero control-like input risk, and missing path-impact proof.
- Changed small/medium presets from `lut_boundary_benefit_gate_mode: hard` to `timing_prune_only` so artifacts match the new behavior.

## Code Changes
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/lut/LutReplicationScoring.java`
  - Added `lut_path_impact_proof`, `lut_path_impact_proof_status`, `lut_load_relief_path_impact`, `lut_load_relief_evidence`, `lut_soft_scoring_flags`, `lut_soft_scoring_flag_count`, and `legacy_lut_soft_rejection_reasons`.
  - Converted:
    - `selected_moved_group_too_small_to_matter` -> `small_moved_group`
    - `input_boundary_cost_dominates_output_savings` -> `boundary_cost_dominates_geometry`
    - `clone_count_overhead_too_high` -> `high_replica_overhead_low_geometry_benefit`
    - slightly negative critical-sink geometry -> `borderline_geometry`
  - Soft-flagged candidates now emit `planner_admission_tier=MODEL_ELIGIBLE` and `lut_planner_decision=model_eligible_lut_clone_candidate` while still being accepted into the LUT candidate pool for TimingModel evidence.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
  - Added `lut_no_path_impact_proof` to LUT score-diagnostic summaries.
- `configs/action_presets.yaml`
  - Small/medium clustered-replication presets now use `lut_boundary_benefit_gate_mode: timing_prune_only`.
- Tests/fixtures updated to expect the new LUT preset mode and source-level admission evidence.

## Source Grounding
- `docs/sources/0_RW-TimingModel.pdf` and the prior timing baseline/pruning seams still define RapidWright TimingModel as approximate pre-apply planner evidence, never Vivado signoff.
- AMD UG904 Physical Synthesis Phase was checked: critical-cell replication considers failing-path cells with high fanout or loads far apart, and high fanout is explicitly not required. That supports treating tiny but path-impacting LUT moves as TimingModel/Vivado-budget candidates rather than hard no-plans.

## Verification
- Python tests:
  - `python -m pytest tests/unit/test_action_presets.py tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py -q`
  - Result: `194 passed, 61 subtests passed`.
- Java compile:
  - Direct `javac` against `fpl26_agent.config.discover_rapidwright_jar()`.
  - Sandboxed compile hit a Windows jar `AccessDeniedException`; outside-sandbox direct compile passed.
- Benchmark smoke outside sandbox:
  - `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm lut_cell_replication_v1 --filter logicnets_jscl_2025.1 --max-dcps 1 --compile-worker always`
  - Final run: `20260514T104835594879Z`.
  - Outcome: promoted.
  - Fmax: `403.551251 -> 404.530744 MHz` (`+0.979493 MHz`).
  - WNS: `-0.978 -> -0.972 ns`.
  - Fast gate: route OK, hold OK (`hold_wns_ns=0.077`), pulse OK.
  - Equivalence: `PASS` via recipe certificate.
  - Selected LUT evidence:
    - `planner_admission_tier=MODEL_ELIGIBLE`
    - `lut_soft_scoring_flags=["small_moved_group"]`
    - `legacy_lut_soft_rejection_reasons=["selected_moved_group_too_small_to_matter"]`
    - `critical_sink_moved_to_replica=true`
    - `logical_sink_count=2`
    - `replica_group_sink_count=1`
    - `rw_timing_design_state=pre_apply_planning`
    - `rw_timing_not_post_route_signoff=true`
    - `rw_timing_pruned=false`

## Artifacts
- Benchmark summary:
  - `tools/phase6/outputs/phase6_recipe_benchmark_20260514T104835594879Z.json`
  - `tools/phase6/outputs/phase6_recipe_benchmark_20260514T104835594879Z.md`
- Timeline:
  - `tools/phase6/outputs/20260514T104835594879Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/timeline.md`
- Plan/apply:
  - `tools/phase6/outputs/20260514T104835594879Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
  - `tools/phase6/outputs/20260514T104835594879Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_apply_0001.json`
- Certificate/equivalence:
  - `tools/phase6/outputs/20260514T104835594879Z/logicnets_jscl_2025.1/replicate.clustered.medium/artifacts/runs/logicnets_jscl_2025.1/20260514T104835594879Z_replicate.clustered.medium/0001_0001_replicate-clustered-medium.replication_certificate.json`
  - `tools/phase6/outputs/20260514T104835594879Z/logicnets_jscl_2025.1/replicate.clustered.medium/artifacts/equivalence/logicnets_jscl_2025.1/20260514T104835594879Z_replicate.clustered.medium/0001_0001_replicate-clustered-medium.equivalence.json`

## Follow-Up Notes
- LUT apply/certificate semantics were not changed.
- TimingModel remains planner evidence only; Vivado route/hold/pulse/equivalence/Fmax remain the promotion authorities.
- This seam fixes the `logicnets_jscl` discrepancy for forced LUT replication without adding benchmark-specific logic or shadow-admission scaffolding.
