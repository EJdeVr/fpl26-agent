# P6 Short-Cone Controlled Apply - 2026-05-13

## Scope
- Expanded `ShortConeReplication.applyShortConeReplication(...)` from a one-copy hard stop into controlled per-copy cone cloning for all selected `replica_i` cone copies.
- Each selected cone copy now clones every cone LUT with unique cell names, preserves INIT and physical-to-logical pin mappings, connects proven boundary input nets, creates unique replica internal nets for every internal cone edge, creates one root output net per cone copy, and moves the exact planned sink group through the shared atomic sink mover.
- Short-cone post-apply proof now records per-copy clone maps, per-copy internal-net maps, root output net/driver-pin maps, planned and actual cone-copy placements, boundary preservation evidence, grouped sink proof for original plus every copy, and changed cells/nets/sites.
- Shared post-mutation sink evidence now emits `post_apply_sink_partition_mismatch` prefixes for driver-map proof failures, and replication proof failure classification recognizes short-cone internal-net and placement mismatch failures.

## Files Changed
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/shortcone/ShortConeReplication.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/PostMutationEvidence.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationContracts.java`
- `tests/unit/test_worker_feature_source.py`
- `docs/codex/repo_map.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/test_inventory.md`

## Verification
- `C:\fpl26\THESIS\tools\gradle-9.5.0\bin\gradle.bat -p java\rw_worker compileJava`
  - Failed locally: Gradle could not find a Java 17 toolchain and no toolchain download repository is configured.
- `python -m pytest tests/integration/test_rw_worker_lifecycle.py::RwWorkerLifecycleIntegrationTests::test_worker_start_health_check_and_shutdown -q`
  - Passed; this compiles the Java worker sources through the existing integration `javac` helper.
- `python -m pytest tests/unit/test_worker_feature_source.py -q`
  - Passed: 74 tests, 6 subtests.
- `python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py tests/unit/test_worker_feature_source.py -q`
  - Passed: 175 tests, 61 subtests.

## Notes
- TimingModel evidence remains planner evidence only; the apply proof is topology/evidence based and does not use TimingModel as certificate truth.
- FF, LUT, and equivalent-driver apply behavior was not weakened.
- No real-DCP topology-changing apply smoke is claimed in this handoff.

## Next Smallest Task
- Run an opt-in real-DCP short-cone apply smoke once a suitable benchmark/scope is selected, then inspect Vivado repair/signoff outcomes and any RapidWright logical/physical connectivity gaps.
