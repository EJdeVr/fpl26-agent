# P6 short-cone pre-cone source pruning handoff

## Scope Completed
- Started from clean checkpoint `8b38410` (`Instrument short-cone runtime diagnostics`).
- Added `ShortConeSourceClassifier.preConeSourceClassEvidence(...)` for target-independent, cone-independent source classification.
- Integrated a source-only pre-cone check before the existing unsafe-source rejection so forced short-cone runs can skip obvious static/clock/control/fixed/name-only sources before sink recovery and cone discovery.
- Integrated a recovered-sink-aware pre-cone check after sink recovery and before `ShortConeReplication.discoverShortCone(...)` so dominant FF-control sink mixes and dominant sink-name classes skip cone discovery.
- Kept the full `shortConeSourceClassEvidence(...)` after discovery for every ambiguous/pre-cone-allowed source.
- Added `short_cone_pre_cone_rejection_reason`, `short_cone_pre_cone_classification`, and sampled `short_cone_pre_cone_evidence` to `short_cone_search_summary` and rejected candidate summaries.

## Behavior Preserved
- Full short-cone source classifier semantics are unchanged for discovered cones, including cone-name, boundary-name, cone-depth/cell, and unknown-control-risk evidence.
- Ambiguous pre-cone sources still reach cone discovery and the full source classifier.
- FF/LUT source classification order is preserved ahead of short-cone source-only precheck when those tactics are enabled.
- Sink recovery, boundary proof, placement, scoring, TimingModel ranking, apply, certificates, route/hold/pulse/equivalence gates, and Vivado promotion truth were not weakened.

## Verification
- Requested unit slice:
  - `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py -q`
  - Passed: `158 passed, 45 subtests passed`
- Java worker compile-oriented integration harness:
  - `python -m pytest tests/integration/test_rw_worker_clustered_replication_contract.py -q`
  - Passed: `11 passed, 1 skipped, 13 subtests passed`
- This checkout still has no repo-root `gradlew`, so the integration harness provided Java compile proof.

## Open Risks
- This seam is source-test plus integration-harness verified; no forced short-cone benchmark was requested.
- Fixed-route source nets are rejected pre-cone using the existing hard source-safety policy and are classified under the existing reset/clock/static-like short-cone source family to avoid adding a new public rejection family.

## Next Small Task
- Run a forced `short_cone_replication_v1` smoke and compare `short_cone_pre_cone_rejects`, discovery calls, and discovery time before and after this gate.
