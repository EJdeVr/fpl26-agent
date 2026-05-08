# P6 seam 4 LUT replication and equivalent-driver rewire

Date: 2026-05-08

## Scope completed
- Added seam-4 Java worker planning/apply support for `lut_cell_replication_v1` and `equivalent_driver_rewire_v1`, while keeping controller/catalog execution blocked.
- Extended the direct non-controller clustered-replication harness so worker-supplied LUT/equivalent-driver certificates can flow through Vivado repair, candidate save, certificate finalization, and append-only certificate writing.
- Enforced exactly zero selected replicas for `equivalent_driver_rewire_v1` at Python plan construction, Python worker-client DTO validation, and Java apply contract validation; clone-style replication plans still require at least one replica.
- Strengthened P6 certificate validation for LUT primitive/INIT/boundary/placement/actual physical-to-logical pin-map proof and equivalent-driver structural proof fields plus no-state-divergence evidence.
- Hardened equivalent-driver Java proof so it requires exact LUT type, exact INIT, identical full connected input-pin net maps, and no extra alternative input before any sink reconnect.
- Hardened equivalent-driver apply so stale or crafted plans cannot reconnect sinks to the source net or to static/static-like, clock/clock-like, control-like, or fixed-route alternative nets before structural proof.
- Updated the Java `planner_contract.selected_object_fields` hint with seam-4 fields consumed by plans/apply: `source_cell`, `alternative_driver`, `alternative_net`, and `alternative_driver_pin`.
- Added an ECOTools topology precondition guard: seam-4 LUT/equivalent paths prove the EDIF netlist has no shared non-leaf definitions via read-only RapidWright netlist inspection or fail closed with `ecotools_topology_precondition_failed` before mutation.
- Updated `repo_map.md` phase-brief coverage from P1-P5.5 to P1-P6.
- Updated repo memory for the seam-4 worker, certificate, and test surfaces.

## Files changed
- `src/fpl26_agent/recipes/clustered_replication.py`
- `src/fpl26_agent/sessions/rw_worker_client.py`
- `src/fpl26_agent/validation/recipe_certificates.py`
- `schemas/replication_certificate.schema.json`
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
- Earlier seam-4 hardening narrow checks:
  - Issue 1: `python -m pytest -p no:cacheprovider tests\unit\test_worker_feature_source.py::WorkerFeatureSourceTests::test_equivalent_driver_proof_requires_exact_lut_type_and_full_input_set -q` -> `1 passed`
  - Issue 1 Java compile: `python -c "from tests.integration.test_rw_worker_lifecycle import compile_worker; from pathlib import Path; compile_worker(Path('tests/integration/work/p6_seam4_issue1_compile'))"`
  - Issue 2: `python -m py_compile src\fpl26_agent\validation\recipe_certificates.py`
  - Issue 2: `python -m pytest -p no:cacheprovider tests\unit\test_replication_certificates.py tests\golden\test_replication_certificate_schema.py -q` -> `21 passed, 15 subtests passed`
  - Issue 3: `python -m pytest -p no:cacheprovider tests\unit\test_worker_feature_source.py::WorkerFeatureSourceTests::test_ecotools_precondition_guard_runs_before_seam4_mutation -q` -> `1 passed`
  - Issue 3 Java compile: `python -c "from tests.integration.test_rw_worker_lifecycle import compile_worker; from pathlib import Path; compile_worker(Path('tests/integration/work/p6_seam4_issue3_compile'))"`
  - Issue 4: `python -m py_compile src\fpl26_agent\validation\recipe_certificates.py`
  - Issue 4: `python -m pytest -p no:cacheprovider tests\unit\test_replication_certificates.py::ReplicationCertificateValidationTests::test_lut_certificate_requires_actual_copied_pin_mapping tests\unit\test_worker_feature_source.py::WorkerFeatureSourceTests::test_lut_clone_certificate_records_actual_copied_pin_mapping tests\golden\test_replication_certificate_schema.py -q` -> `6 passed, 4 subtests passed`
  - Issue 4 Java compile: `python -c "from tests.integration.test_rw_worker_lifecycle import compile_worker; from pathlib import Path; compile_worker(Path('tests/integration/work/p6_seam4_issue4_compile'))"`
- `python -m py_compile src\fpl26_agent\validation\recipe_certificates.py src\fpl26_agent\recipes\clustered_replication.py src\fpl26_agent\sessions\rw_worker_client.py`
- `python -c "from tests.integration.test_rw_worker_lifecycle import compile_worker; from pathlib import Path; compile_worker(Path('tests/integration/work/p6_seam4_final_compile'))"`
- `python -m pytest -p no:cacheprovider tests\unit\test_replication_certificates.py tests\unit\test_worker_feature_source.py tests\unit\test_clustered_replication.py tests\unit\test_rw_worker_client.py tests\golden\test_replication_certificate_schema.py -q` -> `105 passed, 48 subtests passed`
- `python -m pytest -p no:cacheprovider tests\unit -q` -> `374 passed, 100 subtests passed`
- `python -m pytest -p no:cacheprovider tests\golden -q` -> `42 passed, 16 subtests passed`
- `python -m pytest -p no:cacheprovider tests\integration -q` -> `32 passed, 9 skipped, 2 subtests passed`
- Review-fix pass checks:
  - Issue 1 unsafe alternative-net guard: `python -m pytest -p no:cacheprovider tests\unit\test_worker_feature_source.py::WorkerFeatureSourceTests::test_equivalent_driver_apply_rejects_unsafe_alternative_nets_before_reconnect -q` -> `1 passed`
  - Issue 1 Java compile: `python -c "from tests.integration.test_rw_worker_lifecycle import compile_worker; from pathlib import Path; compile_worker(Path('tests/integration/work/p6_seam4_review_issue1_compile'))"`
  - Issue 2 zero-replica guards: `python -m py_compile src\fpl26_agent\recipes\clustered_replication.py src\fpl26_agent\sessions\rw_worker_client.py`
  - Issue 2 zero-replica guards: `python -m pytest -p no:cacheprovider tests\unit\test_clustered_replication.py::ClusteredReplicationPlanningTests::test_equivalent_driver_plan_rejects_positive_replica_count tests\unit\test_rw_worker_client.py::RwWorkerClientUnitTests::test_clustered_replication_plan_response_validator_checks_plan_shape tests\unit\test_worker_feature_source.py::WorkerFeatureSourceTests::test_equivalent_driver_plan_contract_requires_zero_replicas_before_mutation -q` -> `3 passed`
  - Issue 2 Java compile: `python -c "from tests.integration.test_rw_worker_lifecycle import compile_worker; from pathlib import Path; compile_worker(Path('tests/integration/work/p6_seam4_review_issue2_compile'))"`
  - Issue 3 planner-contract fields: `python -m pytest -p no:cacheprovider tests\unit\test_worker_feature_source.py::WorkerFeatureSourceTests::test_replication_planner_contract_lists_seam4_selected_object_fields -q` -> `1 passed`
  - Issue 4 repo-map wording: reread `docs\codex\repo_map.md` top rows after the narrow edit; no runtime test needed.
  - Final compile: `python -m py_compile src\fpl26_agent\recipes\clustered_replication.py src\fpl26_agent\sessions\rw_worker_client.py src\fpl26_agent\validation\recipe_certificates.py`
  - Final Java compile: `python -c "from tests.integration.test_rw_worker_lifecycle import compile_worker; from pathlib import Path; compile_worker(Path('tests/integration/work/p6_seam4_review_final_compile'))"`
  - Final focused suite: `python -m pytest -p no:cacheprovider tests\unit\test_worker_feature_source.py tests\unit\test_clustered_replication.py tests\unit\test_rw_worker_client.py tests\unit\test_replication_certificates.py tests\golden\test_replication_certificate_schema.py -q` -> `109 passed, 48 subtests passed`

## Observed facts
- Java worker compilation succeeds against the installed RapidWright standalone jar.
- Installed RapidWright exposes `EDIFTools.uniqueifyNetlist(Design)` but that mutates; the implemented ECOTools precondition uses read-only EDIF cell-instance inspection and fails closed if it cannot prove no shared non-leaf definitions.
- The seam-4 planner can synthesize simple LUT/equivalent-driver plans from current design and critical-path evidence, or fail before mutation with `replication_planning_no_supported_lut_or_equivalent_driver`.
- LUT clone applies through ECOTools reconnects only after the precondition passes, preserving INIT, actual copied physical-to-logical pin mapping, boundary inputs, placement evidence, changed-object scope, and net-only Vivado repair scope in the returned certificate.
- Equivalent-driver rewire rejects unsafe alternative nets before reconnect, proves exact same LUT type, INIT, full connected input-pin net map, structural digest, and no extra alternative inputs before reconnecting selected sinks to the alternative driver net; successful certificates use zero replicas and changed nets only, and positive equivalent-driver replica counts are rejected before mutation.
- Certificate validation recomputes the equivalent-driver structural digest from `method`, `primitive_type`, `init`, and `input_net_by_pin`; this is separate from the overall replication certificate digest.
- P6 replication actions remain non-executable in the action catalog; controller lifecycle/promotion integration remains a later seam.

## Rejected or deferred outcomes
- No short-cone replication was implemented.
- No controller admission, lifecycle promotion, or action-catalog implementation status changed.
- No real Vivado/RapidWright smoke DCP was run for seam 4; evidence is unit/golden/integration discovery plus Java compilation.

## Open risks
- The live planner is intentionally simple and may fail closed on many real designs until seam 5 adds the final region-aware clustering policy.
- ECOTools-based LUT/equivalent edits still need real-tool characterization on representative synthetic or public DCPs before phase exit; this remains skipped/availability-limited evidence, not proof.
- The read-only EDIF uniqueness guard is conservative and may reject folded designs that would need an explicit reviewed uniqueification seam.
- Controller integration must pass the dedicated replication certificate artifact path to promotion/equivalence in seam 6.

## Next smallest bounded task
- P6 Seam 5: implement bounded short-cone replication and shared region-aware clustering policy across FF, LUT, equivalent-driver, and short-cone choices.
