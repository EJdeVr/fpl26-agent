# P6 LUT boundary precheck handoff

## Scope Completed
- Added target-independent LUT input-boundary precheck in `LutBoundaryPlanner`.
- Routed `lut_cell_replication_v1` through the precheck before LUT sink partitioning, placement-index construction, placement alternative search, and candidate scoring.
- Preserved the existing rich target-aware `lutBoundaryEvidence(design, sourceCell, target)` path for viable/top candidates and certificates.
- Added plan diagnostics for `lut_boundary_precheck_status`, `lut_boundary_precheck_decision`, `lut_boundary_precheck_input_count`, `lut_boundary_precheck_rejection_reason`, and sampled `lut_boundary_precheck_evidence`.

## Files Changed
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/lut/LutBoundaryPlanner.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
- `tests/unit/test_worker_feature_source.py`
- `docs/codex/test_inventory.md`
- `docs/codex/handoffs/intra_phase/P6_lut_boundary_precheck_2026-05-13.md`

## Verification
- `python -m pytest tests/unit/test_worker_feature_source.py -q`
  - Passed: `81 passed, 6 subtests passed`
- `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py -q`
  - Passed: `182 passed, 61 subtests passed`
- `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm lut_cell_replication_v1 --filter rosetta_3d-rendering --max-dcps 1 --compile-worker always`
  - First sandbox run compiled the RapidWright worker, then Vivado failed before startup with the known `load_features` issue (`Vivado opens: 0`, `RW reloads: 0`).
  - Outside-sandbox rerun passed the benchmark harness and compiled the worker again.

## Benchmark Evidence
- Successful outside-sandbox smoke output:
  - Records: `tools/phase6/outputs/phase6_recipe_benchmark_20260513T183830836857Z.json`
  - Summary: `tools/phase6/outputs/phase6_recipe_benchmark_20260513T183830836857Z.md`
  - Timeline: `tools/phase6/outputs/20260513T183830836857Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/timeline.md`
  - Plan log: `tools/phase6/outputs/20260513T183830836857Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Outcome: harness `succeeded`, `candidate_count=1`, `promoted_count=0`, stop reason `iteration_bound`.
- Evidence-backed rejection:
  - `lut_boundary_precheck_calls=20`
  - `lut_boundary_precheck_rejected=20`
  - `lut_boundary_precheck_status=rejected`
  - `lut_boundary_precheck_decision=lut_boundary_precheck_reject_control_like_input`
  - `lut_boundary_precheck_rejection_reason=lut_input_boundary_control_like`
  - `lut_partition_count=0`
  - `partitions_searched=0`
  - `lut_placement_index_build_calls=0`
  - `lut_placement_alternative_search_calls=0`
  - `placement_targets_searched=0`
  - `candidate_topologies_evaluated=0`

## Open Risks
- The precheck intentionally follows the same connected LUT input enumeration used by the existing target-aware boundary evidence, so it does not expand logical-only input discovery in this seam.
- The plan-level generic rejection can still be dominated by other source/sink reasons when their counts are higher; the LUT search summary and rejected-candidate samples carry the specific precheck evidence.

## Next Small Task
- Use the next forced-LUT benchmark batch to compare planning time and no-plan reason distributions now that target-independent boundary rejects skip placement and scoring entirely.
