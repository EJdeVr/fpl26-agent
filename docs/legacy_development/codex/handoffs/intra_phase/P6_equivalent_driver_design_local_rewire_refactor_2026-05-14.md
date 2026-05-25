# P6 Equivalent-Driver Design-Local Rewire Refactor Handoff - 2026-05-14

## Summary
- Refactored equivalent-driver rewiring so the mutation body is reusable on any supplied RapidWright `Design`.
- Added `EquivalentDriverPlanData` as a stable-name plan carrier for source/alternative drivers, sink groups, recovery evidence, repair mode, and planner score components.
- Added `EquivalentDriverMutationResult` so future sandbox timing can inspect:
  - source and alternative fanout before/after,
  - moved sinks on the alternative net,
  - unmoved sinks on the source net,
  - preserved existing alternative-net sinks,
  - changed cells/nets,
  - duplicate/lost original sink status.
- Existing real equivalent-driver apply now delegates to `applyEquivalentDriverRewireToDesign(...)` and returns the same `TacticMutationResult` shape as before.
- No sandbox timing, config, candidate ranking, certificate schema, or Vivado lifecycle behavior was changed in this seam.

## Files Changed
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/equivalent/EquivalentDriverRewire.java`
- `tests/unit/test_worker_feature_source.py`

## Verification
- Requested unit/source slice:
  - `python -m pytest tests/unit/test_replication_certificates.py tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py -q`
  - Result: `204 passed, 63 subtests passed`.
- Direct Java worker compile:
  - Discovered RapidWright standalone jar with `fpl26_agent.config.discover_rapidwright_jar()`.
  - Compiled all `java/rw_worker/src/main/java/**/*.java` with `javac`.
  - Output directory: `java/rw_worker/build/classes/java/main`.
  - Sandboxed compile hit the known RapidWright jar `AccessDeniedException`; rerun outside sandbox succeeded.
- `git diff --check` passed with only CRLF normalization warnings.

## Lifecycle Notes
- The refactor does not call `Design.readCheckpoint(...)`, `DcpStore.writeCurrent(...)`, `DcpStore.reloadFrom(...)`, or `cloneToScratch(...)`.
- No lifecycle `scratch_<iteration>.dcp` is created or written.
- Equivalent-driver real apply still runs through the existing clustered-replication apply path and writes only the normal candidate checkpoint after mutation.

## Next
- Add equivalent-driver post-rewire sandbox timing behind the single planned config switch `equivalent_driver_post_rewire_sandbox_enabled`.
- The next seam should use the new design-local helper on a disposable `Design.readCheckpoint(sourceIdentity.path())` object and must keep it outside the P5.5 candidate scratch lifecycle.
