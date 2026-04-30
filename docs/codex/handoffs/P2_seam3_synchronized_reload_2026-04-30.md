# P2 seam 3 synchronized reload handoff

## Scope completed
- Added `CheckpointIdentity` with path, byte count, and SHA-256 file identity.
- Extended `CheckpointManager` with `reload_engines(...)`.
- `promote(..., rw_worker=...)` and `rollback(..., rw_worker=...)` now force Vivado and RW reload from the same `official_output.dcp`.
- RW reload metadata is checked against disk identity; mismatch raises a boundary error.
- Baseline controller accepts an optional RW worker factory and uses synchronized reload when provided.

## Boundary notes
- SHA-256 identity proves file agreement only; it is not logical equivalence and not Vivado signoff.
- Vivado proof in this seam is the explicit `open_checkpoint` call to the fingerprinted path; Vivado-side report/fingerprint extraction is not added.
- Promotion/equivalence gates remain out of scope.

## Commands/tests run
- `$env:PYTHONPATH='src'; python -m unittest tests.unit.test_checkpoint_manager tests.integration.test_controller_baseline` -> passed, 11 tests.
- `$env:PYTHONPATH='src'; python -m unittest tests.integration.test_rw_worker_checkpoint_roundtrip` -> passed, 2 tests.
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/unit` -> passed, 41 tests.
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/golden` -> passed, 2 tests.
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/integration` -> passed, 8 tests, 1 skipped.

## Next smallest bounded task
- P2 seam 4: freeze admitted DTO/service shells and add negative boundary tests without introducing Phase 3 feature extraction.
