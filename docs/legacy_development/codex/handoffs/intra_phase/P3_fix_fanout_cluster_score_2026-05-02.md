# P3 fanout cluster score fix handoff

## Scope completed
- Fixed `FeatureSnapshot.fanout_cluster_score` semantics for the worker-supported feature path.
- The critical-path population remains Vivado contest critical paths. RapidWright is used only to inspect physical sink tiles for critical high-fanout non-clock nets.
- The emitted JSON/schema key is unchanged. The value now measures sink-cluster separability instead of the fraction of top contest paths containing the hottest net.

## Formula and edge cases
- For each critical high-fanout non-clock net, collect placed sink pin tiles from RapidWright.
- Score the net as `mean_pairwise_sink_tile_manhattan_distance / sink_bounding_box_span`, bounded to `[0, 1]`.
- Average that score across critical hot nets.
- Deterministic degenerate cases return `0.0`: no hot nets, fewer than two placed sinks, or all placed sinks in one tile/location.

## Files changed
- `java/rw_worker/src/main/java/com/fpl26/rw/TimingGraphService.java`
- `tests/unit/test_worker_feature_source.py`
- `tests/integration/test_rw_worker_feature_snapshot.py`
- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/test_inventory.md`
- `docs/codex/handoffs/intra_phase/P3_fix_fanout_cluster_score_2026-05-02.md`

## Tests run
- `$env:PYTHONPATH='src'; python -m unittest tests.unit.test_worker_feature_source` -> passed, 7 tests.
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/unit` -> passed, 79 tests.
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/golden` -> passed, 9 tests.
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/integration` -> passed, 14 tests, 2 skipped.

## External-tool limits and remaining risks
- No live Vivado smoke was run in this seam; integration coverage uses the existing captured contest-path fixtures and the real RapidWright worker.
- The score intentionally avoids policy thresholds. It is a deterministic geometry feature, not an action admission rule.
