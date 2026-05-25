# P6 seam 1 replication certificate dispatch

Date: 2026-05-08

## Scope completed
- Added a dedicated P6 clustered-replication certificate schema at `schemas/replication_certificate.schema.json`.
- Added P6 replication certificate validation for:
  - `ff_driver_fanout_replication_v1`
  - `lut_cell_replication_v1`
  - `equivalent_driver_rewire_v1`
  - `short_cone_replication_v1`
- Extended `RECIPE_CERTIFICATE` equivalence dispatch so P5 physical-only certificates and P6 clustered-replication certificates use distinct validation paths.
- Added append-only `CandidateStore.write_replication_certificate(...)` for schema-valid P6 certificate artifacts under the run artifact directory.
- Kept `replicate.clustered.small` and `replicate.clustered.medium` non-executable; no planner, Java mutation endpoint, controller integration, lifecycle mutation path, or action status change was introduced.

## Files changed
- `schemas/replication_certificate.schema.json`
- `src/fpl26_agent/validation/recipe_certificates.py`
- `src/fpl26_agent/validation/equivalence.py`
- `src/fpl26_agent/history/candidate_store.py`
- `tests/p6_replication_fixtures.py`
- `tests/unit/test_replication_certificates.py`
- `tests/unit/test_equivalence.py`
- `tests/unit/test_history_artifacts.py`
- `tests/golden/test_replication_certificate_schema.py`
- `docs/codex/repo_map.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/test_inventory.md`
- `docs/codex/assumptions_ledger.md`
- `docs/codex/open_issues_ledger.md`
- `docs/codex/module_ownership.md`

## Tests and checks run
- `python -m py_compile src\fpl26_agent\validation\recipe_certificates.py src\fpl26_agent\validation\equivalence.py src\fpl26_agent\history\candidate_store.py`
- `python -m pytest -p no:cacheprovider tests\unit\test_replication_certificates.py tests\golden\test_replication_certificate_schema.py -q` -> `13 passed, 8 subtests passed`
- `python -m pytest -p no:cacheprovider tests\unit\test_equivalence.py tests\unit\test_history_artifacts.py tests\unit\test_policy_actions.py tests\golden\test_candidate_result_schema.py tests\golden\test_recipe_provenance_schema.py -q` -> `80 passed, 21 subtests passed`
- `python -m pytest -p no:cacheprovider tests\unit -q` -> `325 passed, 78 subtests passed`
- `python -m pytest -p no:cacheprovider tests\golden -q` -> `42 passed, 16 subtests passed`
- `python -m pytest -p no:cacheprovider tests\integration -q` -> `32 passed, 9 skipped, 2 subtests passed`
- Final focused rerun after safety tweaks: `python -m pytest -p no:cacheprovider tests\unit\test_replication_certificates.py tests\unit\test_equivalence.py tests\unit\test_history_artifacts.py tests\golden\test_replication_certificate_schema.py -q` -> `52 passed, 8 subtests passed`
- Final full rerun after validation hardening repeated the unit, golden, and integration totals above.

## Observed facts
- P6 certificate validation checks schema shape, action/candidate/iteration identity, source/candidate checkpoint identity including path/byte count/SHA-256, source-object safety flags, exact sink coverage with no duplicates, selected values against certificate-recorded caps, changed-object counts, bounded repair scope, worker method alignment, variant proof consistency, and digest recomputation.
- Valid P6 certificates return `recipe_certificate_match` with `certificate_validation_status=p6_clustered_replication_valid`.
- Invalid P6 proof returns `recipe_certificate_invalid` with `certificate_validation_status=p6_clustered_replication_invalid`.
- Unsupported certificate kind or replication type returns `unsupported_certificate_mode`.
- P5 physical-only recipe certificate tests still pass.
- Replication actions remain blocked by implementation status.

## Accepted outcomes
- O05 is resolved for clustered-replication certificate format and dispatch.
- A06 is resolved by the schema/validator/equivalence path.
- The P6 proof path is ready for Seam 2 planner/DTO work to produce certificate-shaped evidence.

## Rejected or deferred outcomes
- No Java worker plan/apply endpoint was added.
- No replication recipe execution wrapper was added.
- No Vivado repair helper was added.
- No action catalog implementation status was changed.
- No controller/lifecycle mutation path was introduced.

## Open risks
- Seam 1 validates certificate semantics from JSON evidence, but no real worker-generated certificate exists yet.
- Later seams must ensure planner/apply DTOs can produce exact sink identities, changed-object scopes, checkpoint identities, and variant proof fields without trusting free-form worker messages.
- Later controller integration must pass the dedicated replication certificate path to the promotion gate rather than overloading P5 recipe provenance.

## Next smallest bounded task
- P6 Seam 2: add the common clustered-replication recipe scaffold, deterministic params/caps normalization, plan/scope digest, and Python/Java worker plan/apply DTO contract, still without candidate DCP mutation or executable action status changes.
