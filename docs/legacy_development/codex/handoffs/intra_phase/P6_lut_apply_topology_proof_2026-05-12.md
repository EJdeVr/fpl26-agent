# P6 LUT Apply Topology Proof - 2026-05-12

## Scope
- Upgraded `lut_cell_replication_v1` apply evidence from the old weak single-clone proof into a strict controlled LUT post-apply topology proof.
- Kept the external method name `lut_cell_clone_v1` for certificate compatibility.
- Did not weaken route, hold, pulse, promotion, equivalence, or certificate gates.

## Files Changed
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/lut/LutCellReplication.java`
  - Supports the existing `selectedReplicaCount >= 1` plan loop with unique replica cell/net names.
  - Derives the source LUT output pin from the planned driver pin and proves that it drives the selected source net.
  - Replaces fragile `ECOTools.connectNet(...)` calls for replica LUT input/output pins with explicit EDIF logical-net attachment plus RapidWright physical site-pin attachment, matching the controlled FF clone pattern.
  - Copies `INIT` and physical-to-logical pin mappings, then proves replica mappings match the source.
  - Emits strict `variant_proof.lut_cell_clone` fields: source LUT identity, INIT, logical pin mapping, connected input pins, boundary input net evidence, planned/actual replicas, grouped sink proofs, changed objects, topology score components, and replica placements.
  - Uses `PostMutationEvidence.postMutationEvidenceForDrivers(...)` and an additional planned-vs-actual sink-group comparison to prove exact output sink repartition.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
  - Passes `plan.plannerScoreComponents` into the LUT applier so topology score evidence reaches the certificate proof.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/lut/LutReplicationScoring.java`
  - Normalizes accepted LUT pre-apply certificate status to `planned` instead of planner-internal `ranked_candidate`.
- `tests/unit/test_worker_feature_source.py`
  - Added source-level coverage for rich LUT post-apply proof shape and the explicit LUT boundary/output connection helpers.

## Validation
- Java compile:
  - `python -c "from pathlib import Path; from tests.integration.test_rw_worker_lifecycle import compile_worker; p=Path('tools/phase6/tmp/lut_apply_compile/rw_worker_classes'); p.mkdir(parents=True, exist_ok=True); compile_worker(p); print('javac_compile_ok', p.resolve())"`
  - Result: passed. Temporary compile output was removed after validation.
- Python unit tests:
  - `python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py tests/unit/test_worker_feature_source.py -q`
  - Result: `148 passed, 59 subtests passed`.
- Forced LUT benchmark smoke:
  - `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm lut_cell_replication_v1 --filter ispd16_example2 --max-dcps 1 --compile-worker always`
  - Final run: `20260512T212448805219Z`.
  - Result: benchmark succeeded, one LUT candidate applied, Vivado placement sync succeeded, targeted reroute succeeded, fast gate route/hold/pulse clean.
  - Fmax changed from `107.642626 MHz` to `107.089312 MHz`, so the candidate was correctly rejected with `no_contest_fmax_gain`.
  - Generated certificate validated manually with `validate_p6_replication_certificate(..., before_checkpoint=None, after_checkpoint=None)`: `p6_clustered_replication_valid`.

## Artifact Notes
- Final smoke artifacts:
  - `tools/phase6/outputs/20260512T212448805219Z/ispd16_example2_2025.1/replicate.clustered.medium/logs/timeline.md`
  - `tools/phase6/outputs/20260512T212448805219Z/ispd16_example2_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_apply_0001.json`
  - `tools/phase6/outputs/20260512T212448805219Z/ispd16_example2_2025.1/replicate.clustered.medium/artifacts/runs/ispd16_example2_2025.1/20260512T212448805219Z_replicate.clustered.medium/0001_0001_replicate-clustered-medium.replication_certificate.json`
- Latest output tree contains only the run `official_output.dcp` binary; no rejected preserved candidate DCP/EDF remained in that output tree after discard.

## Behavior Notes
- The LUT mutation can now produce a strict rich certificate instead of relying on the old weak proof.
- The first post-change smoke run exposed a raw RapidWright `sourceEhpi` null failure from `ECOTools.connectNet(...)`. The applier now avoids that path for LUT clone boundary/output pins and reports explicit post-apply proof failures if the controlled connection cannot be proven.
- The seam proves correctness of the applied topology, not optimizer quality. The selected `ispd16` LUT candidate was legal and certificate-valid but slower after repair.

## Open Risks / Next Smallest Task
- Add LUT-specific negative-Fmax diagnosis so clean certificate-valid LUT candidates rejected after timing do not end at only `no_contest_fmax_gain`.
- Run forced LUT on `rosetta_3d-rendering` and `vtr_mcml` to expose remaining planner/proof gaps.
- Consider moving the explicit EDIF+physical pin connection helper into a shared controlled-clone utility so LUT, FF, and short-cone do not duplicate this pattern.
