# P6 Name And Protocol Suspicion Proof - 2026-05-15

## Summary

Implemented a bounded `SourceSuspicionProof` stage for FF/LUT/short-cone clustered replication. The proof separates name-only suspicion from structural clock/reset/static/control/protocol risk and emits machine-readable evidence into candidate summaries and plan JSON.

Safety posture:
- Existing classifier hard gates remain intact for real clock/reset/static/control, unsupported source types, control-pin sinks, broad control, and protocol split evidence.
- Name-only clean data-path suspicion is downgraded only to soft scoring flags when source sinks are data pins and boundary proof is clean.
- No Vivado attempts, TimingModel caps, equivalent-driver sandbox policy, route/hold/pulse/equivalence/certificate gates, or cross-tactic ranker behavior were changed.

## Code Changes

- Added `java/rw_worker/src/main/java/com/fpl26/rw/edit/SourceSuspicionProof.java`.
- FF integration:
  - `FfDriverFanoutReplication` emits source suspicion proof for accepted/rejected FF assessments.
  - `FfReplicationScoring` consumes proof and appends soft flags only when clean.
- LUT integration:
  - `LutReplicationScoring.addNameOnlySourceSuspicionEvidence(...)` now delegates to `SourceSuspicionProof`.
  - `ClusteredReplicationService` passes source net/cell into the proof stage.
- Short-cone integration:
  - `ShortConeReplicationScoring` uses `SourceSuspicionProof` before scoring/admission evidence.
- Early hard-reject diagnostics in `ClusteredReplicationService` now include `source_suspicion_*` fields.
- `ReplicationCandidateEnvelope` forwards the source suspicion proof fields into cross-tactic candidate summaries.
- Source/unit test coverage updated in `tests/unit/test_worker_feature_source.py`.

## Verification

Unit tests:

```text
python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py -q
215 passed, 63 subtests passed
```

Java compile:

```text
javac -cp <discover_rapidwright_jar()> -d java/rw_worker/build/classes/java/main @java/rw_worker/build/sources.arg
passed
```

Final focused benchmark smokes:

- `vtr_mcml_2025.1`, forced FF:
  - Record: `tools/phase6/outputs/phase6_recipe_benchmark_20260515T144028131369Z.json`
  - Summary: `tools/phase6/outputs/20260515T144028131369Z/vtr_mcml_2025.1/replicate.clustered.medium/summary.md`
  - Plan: `tools/phase6/outputs/20260515T144028131369Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
  - Outcome: promoted, `+0.155375 MHz`, equivalence PASS, 2 Vivado opens, 2 RW reloads.
  - Plan JSON includes 26 `source_suspicion_proof` occurrences.

- `logicnets_jscl_2025.1`, mixed:
  - Record: `tools/phase6/outputs/phase6_recipe_benchmark_20260515T144519244177Z.json`
  - Summary: `tools/phase6/outputs/20260515T144519244177Z/logicnets_jscl_2025.1/replicate.clustered.medium/summary.md`
  - Plan: `tools/phase6/outputs/20260515T144519244177Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
  - Outcome: promoted, `+0.979493 MHz`, equivalence PASS, 2 Vivado opens, 2 RW reloads.
  - Plan JSON includes 70 `source_suspicion_proof` occurrences.

- `amd_mini-isp_2025.1`, mixed extra suspicion smoke:
  - Record: `tools/phase6/outputs/phase6_recipe_benchmark_20260515T144931766241Z.json`
  - Summary: `tools/phase6/outputs/20260515T144931766241Z/amd_mini-isp_2025.1/replicate.clustered.medium/summary.md`
  - Plan: `tools/phase6/outputs/20260515T144931766241Z/amd_mini-isp_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
  - Outcome: structured rejection, `pre_apply_lut_control_source`, 1 Vivado open, 1 RW reload.
  - Plan JSON includes 14 `source_suspicion_proof` occurrences, including `source_suspicion_control_pin_sink` and `source_suspicion_structural_control` hard evidence.

Promotion safety evidence:
- vtr and logicnets timelines show fast gate route/hold/pulse checks succeeded after apply.
- Both promoted smokes wrote replication certificates and passed promotion-gate equivalence via certificate match.
- amd rejection did not apply; final verification succeeded and rejection is explained by structural source proof.

## Remaining Gaps

- The final smokes did not encounter a clean name-only data-path candidate to downgrade to soft in a real DCP. Unit/source tests cover that path, and the proof fields are present in plan JSON.
- Protocol-bundle split is supported as a hard proof field, but current bounded detection only consumes explicit local evidence and does not run broad recursive protocol inference. This preserves runtime and avoids heuristic false positives.
