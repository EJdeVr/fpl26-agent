# P3 Pathology Magnitude Scoring - 2026-05-03

## Scope
- Refined only Phase 3 pathology-classifier calculations from existing `FeatureSnapshot` fields and existing `PolicyThresholds`.
- Did not change `FeatureSnapshot` field names, JSON/schema shape, DTOs, recipes, action policy, promotion, validation, or LLM behavior.

## Root Cause
- The prior calibration still clipped most component scores at `1.0`, so several public benchmark snapshots collapsed into zero-confidence `mixed` even when one pathology had much stronger raw evidence.
- `max_detour_ratio` could dominate by itself without broad detour support from `mean_detour_ratio_top10`.
- A single hot fanout net could still make repeated critical nets look like saturated shared-fanout evidence.
- `pathology_confidence` for `mixed` still read like "not confident" even when the emitted mixed diagnosis was strongly supported by multiple high-scoring pathologies.

## Changes
- Pathology ranking now uses magnitude-aware internal scores, while emitted confidence remains bounded in `[0, 1]`.
- `mixed` confidence now represents confidence in the emitted mixed diagnosis.
- Detour dominance combines peak detour with mean top-10 detour support.
- Spread dominance preserves magnitude above the configured spread threshold and includes a bounded clock-region-span boost.
- Shared-fanout dominance uses graded hot-net support plus sink-cluster evidence; one hot net alone no longer saturates the score.
- Endpoint hard-block evidence remains derived from `block_endpoint_mix`, not selected-branch route-column crossing.

## Benchmark Reclassification Check
Offline reclassification of `tools/phase3/outputs/feature_benchmark_20260503T125949Z.jsonl` with the new classifier reduced suspicious zero-confidence mixed labels. Strong specific cases now classify as `spread_dominated`, `block_endpoint`, `routing_dominated`, or `detour_dominated`, while close multi-cause cases remain `mixed` with meaningful confidence.

## Tests
- Focused unit tests cover deterministic classification, nonzero mixed confidence for strong ties, graded shared-fanout evidence, endpoint block priority over detour max-only evidence, mean-detour support, extreme spread/clock-region-span dominance, detour-heavy snapshots, and weak mixed cases.
