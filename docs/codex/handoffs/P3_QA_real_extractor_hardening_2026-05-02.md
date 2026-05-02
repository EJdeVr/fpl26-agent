# P3 QA real-extractor hardening handoff

## Scope completed
- Replaced worker-side synthetic feature proxies with RapidWright extractor-backed support data.
- `TimingGraphService` now uses RapidWright `TimingManager`/`TimingGraph` paths, timing edges, repeated critical nets/cells, routed PIPs, endpoint tiles, and config-backed high-fanout extraction.
- `GeometryService` now derives spread, clock-region span, hard-block crossing, congestion, and route fragility from critical-path geometry plus real fabric/site resources in the critical-path region.
- Added `feature_extraction.critical_path_count`, `feature_extraction.detour_top_n`, and `feature_extraction.high_fanout_min` to typed config loading and CLI startup logging.
- Preserved the final P3 Python assembly boundary: `FeatureSnapshot.contest` still comes only from Vivado `ContestClockMetrics`, and hold margin comes from the Vivado fast-gate result.

## Scope exceptions and deferrals
- Human prompt approval covers keeping `src/fpl26_agent/features/snapshot.py` and the minimal `controller.py` baseline snapshot wiring as P3 scope.
- `benchmark_id=Path(input_dcp).stem` remains an explicit P3 deferral; benchmark-ID override infrastructure is later-phase work.
- No policy admission/ranking, recipes, promotion gates, history, benchmark override behavior, or LLM code was added.

## Source provenance
- Worker feature mechanics were adapted from the Apache-2.0 official contest repo primitives: `get_critical_high_fanout_nets`, `extract_critical_path_pins` / `extract_critical_path_cells`, `analyze_critical_path_spread`, `analyze_net_detour`, `analyze_fabric_for_pblock`, `get_tile_info`, and `search_sites`.
- The Java comments document this provenance near the adapted extraction logic.

## Tests run during implementation
- `$env:PYTHONPATH='src'; python -m unittest tests.unit.test_config tests.unit.test_rw_worker_client tests.unit.test_feature_snapshot_pipeline tests.unit.test_worker_feature_source tests.unit.test_main` -> passed, 23 tests.
- `$env:PYTHONPATH='src'; python -m unittest tests.integration.test_rw_worker_feature_snapshot` -> passed, 2 tests.
- `$env:PYTHONPATH='src'; python -m unittest tests.integration.test_controller_baseline` -> passed, 2 tests.

## Notes
- Local `javac` produced class files and no type errors, but the installed RapidWright standalone jar/JDK combination still prints a Windows `AccessDeniedException` diagnostic while closing the jar. The Python integration tests compile and run the worker successfully despite that diagnostic.
