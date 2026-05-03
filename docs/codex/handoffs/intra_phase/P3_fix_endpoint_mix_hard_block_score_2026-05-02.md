# P3 endpoint mix and hard-block score fix handoff

## Scope completed
- Fixed `block_endpoint_mix` to represent endpoint resource mix as CLB vs DSP/BRAM/URAM.
- Retired the worker/schema-visible `lut` endpoint-mix key in favor of `clb`; FF and LUT-like endpoint cells now contribute to `clb`.
- Fixed `hard_block_crossing_score` so it measures critical-path DSP/BRAM/URAM involvement instead of generic delay-heavy or IO-column traversal.

## Files changed
- `java/rw_worker/src/main/java/com/fpl26/rw/FeatureService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/GeometryService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/TimingGraphService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/dto/FeatureResponse.java`
- `schemas/feature_snapshot.schema.json`
- `src/fpl26_agent/features/snapshot.py`
- `src/fpl26_agent/sessions/rw_worker_client.py`
- focused unit/golden/integration tests under `tests/`
- `docs/codex/interface_inventory.md`, `docs/codex/dependency_map.md`, `docs/codex/test_inventory.md`

## Tests run
- `$env:PYTHONPATH='src'; python -m unittest tests.unit.test_worker_feature_source tests.unit.test_feature_modules tests.unit.test_rw_worker_client tests.unit.test_p2_dto_mirrors tests.golden.test_feature_snapshot_schema` -> passed, 35 tests.
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/unit` -> passed, 81 tests.
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/golden` -> passed, 9 tests.
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/integration` -> initially failed because `amd_mini-isp` now correctly reports nonzero `clb` endpoint mix; after updating the assertion, passed, 14 tests, 2 skipped.

## External-tool limits and remaining risks
- No live Vivado smoke was run in this seam; the integration suite used captured Vivado contest-path evidence with the real RapidWright worker.
- Endpoint mix ignores unclassified endpoint cells for the emitted fractions, so emitted category fractions sum to `1.0` when at least one endpoint falls into CLB/DSP/BRAM/URAM.
