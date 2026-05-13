# P6 Short-Cone Strict Contract - 2026-05-13

## Scope
- Hardened `short_cone_replication_v1` certificate/schema/Python validation so old one-copy-only proof cannot pass as production evidence.
- Required the short-cone proof to carry explicit planned replica count, planned cone-copy placements, per-copy clone maps, per-copy internal-net maps, per-copy root output net/driver maps, actual placement proof, grouped sink proofs, proof-local changed objects, topology score components, and TimingModel evidence marked `not_signoff_truth` when present.
- Tightened short-cone plan validation in Python recipe objects, Python worker-client DTO checks, and Java apply-contract validation so placement targets must cover `selected_replica_count * cone_cell_count` and each listed cone cell for every selected replica.
- Updated Java short-cone certificate assembly to emit the richer one-copy proof shape while leaving mutation behavior at the existing one-copy apply limit.

## Files Changed
- `schemas/replication_certificate.schema.json`
- `src/fpl26_agent/validation/recipe_certificates.py`
- `src/fpl26_agent/recipes/clustered_replication.py`
- `src/fpl26_agent/sessions/rw_worker_client.py`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/shortcone/ShortConeReplication.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
- `tests/p6_replication_fixtures.py`
- `tests/unit/test_replication_certificates.py`
- `tests/unit/test_clustered_replication.py`
- `tests/unit/test_rw_worker_client.py`
- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/test_inventory.md`

## Verification
- `python -m pytest tests/unit/test_replication_certificates.py tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py -q`
  - Passed: 101 tests, 55 subtests.
- `python -m pytest tests/golden/test_replication_certificate_schema.py -q`
  - Passed: 8 tests, 4 subtests.
- `python -m pytest tests/integration/test_rw_worker_clustered_replication_contract.py -q`
  - Passed: 11 tests, 1 skipped, 13 subtests.
- `python -m py_compile src\fpl26_agent\validation\recipe_certificates.py src\fpl26_agent\recipes\clustered_replication.py src\fpl26_agent\sessions\rw_worker_client.py tests\p6_replication_fixtures.py tests\unit\test_replication_certificates.py tests\unit\test_clustered_replication.py tests\unit\test_rw_worker_client.py`
  - Passed.

## Notes
- TimingModel remains planner evidence only. Certificate validation only checks the `not_signoff_truth` marking; Vivado remains the authority for route, hold, pulse, and contest-clock timing.
- Java short-cone apply still rejects `selected_replica_count != 1`; multi-copy certificate support is established in schema/Python/client tests ahead of planner/apply behavior changes.
- The real-DCP short-cone apply smoke remains outside this seam.

## Next Smallest Task
- Teach the short-cone planner/apply path to produce ranked multi-copy plans and post-apply evidence matching this strict contract, without relaxing the certificate validator.
