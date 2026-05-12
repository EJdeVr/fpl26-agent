# P6 LUT Replication Hardening Baseline - 2026-05-12

## Scope
- Created a behavior-preserving baseline for hardening `lut_cell_replication_v1`.
- Inspected the current LUT planning/apply path and the existing replication certificate schema/validator.
- No Java, Python runtime, schema, or benchmark behavior was changed in this seam.

## Baseline Status
- Starting commit: `9fecae0` (`Default RW route repair to timing driven`).
- Starting worktree status: clean.
- No generated benchmark artifacts were deleted in this seam.

## Files Inspected
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/lut/LutCellReplication.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationCertificateBuilder.java`
- `schemas/replication_certificate.schema.json`
- `src/fpl26_agent/validation/recipe_certificates.py`

## Current LUT Behavior
- `ClusteredReplicationService` still treats LUT cloning as a simple non-FF fallback plan:
  - uses `SinkPartitionPlan.timingRegionBalanced(...)`;
  - calls `findEmptyLutPlacementTarget(...)`, which searches near the source LUT;
  - emits `selected_replica_count = 1`;
  - stores the first available LUT plan in `firstNonFfPlan`.
- `LutCellReplication.applyLutCellReplication(...)` can loop over `selectedReplicaCount`, but the current planner normally feeds it one replica target.
- The apply path:
  - supports LUT primitives matching `LUT[1-6]`;
  - requires source `INIT`;
  - copies physical-to-logical pin mappings;
  - connects every currently connected LUT input pin to the same boundary nets on the replica;
  - creates one replica output net per replica;
  - moves the exact planned sink group to each replica output net;
  - uses `PostMutationEvidence.postMutationEvidenceForDrivers(...)` for output sink repartition proof.
- The apply path still has hardening gaps:
  - output pin is assumed to be `O`;
  - replica names use `sourceName + "_rep" + index`;
  - no LUT source classification exists;
  - no LUT input-boundary topology/cost evidence is used in planning;
  - no ranked candidate search or candidate-level rejection summary exists;
  - placement is source-near instead of sink-cluster-near;
  - no LUT-specific negative-Fmax physical diagnosis exists.

## Current Certificate/Proof Weakness
- Current schema `lutCellCloneProof` requires only:
  - `primitive_type`;
  - `init`;
  - `logical_pin_mapping`;
  - `replica_logical_pin_mapping`;
  - `boundary_input_pins`;
  - `output_sink_reassignment`;
  - `replica_placements`.
- Current Python validation checks useful basics:
  - LUT primitive matches the source object;
  - `INIT` is present;
  - logical pin mapping is non-empty and not identity-only;
  - boundary input pins are covered by the mapping and preserved in `preserved_boundary_pins`;
  - replica pin mappings match the copied source mapping;
  - replica placement IDs match `replica_map`;
  - output sink reassignment covers the original sink set.
- This is not FF-equivalent production proof. It does not yet require:
  - source LUT site/BEL and output pin/net proof;
  - connected input pin net evidence with physical/source/sink/PIP detail;
  - planned versus actual replica count/site/BEL proof specific to LUTs;
  - per-replica `INIT` and pin-mapping proof tied to actual cells;
  - grouped sink proof details in the LUT variant proof;
  - changed-cell/net/site bounds specific to the LUT clone;
  - topology score components and rejection/diagnosis evidence.

## Planned Hardening Order
1. Update the rich LUT certificate/schema/Python validation contract early so old weak LUT proof cannot be mistaken for production-quality proof.
2. Add LUT source classification and LUT input-boundary evidence.
3. Generalize sink partitioning out of the FF package and add LUT placement near moved sink clusters.
4. Replace first-plan-wins LUT planning with ranked candidate search and candidate-level rejection summaries.
5. Harden LUT apply into controlled multi-replica cloning with exact post-apply proof that satisfies the rich certificate.
6. Add LUT negative-Fmax diagnosis and pre-apply pruning with reported thresholds/score components.
7. Run forced LUT benchmarks and iterate only from artifacts.

## Hard Rule For Next Seams
- The old `lut_cell_clone_v1` proof shape is a compatibility artifact, not production-quality proof.
- After the rich certificate contract lands, LUT candidates that cannot satisfy the rich proof must either fail certificate validation or be explicitly non-promotable.
- Do not weaken route, hold, pulse-width, equivalence, promotion, or certificate gates to keep the old LUT path passing.

## Validation
- `python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py -q`
  - Passed: `91 passed, 53 subtests passed in 2.85s`.

## Open Risks
- Updating the certificate contract early will deliberately break old weak LUT certificates until Java emits richer proof.
- The next seam should therefore include focused failing/pass tests that distinguish old weak proof rejection from rich proof acceptance.
