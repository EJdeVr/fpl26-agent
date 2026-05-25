# P6 short-cone runtime instrumentation handoff

## Scope Completed
- Started from clean checkpoint `868d431` (`Bound short-cone discovery by depth before recursion`).
- Added scalar short-cone runtime diagnostics without changing planner behavior, scoring, placement, apply, or certificates.
- Timed actual short-cone discovery work on `ShortConeDiscoveryCache` misses.
- Timed existing source-classification, placement-search, and boundary-evidence calls in the short-cone planning branch.
- Added `short_cone_search_summary` counters/timings:
  - `sink_recovery_calls`
  - `sink_recovery_ms`
  - `short_cone_discovery_calls`
  - `short_cone_unique_discovery_keys`
  - `short_cone_discovery_ms`
  - `short_cone_source_classification_ms`
  - `short_cone_discovery_rejects_by_depth`
  - `short_cone_discovery_rejects_by_cell_cap`
  - `short_cone_pre_cone_rejects`
  - `short_cone_placement_search_calls`
  - `short_cone_placement_search_ms`
  - `short_cone_boundary_evidence_calls`
  - `short_cone_boundary_evidence_ms`
- Mirrored the same scalar hot-path diagnostics in `runtime_counters` for consistency with existing cache counters.
- Kept no-plan/forced short-cone errors emitting a top-level zero-candidate `short_cone_search_summary`.

## Behavior Preserved
- Discovery cache keys and defensive copies are unchanged.
- Discovery/source-class/boundary/scoring rejection flow is unchanged.
- Depth and cell-cap rejection reasons remain `max_cone_depth_exceeded` and `max_cone_cells_exceeded`; the new counters only classify those existing discovery outcomes.
- TimingModel remains comparative planner evidence only.
- No route/hold/pulse/equivalence/certificate gates were touched.

## Verification
- Requested unit slice:
  - `python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_worker_feature_source.py tests/unit/test_rw_worker_client.py -q`
  - Passed: `142 passed, 33 subtests passed`
- Java worker compile-oriented integration harness:
  - `python -m pytest tests/integration/test_rw_worker_clustered_replication_contract.py -q`
  - Passed: `11 passed, 1 skipped, 13 subtests passed`
- This checkout still has no repo-root `gradlew`, so the integration harness provided the Java compile proof.

## Open Risks
- This seam is diagnostics-only and did not run real forced short-cone benchmarks.
- The next benchmark pass should inspect the new counters to decide whether runtime is dominated by sink recovery, discovery, source classification, placement search, or boundary evidence.

## Next Small Task
- Run a forced `short_cone_replication_v1` benchmark smoke and compare the new `short_cone_search_summary` timing/counter fields across accepted and rejected outcomes.
