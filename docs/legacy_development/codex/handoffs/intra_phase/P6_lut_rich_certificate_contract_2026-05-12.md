# P6 LUT Rich Certificate Contract - 2026-05-12

## Scope
- Added the strict rich certificate contract for `lut_cell_replication_v1` early, before planner/apply hardening.
- The old compact `lut_cell_clone_v1` proof is now intentionally insufficient for validation.
- No Java LUT planner/apply behavior was changed in this seam.

## Files Changed
- `schemas/replication_certificate.schema.json`
  - Extended `lutCellCloneProof` with required rich proof fields:
    - `source_lut`
    - `connected_input_pins`
    - `boundary_input_net_evidence`
    - `planned_replicas`
    - `actual_replicas`
    - `grouped_sink_proofs`
    - `changed_objects`
    - `topology_score_components`
  - Added schema definitions for:
    - `lutSourceProof`
    - `lutBoundaryNetEvidence`
    - `lutActualReplica`
    - `groupedSinkProof`
    - `scoreComponents`
- `src/fpl26_agent/validation/recipe_certificates.py`
  - Replaced the old compact LUT proof validation with `_validate_lut_cell_clone_proof(...)`.
  - Added strict checks for source LUT identity, source output net/pin, source site/BEL, INIT, physical-to-logical pin mapping, boundary input evidence, planned/actual replicas, grouped sink proof, changed-object consistency, and topology score evidence.
- `tests/p6_replication_fixtures.py`
  - Upgraded synthetic LUT certificates to the rich proof shape.
- `tests/unit/test_replication_certificates.py`
  - Added tests proving rich LUT proof passes.
  - Added tests proving old weak LUT proof is rejected.
  - Added tests for missing boundary evidence and missing actual replica INIT/pin mapping.
- `tests/golden/test_replication_certificate_schema.py`
  - Added schema-level old weak LUT proof rejection test.

## Validation
- `python -m pytest tests/unit/test_replication_certificates.py tests/golden/test_replication_certificate_schema.py tests/unit/test_clustered_replication.py -q`
  - Passed: `73 passed, 41 subtests passed in 2.41s`.

## Intentional Temporary Gap
- Current Java `LutCellReplication.applyLutCellReplication(...)` still emits the older compact `lut_cell_clone` proof.
- That means real forced LUT candidates should now fail certificate validation until the Java LUT planner/apply path emits the rich fields.
- This is deliberate: old weak LUT proof must not silently promote while LUT hardening is incomplete.

## Next Smallest Seam
1. Add LUT source classification and LUT boundary input evidence in Java plan/apply artifacts.
2. Then generalize sink partitioning and sink-cluster LUT placement.
3. Then update LUT apply to emit the rich post-apply proof required by this contract.
