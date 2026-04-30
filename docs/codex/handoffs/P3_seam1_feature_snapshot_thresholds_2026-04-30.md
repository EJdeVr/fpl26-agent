# P3 seam 1 handoff: FeatureSnapshot schema and thresholds

## Scope completed
- Added the Phase 3 `FeatureSnapshot` dataclass and `schemas/feature_snapshot.schema.json`.
- Added the complete P3-required `policy.*` threshold block to `configs/default.yaml`.
- Exposed thresholds as typed `PolicyThresholds` through `AgentConfig.policy`.
- Added focused unit and golden coverage for threshold parsing, missing-threshold rejection, snapshot serialization, schema validation, and invalid pathology rejection.

## Files changed
- `configs/default.yaml`
- `schemas/feature_snapshot.schema.json`
- `src/fpl26_agent/config.py`
- `src/fpl26_agent/types.py`
- `tests/unit/test_config.py`
- `tests/unit/test_feature_snapshot.py`
- `tests/unit/fixtures/valid_config.yaml`
- `tests/unit/fixtures/invalid_config_missing_policy_key.yaml`
- `tests/golden/test_feature_snapshot_schema.py`
- `docs/codex/interface_inventory.md`
- `docs/codex/test_inventory.md`
- `docs/codex/repo_map.md`
- `docs/codex/open_issues_ledger.md`

## Tests run
- `$env:PYTHONPATH='src'; python -m unittest tests.unit.test_config tests.unit.test_feature_snapshot` -> passed, 6 tests.
- `$env:PYTHONPATH='src'; python -m unittest tests.golden.test_feature_snapshot_schema` -> passed, 2 tests.

## Decisions recorded
- `block_endpoint_mix` is a compact JSON object with numeric values keyed by endpoint/block category.
- `hold_margin_min_ns` is nullable until a later P3 seam wires an authoritative cheap source; `null` does not imply hold-clean.
- `PolicyThresholds.to_dict()` is the active-threshold representation to log in later run-record wiring.

## Open risks / next seam
- Exact `DesignScale` bucketing remains open for later P3 feature-helper work.
- Seam 2 should implement worker-side feature DTO/service plumbing without adding policy, recipes, promotion gates, or signoff logic to Java.
