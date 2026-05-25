# P3 selected-branch feature semantics handoff

## Scope completed
- Corrected the existing `FeatureSnapshot` support calculations for `congestion_score`, `route_fragility_score`, `hard_block_crossing_score`, `path_spread_tiles_mean`, `path_spread_tiles_max`, and `clock_region_span_mean`.
- Preserved the public `FeatureSnapshot`/`FeatureResponse` contract: no field names, DTO names, dataclass fields, schema keys, policy behavior, recipe behavior, promotion logic, or LLM behavior changed.
- Reused Vivado-exported `net_source_pins[i]` / `net_sink_pins[i]` as the selected branch identity. Routed branch walks now provide shared tile/PIP evidence for spread, clock-region span, hard-block crossing, congestion, and route-fragility internals.

## Calculation changes
- `path_spread_tiles_mean/max`: bounding-box tile span now includes timing-path cells plus selected branch-walk tiles only. Whole-net multisink PIPs are not included.
- `clock_region_span_mean`: now uses RapidWright clock-region coordinates and computes `(max_x - min_x) + (max_y - min_y)` per path.
- `hard_block_crossing_score`: now averages selected-branch hard-block route-column crossing severity. Endpoint DSP/BRAM/URAM cells alone do not increase it.
- `congestion_score`: now combines selected branch tile/PIP reuse, maximum branch sharing, hard-block column pressure, and a small local site-density component.
- `route_fragility_score`: now combines detour, branch route pressure, alternate-route richness, hard-block crossing, clock-region span, and fanout/shared critical pressure instead of counting detoured nets.

## Files changed
- `java/rw_worker/src/main/java/com/fpl26/rw/TimingGraphService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/GeometryService.java`
- `tests/unit/test_worker_feature_source.py`
- `tests/integration/test_rw_worker_feature_snapshot.py`
- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/test_inventory.md`
- `docs/codex/handoffs/intra_phase/P3_selected_branch_feature_semantics_2026-05-02.md`

## Tests run
- `python -m unittest discover -s tests/unit` -> passed, 99 tests.
- `python -m unittest discover -s tests/golden` -> passed, 11 tests.
- `python -m unittest tests.integration.test_rw_worker_feature_snapshot` -> passed, 3 tests.
- `python -m unittest discover -s tests/integration` -> passed, 14 tests, 2 skipped.

## Remaining proxy limitations
- Congestion remains a deterministic RapidWright route-pressure proxy, not a Vivado congestion report.
- Alternate-route richness is sampled from local uphill/downhill PIP degree along selected branch nodes.
- Zero-PIP site-wire branches contribute selected source/sink cell tiles for geometry but no PIP pressure.
- Live Vivado smoke remains opt-in through `FPL26_REAL_DCP`; it was not rerun in this seam.
