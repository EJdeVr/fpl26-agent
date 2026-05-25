# P6 LUT Ranked Candidate Search - 2026-05-12

## Scope
- Upgraded forced `lut_cell_replication_v1` planning from first-surviving LUT clone plan to ranked controlled candidate search.
- Added LUT-specific scoring evidence so candidate artifacts can explain why one source/partition/placement topology was selected.
- Kept FF-driver candidate ranking and selection order unchanged.
- Kept the rich LUT certificate fail-closed contract intact; LUT apply/post-proof is still intentionally not production-complete.

## Files Changed
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/lut/LutReplicationScoring.java`
  - New LUT topology scorer.
  - Scores output fanout reduction, output route-span reduction, critical-sink movement/benefit, moved-sink fraction, cluster separability, placement quality, LUT input-boundary cost, control-like input risk, replica-count overhead, and small moved-group penalty.
  - Emits evidence-backed candidate rejection reasons for empty moved groups, missing placement targets, unresolved/control-like/unsafe LUT input boundaries.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/lut/LutCellReplicationPlanner.java`
  - New LUT planner helper with `LutReplicationPlanCandidate`.
  - Ranks accepted LUT candidates by score, critical-sink movement, moved sink count, replica count, and stable source/partition tie-breakers.
  - Honors suppressed scope digests so clean no-gain LUT scopes can be skipped without terminating all LUT search.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
  - Collects accepted LUT candidates across supported sources, shared sink partitions, and LUT placement alternatives.
  - Records candidate-level rejection evidence instead of stopping at the first rejected/weak LUT topology.
  - Selects a ranked LUT plan only after FF ranking and existing non-FF first-plan behavior are preserved.
- `tests/unit/test_worker_feature_source.py`
  - Added source-level coverage for ranked LUT candidate search, scorer components, suppressed-scope handling, and pre-apply rich-certificate requirement.

## Validation
- Java:
  - Direct `javac` compile over all RW worker Java sources with the local RapidWright jar.
  - Result: passed after approved filesystem access to the local RapidWright jar.
  - Temporary compile output under `tools/phase6/tmp/lut_ranked_compile` was removed.
- Python:
  - `python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py tests/unit/test_replication_certificates.py tests/unit/test_worker_feature_source.py -q`
  - Result: `147 passed, 59 subtests passed`.

## Behavior Notes
- Forced LUT mode now searches multiple candidate topologies and emits plan metadata including `lut_candidate_rank`, `lut_candidate_score_components`, `planner_score_components`, `lut_boundary_evidence_by_replica`, selected partition key, placement targets, and rich LUT certificate requirement.
- Control/protocol/state/reset-like LUT sources still reject before mutation through `LutSourceClassifier`.
- LUT input boundaries with unresolved/control-like/unsafe evidence are rejected as candidate-level topology failures before apply.
- This seam does not make LUT replication production-ready by itself because the apply path still needs the rich post-apply LUT proof shape.

## Next Smallest Seam
Upgrade LUT apply/post-apply proof:
- controlled multi-replica LUT clone applier,
- exact source output pin proof,
- replica INIT and pin-mapping proof,
- boundary input net preservation proof,
- exact output sink repartition proof,
- rich `lut_cell_clone_v1` certificate emission that satisfies the strict validator.
