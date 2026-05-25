# P6 Load-Relief Path-Impact Proof Handoff - 2026-05-14

## Scope Completed
- Added strict, config-governed load-relief path-impact proof for:
  - `lut_cell_replication_v1`
  - `ff_driver_fanout_replication_v1`
  - `short_cone_replication_v1`
- Preserved the existing green path-impact case when the critical sink moves.
- Kept non-critical moved groups hard-rejected unless they satisfy the strict load-relief admission rules and, by default, receive positive pre-apply TimingModel evidence.

## Required Issue Statement
7: Path-impact proof may be too binary

Current: LUT/FF/short-cone hard-reject without critical-sink move or load-relief proof: LutReplicationScoring.java (line 615), FfReplicationScoring.java (line 578), ShortConeReplicationScoring.java (line 685).

Why conservative: moving non-critical far branches can improve the original critical branch via load/span relief, but only if there is explicit proof.

Fix: do not make this broad. Add a stricter configurable load-relief proof: critical sink remains original, moved branch reduces route span above threshold, fanout drops, boundary is clean, and TimingModel can estimate original critical-sink benefit.

## Implementation
- Added action preset/config keys:
  - `load_relief_path_impact_enabled`
  - `load_relief_min_route_span_reduction`
  - `load_relief_min_fanout_drop`
  - `load_relief_requires_timing_model`
- Threaded the keys through:
  - `configs/action_presets.yaml`
  - `src/fpl26_agent/recipes/clustered_replication.py`
  - `src/fpl26_agent/sessions/rw_worker_client.py`
  - `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationModels.java`
  - `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
  - `schemas/replication_certificate.schema.json`
- Added shared Java helper:
  - `java/rw_worker/src/main/java/com/fpl26/rw/edit/LoadReliefPathImpact.java`
- The helper admits load-relief candidates only when:
  - critical sink remains on the original group,
  - critical sink is not moved to a replica,
  - moved branch fanout drop is at least the configured threshold,
  - route-span reduction is at least the configured threshold,
  - tactic boundary evidence is clean,
  - and, by default, TimingModel later reports positive original-critical-sink benefit.
- Added common evidence fields:
  - `path_impact_proof_kind`
  - `load_relief_route_span_reduction`
  - `load_relief_fanout_drop`
  - `load_relief_timing_estimated_benefit_ps`
  - `load_relief_path_impact_evidence`
- Pending load-relief candidates can reach TimingModel, but are pruned as `rw_timing_estimate_no_load_relief_path_impact` if the configured positive TimingModel proof is unavailable.

## Safety
- Boundary proof remains hard:
  - LUT unresolved/control/unsafe input evidence still rejects.
  - FF D/clock/control/reset boundary proof still rejects where it rejected before.
  - Short-cone unresolved/fixed/control/site-local/unsafe boundary proof still rejects.
- TimingModel remains planner-only evidence and is not used as Vivado signoff.
- Route/hold/pulse/equivalence/certificate gates were not weakened.

## Verification
- Unit/source tests:
  - `python -m pytest tests/unit/test_action_presets.py tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py -q`
  - Result: `203 passed, 63 subtests passed`.
- Direct Java compile:
  - RapidWright jar discovered with `fpl26_agent.config.discover_rapidwright_jar()`.
  - All `java/rw_worker/src/main/java/**/*.java` compiled with `javac`.
  - Output path: `java/rw_worker/build/classes/java/main`.
  - The sandboxed compile could not read the RapidWright jar; rerun outside sandbox succeeded.

## Benchmark Smoke
- Command was run outside the sandbox:
  - `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter vtr_mcml_2025.1 --max-dcps 1 --compile-worker always`
- Records:
  - `tools/phase6/outputs/phase6_recipe_benchmark_20260514T155652719358Z.json`
  - `tools/phase6/outputs/phase6_recipe_benchmark_20260514T155652719358Z.md`
  - `tools/phase6/outputs/20260514T155652719358Z/vtr_mcml_2025.1/replicate.clustered.medium/`
- Outcome:
  - Status: `succeeded`.
  - Candidates: `1`.
  - Promoted: `1`.
  - Vivado opens: `2`.
  - Selected type: `ff_driver_fanout_replication_v1`.
  - Source: `u_calc/dropSpin/scattererReflector/squareRoot1_6/one__7_q_reg[16] -> u_calc/dropSpin/scattererReflector/squareRoot1_6/one__7_q[16]`.
  - Fmax: `62.247121 -> 62.37914 MHz`, delta `+0.132019 MHz`.
  - Fast gate: route/hold/pulse clean.
  - Equivalence: `PASS` via certificate match.
- Selected plan evidence:
  - `path_impact_proof_kind=critical_sink_moved`.
  - `ff_path_impact_proof=true`.
  - `ff_path_impact_proof_status=critical_sink_moved`.
  - `load_relief_boundary_clean=true`.
  - `load_relief_fanout_drop=10`.
  - `load_relief_min_route_span_reduction=0.02`.
  - `load_relief_min_fanout_drop=1`.
  - `rw_timing_model_status=incomplete`, not pruned.
  - Cross-tactic rank used incomplete TimingModel fallback, as expected for this known-good FF shape.

## Assessment
- The stricter load-relief proof did not regress the `vtr_mcml_2025.1` mixed-mode promoted case because it uses the green critical-sink-moved proof path.
- Non-critical moved groups now need explicit, bounded load-relief evidence instead of the previous loose `fanout > 0 && routeReduction > 0` style proof.
- The new evidence should make future no-path-impact rejections easier to diagnose across all three tactics.

## Open Risks
- Positive load-relief TimingModel proof depends on `rw_timing_critical_sink_improvement_ps`; if output TimingModel is incomplete for an otherwise plausible load-relief candidate, it will be pruned under the default `load_relief_requires_timing_model=true`.
- This is intentional for now because the requested fix was strict, not broad.
- Issue 8, short-cone changed-cell cap rigidity, remains intentionally untouched.

## Next Smallest Task
- Run a targeted design search for actual non-critical load-relief candidates and inspect:
  - how often they reach TimingModel,
  - whether the strict proof rejects for boundary, route-span, fanout-drop, or TimingModel coverage,
  - whether any threshold should be tuned after real evidence.
