# P6 LUT Pre-Apply Evidence - 2026-05-12

## Scope
- Added planner-side LUT source classification and input-boundary evidence for `lut_cell_replication_v1`.
- Integrated the evidence into `ClusteredReplicationService` plan artifacts before LUT mutation.
- Kept the existing LUT apply path unchanged; it still emits the older compact proof and remains non-production until the rich post-apply LUT proof is implemented.

## Files Changed
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/lut/LutSourceClassifier.java`
  - Classifies LUT sources as data, control, valid/ready protocol, state/FSM, reset/clock-like, unknown control risk, or unsupported.
  - Records source/net name tokens, sink pin mix, FF D vs control sink counts, LUT input sink count, and `NetSafety` flags.
  - Emits pre-apply rejection reasons such as `pre_apply_lut_state_or_fsm_source`, `pre_apply_lut_valid_protocol_source`, `pre_apply_lut_control_source`, `pre_apply_lut_reset_or_clock_like_source`, and `pre_apply_lut_unknown_control_risk`.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/lut/LutBoundaryPlanner.java`
  - Records connected LUT input pins and per-input boundary net evidence using shared `BoundaryEvidence` and `PostMutationEvidence` helpers.
  - Emits static/clock/control/fixed flags, site-local or unrouted classification, targeted-repair safety, physical driver evidence, site-pin/PIP evidence, and target-distance hooks.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
  - Runs name-only LUT classification before sink recovery and recovered-sink LUT classification before source admission.
  - Rejects non-data LUT sources before mutation with classifier evidence.
  - Adds `lut_source_classification`, `lut_boundary_evidence`, and `lut_pre_apply_admission` planner metadata for selected LUT plans.
  - Marks LUT plans with `rich_lut_certificate_required` so the old weak proof is not confused with production proof.
- `tests/unit/test_worker_feature_source.py`
  - Updated source-structure tests for the post-`EditService` split modules.
  - Added coverage for LUT pre-apply classifier and boundary evidence strings, plus the rich certificate validator guard.

## Validation
- Java compile:
  - `javac -cp C:\Users\emiel\AppData\Local\Programs\Python\Python313\Lib\site-packages\rapidwright\rapidwright-2025.2.1-standalone-win64.jar -d tools\phase6\tmp\lut_pre_apply_compile\rw_worker_classes <java sources>`
  - Result: passed when run outside the sandbox restrictions that blocked reading the local RapidWright jar.
  - Temporary compile output was removed after verification.
- Python tests:
  - `python -m pytest tests/unit/test_worker_feature_source.py -q`
    - `50 passed, 6 subtests passed`
  - `python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_worker_feature_source.py -q`
    - `115 passed, 43 subtests passed`

## Remaining Gap
- LUT apply still needs the next seam:
  - controlled multi-replica LUT cloning,
  - exact output sink partition proof,
  - actual replica INIT/pin-mapping proof,
  - rich `lut_cell_clone_v1` certificate emission.
- Until then, real forced LUT candidates should remain non-promotable under the strict rich LUT certificate contract from the prior seam.

## Next Smallest Seam
Upgrade `LutCellReplication.applyLutCellReplication(...)` or create `LutControlledCloneApplier` so the Java worker emits the rich post-apply topology proof required by the certificate validator.
