# P6 seam 5 short-cone replication and region-aware clustering

Date: 2026-05-08
Updated: 2026-05-09

## Scope completed
- Added seam-5 Java worker planning/apply support for bounded `short_cone_replication_v1` while keeping the action catalog/controller execution blocked.
- Replaced the one-LUT short-cone limitation with bounded multi-cell LUT-cone discovery/apply. The worker walks backward from the selected root through supported LUTs, proves caps/depth/acyclic topology, clones every cone LUT, preserves INIT and actual physical-to-logical pin mappings per cloned cell, creates replica internal nets for internal cone edges, connects preserved boundary input nets, creates the replica root output net, and moves only the selected sink group.
- Fixed short-cone changed-object and repair-scope evidence so every boundary input net touched by ECOTools is included in changed logical/physical nets, `vivado_repair_scope.net_names`, and selected changed-net counts.
- Added Java planner support for all four P6 primitive families: FF fanout, LUT clone, equivalent-driver rewire, and bounded short-cone clone.
- Made short-cone reachable under the default allowed type list when discovery finds a valid multi-cell cone; a single supported LUT can still fall back to the simpler LUT clone when both are allowed.
- Replaced the simple critical-sink partitioner with shared `timing_region_balanced_v1` region-aware sink partitioning used before primitive selection. It groups same-clock-region sinks with the critical sink when site evidence is available and records centroid/region/reason-tag evidence.
- Extended plan contracts so short-cone plans require positive `cone_root`, `cone_cell_count`, and `cone_depth` at Python plan construction, Python worker-client validation, and Java apply contract validation, with valid two-cell plans accepted through those layers and over-cap cones rejected before mutation.
- Strengthened short-cone certificate validation/schema so root/cell/depth consistency, unique topological order, internal connectivity, internal replica-net mapping, clone mapping, per-cell LUT property and source/replica pin mapping preservation, preserved boundary input nets, selected sink reassignment, and changed/repair-scope coverage are checked.
- Updated repo memory for seam-5 worker, certificate, test, and ownership surfaces.
- QA improvement pass: short-cone discovery now rejects unsafe static/static-like, clock/clock-like, fixed-route, and control-like boundary input nets before they enter cone proof evidence. Apply repeats the same check before boundary `ECOTools.connectNet(...)` so stale or tampered plans cannot widen the repair surface through boundary nets.
- QA improvement pass: short-cone certificate validation now requires complete LUT input coverage from each cell's logical pin mapping, requires boundary inputs to be present in that mapping, requires every clone-mapping replica cell in changed logical and physical cells, requires per-clone placement proof with `replica_cell`, and keeps internal replica nets in changed objects and Vivado repair scope.
- QA improvement pass: planner reachability evidence now includes a behavior-level deterministic Java planner seam that returns the same production plan JSON shape for a multi-cell short-cone under the default allowed types including LUT and short-cone. The older helper-level `preferShortConeForPlanner(...)` coverage remains as supplementary evidence, not the only planner evidence.
- QA follow-up pass: LUT-clone apply now passes `ReplicationChangeSet` fields in the correct order, so replica cells remain cells and replica output nets remain nets in `replica_map`, `changed_objects`, and `repair_scope`; a behavior-level Java harness mode exercises the production response-shaping path.
- QA follow-up pass: short-cone certificate validation now binds `replica_map` to the cloned bounded-cone root from `clone_mapping[bounded_cone_root]`, requires the replica driver pin to be the cloned root output, requires the root replica net in changed/repair scope, and rejects selected-sink reassignment to unknown or mid-cone clone drivers even when sink union coverage still matches.
- QA follow-up pass: Python plan construction and worker-client DTO validation now require multi-cell short-cone `placement_targets` to cover `cone_cell_count`, and require each listed `cone_cells` entry to have a matching placement-target `source_cell`.
- QA certificate hardening pass: short-cone internal connectivity source pins must be output logical pins, so an input or boundary pin cannot appear as the driver of an internal cone edge in the proof.
- QA certificate hardening pass: short-cone per-cell `logical_pin_mapping` proof now rejects identity-only mappings and requires actual physical-to-logical pin evidence matching the LUT-clone contract. The replication certificate schema remains a shape contract; this non-identity proof is enforced by the semantic validator.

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
- `tests/golden/test_replication_certificate_schema.py`
- `tests/unit/test_worker_feature_source.py`
- `tests/integration/test_rw_worker_clustered_replication_contract.py`
- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/repo_map.md`
- `docs/codex/module_ownership.md`
- `docs/codex/test_inventory.md`
- `docs/codex/handoffs/intra_phase/P6_seam5_short_cone_region_clustering_2026-05-08.md`

## Tests and checks run
- Certificate hardening Issue 1 short-cone slice: `python -m pytest -p no:cacheprovider tests/unit/test_replication_certificates.py -k short_cone -q` -> `10 passed, 18 deselected, 11 subtests passed`
- Certificate hardening Issue 2 pin-mapping slice: `python -m pytest -p no:cacheprovider tests/unit/test_replication_certificates.py -k "short_cone or lut_certificate_requires_actual_copied_pin_mapping" -q` -> `12 passed, 17 deselected, 11 subtests passed`
- Certificate hardening focused certificate/schema suite: `python -m pytest -p no:cacheprovider tests/unit/test_replication_certificates.py tests/golden/test_replication_certificate_schema.py -q` -> `34 passed, 26 subtests passed`
- Certificate hardening focused seam-5 suite: `python -m pytest -p no:cacheprovider tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py tests/unit/test_replication_certificates.py tests/golden/test_replication_certificate_schema.py tests/integration/test_rw_worker_clustered_replication_contract.py -q` -> `135 passed, 1 skipped, 72 subtests passed`
- Certificate hardening broader unit/golden discovery: `python -m pytest -p no:cacheprovider tests/unit tests/golden -q` -> `435 passed, 127 subtests passed`
- Certificate hardening broader integration discovery: `python -m pytest -p no:cacheprovider tests/integration -q` -> `43 passed, 10 skipped, 15 subtests passed`
- Follow-up Issue 1 LUT response behavior: `python -m pytest -p no:cacheprovider tests\integration\test_rw_worker_clustered_replication_contract.py::RwWorkerClusteredReplicationContractTests::test_lut_clone_response_shape_keeps_replica_cells_and_nets_distinct -q` -> `1 passed`
- Follow-up Issue 1 Java seam-5 contract suite: `python -m pytest -p no:cacheprovider tests\integration\test_rw_worker_clustered_replication_contract.py -q` -> `11 passed, 1 skipped, 13 subtests passed`
- Follow-up Issue 1 certificate/schema regression: `python -m pytest -p no:cacheprovider tests\unit\test_replication_certificates.py tests\golden\test_replication_certificate_schema.py -q` -> `31 passed, 25 subtests passed`
- Follow-up Issue 2 short-cone certificate slice: `python -m pytest -p no:cacheprovider tests\unit\test_replication_certificates.py -k short_cone -q` -> `10 passed, 18 deselected, 10 subtests passed`
- Follow-up Issue 2 certificate/schema suite: `python -m pytest -p no:cacheprovider tests\unit\test_replication_certificates.py tests\golden\test_replication_certificate_schema.py -q` -> `33 passed, 25 subtests passed`
- Follow-up Issue 2 equivalence dispatch slice: `python -m pytest -p no:cacheprovider tests\unit\test_equivalence.py::LogicalFingerprintTests::test_p6_replication_recipe_certificate_passes tests\unit\test_equivalence.py::LogicalFingerprintTests::test_p6_replication_recipe_certificate_rejects_invalid_proof -q` -> `2 passed`
- Follow-up Issue 3 Python plan slice: `python -m pytest -p no:cacheprovider tests\unit\test_clustered_replication.py -k "short_cone_plan or multicell_short_cone" -q` -> `3 passed, 19 deselected`
- Follow-up Issue 3 worker-client plan validator slice: `python -m pytest -p no:cacheprovider tests\unit\test_rw_worker_client.py -k "clustered_replication_plan_response_validator" -q` -> `1 passed, 29 deselected`
- Follow-up focused seam-5 suite: `python -m pytest -p no:cacheprovider tests\unit\test_worker_feature_source.py tests\unit\test_clustered_replication.py tests\unit\test_rw_worker_client.py tests\unit\test_replication_certificates.py tests\golden\test_replication_certificate_schema.py tests\integration\test_rw_worker_clustered_replication_contract.py -q` -> `134 passed, 1 skipped, 71 subtests passed`
- Follow-up Python compile: `python -m py_compile src\fpl26_agent\recipes\clustered_replication.py src\fpl26_agent\sessions\rw_worker_client.py src\fpl26_agent\validation\recipe_certificates.py`
- Follow-up Java worker compile: `python -c "from tests.integration.test_rw_worker_lifecycle import compile_worker; from pathlib import Path; compile_worker(Path('tests/integration/work/p6_seam5_qa_followup_compile'))"`
- Follow-up broader unit discovery: `python -m pytest -p no:cacheprovider tests\unit -q` -> `391 passed, 110 subtests passed`
- Follow-up broader golden discovery: `python -m pytest -p no:cacheprovider tests\golden -q` -> `43 passed, 16 subtests passed`
- Follow-up broader integration discovery: `python -m pytest -p no:cacheprovider tests\integration -q` -> `43 passed, 10 skipped, 15 subtests passed`
- QA Issue 1 source guard: `python -m pytest -p no:cacheprovider tests\unit\test_worker_feature_source.py::WorkerFeatureSourceTests::test_short_cone_boundary_nets_fail_closed_before_proof_or_connect -q` -> `1 passed`
- QA Issue 1 Java seam-5 contract suite: `python -m pytest -p no:cacheprovider tests\integration\test_rw_worker_clustered_replication_contract.py -q` -> `9 passed, 1 skipped, 13 subtests passed`
- QA Issue 2 certificate/schema suite: `python -m pytest -p no:cacheprovider tests\unit\test_replication_certificates.py tests\golden\test_replication_certificate_schema.py -q` -> `31 passed, 25 subtests passed`
- QA Issue 3 planner behavior test: `python -m pytest -p no:cacheprovider tests\integration\test_rw_worker_clustered_replication_contract.py::RwWorkerClusteredReplicationContractTests::test_default_planner_behavior_returns_short_cone_plan -q` -> `1 passed`
- QA Issue 3 Java seam-5 contract suite: `python -m pytest -p no:cacheprovider tests\integration\test_rw_worker_clustered_replication_contract.py -q` -> `10 passed, 1 skipped, 13 subtests passed`
- QA focused seam-5 suite: `python -m pytest -p no:cacheprovider tests\unit\test_worker_feature_source.py tests\unit\test_clustered_replication.py tests\unit\test_rw_worker_client.py tests\unit\test_replication_certificates.py tests\golden\test_replication_certificate_schema.py tests\integration\test_rw_worker_clustered_replication_contract.py -q` -> `130 passed, 1 skipped, 71 subtests passed`
- QA broader unit discovery: `python -m pytest -p no:cacheprovider tests\unit -q` -> `388 passed, 110 subtests passed`
- QA broader golden discovery: `python -m pytest -p no:cacheprovider tests\golden -q` -> `43 passed, 16 subtests passed`
- QA broader integration discovery: `python -m pytest -p no:cacheprovider tests\integration -q` -> `42 passed, 10 skipped, 15 subtests passed`
- QA Python compile: `python -m py_compile src\fpl26_agent\validation\recipe_certificates.py`
- QA Java worker compile: `python -c "from tests.integration.test_rw_worker_lifecycle import compile_worker; from pathlib import Path; compile_worker(Path('tests/integration/work/p6_seam5_qa_compile'))"`

Earlier 2026-05-09 post-tightening evidence:
- Boundary-net changed/repair scope focused slice: `python -m pytest -p no:cacheprovider tests\unit\test_replication_certificates.py::ReplicationCertificateValidationTests::test_valid_representative_certificates_pass_for_all_variants tests\unit\test_replication_certificates.py::ReplicationCertificateValidationTests::test_short_cone_boundary_input_nets_must_be_changed_and_repaired -q` -> `2 passed, 4 subtests passed`
- Multi-cell Java short-cone contract slice: `python -m pytest -p no:cacheprovider tests\integration\test_rw_worker_clustered_replication_contract.py::RwWorkerClusteredReplicationContractTests::test_multicell_short_cone_contract_reaches_identity_gate_before_candidate_write tests\integration\test_rw_worker_clustered_replication_contract.py::RwWorkerClusteredReplicationContractTests::test_over_cap_short_cone_contract_rejects_before_candidate_write -q` -> `2 passed`
- Strengthened short-cone certificate/schema slice: `python -m pytest -p no:cacheprovider tests\unit\test_replication_certificates.py::ReplicationCertificateValidationTests::test_valid_representative_certificates_pass_for_all_variants tests\unit\test_replication_certificates.py::ReplicationCertificateValidationTests::test_short_cone_certificate_requires_clone_mapping_and_boundary_proof tests\unit\test_replication_certificates.py::ReplicationCertificateValidationTests::test_short_cone_certificate_requires_lut_property_preservation tests\unit\test_replication_certificates.py::ReplicationCertificateValidationTests::test_short_cone_certificate_rejects_bad_topology_semantics tests\unit\test_replication_certificates.py::ReplicationCertificateValidationTests::test_short_cone_boundary_input_nets_must_be_changed_and_repaired tests\unit\test_replication_certificates.py::ReplicationCertificateValidationTests::test_over_cap_cone_fails_closed tests\golden\test_replication_certificate_schema.py -q` -> `10 passed, 16 subtests passed`
- Planner reachability check: `python -m pytest -p no:cacheprovider tests\integration\test_rw_worker_clustered_replication_contract.py::RwWorkerClusteredReplicationContractTests::test_default_planner_prefers_multicell_short_cone_over_lut_clone -q` -> `1 passed`
- Cross-contract multi-cell alignment slice: `python -m pytest -p no:cacheprovider tests\unit\test_clustered_replication.py::ClusteredReplicationPlanningTests::test_multicell_short_cone_plan_passes_within_selected_caps tests\unit\test_clustered_replication.py::ClusteredReplicationPlanningTests::test_short_cone_plan_requires_bounded_cone_fields tests\unit\test_rw_worker_client.py::RwWorkerClientUnitTests::test_clustered_replication_plan_response_validator_checks_plan_shape tests\unit\test_worker_feature_source.py::WorkerFeatureSourceTests::test_short_cone_clone_records_bounded_cone_proof tests\integration\test_rw_worker_clustered_replication_contract.py::RwWorkerClusteredReplicationContractTests::test_multicell_short_cone_contract_reaches_identity_gate_before_candidate_write tests\integration\test_rw_worker_clustered_replication_contract.py::RwWorkerClusteredReplicationContractTests::test_over_cap_short_cone_contract_rejects_before_candidate_write -q` -> `6 passed`
- Final Python compile: `python -m py_compile src\fpl26_agent\recipes\clustered_replication.py src\fpl26_agent\sessions\rw_worker_client.py src\fpl26_agent\validation\recipe_certificates.py`
- Final Java worker compile: `python -c "from tests.integration.test_rw_worker_lifecycle import compile_worker; from pathlib import Path; compile_worker(Path('tests/integration/work/p6_seam5_post_docs_compile'))"`
- Post-tightening planner/contract slice: `python -m pytest -p no:cacheprovider tests\integration\test_rw_worker_clustered_replication_contract.py::RwWorkerClusteredReplicationContractTests::test_default_planner_prefers_multicell_short_cone_over_lut_clone tests\integration\test_rw_worker_clustered_replication_contract.py::RwWorkerClusteredReplicationContractTests::test_multicell_short_cone_contract_reaches_identity_gate_before_candidate_write tests\integration\test_rw_worker_clustered_replication_contract.py::RwWorkerClusteredReplicationContractTests::test_over_cap_short_cone_contract_rejects_before_candidate_write tests\unit\test_worker_feature_source.py::WorkerFeatureSourceTests::test_short_cone_clone_records_bounded_cone_proof -q` -> `4 passed`
- Focused seam-5 suite: `python -m pytest -p no:cacheprovider tests\unit\test_worker_feature_source.py tests\unit\test_clustered_replication.py tests\unit\test_rw_worker_client.py tests\unit\test_replication_certificates.py tests\golden\test_replication_certificate_schema.py tests\integration\test_rw_worker_clustered_replication_contract.py -q` -> `122 passed, 1 skipped, 63 subtests passed`
- Broader unit discovery: `python -m pytest -p no:cacheprovider tests\unit -q` -> `383 passed, 108 subtests passed`
- Broader golden discovery: `python -m pytest -p no:cacheprovider tests\golden -q` -> `42 passed, 16 subtests passed`
- Broader integration discovery: `python -m pytest -p no:cacheprovider tests\integration -q` -> `40 passed, 10 skipped, 9 subtests passed`

Earlier seam-5 evidence retained from the initial 2026-05-08 pass:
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
- The Java worker compiles against the installed RapidWright standalone jar after adding bounded multi-cell short-cone and region-aware planner logic.
- The short-cone internal source-pin/output role and non-identity physical-to-logical mapping checks are semantic validator rules. `schemas/replication_certificate.schema.json` was checked during the hardening pass and did not need awkward schema-only logic for arbitrary mapping contents.
- The default integration suite skips real-tool smokes that require explicit environment variables. The seam-5 real-DCP planner smoke is gated by `FPL26_REAL_P6_SEAM5_CONTRACT_SMOKE=1`; skipped real-tool smokes are availability checks, not proof.
- No real Vivado signoff smoke and no real topology-changing RapidWright apply DCP smoke were run for this fix pass. Current evidence is unit/golden/integration discovery, Java compilation, and Java behavior harness checks that do not mutate a real DCP.
- P6 replication actions remain non-executable in the action catalog; controller lifecycle/promotion integration remains a later seam.

## Open risks
- Multi-cell short-cone cloning is implemented and deterministically covered, but ECOTools-based LUT/equivalent/short-cone edits still need real-DCP apply smoke and Vivado repair/signoff evidence before phase exit.
- Region-aware clustering uses site/clock-region evidence from RapidWright sink pins when available, but it is still a bounded heuristic, not a placement legality proof.
- Controller integration must still pass the dedicated replication certificate artifact path to promotion/equivalence in seam 6.

## Next smallest bounded task
- Optional before Seam 6 if tool time is available: run an opt-in real RapidWright/Vivado topology-changing smoke for LUT/equivalent/short-cone with explicit outside-sandbox approval and record it as real-tool evidence. Otherwise continue to P6 Seam 6: wire clustered replication through the controller/lifecycle path without weakening P5/P5.5 promotion and signoff invariants, and keep real Vivado/RapidWright topology-changing smoke evidence clearly separated from default tests.
