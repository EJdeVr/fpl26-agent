# P6 Equivalent-Driver Certificate Apply Proof Handoff - 2026-05-14

## Scope Completed
- Hardened equivalent-driver rewire certificate/apply proof shape before planner changes.
- Planner selection and equivalent-driver ranking behavior were intentionally left unchanged.
- Vivado route, hold, pulse, equivalence, and promotion gates were not weakened.

## Implementation Notes
- `schemas/replication_certificate.schema.json`
  - Extended `equivalent_driver_rewire_proof` to require structured original and alternative driver objects.
  - Added planned, actual, and selected sink reassignment proof.
  - Added alternative-net before/after fanout and preserved existing sink evidence.
  - Added proof-local changed-object scope, Vivado repair scope, topology score components, and structured no-state proof.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/equivalent/EquivalentDriverRewire.java`
  - Captures alternative-net sink pins before and after mutation.
  - Emits planned reassignment before mutation and actual reassignment from the mutated design.
  - Emits changed objects as zero changed cells and the two expected changed nets.
  - Emits repair scope from the selected repair mode and both changed nets.
  - Fails evidence if existing alternative-net sinks are lost.
- `src/fpl26_agent/validation/recipe_certificates.py`
  - Recomputes structural digest and rejects heuristic equivalent-driver proof.
  - Validates planned, actual, and selected sink reassignment against original sinks and exact source/alternative driver pins.
  - Validates alternative-net preservation, changed-object scope, repair scope, topology score components, and no-state proof.
- `tests/p6_replication_fixtures.py` and `tests/unit/test_replication_certificates.py`
  - Updated fixture to the richer proof shape.
  - Added negative tests for missing/incomplete actual reassignment, changed-net mismatch, alternative existing sink loss, structural digest mismatch, and heuristic no-state proof.

## Verification
- `python -m pytest tests/unit/test_replication_certificates.py tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py -q`
  - Result: `196 passed, 63 subtests passed`
- `python -m pytest tests/golden/test_replication_certificate_schema.py -q`
  - Result: `8 passed, 4 subtests passed`
- `git -c safe.directory=C:/fpl26/THESIS/fpl26-agent diff --check`
  - Result: passed; only CRLF working-copy warnings.
- Direct Java compile with discovered RapidWright jar:
  - Command shape: discover jar via `fpl26_agent.config.discover_rapidwright_jar()`, compile all `java/rw_worker/src/main/java/**/*.java` with `javac`, output to `java/rw_worker/build/classes/java/main`.
  - Result: passed outside the sandbox.
  - Note: the same compile shape had previously failed inside the sandbox with `AccessDeniedException` on the RapidWright standalone jar.

## External References
- AMD UG904 Physical Synthesis Phase was inspected for physical optimization context. Equivalent-driver certificate safety still relies on local structural proof and Vivado signoff, not heuristic physical optimization claims.

## Open Risks
- Equivalent-driver planner/scoring remains intentionally unchanged in this seam.
- Remaining equivalent-driver work should address planner-side cap/ranking diagnostics and no-gain diagnosis observed in the seven-DCP scoring benchmark.
- No Vivado benchmark was run for this seam because the task focused on schema, apply proof, validator, unit tests, and Java compile.

## Next Smallest Task
- Implement equivalent-driver planner/apply integration improvements on top of the new proof shape: bounded sink-count admission, rank evidence comparable to FF/LUT/short-cone, and certificate-backed rejection diagnostics.
