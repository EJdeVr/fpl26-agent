# P3 seam 3 handoff: Python feature modules and classifier

## Scope completed
- Added the Python `features/` package with deterministic calculator modules for baseline, path signature, fanout, detour, geometry, congestion, and pathology classification.
- Fixed design-scale bucketing as `small < 50k`, `medium < 200k`, `large < 750k`, and `huge >= 750k` using `lut_count + ff_count`.
- Added deterministic pathology classification from `FeatureSnapshot` plus `PolicyThresholds`.
- Added focused unit coverage for every introduced module and classifier behavior.

## Files changed
- `src/fpl26_agent/features/__init__.py`
- `src/fpl26_agent/features/baseline.py`
- `src/fpl26_agent/features/path_signature.py`
- `src/fpl26_agent/features/fanout.py`
- `src/fpl26_agent/features/detour.py`
- `src/fpl26_agent/features/geometry.py`
- `src/fpl26_agent/features/congestion.py`
- `src/fpl26_agent/features/pathology_classifier.py`
- `tests/unit/test_feature_modules.py`
- `docs/codex/interface_inventory.md`
- `docs/codex/module_ownership.md`
- `docs/codex/repo_map.md`
- `docs/codex/test_inventory.md`
- `docs/codex/assumptions_ledger.md`
- `docs/codex/open_issues_ledger.md`

## Tests run
- `$env:PYTHONPATH='src'; python -m unittest tests.unit.test_feature_modules tests.unit.test_feature_snapshot` -> passed, 7 tests.
- `$env:PYTHONPATH='src'; python -m py_compile src\fpl26_agent\features\baseline.py src\fpl26_agent\features\path_signature.py src\fpl26_agent\features\fanout.py src\fpl26_agent\features\detour.py src\fpl26_agent\features\geometry.py src\fpl26_agent\features\congestion.py src\fpl26_agent\features\pathology_classifier.py` -> passed.

## Boundary notes
- The classifier consumes an already-built `FeatureSnapshot` and thresholds only; it does not call Vivado, the RW worker, policy, recipes, or promotion gates.
- Geometry and detour modules compute analysis features only, not movement plans or site rankings.
- No cross-phase code was implemented.

## Open risks / next seam
- Seam 4 should add action presets and repeated-run/golden determinism wiring without turning presets into policy logic.
