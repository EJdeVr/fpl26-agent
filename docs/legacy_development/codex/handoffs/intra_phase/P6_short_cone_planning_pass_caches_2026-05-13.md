# P6 short-cone planning-pass caches handoff

## Scope Completed
- Started from clean checkpoint `132fb20` (`Fix short-cone LUT output net wiring`).
- Added planning-pass scoped caches inside `ClusteredReplicationService.planClusteredReplicationCandidate(...)`.
- Cached recovered sinks by `(sourceCellName, sourceNetName)`.
- Cached short-cone discovery by `(sourceCellName, sourceNetName, maxConeCells, maxConeDepth)`.
- Kept caches local to one immutable RapidWright planning call; nothing is worker-global and nothing persists across DCP loads.
- Preserved planner logic for scoring, source classification, partitioning, placement, apply, and certificates.

## Code Changes
- `SinkRecoveryCache` wraps `recoverSourceNetSinks(...)`, records hit/miss counters, and returns defensive `RecoveredSinkSet` copies.
- `ShortConeDiscoveryCache` wraps `ShortConeReplication.discoverShortCone(...)`, records hit/miss/key-count counters, and returns defensive `ShortConeModel` copies.
- LUT source-fact recovery now routes through the shared sink-recovery cache, while retaining the existing LUT source-fact cache and diagnostics.
- Short-cone planning still runs the same discovery rejection, source-class rejection, boundary evidence, placement, scoring, TimingModel ranking, and candidate selection flow after the cached model is returned.

## Diagnostics Added
- `sink_recovery_cache_hits`
- `sink_recovery_cache_misses`
- `short_cone_discovery_cache_hits`
- `short_cone_discovery_cache_misses`
- `short_cone_discovery_cache_key_count`

These appear in short-cone search summaries and shared runtime counters.

## Verification
- Requested unit slice:
  - `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py -q`
  - Passed: `155 passed, 45 subtests passed`
- Extra Java compile-oriented check:
  - `python -m pytest tests/integration/test_rw_worker_clustered_replication_contract.py -q`
  - Passed: `11 passed, 1 skipped, 13 subtests passed`
  - This also compiled the Java worker through the existing `javac`/RapidWright harness path.
  - The synthetic short-cone placement fixture was refreshed to the current contract shape with `replica_id=replica_0`, matching `cone_copy_id`, `cone_cell_id`, and `source_cell` so the harness reaches the intended identity gate again.
- `git diff --check` passed, with only expected Windows line-ending notices.

## Behavior Notes
- Sink recovery errors are cached and reused as the same `RecoveredSinkSet` evidence.
- Short-cone discovery errors are cached and reused as the same `ShortConeModel` rejection evidence.
- Candidate rejection reason families remain routed through the existing `short_cone_discovery_failed`, source-class, boundary, placement, and score rejection paths.
- No TimingModel, Vivado, apply, or certificate semantics were changed.

## Open Risks
- A benchmark smoke was not requested for this cache seam. The next runtime benchmark should compare cache counters against repeated-source short-cone artifacts.

## Next Small Task
- Rerun a forced short-cone benchmark with repeated critical-path source entries and confirm `sink_recovery_cache_hits` and `short_cone_discovery_cache_hits` are nonzero while rejection/promotion decisions remain unchanged.
