# P2 seam 1 worker bootstrap and client lifecycle handoff

## Scope completed
- Added the Phase 2 seam 1 RapidWright worker lifecycle boundary only.
- Python can start a persistent local Java worker, send bounded line-delimited JSON requests over stdin/stdout, validate response shape and request IDs, health-check the worker, and shut it down.
- Java `RwWorkerServer` implements only `health` and `shutdown`; no DCP I/O, feature extraction, edit planning, checkpoint fingerprinting, or DTO mirrors were added.
- Config now has `rw_worker.*` launch keys.

## Files changed
- `src/fpl26_agent/sessions/rw_worker_client.py`
- `java/rw_worker/build.gradle`
- `java/rw_worker/src/main/java/com/fpl26/rw/RwWorkerServer.java`
- `src/fpl26_agent/config.py`
- `configs/default.yaml`
- `tests/unit/test_config.py`
- `tests/unit/test_checkpoint_manager.py`
- `tests/unit/test_rw_worker_client.py`
- `tests/unit/fixtures/valid_config.yaml`
- `tests/integration/test_controller_baseline.py`
- `tests/integration/test_rw_worker_lifecycle.py`
- `README.md`
- relevant `docs/codex/` memory artifacts

## Commands/tests run
- `$env:PYTHONPATH='src'; python -m unittest tests.unit.test_config tests.unit.test_rw_worker_client` -> passed, 9 tests.
- `$env:PYTHONPATH='src'; python -m unittest tests.integration.test_rw_worker_lifecycle` -> passed, 2 tests.
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/unit` -> passed, 36 tests.
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/golden` -> passed, 2 tests.
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/integration` -> passed, 5 tests, 1 skipped.

## Decisions recorded
- Python to Java transport is `stdio-json-v1`: one JSON request per line, one JSON response per line, local persistent Java subprocess.
- Worker stdout is reserved for protocol frames; diagnostics should use stderr.
- P2 seam 1 admitted methods are only `health` and `shutdown`.

## Open risks / next seam
- P2 seam 2 should add `DcpStore` and checkpoint I/O roundtrip without expanding this lifecycle client into a general RPC framework.
- Checkpoint fingerprinting remains unresolved for later P2 seams.
- A separate read-only review is still required for the Phase 2 cross-language boundary before merge.
