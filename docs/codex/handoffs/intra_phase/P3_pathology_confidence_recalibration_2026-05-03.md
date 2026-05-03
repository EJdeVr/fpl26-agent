# P3 Pathology Confidence Recalibration - 2026-05-03

## Scope
- Recalibrated only Phase 3 pathology-classifier logic.
- Did not change `FeatureSnapshot` field names, JSON keys, schemas, DTOs, recipes, action policy, promotion, validation, or LLM behavior.

## Root Cause
- The magnitude-aware classifier made labels more plausible, but confidence was still too absolute: clear multi-cause `mixed` cases could emit `mixed` with `1.0`, and near-threshold spread with clock-region support could become `spread_dominated` with `1.0`.

## Changes
- `mixed` confidence reflects the strength of near-tied pathology evidence.
- Non-mixed confidence now includes margin over the next-highest pathology score.
- Clock-region span is now bounded support for tile spread rather than an additive term that can over-amplify near-threshold spread.

## Offline Benchmark Check
Reclassifying `tools/phase3/outputs/feature_benchmark_20260503T134041Z.jsonl` with the new logic changes the main suspicious cases as intended:
- `rosetta_3d-rendering_2025.1`: `spread_dominated 1.000` -> `mixed` with high near-tie confidence
- high-confidence mixed labels such as `amd_mini-isp_2025.1` and `vtr_mcml_2025.1` remain high confidence because the ambiguity itself is strongly evidenced

Borderline non-mixed labels remain possible without a hidden derived threshold, but their confidence now reflects margin over the runner-up score rather than raw threshold saturation.

## Tests
- Unit tests cover strong mixed confidence, near-threshold spread ambiguity, margin-aware non-mixed confidence, detour support, shared-fanout evidence requirements, endpoint-driven block classification, and extreme spread dominance.
