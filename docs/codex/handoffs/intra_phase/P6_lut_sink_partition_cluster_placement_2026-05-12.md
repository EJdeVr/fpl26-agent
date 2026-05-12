# P6 LUT Sink Partition Cluster Placement - 2026-05-12

## Scope
- Generalized the FF sink partition model so LUT replication can reuse the same exact original/moved/remaining sink grouping machinery.
- Added LUT placement search near moved sink clusters instead of defaulting to source-near placement.
- Updated LUT planning to emit selected sink partition and placement target evidence based on moved sink groups.
- Kept LUT apply/certificate behavior intentionally non-production until the rich post-apply LUT proof seam is implemented.

## Files Changed
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/SinkPartitioning.java`
  - New shared home for `SinkPartitionPlan` and generic partition helpers.
  - Preserves existing partition ordering and JSON-facing cluster output.
  - Retains `ffCandidatePartitions(...)` compatibility wrappers while adding generic `candidatePartitions(...)`.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfSinkPartitioner.java`
  - Reduced to an FF wrapper around shared `SinkPartitioning`.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfDriverFanoutReplication.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfReplicationScoring.java`
  - Updated FF code to import/use the shared `SinkPartitionPlan`.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/PlacementSearch.java`
  - Added `findLutPlacementTargetsNearSinkCluster(...)`.
  - Added `findLutPlacementTargetAlternatives(...)`.
  - LUT placement now uses sink centroid, dominant clock region, compatible LUT site/BEL targets, `only_use_empty_sites`, and duplicate target avoidance.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
  - LUT planning now enumerates shared candidate sink partitions.
  - LUT placement targets are chosen near moved replica sink groups.
  - Plan metadata records `shared_sink_partitioning_v1`, `sink_cluster_lut_placement_v1`, `lut_sink_partition_strategy`, and exact planned placement targets.
- `tests/unit/test_worker_feature_source.py`
  - Updated FF source-structure expectations for shared partitioning.
  - Added LUT shared partitioning and cluster-placement source coverage.

## Validation
- Python:
  - `python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_worker_feature_source.py -q`
  - Result: `116 passed, 43 subtests passed`
- Java:
  - Direct `javac` compile over all RW worker Java sources with local RapidWright jar.
  - Result: passed when run with filesystem access to the local RapidWright jar.
  - Temporary compile output under `tools/phase6/tmp/lut_cluster_partition_compile` was removed.

## Behavior Notes
- FF behavior should be preserved: the same partition logic moved to a shared class, and FF still calls the same algorithm through the shared model.
- LUT planning now uses moved sink groups for placement target selection, but it is still not production-promotable because the Java LUT apply path has not yet been upgraded to emit the rich LUT post-apply certificate proof.
- The old source-near `findEmptyLutPlacementTarget(...)` remains for compatibility, but clustered LUT planning no longer uses it for selected replica placement.

## Next Smallest Seam
Upgrade LUT apply/post-apply proof:
- controlled multi-replica LUT clone applier,
- exact source output pin proof,
- replica INIT and pin-mapping proof,
- boundary input net preservation proof,
- exact output sink repartition proof,
- rich `lut_cell_clone_v1` certificate emission.
