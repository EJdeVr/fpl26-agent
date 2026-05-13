# P6 Timing Estimate Params - 2026-05-13

## Scope
- Added config-governed clustered-replication timing-estimate action params for the shared RapidWright timing-estimate foundation.
- Kept behavior artifact-only: ranking and pruning remain false in both clustered presets, and no FF/LUT/short-cone planner scoring path consumes the fields.
- Made the active knobs visible in plan artifacts through `normalized_action_params` and `selected_planner_caps`.

## Files Changed
- `configs/action_presets.yaml`
  - Adds `timing_estimate_enabled`, `timing_estimate_max_candidates`, `timing_estimate_use_for_ranking`, `timing_estimate_use_for_pruning`, `timing_estimate_strong_unfavorable_margin_ps`, `timing_estimate_max_boundary_to_output_ratio`, and `timing_estimate_probe_after_rwroute` to `replicate.clustered.small` and `.medium`.
- `src/fpl26_agent/recipes/clustered_replication.py`
  - Normalizes the new params, hard-caps `timing_estimate_max_candidates`, validates finite threshold values, and round-trips them through action params and selected planner caps.
- `src/fpl26_agent/sessions/rw_worker_client.py`
  - Validates clustered replication request params and successful plan payload params so the timing-estimate fields cannot silently disappear from worker DTOs.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationModels.java`
  - Extends `ReplicationActionParams.fromJson()`, `toMap()`, and `sameSemantics()` coverage via the shared map.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
  - Validates the new fields on plan/apply requests and advertises timing-estimate param fields in the planner contract.
- `schemas/replication_certificate.schema.json`, test fixtures, and repo memory docs
  - Keep certificate-shaped selected planner caps and documentation aligned with the expanded param surface.

## Validation
- Requested Gradle command:
  - `.\gradlew -p java\rw_worker compileJava`
  - Result: failed because this checkout has no repo-root `gradlew`.
- Requested unit slice:
  - `python -m pytest tests/unit/test_rw_worker_client.py tests/unit/test_clustered_replication.py tests/unit/test_worker_feature_source.py -q`
  - Result: `113 passed, 33 subtests passed`.
- Adjacent config/certificate tests:
  - `python -m pytest tests/unit/test_action_presets.py tests/unit/test_equivalence.py tests/unit/test_history_artifacts.py -q`
  - Result: `41 passed`.
- Java worker compile helper:
  - `python -m pytest tests/integration/test_rw_worker_lifecycle.py -q`
  - Result: `4 passed`.

## Notes
- The timing model remains comparative and approximate. These params are config-visible controls for future estimate artifacts, not Vivado Fmax, signoff truth, certificate proof, route legality, hold/pulse evidence, promotion authority, or planner behavior in this seam.
- Future seams that emit timing estimates should persist these active threshold values beside the estimate evidence and only compare candidates produced under the same modeling assumptions.
