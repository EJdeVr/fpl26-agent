# P6 seam 4 LUT replication and equivalent-driver rewire

Date: 2026-05-08

## Scope completed
- Added seam-4 Java worker planning/apply support for `lut_cell_replication_v1` and `equivalent_driver_rewire_v1`, while keeping controller/catalog execution blocked.
- Extended the direct non-controller clustered-replication harness so worker-supplied LUT/equivalent-driver certificates can flow through Vivado repair, candidate save, certificate finalization, and append-only certificate writing.
- Allowed zero selected replicas only for `equivalent_driver_rewire_v1`; clone-style replication plans still require at least one replica.
- Strengthened P6 certificate validation for LUT primitive/INIT/boundary/placement proof and equivalent-driver structural same-LUT-INIT/input-net proof plus no-state-divergence evidence.
- Updated repo memory for the seam-4 worker, certificate, and test surfaces.

## Files changed
- `src/fpl26_agent/recipes/clustered_replication.py`
- `src/fpl26_agent/sessions/rw_worker_client.py`
- `src/fpl26_agent/validation/recipe_certificates.py`
- `java/rw_worker/src/main/java/com/fpl26/rw/EditService.java`
- `tests/p6_replication_fixtures.py`
- `tests/unit/test_clustered_replication.py`
- `tests/unit/test_rw_worker_client.py`
- `tests/unit/test_replication_certificates.py`
- `tests/unit/test_worker_feature_source.py`
- `docs/codex/repo_map.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/module_ownership.md`
- `docs/codex/test_inventory.md`

## Tests and checks run
- `python -m py_compile src\fpl26_agent\validation\recipe_certificates.py src\fpl26_agent\recipes\clustered_replication.py src\fpl26_agent\sessions\rw_worker_client.py`
- `python -c "from tests.integration.test_rw_worker_lifecycle import compile_worker; from pathlib import Path; compile_worker(Path('tests/integration/work/p6_seam4_compile'))"`
- `python -m pytest -p no:cacheprovider tests\unit\test_clustered_replication.py tests\unit\test_rw_worker_client.py tests\unit\test_replication_certificates.py tests\unit\test_worker_feature_source.py tests\golden\test_replication_certificate_schema.py -q` -> `99 passed, 45 subtests passed`
- `python -m pytest -p no:cacheprovider tests\unit -q` -> `368 passed, 97 subtests passed`
- `python -m pytest -p no:cacheprovider tests\golden -q` -> `42 passed, 16 subtests passed`
- `python -m pytest -p no:cacheprovider tests\integration -q` -> `32 passed, 9 skipped, 2 subtests passed`

## Observed facts
- Java worker compilation succeeds against the installed RapidWright standalone jar.
- The seam-4 planner can synthesize simple LUT/equivalent-driver plans from current design and critical-path evidence, or fail before mutation with `replication_planning_no_supported_lut_or_equivalent_driver`.
- LUT clone applies through ECOTools reconnects, preserving INIT, pin mapping, boundary inputs, placement evidence, changed-object scope, and net-only Vivado repair scope in the returned certificate.
- Equivalent-driver rewire proves same LUT type, INIT, and input nets before reconnecting selected sinks to the alternative driver net; successful certificates use zero replicas and changed nets only.
- P6 replication actions remain non-executable in the action catalog; controller lifecycle/promotion integration remains a later seam.

## Rejected or deferred outcomes
- No short-cone replication was implemented.
- No controller admission, lifecycle promotion, or action-catalog implementation status changed.
- No real Vivado/RapidWright smoke DCP was run for seam 4; evidence is unit/golden/integration discovery plus Java compilation.

## Open risks
- The live planner is intentionally simple and may fail closed on many real designs until seam 5 adds the final region-aware clustering policy.
- ECOTools-based LUT/equivalent edits still need real-tool characterization on representative synthetic or public DCPs before phase exit.
- Controller integration must pass the dedicated replication certificate artifact path to promotion/equivalence in seam 6.

## Next smallest bounded task
- P6 Seam 5: implement bounded short-cone replication and shared region-aware clustering policy across FF, LUT, equivalent-driver, and short-cone choices.
