# P6 RW Route Repair Timing-Driven Default - 2026-05-12

## Scope
- Updated clustered replication RapidWright route repair to support both timing-driven and non-timing-driven `PartialRouter` repair modes.
- Made timing-driven partial repair the default for existing clustered replication apply callers.
- Preserved non-timing-driven repair as an explicit selectable Java mode.

## Files Changed
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/RouteRepair.java`
  - Added `RwRouteRepairMode`.
  - Default `repairFanoutUnroutedPinsWithRwRoute(...)` now calls `PartialRouter.routeDesignPartialTimingDriven(...)`.
  - Added shared `repairUnroutedPinsWithRwRoute(...)` mode-aware helper.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationModels.java`
  - Extended `RwRouteRepairEvidence` with `timing_driven` and `soft_preserve` fields.
- `tests/unit/test_worker_feature_source.py`
  - Updated source-level route-repair test for refactored files and both RW repair modes.

## Validation
- `gradle -p java\rw_worker compileJava`
  - Not available in this workspace: `gradle` is not on `PATH` and no Gradle wrapper is present.
- `python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_worker_feature_source.py::WorkerFeatureSourceTests::test_ff_driver_fanout_uses_split_count_and_partial_router_repair -q`
  - Passed: `62 passed, 37 subtests passed`.
- Benchmark first attempt inside sandbox:
  - Run: `20260512T184949164313Z`
  - Failed before tool work because Vivado exited on startup with `ERROR: [Common 17-356] Failed to install all user apps`.
- Benchmark rerun outside sandbox:
  - Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm ff_driver_fanout_replication_v1 --filter ispd16_example2 --max-dcps 1 --compile-worker always`
  - Run: `20260512T185023958124Z`
  - Java worker compile via benchmark `javac`: succeeded in `2.741s`.
  - Result: succeeded, 1 candidate, 1 promoted.
  - Fmax: `107.642626 -> 108.026358 MHz`, delta `+0.383732 MHz`.
  - RW route repair evidence: `partial_router_timing_driven_v1`, `timing_driven=true`, `soft_preserve=false`, unrouted pins `9 -> 0`.

## Comparison Against Prior Non-Timing-Driven Reference
- Reference run: `20260512T175909742541Z`
- Reference Fmax: `107.642626 -> 108.026358 MHz`, delta `+0.383732 MHz`.
- Reference RW route repair evidence: `partial_router_unrouted_pins_v1`, unrouted pins `9 -> 0`.
- Reference elapsed: `703.304s`.
- Timing-driven elapsed: `741.702s`.
- Reference RW apply: `47.970s`.
- Timing-driven RW apply: `55.149s`.
- Reference Vivado route repair: `81.880s`.
- Timing-driven Vivado route repair: `92.530s`.

## Interpretation
- On `ispd16_example2_2025.1`, timing-driven RW partial repair did not change the final promoted Fmax gain.
- It also did not reduce the number of unrouted pins handed to Vivado; both modes repaired `9 -> 0` in RW.
- This single run suggests no obvious benefit for this known positive FF split, and modest runtime increase. More runs or a harder route-repair case would be needed before treating timing-driven RW repair as a universal win.

## Open Follow-Up
- Consider exposing RW repair mode through action params if timing-driven repair helps some designs but slows known easy repairs.
- If more benchmark evidence shows consistent slowdown without Fmax or routability gain, revert the default to non-timing-driven while keeping timing-driven as an opt-in.
