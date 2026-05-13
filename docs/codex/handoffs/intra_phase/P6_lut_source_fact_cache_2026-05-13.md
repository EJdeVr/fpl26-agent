# P6 LUT source fact cache handoff

## Scope Completed
- Added a per-planning-pass `LutSourceFactCache` inside `ClusteredReplicationService.planClusteredReplicationCandidate(...)`.
- Cached only immutable LUT source facts for one planning request: name-only and recovered-sink `LutSourceClassEvidence`, `RecoveredSinkSet`, connected LUT input pin names, and target-independent `LutBoundaryPrecheck`.
- Kept target-dependent facts uncached: placement targets, full target-aware boundary evidence, TimingModel estimates, candidate scores, and final selected plan state.
- Added overloads in `LutBoundaryPlanner` so cached connected input pin names can feed both the precheck and full target-aware boundary evidence without repeated input discovery.
- Added LUT search diagnostics for `lut_source_fact_cache_hits`, `lut_source_fact_cache_misses`, `lut_source_fact_cache_size`, and sampled `lut_source_fact_cache_evidence`.

## Files Changed
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/lut/LutBoundaryPlanner.java`
- `tests/unit/test_worker_feature_source.py`
- `docs/codex/test_inventory.md`
- `docs/codex/handoffs/intra_phase/P6_lut_source_fact_cache_2026-05-13.md`

## Verification
- `python -m pytest tests/unit/test_worker_feature_source.py -q`
  - Passed: `82 passed, 6 subtests passed`
- `git -c safe.directory=C:/fpl26/THESIS/fpl26-agent diff --check`
  - Passed with only CRLF normalization warnings.
- `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py -q`
  - Passed: `138 passed, 33 subtests passed`
- `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm lut_cell_replication_v1 --filter vtr_mcml --max-dcps 1 --compile-worker always`
  - First sandbox run compiled the RapidWright worker, then Vivado failed before startup with the known `load_features` issue (`Vivado opens: 0`, `RW reloads: 0`).
  - Outside-sandbox rerun passed the benchmark harness and compiled the worker again.

## Benchmark Evidence
- Successful outside-sandbox smoke output:
  - Records: `tools/phase6/outputs/phase6_recipe_benchmark_20260513T185315711553Z.json`
  - Summary: `tools/phase6/outputs/phase6_recipe_benchmark_20260513T185315711553Z.md`
  - Timeline: `tools/phase6/outputs/20260513T185315711553Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/timeline.md`
  - Plan log: `tools/phase6/outputs/20260513T185315711553Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Outcome: harness `succeeded`, `candidate_count=1`, `promoted_count=0`, stop reason `iteration_bound`.
- Cache evidence:
  - `lut_source_fact_cache_hits=418`
  - `lut_source_fact_cache_misses=22`
  - `lut_source_fact_cache_size=22`
  - `lut_source_fact_cache_evidence` sampled 8 events.
- Candidate-search evidence:
  - `lut_boundary_precheck_calls=120`
  - `lut_boundary_precheck_rejected=0`
  - `lut_partition_count=320`
  - `lut_candidate_topology_budget=24`
  - `lut_candidate_topologies_evaluated=24`
  - `lut_candidate_topologies_budget_capped=320`
  - `lut_placement_index_build_calls=120`
  - `lut_placement_alternative_search_calls=3`
- Evidence-backed rejection:
  - Candidate rejected with `rw_timing_estimate_boundary_cost_exceeds_output_savings`.
  - No promotion was made because the surviving candidate was pruned/rejected by approximate TimingModel evidence before mutation.

## Open Risks
- The cache is intentionally local to one `planClusteredReplicationCandidate(...)` invocation and should not be lifted to service state without a fresh DCP/reload invalidation design.
- Cache hit evidence is sampled at lookup time; richer source/precheck details continue to appear through the existing classifier/precheck/rejection evidence streams.

## Next Small Task
- Compare plan time and sink-recovery counters across a small forced-LUT batch now that repeated critical-path entries for the same source reuse immutable source facts.
