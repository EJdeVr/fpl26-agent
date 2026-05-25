# P3 Feature Vector Shape Delta - 2026-05-03

## Scope Completed
- Added five compact Phase 3 `FeatureSnapshot` fields across Python dataclasses, JSON schema, Python worker validation, Java worker DTOs, Java feature calculations, fixtures, and tests.
- Added `feature_extraction.site_headroom_margin_tiles` to default config, typed config parsing, validation, `to_dict()`, benchmark overrides, and worker request payloads.
- Tightened bounded proxy contracts so `congestion_score`, `hard_block_crossing_score`, `route_fragility_score`, `critical_region_clb_site_headroom`, and `fanout_cluster_score_max` are contractually `[0, 1]`; existing `fanout_cluster_score` remains bounded.
- Changed clock-sensitive classifier evidence so `hold_margin_min_ns=None` contributes `0.0`, not `0.75`.
- Verified the Phase 3 benchmark tool already serializes `snapshot.to_dict()` and `worker_features` generically; no benchmark-tool code change was required.

## Feature Vector Shape Delta
- Added `critical_region_clb_site_headroom`: compact CLB/Slice placement headroom in the selected critical region expanded by `feature_extraction.site_headroom_margin_tiles`. This concretizes the source-doc nearby legal-site availability idea as CLB-only expanded-critical-region availability, not full Vivado legal-placement proof.
- Added `max_hot_net_fanout`: worst fanout among critical hot non-clock nets. This complements `fanout_hot_net_count` and differs from the worker support `max_net_fanout`, which is global design fanout and not policy-facing.
- Added `max_shared_net_path_count`: maximum number of selected critical paths containing the same net. This keeps `shared_net_count_top20` as the distinct repeated-net count while adding dominance/frequency severity.
- Added `max_shared_cell_path_count`: maximum number of selected critical paths containing the same cell. This keeps `shared_cell_count_top20` as the distinct repeated-cell count while adding dominance/frequency severity.
- Added `fanout_cluster_score_max`: best single critical hot-net sink-cluster separability. This complements `fanout_cluster_score`, which remains the mean over hot nets, and captures whether one replication candidate is unusually clean.
- Fields now contractually bounded `[0, 1]`: `net_delay_fraction_top20_mean`, `logic_delay_fraction_top20_mean`, `fanout_cluster_score`, `fanout_cluster_score_max`, `congestion_score`, `hard_block_crossing_score`, `critical_region_clb_site_headroom`, `block_endpoint_mix.*`, `route_fragility_score`, and `pathology_confidence`.
- Intentionally absent/deferred: donor slack, full congestion component dumps, full route-fragility component dumps, and a separate critical-region occupancy-density field.

## Known Limitations
- `critical_region_clb_site_headroom` is not Vivado placement legality.
- CLB headroom does not represent DSP/BRAM/URAM move freedom.
- Max shared counts indicate path dominance, not timing impact by themselves.
- Max fanout/cluster fields identify possible candidates, not guaranteed beneficial edits.

## Files Changed
- Python/config/schema: `src/fpl26_agent/types.py`, `schemas/feature_snapshot.schema.json`, `src/fpl26_agent/features/snapshot.py`, `src/fpl26_agent/features/pathology_classifier.py`, `src/fpl26_agent/sessions/rw_worker_client.py`, `src/fpl26_agent/config.py`, `configs/default.yaml`.
- Java worker: `java/rw_worker/src/main/java/com/fpl26/rw/dto/FeatureResponse.java`, `java/rw_worker/src/main/java/com/fpl26/rw/FeatureService.java`, `java/rw_worker/src/main/java/com/fpl26/rw/TimingGraphService.java`, `java/rw_worker/src/main/java/com/fpl26/rw/GeometryService.java`.
- Tests/fixtures: focused unit, golden, integration fixtures, DTO mirror/source regression tests, and benchmark override fixtures.
- Repo memory: `docs/codex/interface_inventory.md`, `docs/codex/test_inventory.md`, `docs/codex/dependency_map.md`, this handoff.

## Commands Run
- `python -m unittest tests.unit.test_feature_snapshot tests.unit.test_feature_snapshot_pipeline tests.unit.test_rw_worker_client tests.unit.test_config` - passed, 35 tests.
- `python -m unittest discover -s tests/golden` - passed, 11 tests.
- `python -m unittest tests.unit.test_p2_dto_mirrors tests.unit.test_worker_feature_source` - passed, 28 tests.
- `python -m unittest tests.integration.test_rw_worker_lifecycle` - passed, 4 tests.
- `python -m unittest tests.unit.test_feature_modules tests.unit.test_feature_snapshot_pipeline` - passed, 24 tests.
- `python -m unittest tests.integration.test_controller_baseline tests.integration.test_rw_worker_feature_snapshot` - passed, 5 tests.
- `python -m unittest tests.unit.test_phase3_benchmark_tool tests.unit.test_phase3_benchmark_serialization` - passed, 4 tests.
- Final regression: `python -m unittest discover -s tests/unit` - passed, 124 tests.
- Final regression: `python -m unittest discover -s tests/golden` - passed, 11 tests.
- Final regression: `python -m unittest tests.integration.test_controller_baseline tests.integration.test_rw_worker_feature_snapshot` - passed, 5 tests.

## Scope Boundaries Held
- No edits to policy, recipes, history, LLM, validation gates, promotion logic, action ranking, or benchmark qualification logic.
- No raw timing reports exposed upward.
- No donor-slack field, full congestion component dump, route-fragility component dump, or occupancy-density field added.
- No benchmark rerun was performed or required.
