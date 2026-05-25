# P6 Config Scoring Admission Thresholds Handoff - 2026-05-14

## Scope Completed
- Added config-governed FF/LUT/short-cone scoring threshold fields to `replicate.clustered.small` and `replicate.clustered.medium`.
- Mirrored the expanded action-param contract through Python normalization, worker-client validation, Java `ReplicationActionParams`, planner contract JSON, and replication certificate selected-planner-caps schema.
- Added shared planner admission vocabulary in Java score components:
  - `planner_admission_tier`
  - `hard_rejection_reason`
  - `soft_scoring_flags`
  - `model_eligible_reason`
- Preserved current tactic behavior by keeping all new default values equal to existing hardcoded thresholds and keeping all benefit gate modes set to `hard`.

## Files Changed
- `configs/action_presets.yaml`
  - Adds the scoring threshold and gate-mode params to both clustered replication presets.
- `src/fpl26_agent/recipes/clustered_replication.py`
  - Parses, validates, normalizes, and echoes the new params.
- `src/fpl26_agent/sessions/rw_worker_client.py`
  - Requires the expanded clustered replication action-param surface on requests/plans.
- `schemas/replication_certificate.schema.json`
  - Allows and requires the new selected-planner-caps fields.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationModels.java`
  - Adds `PlannerAdmissionTier` and `putPlannerAdmissionEvidence(...)`.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
  - Validates new params and emits active scoring thresholds in search summaries.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfDriverFanoutReplication.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfReplicationScoring.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/lut/LutReplicationScoring.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/shortcone/ShortConeReplicationScoring.java`
  - Echo active thresholds and add admission-tier evidence without changing default decisions.
- `tests/p6_replication_fixtures.py`
- `tests/unit/test_action_presets.py`
- `tests/unit/test_clustered_replication.py`
- `tests/unit/test_rw_worker_client.py`
- `tests/unit/test_worker_feature_source.py`
  - Updated fixtures and source/unit coverage for the expanded contract.
- `docs/codex/repo_map.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/test_inventory.md`
  - Updated repo memory.

## Verification
- Direct Java worker compile with `javac` against the jar from `fpl26_agent.config.discover_rapidwright_jar()`.
  - Initial sandboxed run hit an access-denied compiler exception on the RapidWright jar under Python site-packages.
  - Re-run outside the sandbox completed successfully.
- `python -m pytest tests/unit/test_action_presets.py tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py tests/unit/test_worker_feature_source.py -q`
  - `148 passed, 33 subtests passed`
- `python -m pytest tests/unit/test_replication_certificates.py -q`
  - `46 passed, 28 subtests passed`

## Behavior Notes
- This seam does not loosen scoring behavior yet.
- FF fanout, LUT moved-sink thresholds, short-cone marginal benefit, and timing-pruning mode are now config/contract fields, but defaults preserve current hard gating.
- Existing proof/safety failures remain hard rejections.
- Current heuristic/benefit rejections can now be labeled separately in score components as `MODEL_ELIGIBLE` evidence without admitting extra Vivado attempts.

## Next Suggested Seam
- Use the new admission vocabulary to change benefit gates from hard rejections into TimingModel-ranked, tightly budgeted candidates where the source/sink/placement/boundary proof is clean.
