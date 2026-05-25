# P3 QA real-extractor hardening handoff

## Scope completed
- Replaced worker-side synthetic feature proxies with RapidWright extractor-backed support data.
- Corrective pass: `contest_clock.tcl` now exports bounded top contest-clock paths with Vivado `DATAPATH_NET_DELAY`, `DATAPATH_LOGIC_DELAY`, cells, nets, pins, and explicit per-net `net_source_pins` / `net_sink_pins`. The branch-pin lists are positional: `net_source_pins[i]` and `net_sink_pins[i]` correspond to `nets[i]`.
- `TimingGraphService` now requires Vivado contest critical-path evidence and uses RapidWright only for support data around those objects: repeated critical nets/cells, routed PIPs, endpoint/cell tiles, hard-block/resource classification, and config-backed high-fanout extraction.
- Corrective QA pass fixed the remaining semantic regressions: routed detour is measured with the official contest-style node-chain formula for each Vivado contest source/sink branch, not whole routing-tree PIP count, shortest PIP-hop count, or an arbitrary first sink; `block_endpoint_mix` is derived from Vivado startpoint/endpoint cells only, not all interior path cells.
- `GeometryService` now derives spread, clock-region span, hard-block crossing, congestion, and route fragility from critical-path geometry plus real fabric/site resources in the critical-path region.
- Added `feature_extraction.critical_path_count`, `feature_extraction.detour_top_n`, and `feature_extraction.high_fanout_min` to typed config loading and CLI startup logging.
- Preserved the final P3 Python assembly boundary: `FeatureSnapshot.contest` still comes only from Vivado `ContestClockMetrics`, and hold margin comes from the Vivado fast-gate result.
- Missing contest critical-path evidence is surfaced as a worker/client error, `critical_path_source` must be exactly `vivado_contest_paths`, and `build_feature_snapshot(...)` rejects zero `critical_path_count`; no final snapshot treats missing evidence as measured zero.

## Scope exceptions and deferrals
- Human prompt approval covers keeping `src/fpl26_agent/features/snapshot.py` and the minimal `controller.py` baseline snapshot wiring as P3 scope.
- `benchmark_id=Path(input_dcp).stem` remains an explicit P3 deferral; benchmark-ID override infrastructure is later-phase work.
- No policy admission/ranking, recipes, promotion gates, history, benchmark override behavior, or LLM code was added.

## Source provenance
- Worker feature mechanics were adapted from the Apache-2.0 official contest repo primitives: `get_critical_high_fanout_nets`, `extract_critical_path_pins` / `extract_critical_path_cells`, `analyze_critical_path_spread`, `analyze_net_detour`, `analyze_fabric_for_pblock`, `convert_fabric_region_to_pblock`, `get_design_info`, `search_cells`, `get_tile_info`, and `search_sites`.
- The Tcl branch export follows the official `extract_critical_path_pins` path convention: adjacent pins on the same cell are cell arcs, while adjacent pins on different cells identify the routed net branch. Vivado pin direction is used to orient each branch source/sink when possible. If Vivado does not yield exactly one branch pair per emitted net, the Tcl errors before emitting an invalid `FPL26_CONTEST_PATH` row.
- The Java comments document this provenance near the adapted extraction logic.

## Tests run during implementation
- `$env:PYTHONPATH='src'; python -m unittest tests.unit.test_config tests.unit.test_rw_worker_client tests.unit.test_feature_snapshot_pipeline tests.unit.test_worker_feature_source tests.unit.test_main` -> passed, 23 tests.
- `$env:PYTHONPATH='src'; python -m unittest tests.integration.test_rw_worker_feature_snapshot` -> passed, 2 tests.
- `$env:PYTHONPATH='src'; python -m unittest tests.integration.test_controller_baseline` -> passed, 2 tests.
- Corrective verification:
  - `$env:PYTHONPATH='src'; python -m unittest discover -s tests/unit` -> passed, 73 tests.
  - `$env:PYTHONPATH='src'; python -m unittest discover -s tests/golden` -> passed, 6 tests.
  - `$env:PYTHONPATH='src'; python -m unittest discover -s tests/integration` -> passed, 14 tests, 2 skipped.
  - `$env:PYTHONPATH='src'; python -m unittest tests.unit.test_timing_math tests.integration.test_vivado_real_smoke` -> passed, 9 tests, 1 skipped.
  - `$env:PYTHONPATH='src'; python -m unittest tests.unit.test_timing_math tests.unit.test_rw_worker_client tests.unit.test_feature_snapshot_pipeline tests.unit.test_worker_feature_source tests.integration.test_rw_worker_feature_snapshot` -> passed, 29 tests.
  - `$env:PYTHONPATH='src'; python -m unittest tests.integration.test_rw_worker_feature_snapshot` -> passed, 3 tests. This uses captured Vivado `FPL26_CONTEST_PATH` rows parsed by the production parser, sends the parsed rows to the real Java worker, and verifies deterministic schema-valid snapshots on `vexriscv_re-place_2025.1.dcp` and `amd_mini-isp_2025.1.dcp`.
  - Follow-up contest-equivalent detour spot-check values after replacing PIP-hop/corridor proxies: `vexriscv` produced `max_detour_ratio=1.1333333333333333`, `mean_detour_ratio_top10=1.0444444444444445`, `route_fragility_score=0.3333333333333333`, and `block_endpoint_mix={'lut': 0.0, 'dsp': 0.0, 'bram': 0.0, 'uram': 0.0}`; `amd_mini-isp` produced `max_detour_ratio=1.5`, `mean_detour_ratio_top10=1.1704545454545454`, `route_fragility_score=0.5`, and `block_endpoint_mix={'lut': 0.0, 'dsp': 0.0, 'bram': 0.5, 'uram': 0.0}`.
  - Optional live Vivado smoke was run locally on both public DCPs:
    - In the sandboxed shell, Vivado failed before Tcl execution with `ERROR: [Common 17-356] Failed to install all user apps.` The same command was rerun outside the sandbox so Vivado could initialize its user app/cache directories.
    - `$env:PYTHONPATH='src'; $env:FPL26_REAL_DCP='C:\fpl26\THESIS\fpl26-benchmarks\Input\fpl26_contest_benchmarks\vexriscv_re-place_2025.1.dcp'; python -m unittest tests.integration.test_vivado_real_smoke` -> passed, 1 test in 30.159s.
    - `$env:PYTHONPATH='src'; $env:FPL26_REAL_DCP='C:\fpl26\THESIS\fpl26-benchmarks\Input\fpl26_contest_benchmarks\amd_mini-isp_2025.1.dcp'; python -m unittest tests.integration.test_vivado_real_smoke` -> passed, 1 test in 33.985s.
  - These live smokes prove the Tcl path-export boundary for both local public DCPs, including `len(net_source_pins) == len(nets)`, `len(net_sink_pins) == len(nets)`, and non-empty branch pins on every returned path. CI still relies on captured-output parser coverage and parser-to-worker real-worker coverage because live Vivado is opt-in.

## Follow-up detour semantics
- `TimingGraphService` now builds a `Map<Node, Node>` from each routed PIP downstream/end node to its upstream/start node, resolves the source and sink `SitePinInst` from explicit Vivado-exported `net_source_pins[i]` / `net_sink_pins[i]`, starts at the sink pin connected node, walks back to the source node, and accumulates `currentNode.getTile().getManhattanDistance(upstreamNode.getTile())`.
- The detour ratio is `routed_path_length / Manhattan(source_tile, sink_tile)`, bounded to at least `1.0` as in the prior Phase 3 behavior. Nets with no PIPs do not emit routed detour evidence; routed nets whose exact source/sink node chain cannot be resolved fail the worker request instead of returning a proxy ratio.
- The worker no longer infers branch identity from `pins[2*i]` / `pins[2*i+1]`. Captured parser-to-worker coverage deliberately scrambles the global `pins` list for `amd_mini-isp` while keeping explicit branch fields correct, and the real-worker detour values remain locked.

## Notes
- Local `javac` produced class files and no type errors, but the installed RapidWright standalone jar/JDK combination still prints a Windows `AccessDeniedException` diagnostic while closing the jar. The Python integration tests compile and run the worker successfully despite that diagnostic.
