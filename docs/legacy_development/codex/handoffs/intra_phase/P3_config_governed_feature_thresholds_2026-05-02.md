# P3 config-governed feature thresholds handoff

## Scope completed
- Moved design-scale bucket boundaries into typed `feature_extraction.design_scale` config.
- Moved the route-fragility detour-ratio cutoff into typed `feature_extraction.route_fragility_detour_ratio_min` config.
- Preserved current defaults: design size is `lut_count + ff_count`, with 50k/200k/750k boundaries, and route fragility counts nets with detour ratio greater than `1.0`.
- Passed the route-fragility cutoff to the Java worker and made the worker reject invalid values.

## Constants intentionally left in code
- Pure arithmetic and normalization constants remain local: `0.0`/`1.0` bounds, pairwise-distance averaging, and bbox-span arithmetic. These are mathematical guardrails rather than policy thresholds.

## Files changed
- `configs/default.yaml`
- `src/fpl26_agent/config.py`
- `src/fpl26_agent/features/baseline.py`
- `src/fpl26_agent/features/snapshot.py`
- `src/fpl26_agent/controller.py`
- `src/fpl26_agent/sessions/rw_worker_client.py`
- `java/rw_worker/src/main/java/com/fpl26/rw/FeatureService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/GeometryService.java`
- config fixtures and focused unit/integration tests
- `docs/codex/interface_inventory.md`, `docs/codex/dependency_map.md`, `docs/codex/test_inventory.md`, `docs/codex/open_issues_ledger.md`

## Tests run
- `$env:PYTHONPATH='src'; python -m unittest tests.unit.test_config tests.unit.test_rw_worker_client tests.unit.test_feature_modules tests.unit.test_feature_snapshot_pipeline tests.unit.test_worker_feature_source` -> passed, 44 tests.
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/unit` -> passed, 84 tests.
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/golden` -> passed, 10 tests.
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/integration` -> passed, 14 tests, 2 skipped.

## External-tool limits and remaining risks
- No live Vivado smoke was run in this seam; Java worker behavior is covered through the existing integration suite and source regression tests.
- Benchmark-specific override plumbing remains a separate approved prompt in `CHANGES.txt`.
