# P6 seam 5 short-cone replication and region-aware clustering

Date: 2026-05-08

## Scope completed
- Added seam-5 Java worker planning/apply support for bounded `short_cone_replication_v1` while keeping the action catalog/controller execution blocked.
- Kept the short-cone implementation deliberately conservative: seam 5 proves and clones a single supported LUT cone root with INIT, actual physical-to-logical pin mapping, boundary input nets, acyclic cone proof, clone mapping, and selected sink reassignment.
- Added Java planner support for all four P6 primitive families: FF fanout, LUT clone, equivalent-driver rewire, and bounded short-cone clone.
- Replaced the simple critical-sink partitioner with shared `timing_region_balanced_v1` region-aware sink partitioning used before primitive selection. It groups same-clock-region sinks with the critical sink when site evidence is available and records centroid/region/reason-tag evidence.
- Extended plan contracts so short-cone plans require `cone_root`, `cone_cell_count`, and `cone_depth` at Python plan construction, Python worker-client validation, and Java apply contract validation.
- Strengthened short-cone certificate validation/schema so clone mapping, LUT property preservation, preserved cone-boundary inputs, acyclic order, and selected sink reassignment are checked.
- Updated repo memory for seam-5 worker, certificate, test, and ownership surfaces.

## Files changed
- `java/rw_worker/src/main/java/com/fpl26/rw/EditService.java`
- `src/fpl26_agent/recipes/clustered_replication.py`
- `src/fpl26_agent/sessions/rw_worker_client.py`
- `src/fpl26_agent/validation/recipe_certificates.py`
- `schemas/replication_certificate.schema.json`
- `tests/p6_replication_fixtures.py`
- `tests/unit/test_clustered_replication.py`
- `tests/unit/test_rw_worker_client.py`
- `tests/unit/test_replication_certificates.py`
- `tests/unit/test_worker_feature_source.py`
- `tests/integration/test_rw_worker_clustered_replication_contract.py`
- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/repo_map.md`
- `docs/codex/module_ownership.md`
- `docs/codex/test_inventory.md`

## Tests and checks run
- Short-cone certificate/schema slice: `python -m pytest -p no:cacheprovider tests\unit\test_replication_certificates.py::ReplicationCertificateValidationTests::test_valid_representative_certificates_pass_for_all_variants tests\unit\test_replication_certificates.py::ReplicationCertificateValidationTests::test_short_cone_certificate_requires_clone_mapping_and_boundary_proof tests\unit\test_replication_certificates.py::ReplicationCertificateValidationTests::test_short_cone_certificate_requires_lut_property_preservation tests\golden\test_replication_certificate_schema.py -q` -> `7 passed, 8 subtests passed`
- Java behavior harness after seam-5 partition/short-cone contract tests: `python -m pytest -p no:cacheprovider tests\integration\test_rw_worker_clustered_replication_contract.py -q` -> `5 passed, 1 skipped, 7 subtests passed`
- Worker source/client focused checks: `python -m pytest -p no:cacheprovider tests\unit\test_worker_feature_source.py::WorkerFeatureSourceTests::test_clustered_replication_worker_endpoints_guard_plan_and_seam5_apply tests\unit\test_worker_feature_source.py::WorkerFeatureSourceTests::test_ecotools_precondition_guard_runs_before_seam5_mutation tests\unit\test_worker_feature_source.py::WorkerFeatureSourceTests::test_short_cone_clone_records_bounded_cone_proof tests\unit\test_rw_worker_client.py::RwWorkerClientUnitTests::test_clustered_replication_plan_request_uses_structured_boundary tests\unit\test_rw_worker_client.py::RwWorkerClientUnitTests::test_clustered_replication_plan_response_validator_checks_plan_shape -q` -> `5 passed`
- Python plan short-cone checks: `python -m pytest -p no:cacheprovider tests\unit\test_clustered_replication.py::ClusteredReplicationPlanningTests::test_medium_plan_may_keep_single_short_cone_replica_when_evidence_is_narrow tests\unit\test_clustered_replication.py::ClusteredReplicationPlanningTests::test_short_cone_plan_requires_bounded_cone_fields -q` -> `2 passed`
- Short-cone cap-guard check after tightening Python/client caps: `python -m pytest -p no:cacheprovider tests\unit\test_clustered_replication.py::ClusteredReplicationPlanningTests::test_short_cone_plan_requires_bounded_cone_fields tests\unit\test_rw_worker_client.py::RwWorkerClientUnitTests::test_clustered_replication_plan_response_validator_checks_plan_shape -q` -> `2 passed`
- Java worker compile after initial short-cone implementation: `python -c "from tests.integration.test_rw_worker_lifecycle import compile_worker; from pathlib import Path; compile_worker(Path('tests/integration/work/p6_seam5_first_compile'))"`
- Java worker compile after short-cone/source checks: `python -c "from tests.integration.test_rw_worker_lifecycle import compile_worker; from pathlib import Path; compile_worker(Path('tests/integration/work/p6_seam5_short_cone_compile'))"`
- Java worker compile after FF planner addition: `python -c "from tests.integration.test_rw_worker_lifecycle import compile_worker; from pathlib import Path; compile_worker(Path('tests/integration/work/p6_seam5_ff_planner_compile'))"`
- Focused seam-5 suite: `python -m pytest -p no:cacheprovider tests\unit\test_worker_feature_source.py tests\unit\test_clustered_replication.py tests\unit\test_rw_worker_client.py tests\unit\test_replication_certificates.py tests\golden\test_replication_certificate_schema.py tests\integration\test_rw_worker_clustered_replication_contract.py -q` -> `116 passed, 1 skipped, 55 subtests passed`
- Final Python compile: `python -m py_compile src\fpl26_agent\recipes\clustered_replication.py src\fpl26_agent\sessions\rw_worker_client.py src\fpl26_agent\validation\recipe_certificates.py`
- Final Java worker compile: `python -c "from tests.integration.test_rw_worker_lifecycle import compile_worker; from pathlib import Path; compile_worker(Path('tests/integration/work/p6_seam5_final_compile'))"`
- Broader unit discovery: `python -m pytest -p no:cacheprovider tests\unit -q` -> `380 passed, 100 subtests passed`
- Broader golden discovery: `python -m pytest -p no:cacheprovider tests\golden -q` -> `42 passed, 16 subtests passed`
- Broader integration discovery: `python -m pytest -p no:cacheprovider tests\integration -q` -> `37 passed, 10 skipped, 9 subtests passed`

## Observed facts
- The Java worker compiles against the installed RapidWright standalone jar after adding short-cone and region-aware planner logic.
- The default integration suite skips real-tool smokes that require explicit environment variables. The seam-5 real-DCP planner smoke is gated by `FPL26_REAL_P6_SEAM5_CONTRACT_SMOKE=1`.
- No real Vivado signoff smoke and no real topology-changing RapidWright apply DCP smoke were run for seam 5. Current evidence is unit/golden/integration discovery, Java compilation, and Java behavior harness checks that do not mutate a real DCP.
- P6 replication actions remain non-executable in the action catalog; controller lifecycle/promotion integration remains a later seam.

## Open risks
- Short-cone replication is intentionally one-LUT bounded in seam 5. Multi-cell combinational cone cloning remains future work because hierarchy, internal net cloning, placement, and boundary proof need stronger real-tool characterization.
- ECOTools-based LUT/equivalent/short-cone edits still need real-DCP apply smoke and Vivado repair/signoff evidence before phase exit.
- Region-aware clustering uses site/clock-region evidence from RapidWright sink pins when available, but it is still a bounded heuristic, not a placement legality proof.
- Controller integration must still pass the dedicated replication certificate artifact path to promotion/equivalence in seam 6.

## Next smallest bounded task
- P6 Seam 6: wire clustered replication through the controller/lifecycle path without weakening P5/P5.5 promotion and signoff invariants, and keep real Vivado/RapidWright topology-changing smoke evidence clearly separated from default tests.
