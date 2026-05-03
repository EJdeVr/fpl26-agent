# P3 path spread bounding-box fix handoff

## Scope completed
- Fixed `path_spread_tiles_mean` and `path_spread_tiles_max` to represent critical-path physical footprint.
- Worker spread is now per-critical-path bounding-box span in tile units, aggregated as mean/max.
- Missing or unplaced path evidence remains deterministic: no tiles means span `0`.

## Compatibility note
- This follows the source PDF compact-state wording: "Path spread, bounding-box size, and clock-region span."
- It is also compatible with the official `analyze_critical_path_spread` primitive at the feature-intent level: both use critical path physical tile evidence to estimate spread. This implementation stores the bbox footprint rather than only adjacent sequential hops because the FeatureSnapshot field names are `path_spread_tiles_*`.

## Files changed
- `java/rw_worker/src/main/java/com/fpl26/rw/TimingGraphService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/GeometryService.java`
- `tests/unit/test_worker_feature_source.py`
- `tests/unit/test_feature_modules.py`
- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/test_inventory.md`
- `docs/codex/handoffs/intra_phase/P3_fix_path_spread_bbox_2026-05-02.md`

## Tests run
- `$env:PYTHONPATH='src'; python -m unittest tests.unit.test_worker_feature_source tests.unit.test_feature_modules` -> passed, 17 tests.
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/unit` -> passed, 83 tests.
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/golden` -> passed, 10 tests.
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/integration` -> passed, 14 tests, 2 skipped.

## External-tool limits and remaining risks
- No live Vivado smoke was run in this seam; integration coverage used the existing captured contest-path fixtures and real RapidWright worker.
- Spread is a feature/ranking support value only. Vivado remains timing/signoff truth.
