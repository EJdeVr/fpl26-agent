# P2 phase exit signoff

## Scope completed
- Persistent Java RapidWright worker is available through the Python `RwWorkerClient` and the production CLI baseline path.
- Default config now carries the compiled worker classes and the RapidWright standalone jar via the `rapidwright` classpath discovery entry.
- `CheckpointManager.reload_engines(...)` synchronizes Vivado and RapidWright from the same authoritative `official_output.dcp` and rejects path, byte-count, or SHA-256 drift.
- Java worker requests validate protocol `schema_version == 1`, require `params`, and read checkpoint path fields from `params` only.
- P2 DTO mirrors use the documented nested checkpoint shape in Python and Java.
- Service shells remain placeholders only; no Phase 3 feature extraction, policy, recipe, history, promotion gate, or schema work was added.

## QA fixes closed
- Added negative coverage for same hash/size with a different RW `current_path`.
- Wired `run_optimizer()` through the production RW worker factory instead of leaving synchronization only in injected tests.
- Added default-config worker launch coverage when Java and RapidWright are available.
- Added malformed Java worker request coverage for schema mismatch and missing `params`.
- Added a Tcl helper contract test for route, hold, and pulse-width failure extraction; it skips when `tclsh` is not available.
- Added a comment documenting why the real Vivado smoke test is opt-in and may skip/fail in sandboxed subprocess environments.

## Tests run
- `$env:PYTHONPATH='src'; python -m unittest tests.unit.test_checkpoint_manager tests.unit.test_config tests.unit.test_main tests.unit.test_p2_dto_mirrors tests.unit.test_rw_worker_client` -> passed, 27 tests.
- `$env:PYTHONPATH='src'; python -m unittest tests.integration.test_fast_gate_tcl_contract` -> skipped, 1 test, because `tclsh` is not available in this sandbox path.
- `$env:PYTHONPATH='src'; python -m unittest tests.integration.test_rw_worker_lifecycle tests.integration.test_rw_worker_checkpoint_roundtrip tests.integration.test_controller_baseline` -> passed, 8 tests.
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/unit` -> passed, 45 tests.
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/golden` -> passed, 2 tests.
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/integration` -> passed, 11 tests, 2 skipped.

## Remaining human checkpoint
- The opt-in real Vivado smoke remains environment-dependent. The user reported it passes from their normal PowerShell session; Codex sandbox subprocess startup previously failed inside Vivado feature loading before repo code opened a DCP.
- P2 brief still calls for read-only reviewer and human signoff before merge.
