# P2 seam 2 DcpStore and checkpoint I/O handoff

## Scope completed
- Added worker-side `DcpStore` and `CheckpointService`.
- Extended `RWWorkerClient` with `read_checkpoint`, `write_checkpoint`, `reload_from`, and `clone_to_scratch`.
- Extended `RwWorkerServer` to dispatch checkpoint methods over the existing `stdio-json-v1` transport.
- Proved a single warm worker can load a real DCP with RapidWright `Design.readCheckpoint`, write it to a new path with `Design.writeCheckpoint`, reload from that path, and clone to scratch without process restart.

## Boundary notes
- This seam intentionally does not implement synchronized Vivado/RapidWright rollback; P2 seam 3 owns that.
- This seam intentionally does not define the final checkpoint fingerprint method; byte count/generation metadata is operational metadata only.
- `DcpStore` is now a resident RapidWright `Design` holder. It still does not claim Vivado legality, feature extraction, or signoff truth.
- Tests add the pip-installed RapidWright standalone jar to the Java classpath and override `APPDATA` / `LOCALAPPDATA` / `user.home` to keep RapidWright support-data writes in ignored test scratch.
- Python sends absolute POSIX-style paths; Java normalizes them with `Path.of(...).toAbsolutePath().normalize()`.

## Files changed
- `src/fpl26_agent/sessions/rw_worker_client.py`
- `java/rw_worker/src/main/java/com/fpl26/rw/RwWorkerServer.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/DcpStore.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/CheckpointService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/JsonSupport.java`
- `tests/unit/test_rw_worker_client.py`
- `tests/integration/test_rw_worker_lifecycle.py`
- `tests/integration/test_rw_worker_checkpoint_roundtrip.py`
- `README.md`
- relevant `docs/codex/` memory artifacts

## Commands/tests run
- `$env:PYTHONPATH='src'; python -m unittest tests.unit.test_rw_worker_client` -> passed, 7 tests.
- `$env:PYTHONPATH='src'; python -m unittest tests.unit.test_rw_worker_client tests.integration.test_rw_worker_lifecycle tests.integration.test_rw_worker_checkpoint_roundtrip` -> passed, 11 tests.
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/unit` -> passed, 38 tests.
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/golden` -> passed, 2 tests.
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/integration` -> passed, 7 tests, 1 skipped.

## Next smallest bounded task
- P2 seam 3: extend checkpoint synchronization so controller/checkpoint manager can force both Vivado and the RW worker back to the same explicit checkpoint after rollback/promotion.
