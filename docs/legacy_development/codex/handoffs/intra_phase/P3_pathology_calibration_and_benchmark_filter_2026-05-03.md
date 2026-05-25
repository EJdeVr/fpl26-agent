# P3 Pathology Calibration and Benchmark Filter - 2026-05-03

## Scope
- Corrected Phase 3 pathology classification semantics without changing `FeatureSnapshot` field names, schema keys, DTO names, policy/action behavior, recipes, promotion, validation, or LLM behavior.
- Calibrated existing default policy threshold values by prompt approval; no threshold keys were added or removed.
- Changed only the standalone Phase 3 benchmark tool's DCP discovery default so generated Output/Scratch DCPs are not double-counted as public benchmark inputs unless explicitly requested.

## Root Cause
- The previous classifier reported the winning saturated threshold ratio as `pathology_confidence`. On the full public benchmark sweep, several component scores often saturated at `1.0`, so confidence became `1.0` even when multiple pathologies were tied.
- Tie-breaking used enum string ordering, which could make labels such as `spread_dominated` win by lexical accident rather than semantic separation.
- `shared_fanout` could saturate from repeated critical nets alone, even when `fanout_hot_net_count == 0` and `fanout_cluster_score == 0.0`.
- After selected-branch hard-block corrections, `hard_block_crossing_score` no longer means endpoint involvement, so using it for `block_endpoint` classification was stale. Endpoint involvement is now represented by `block_endpoint_mix`.
- The recursive benchmark sweep included generated `Output`/`Scratch` checkpoints, including a duplicate `official_output.dcp`, which made the summary look like an extra benchmark.

## Changes
- `pathology_classifier.py` now ranks pathologies in an explicit deterministic priority order and returns `mixed` with reduced confidence for near-ties.
- `pathology_confidence` now represents confidence in one dominant pathology rather than raw threshold saturation.
- `shared_fanout` scoring now requires repeated critical-net evidence plus actual hot-fanout or sink-cluster evidence.
- `block_endpoint` scoring now uses `max(block_endpoint_mix.dsp, block_endpoint_mix.bram, block_endpoint_mix.uram)` and does not use route-column crossing.
- Default classifier thresholds are calibrated to reduce real-benchmark saturation: `shared_net_count_top20_min=10`, `fanout_cluster_score_min=0.40`, `routing_dominated_net_delay_fraction_min=0.80`, `detour_ratio_min=2.5`, and `moderate_spread_tiles_mean_max=150`.
- `tools/phase3/run_feature_extractor_benchmark.py` now skips DCPs under benchmark `Output` or `Scratch` directories by default, prints the skipped count, and adds `--include-output-dcps` for full recursive sweeps that intentionally include generated checkpoints.

## Files Changed
- `configs/default.yaml`
- `src/fpl26_agent/features/pathology_classifier.py`
- `tools/phase3/run_feature_extractor_benchmark.py`
- `tests/unit/test_feature_modules.py`
- `tests/unit/test_feature_snapshot_pipeline.py`
- `tests/unit/test_config.py`
- `tests/unit/test_phase3_benchmark_tool.py`
- `tests/golden/test_feature_snapshot_determinism.py`
- `docs/codex/interface_inventory.md`
- `docs/codex/test_inventory.md`
- `docs/codex/handoffs/intra_phase/P3_pathology_calibration_and_benchmark_filter_2026-05-03.md`

## Tests
- Focused tests cover deterministic margin-aware classification, near-tie `mixed`, shared-fanout evidence requirements, endpoint-driven block classification, calibrated default config values, and benchmark Output/Scratch DCP filtering.

## Notes
- The classifier still consumes only completed `FeatureSnapshot` values plus existing `PolicyThresholds`; it does not call tools and does not become policy/admission logic.
- Benchmark override plumbing remains unchanged. A benchmark override may still replace the calibrated defaults by benchmark ID.
- The benchmark discovery default is intentionally narrower than the original all-`.dcp` diagnostic sweep because generated checkpoints are not original benchmark inputs. The `--include-output-dcps` flag preserves the old diagnostic behavior.
