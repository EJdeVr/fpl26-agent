# P6 Short-Cone Sink-Cluster Placement - 2026-05-13

## Scope
- Moved short-cone planning from one local cone copy near source cells to shared `SinkPartitionPlan.candidatePartitions(...)`, so recovered atomic site-wire sink groups remain indivisible through the existing partition guard.
- Added cone-copy placement search in `PlacementSearch.findConePlacementTargetAlternativesNearSinkCluster(...)`: root cone cells are placed near moved sink-cluster centroids, upstream cone cells are placed near the chosen root/boundary side, and placement alternatives preserve LUT compatibility, empty-site policy, and duplicate site/BEL avoidance.
- Extended `PlacementTarget` with optional `cone_copy_id` and `cone_cell_id`; short-cone plan JSON now emits `replica_id`, `cone_copy_id`, `cone_cell_id`, `source_cell`, `site`, and `bel` for every cone-cell copy.
- Tightened Python recipe, Python client, and Java apply-plan validation so short-cone plans must cover `selected_replica_count * cone_cell_count` and every listed cone cell in every selected `replica_i` copy.
- Added short-cone plan metadata/evidence fields: `short_cone_sink_partition_strategy`, `short_cone_selected_partition_key`, `short_cone_placement_strategy`, `short_cone_selected_replica_count`, `short_cone_selected_moved_sink_count`, `short_cone_expected_placement_target_count`, and `short_cone_sink_cluster_placement_evidence`.

## Files Changed
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/PlacementSearch.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationModels.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/shortcone/ShortConeBoundaryPlanner.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/shortcone/ShortConeReplication.java`
- `src/fpl26_agent/recipes/clustered_replication.py`
- `src/fpl26_agent/sessions/rw_worker_client.py`
- `tests/unit/test_clustered_replication.py`
- `tests/unit/test_rw_worker_client.py`
- `tests/unit/test_worker_feature_source.py`
- `docs/codex/repo_map.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/test_inventory.md`

## Verification
- `.\gradlew -p java\rw_worker compileJava`
  - Not available in this checkout: no repo-root `gradlew`.
- `python -c "from pathlib import Path; from tests.integration.test_rw_worker_lifecycle import compile_worker; out=Path('tools/phase6/_work/rw_worker_compile_check_short_cone_sink_cluster'); out.mkdir(parents=True, exist_ok=True); compile_worker(out); print('javac_compile_ok', out.resolve())"`
  - Passed; Java worker sources compile through the existing integration `javac` helper.
- `python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py tests/unit/test_worker_feature_source.py -q`
  - Passed: 126 tests, 33 subtests.

## External References Checked
- RapidWright `Design` Javadoc was checked for `createAndPlaceCell(...)`, `placeCell(...)`, `getCells()`, and compatible-placement APIs while preserving the repo's existing conservative `Cell.getCompatiblePlacements(...)`/site-occupancy placement filters.

## Notes
- FF and LUT placement behavior was not changed.
- Short-cone apply behavior is intentionally not expanded to fully execute multiple cone copies in this seam; the plan/client contract and Java apply-plan validation now describe the copy-aware placement shape, while existing mutation code still has the prior one-copy implementation boundary.
- TimingModel evidence remains planner-only and is not used as certificate truth or Vivado signoff timing.

## Next Smallest Task
- Either add multi-copy short-cone apply support to consume the copy-aware placement plan, or gate selected short-cone plans to one copy until apply is intentionally upgraded. Keep certificate proof strict and do not relax boundary/source admission.
