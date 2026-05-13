# P6 LUT Placement Index - 2026-05-13

## Context
- Goal: reduce `lut_cell_replication_v1` planning runtime by avoiding repeated all-site scans during LUT placement target lookup.
- Prior state: FF replication already had `PlacementSearch.FfPlacementTargetIndex`; LUT placement repeatedly searched/sorted compatible sites for each partition/alternative.
- Planner philosophy preserved: hard legality filters first, cheap geometry ranking next, bounded TimingModel only for surviving candidates, and Vivado remains final truth.

## Implementation
- Added `PlacementSearch.LutPlacementTargetIndex` beside the existing FF index. FF behavior was not changed.
- The LUT index is built once per source LUT planning pass and groups legal compatible targets by clock region.
- The index applies LUT physical-family compatibility, site/BEL compatibility, source-site exclusion, duplicate placement-key filtering, `only_use_empty_sites`, and initial `PlacementTarget.isUsableFor(...)` screening.
- Indexed lookups return nearest targets to the sink-cluster centroid with deterministic ordering: Manhattan distance first, then placement key.
- Existing non-indexed LUT helper signatures remain available as fallbacks.
- `ClusteredReplicationService` now routes LUT planning through the per-source index and records counters/evidence in the LUT search summary:
  - `lut_placement_index_target_count`
  - `lut_placement_index_regions`
  - `lut_placement_search_mode: indexed_by_region`
  - build/search call, result, and elapsed-time counters.
- Apply-side target usability revalidation remains in place before `design.createAndPlaceCell(...)`.

## Files Changed
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/PlacementSearch.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
- `tests/unit/test_worker_feature_source.py`
- `docs/codex/repo_map.md`
- `docs/codex/test_inventory.md`

## Verification
- `python -c "from pathlib import Path; from tests.integration.test_rw_worker_lifecycle import compile_worker; p=Path('tools/phase6/tmp/lut_index_compile/rw_worker_classes'); p.mkdir(parents=True, exist_ok=True); compile_worker(p); print('javac_compile_ok', p.resolve())"` -> passed.
- `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py -q` -> passed, 134 tests and 33 subtests.
- Requested benchmark smoke first failed in the sandbox before Vivado startup with the known `load_features` user-app startup issue.
- Reran the requested smoke outside the sandbox with approval:
  - Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm lut_cell_replication_v1 --filter vtr_mcml --max-dcps 1 --compile-worker always`
  - Run id: `20260513T180510148366Z`
  - Scenario/design: `vtr_mcml_2025.1` / `replicate.clustered.medium`
  - Outcome: benchmark command succeeded; candidate rejected, no promotion.
  - Stop reason: `iteration_bound`
  - Rejection reason: `route_repair_changed_criticality_unfavorably`
  - Contest before: Fmax `62.247121 MHz`, WNS `-14.527 ns`
  - Contest after: Fmax `61.839095 MHz`, WNS `-14.633 ns`
  - Delta: Fmax `-0.408026 MHz`, WNS `-0.106 ns`
  - Fast gate passed route/hold/pulse; equivalence was not run because the candidate was rejected for regression/no gain.

## Artifact Evidence
- Timeline: `tools/phase6/outputs/20260513T180510148366Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/timeline.md`
- Plan artifact: `tools/phase6/outputs/20260513T180510148366Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Extracted plan counters:
  - `SearchMode: indexed_by_region`
  - `PlacementTargets: 5760`
  - `IndexBuilds: 120`
  - `IndexTargets: 46294080`
  - `IndexRegions: 3600`
  - `AltSearchMs: 107.8739`
  - `IndexBuildMs: 22232.678`
- Interpretation: all-site scanning is now concentrated in per-source index builds. The 320 LUT placement alternative searches used the indexed path and took about 108 ms total.

## Remaining Risks
- This is a runtime optimization, not a scoring or timing-semantics change. Equivalent ordering can differ only where previous tie ordering was under-specified.
- The benchmark smoke reached mutation and fast-gate, but rejected after route repair worsened contest timing. That is an evidence-backed rejection, not a promotion.
- A future runtime pass could cache compatible target sets across sources with identical LUT physical family and `only_use_empty_sites`, but this handoff intentionally stays at the requested per-source/per-planning-pass index boundary.
