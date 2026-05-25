# P6 Short-Cone Pre-Apply Admission - 2026-05-13

## Scope
- Added `ShortConeSourceClassifier` for conservative short-cone root/source classification before placement search.
- Added `ShortConeBoundaryPlanner` for one-row-per-boundary-input evidence, including logical/physical driver evidence, site-pin/PIP evidence, `NetSafety` flags, safe-repair status, route class, and TimingModel planner hooks marked `not_signoff_truth`.
- Wired the classifier and boundary planner into `ClusteredReplicationService` so non-data short-cone roots and unsafe/unresolved/site-local-or-unrouted/hard/control-like boundary inputs reject before plan emission.
- Added `short_cone_pre_apply_admission` to selected short-cone plan artifacts without changing short-cone apply behavior.

## Files Changed
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/shortcone/ShortConeSourceClassifier.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/shortcone/ShortConeBoundaryPlanner.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
- `tests/unit/test_worker_feature_source.py`
- `docs/codex/repo_map.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/test_inventory.md`

## Verification
- `python -m pytest tests/integration/test_rw_worker_lifecycle.py::RwWorkerLifecycleIntegrationTests::test_default_config_launches_real_worker_when_compiled -q`
  - Passed; worker sources compiled through the repo's existing `javac` integration path.
- `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py -q`
  - Passed: 140 tests, 45 subtests.

## External References Checked
- RapidWright `TimingModel` Javadoc confirms TimingModel calculates/estimates net delay in picoseconds and must remain planner evidence here, not certificate truth or Vivado signoff timing.
- RapidWright report-timing example was rechecked for timing-report context; this seam does not consume or claim Vivado Fmax/WNS.

## Notes
- The repo still has no root `.\gradlew`, and `tools/phase0/gradle.ps1` points at a missing local Gradle install, so Java compile verification used the existing integration `javac` helper.
- Short-cone apply behavior is unchanged. It still recomputes discovery and clones the bounded cone as before; this seam only adds stricter plan admission evidence.
- The strict short-cone certificate contract remains the production proof boundary. TimingModel hook fields in admission evidence are planner-only and marked `not_signoff_truth`.

## Next Smallest Task
- Use the new source/boundary admission evidence for ranked short-cone candidate scoring without broadening cone size/depth limits or relaxing certificate proof requirements.
