# P3 benchmark override config handoff

## Scope completed
- Added schema-versioned `configs/public_benchmarks.yaml` as a prompt-approved P3 phase-alignment exception.
- `load_config(..., benchmark_id=...)` now merges a matching benchmark override into defaults before typed validation.
- Overrides support `policy` and `feature_extraction` thresholds, including design-scale thresholds.
- Unknown benchmark IDs keep default behavior unchanged.
- CLI startup logs benchmark ID, override path, whether an override applied, and the active merged threshold blocks.

## Files changed
- `configs/public_benchmarks.yaml`
- `src/fpl26_agent/config.py`
- `src/fpl26_agent/main.py`
- `tests/unit/test_config.py`
- `tests/unit/test_main.py`
- `tests/unit/fixtures/benchmark_overrides_*.yaml`
- `docs/codex/interface_inventory.md`
- `docs/codex/open_issues_ledger.md`
- `docs/codex/repo_map.md`
- `docs/codex/test_inventory.md`

## Tests run
- `$env:PYTHONPATH='src'; python -m unittest tests.unit.test_config tests.unit.test_main` -> passed, 13 tests.
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/unit` -> passed, 88 tests.
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/golden` -> passed, 10 tests.
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/integration` -> passed, 14 tests, 2 skipped.

## External-tool limits and remaining risks
- No live Vivado smoke was run; this seam is config loading/logging only.
- The example benchmark entry is intentionally inert (`example_benchmark`) so public benchmark behavior is unchanged until a real benchmark ID entry is added.
- `benchmark_id` is still derived as `Path(input_dcp).stem`; richer contest benchmark identity remains later-phase work.
