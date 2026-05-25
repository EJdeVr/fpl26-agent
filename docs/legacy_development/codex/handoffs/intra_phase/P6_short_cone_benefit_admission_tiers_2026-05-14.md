# P6 Short-Cone Benefit Admission Tiers Handoff - 2026-05-14

## Summary
- Converted short-cone benefit-only rejection rules into admission-tier evidence so legal, proof-clean short-cone candidates can reach bounded pre-apply TimingModel ranking.
- Kept hard rejects for source/control classification failure, incomplete cone discovery, no legal cone placement, unresolved/fixed/control/site-local/unsafe boundary evidence, changed-object caps, and missing path-impact proof.
- Removed the one-cell cone suppression caused solely by LUT replication being enabled; one-cell short-cone candidates can now compete on their own evidence.

## Code Changes
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/shortcone/ShortConeReplicationScoring.java`
  - Added `short_cone_path_impact_proof`, `short_cone_path_impact_proof_status`, `short_cone_load_relief_path_impact`, `short_cone_load_relief_evidence`, `short_cone_soft_scoring_flags`, `short_cone_soft_scoring_flag_count`, and `legacy_short_cone_soft_rejection_reasons`.
  - Converted benefit concerns into soft flags on otherwise legal candidates:
    - `short_cone_boundary_cost_unfavorable`
    - `short_cone_internal_cost_dominates_output_savings`
    - `short_cone_clone_count_no_marginal_benefit`
    - `short_cone_borderline_geometry`
    - `short_cone_load_relief_without_critical_sink_move`
  - Candidates with clean proof plus soft flags now emit `planner_admission_tier=MODEL_ELIGIBLE`; candidates without soft flags emit `VIVADO_ELIGIBLE`.
  - Missing path-impact proof is a hard `short_cone_no_path_impact_proof` rejection.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
  - `preferShortConeForPlanner(...)` now admits any proven cone with `coneCellCount >= 1` instead of requiring either a multi-cell cone or disabled LUT replication.
  - Active scoring thresholds default `short_cone_benefit_gate_mode` to `timing_prune_only`.
  - Planning summaries now preserve hard short-cone no-moved/no-path-impact reasons without treating benefit concerns as planner-decision failures.
- `configs/action_presets.yaml`
  - Small/medium clustered-replication presets now use `short_cone_benefit_gate_mode: timing_prune_only`.
- Tests/fixtures updated to expect the new short-cone preset mode and source-level admission evidence.

## Source Grounding
- `docs/sources/0_RW-TimingModel.pdf` was reread for this seam: RapidWright TimingModel is approximate planner evidence for timing-driven algorithms, not Vivado signoff.
- The existing topology/certificate surfaces remain the final short-cone proof; Vivado route/hold/pulse/equivalence/Fmax remain promotion truth.

## Verification
- Focused Python tests:
  - `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_action_presets.py tests/unit/test_rw_worker_client.py -q`
  - Result: `149 passed, 33 subtests passed`.
- Requested Python tests:
  - `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py -q`
  - Result: `193 passed, 61 subtests passed`.
- Java clustered-replication contract integration slice:
  - `python -m pytest tests/integration/test_rw_worker_clustered_replication_contract.py -q`
  - Result: `11 passed, 1 skipped, 13 subtests passed`.
- Java compile:
  - Direct `javac` over `java/rw_worker/src/main/java/**/*.java` against `fpl26_agent.config.discover_rapidwright_jar()`.
  - Outside-sandbox direct compile passed.
- Benchmark smoke outside sandbox:
  - `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm short_cone_replication_v1 --filter logicnets_jscl_2025.1 --max-dcps 1 --compile-worker always`
  - Run: `20260514T112713332588Z`.
  - Outcome: promoted.
  - Fmax: `403.551251 -> 404.530744 MHz` (`+0.979493 MHz`).
  - WNS: `-0.978 -> -0.972 ns`.
  - Fast gate: route OK, hold OK (`hold_wns_ns=0.077`), pulse OK.
  - Equivalence: `PASS` via recipe certificate.
  - Selected short-cone evidence:
    - `cone_cell_count=1`
    - `cone_depth=1`
    - `planner_admission_tier=VIVADO_ELIGIBLE`
    - `short_cone_benefit_gate_mode=timing_prune_only`
    - `short_cone_path_impact_proof=true`
    - `short_cone_path_impact_proof_status=critical_sink_moved`
    - `rw_timing_design_state=pre_apply_planning`
    - `rw_timing_not_post_route_signoff=true`
    - `rw_timing_pruned=false`
    - `rw_timing_rank_penalty_reason=rw_timing_estimate_boundary_cost_exceeds_output_savings` as rank evidence, not a promotion gate.

## Artifacts
- Benchmark summary:
  - `tools/phase6/outputs/phase6_recipe_benchmark_20260514T112713332588Z.json`
  - `tools/phase6/outputs/phase6_recipe_benchmark_20260514T112713332588Z.md`
- Timeline:
  - `tools/phase6/outputs/20260514T112713332588Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/timeline.md`
- Plan/apply:
  - `tools/phase6/outputs/20260514T112713332588Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
  - `tools/phase6/outputs/20260514T112713332588Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_apply_0001.json`

## Follow-Up Notes
- Short-cone apply and certificate validation were not weakened.
- Boundary safety remains hard, including unresolved/fixed/control/site-local/unsafe evidence.
- This seam does not implement full cross-tactic ranking; it removes the one-cell suppression so future unified ranking can compare one-cell LUT and short-cone candidates instead of hiding one path.
