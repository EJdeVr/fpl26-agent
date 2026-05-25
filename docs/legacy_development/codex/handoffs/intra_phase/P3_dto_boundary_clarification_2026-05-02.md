# P3 DTO boundary clarification handoff

## Scope completed
- Clarified Java `FeatureResponse` as a RapidWright worker support response, not the full PDF/policy `FeatureSnapshot`.
- Added the same clarification to the Python DTO mirror.
- Updated DTO tests to assert worker support fields and final Python `FeatureSnapshot` ownership separately.
- Preserved wire compatibility and field names.

## Files changed
- `java/rw_worker/src/main/java/com/fpl26/rw/dto/FeatureResponse.java`
- `src/fpl26_agent/types.py`
- `tests/unit/test_p2_dto_mirrors.py`
- `docs/codex/interface_inventory.md`
- `docs/codex/test_inventory.md`
- `docs/codex/handoffs/intra_phase/P3_dto_boundary_clarification_2026-05-02.md`

## Tests run
- `$env:PYTHONPATH='src'; python -m unittest tests.unit.test_p2_dto_mirrors` -> passed, 3 tests.
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/unit` -> passed, 89 tests.
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/golden` -> passed, 10 tests.

## External-tool limits and remaining risks
- Integration tests were not needed for this documentation/test-only boundary clarification beyond unit/golden DTO/schema checks.
- No serialization key changed.
