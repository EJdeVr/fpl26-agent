# P6 Load-Relief Proof Enrichment - 2026-05-15

## Scope
- Added shared branch-level load-relief proof for FF/LUT/short-cone scoring.
- Kept critical-sink movement as the clean path-impact proof.
- Kept critical-sink-retained admission strict: fanout drop, retained-branch relief, route/span reduction, moved-branch outlier score, clean boundary proof, and existing caps must all pass before a candidate becomes TimingModel eligible.
- Left TimingModel, certificate, Vivado route/hold/pulse, equivalence, and final Fmax as the promotion gates.
- Kept equivalent-driver sandbox pruning unchanged; no extra sandbox runs or Vivado attempts were added.

## Code Changes
- `LoadReliefPathImpact` now exposes `LoadReliefProof` with machine-readable fields for original/retained/moved fanout, fanout drop, original and retained route/span proxies, candidate and computed span reduction, moved-branch outlier score, thresholds, boundary status, soft flags, and exact rejection reason.
- FF, LUT, and short-cone scoring now call the shared proof helper instead of carrying tactic-local variants of the same load-relief formulas.
- `ReplicationCandidateEnvelope` forwards load-relief proof fields into cross-tactic candidate summaries and plan JSON.
- `ClusteredReplicationService` emits bounded `load_relief_rejected_candidate_samples` so dominant no-path-impact cases are visible without retaining every rejected candidate.
- FF no-path-impact rejection is now enforced through the controlled FF physical-benefit rejection path even outside the old large-fanout-only branch, so `ff_no_path_impact_proof` cannot silently fall through to a selectable candidate.

## Verification
- `python -m pytest tests/unit/test_action_presets.py tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py -q`
  - `217 passed, 63 subtests passed`
- Direct Java compile with `javac` and `fpl26_agent.config.discover_rapidwright_jar()` passed outside the sandbox after the known sandbox-only RapidWright jar `AccessDeniedException`.

## Focused Benchmark Evidence
- Forced FF load-relief smoke:
  - Run: `20260515T131049966798Z`
  - Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm ff_driver_fanout_replication_v1 --filter vtr_mcml_2025.1 --max-dcps 1 --compile-worker always`
  - Summary: `tools/phase6/outputs/phase6_recipe_benchmark_20260515T131049966798Z.json`
  - Timeline: `tools/phase6/outputs/20260515T131049966798Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/timeline.md`
  - Plan: `tools/phase6/outputs/20260515T131049966798Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
  - Outcome: valid no-apply planner rejection by `cross_tactic_insufficient_rank_score`; no apply/certificate was produced. The FF search summary reports `ff_no_path_impact_proof=11`, and capped load-relief samples show `path_impact_proof_kind=none`, `ff_driver_planner_decision=ff_no_path_impact_proof`, and `load_relief_rejection_reason=load_relief_moved_branch_not_outlier`. This proves non-critical branch moves that are not outliers still fail closed.
  - Runtime remained bounded: one Vivado open, one RW reload, no save/apply/route repair, `timing_estimate_max_candidates=12`, and capped load-relief samples limited to 8.
- Mixed FF/LUT/short-cone smoke:
  - Run: `20260515T131305941236Z`
  - Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter logicnets_jscl_2025.1 --max-dcps 1 --compile-worker always`
  - Summary: `tools/phase6/outputs/phase6_recipe_benchmark_20260515T131305941236Z.json`
  - Timeline: `tools/phase6/outputs/20260515T131305941236Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/timeline.md`
  - Plan: `tools/phase6/outputs/20260515T131305941236Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
  - Apply: `tools/phase6/outputs/20260515T131305941236Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_apply_0001.json`
  - Certificate: `tools/phase6/outputs/20260515T131305941236Z/logicnets_jscl_2025.1/replicate.clustered.medium/artifacts/runs/logicnets_jscl_2025.1/20260515T131305941236Z_replicate.clustered.medium/0001_0001_replicate-clustered-medium.replication_certificate.json`
  - Equivalence: `tools/phase6/outputs/20260515T131305941236Z/logicnets_jscl_2025.1/replicate.clustered.medium/artifacts/equivalence/logicnets_jscl_2025.1/20260515T131305941236Z_replicate.clustered.medium/0001_0001_replicate-clustered-medium.equivalence.json`
  - Outcome: promoted `short_cone_replication_v1`, Fmax `403.551251 -> 404.530744 MHz` (`+0.979493 MHz`), route/hold/pulse fast gate clean, certificate written, equivalence `PASS`. The selected candidate reports `path_impact_proof_kind=critical_sink_moved`, `load_relief_original_fanout=2`, retained and moved branch fanout `1`, clean boundary status, and empty load-relief rejection reason.
  - Runtime remained bounded: two Vivado opens, two RW reloads, one save, one route repair, no physopt, and `timing_estimate_max_candidates=12`.

## Remaining Notes
- The strict geometric proof intentionally rejects critical-sink-retained candidates whose moved branch is not a proven outlier or whose retained critical branch does not receive measurable relief. That is structural FPGA evidence, not a timing result.
- `LoadReliefProof` does not widen placement or sink search. It uses existing sink partitioning and scoring evidence, emits capped samples, and fails closed if proof is missing.
- The unrelated modified file `docs/codex/phase_briefs/P7_detour_move.md` was present before this task and was not part of this seam.
