# P6 Short-Cone Indexed Placement - 2026-05-15

## Scope

Implemented Prompt 19: route short-cone cone-cell placement through indexed/cached LUT placement lookup instead of repeated centroid all-site target materialization.

This is a runtime-only seam. It does not change short-cone discovery, source/boundary/path-impact admission, placement legality, ranking rules, TimingModel budgets, Vivado attempts, certificates, equivalence, route, hold, pulse, or promotion gates. Equivalent-driver sandbox policy is unchanged.

## Code Changes

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/PlacementSearch.java`
  - Added `ShortConeIndexedPlacementStats` and thread-scoped begin/end/current summary helpers.
  - Added `LutPlacementTargetIndex.forSourceRegion(...)` and `PlacementTargetIndexCache.lutForSourceRegion(...)`.
  - Region-scoped short-cone index keys append `target_region=<region>` so cone placement does not build unrelated clock-region target evidence.
  - Updated `conePlacementTargetsNearCentroid(...)` to use region-scoped LUT index lookup when a dominant target clock region exists.
  - Preserved the old centroid placement fallback when no target region is available.
  - Refreshed full BEL-local placement evidence on every returned indexed cone-cell target before scoring/apply.

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
  - Starts/ends short-cone indexed placement stats with the existing placement bucket/index planning-pass scopes.
  - Emits `short_cone_indexed_placement_summary` plus flat short-cone indexed placement fields in `short_cone_search_summary`.

- `tests/unit/test_worker_feature_source.py`
  - Added source coverage that short-cone cone-cell placement uses `LutPlacementTargetIndex.forSourceRegion(...)`, keeps the fallback path, records stats, and emits the new summary fields.

- `docs/codex/interface_inventory.md`
- `docs/codex/test_inventory.md`
  - Documented the region-scoped indexed placement contract and verification evidence.

## Root-Cause Note

An initial full-index implementation preserved the selected candidate but regressed short-cone placement search on `logicnets_jscl_2025.1` because it built all-region LUT indexes for sources that only needed one dominant clock region:

- interim run `20260515T182307701854Z`: same selected short-cone target, promoted, but short-cone placement search increased to `14577.827ms`.

The final implementation uses region-scoped LUT indexes. This keeps indexed reuse where applicable without materializing unrelated region evidence.

## Verification

Unit/source tests:

```text
python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py -q
188 passed, 47 subtests passed
```

Direct Java compile:

```text
javac -cp <discover_rapidwright_jar()> -d java/rw_worker/build/classes/java/main java/rw_worker/src/main/java/**/*.java
passed
```

## Focused Smoke

### logicnets_jscl_2025.1 mixed

- Run: `20260515T182957023822Z`
- Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter logicnets_jscl_2025.1 --max-dcps 1 --compile-worker always`
- Summary: `tools/phase6/outputs/20260515T182957023822Z/logicnets_jscl_2025.1/replicate.clustered.medium/summary.md`
- Timeline: `tools/phase6/outputs/20260515T182957023822Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/timeline.md`
- Plan: `tools/phase6/outputs/20260515T182957023822Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Apply: `tools/phase6/outputs/20260515T182957023822Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_apply_0001.json`
- Certificate: `tools/phase6/outputs/20260515T182957023822Z/logicnets_jscl_2025.1/replicate.clustered.medium/artifacts/runs/logicnets_jscl_2025.1/20260515T182957023822Z_replicate.clustered.medium/0001_0001_replicate-clustered-medium.replication_certificate.json`
- Result: promoted `short_cone_replication_v1`, same selected source `layer0_inst/layer0_N25_inst/data_out[76]_i_19`, same target `SLICE_X39Y275/B6LUT`, same final rank `1`, same geometry rank `13`.
- Fmax: `403.551251 -> 404.530744 MHz`, delta `+0.979493 MHz`.
- Gates: route clean, hold clean (`hold_wns_ns=0.077`), pulse-width clean, certificate equivalence PASS.
- Vivado opens/RW reloads: `2/2`, unchanged.

Runtime comparison against baseline `20260515T154753817002Z`:

- `rw_clustered_replication_plan`: `126.959s -> 63.894s`
- `short_cone_placement_search_ms`: `756.794ms -> 342.2867ms`
- `short_cone_cone_cell_placement_search_ms`: `342.267ms`
- `short_cone_indexed_placement_enabled`: `true`
- `short_cone_cone_cell_placement_index_misses`: `2`
- `short_cone_cone_cell_placement_index_hits`: `0`
- `short_cone_cone_cell_fallback_search_used`: `false`
- Placement targets remained bounded: rejected `210134 -> 93262`, considered `4057704 -> 2385536`.

The zero short-cone hit count is expected for this DCP because the two short-cone index builds use distinct source/region signatures. The runtime win comes from region-scoped indexed materialization and avoiding unrelated-region target evidence.

## Notes

- Full-index short-cone placement was explicitly not kept because it would be a runtime regression.
- Region-scoped indexing changes only evidence materialization volume, not target legality or ranking.
- The unrelated pre-existing worktree change in `docs/codex/phase_briefs/P7_detour_move.md` was not touched.
