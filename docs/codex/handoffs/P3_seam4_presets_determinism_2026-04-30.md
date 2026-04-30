# P3 seam 4 handoff: presets and determinism

## Scope completed
- Added `configs/action_presets.yaml` as declarative action preset data only.
- Added unit coverage that verifies preset shape and action-ID alignment without admitting or ranking actions.
- Added golden determinism coverage for high-fanout and detour-heavy classified `FeatureSnapshot` examples.
- Added active threshold logging at CLI startup using `PolicyThresholds.to_dict()`.

## Scope exceptions used
- The user approved intra-phase cross-seam implementation when needed. This seam touched `src/fpl26_agent/main.py` only to log active P3 thresholds; no controller decision, policy, recipe, promotion, benchmark override, or LLM behavior was added.

## Files changed
- `configs/action_presets.yaml`
- `src/fpl26_agent/main.py`
- `tests/unit/test_action_presets.py`
- `tests/unit/test_main.py`
- `tests/golden/test_feature_snapshot_determinism.py`
- `docs/codex/interface_inventory.md`
- `docs/codex/repo_map.md`
- `docs/codex/test_inventory.md`

## Tests run
- `$env:PYTHONPATH='src'; python -m unittest tests.unit.test_action_presets` -> passed, 1 test.
- `$env:PYTHONPATH='src'; python -m unittest tests.golden.test_feature_snapshot_determinism tests.golden.test_feature_snapshot_schema` -> passed, 4 tests.
- `$env:PYTHONPATH='src'; python -m unittest tests.unit.test_action_presets tests.unit.test_main` -> passed, 4 tests.
- `$env:PYTHONPATH='src'; python -m py_compile src\fpl26_agent\main.py` -> passed.

## Boundary notes
- `configs/action_presets.yaml` is data, not policy logic.
- Active threshold logging records configured values but does not interpret thresholds for action admission.

## Open risks / next seam
- Phase-exit verification should run the broader unit/golden/integration suites and confirm no P4+ behavior leaked into P3.
