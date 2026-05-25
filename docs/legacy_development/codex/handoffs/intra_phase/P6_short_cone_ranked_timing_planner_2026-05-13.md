# P6 Short-Cone Ranked Timing Planner - 2026-05-13

## Scope
- Added `ShortConeReplicationScoring` for short-cone candidate score components covering output fanout/route reduction, critical sink distance reduction, moved-sink fraction, replica-count marginal benefit, placement quality, cone size/depth overhead, boundary input cost/count/status, source/control risk, geometry slack, and TimingModel planner evidence fields.
- Added `ShortConeReplicationPlanner` for ranked short-cone candidate selection. It geometry-ranks accepted candidates, bounds TimingModel calls with `timing_estimate_max_candidates`, optionally reorders the timing-estimated prefix when `timing_estimate_use_for_ranking` is enabled, leaves incomplete estimates eligible, and records timing-pruned candidates through shared diagnostics.
- Updated `ClusteredReplicationService` so short-cone planning collects candidates instead of selecting the largest first available plan. Score-rejected short-cone candidates now emit rejection summaries and the loop continues to later candidates.
- Short-cone TimingModel evidence is still comparative planner evidence only: emitted with `not_signoff_truth` and `comparative_pre_vivado_ranking_only`, not certificate proof and not Vivado Fmax/WNS.

## Files Changed
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/shortcone/ShortConeReplicationPlanner.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/shortcone/ShortConeReplicationScoring.java`
- `tests/unit/test_worker_feature_source.py`
- `docs/codex/repo_map.md`
- `docs/codex/test_inventory.md`

## Verification
- `gradle -p java\rw_worker compileJava`
  - Failed locally: `gradle` is not on `PATH`.
- `C:\fpl26\THESIS\tools\gradle-9.5.0\bin\gradle.bat -p java\rw_worker compileJava`
  - Failed locally: Gradle could not find a Java 17 toolchain and no toolchain download repository is configured.
- `python -m pytest tests/integration/test_rw_worker_lifecycle.py::RwWorkerLifecycleIntegrationTests::test_worker_start_health_check_and_shutdown -q`
  - Passed; this compiles all Java worker sources through the existing integration `javac` helper.
- `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py -q`
  - Passed: 172 tests, 61 subtests.

## External References Checked
- RapidWright `TimingModel` Javadoc: confirms the model is a lightweight net-delay calculator and requires `build()` initialization before delay calculation use.
- RapidWright `TimingManager` Javadoc: confirms manager construction builds TimingModel/TimingGraph examples for a design, reinforcing that this seam should stay on the existing shared no-mutation TimingModel helper rather than design-level graph truth.
- RapidWright `TimingGraph` Javadoc: confirms TimingGraph is a weighted directed timing graph over design logic/net delays; no certificate or Vivado signoff dependency was added.

## Notes
- Java apply behavior was not expanded in this seam.
- FF/LUT ranking, scoring, placement, certificate validation, and pruning behavior were left unchanged.
- Short-cone multi-copy planning remains a planner/contract capability; apply-side multi-copy execution is still a separate upgrade.

## Next Smallest Task
- Upgrade short-cone apply to consume multiple ranked cone-copy placements end to end, or explicitly gate executable selected short-cone plans to one copy until that apply support lands.
