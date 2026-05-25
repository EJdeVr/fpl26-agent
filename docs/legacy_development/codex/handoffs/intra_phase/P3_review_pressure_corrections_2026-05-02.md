# P3 Review Pressure Corrections - 2026-05-02

## Scope
- Phase 3 feature extraction only.
- Public `FeatureSnapshot`, schema, DTO, JSON, policy, recipe, promotion, validation, and LLM contracts remain unchanged.
- Corrected calculation semantics for existing worker-side fields:
  - `route_fragility_score`
  - `congestion_score`
  - `hard_block_crossing_score`

## Corrections
- Zero-PIP/site-local selected branches are still represented for path geometry, but they no longer imply low alternate-routing richness in route fragility or branch route pressure. The route-pressure helpers infer inter-site evidence from non-empty selected-branch PIP keys.
- Congestion keeps selected-branch tile/PIP reuse and branch sharing, but now also includes local thin-route pressure. That pressure is high only when low alternate-routing richness combines with detour, hard-block crossing, clock-region span, or nontrivial selected-branch route extent.
- Hard-block crossing continues to exclude endpoint resource involvement. Selected branch PIP tiles now count direct DSP/BRAM/RAMB/URAM tile types and clear hard-block interface/routing tile names, while IO-only and generic INT-only columns remain excluded.

## Files Changed
- `java/rw_worker/src/main/java/com/fpl26/rw/GeometryService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/TimingGraphService.java`
- `tests/unit/test_worker_feature_source.py`
- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/test_inventory.md`
- `docs/codex/handoffs/intra_phase/P3_review_pressure_corrections_2026-05-02.md`

## Tests
- Source and formula coverage was extended in `tests/unit/test_worker_feature_source.py` for:
  - low zero-PIP route fragility,
  - nonzero fragility for risky thin routes,
  - congestion response without route reuse/overlap,
  - zero-PIP direct branches not raising congestion,
  - interface-aware hard-block column classification that rejects IO/generic INT-only columns.
- Executed locally:
  - `python -m unittest tests.unit.test_worker_feature_source`
  - `python -m unittest discover -s tests/unit`
  - `python -m unittest discover -s tests/golden`
  - `python -m unittest tests.integration.test_rw_worker_feature_snapshot`
  - `python -m unittest discover -s tests/integration`
- `gradle -p java/rw_worker test` remains unavailable in this environment because `gradle` is not on `PATH`; the worker was compiled and exercised through the existing `javac` integration helper.

## Follow-Up Notes
- The local route-pressure formula remains a deterministic proxy based on RapidWright physical evidence, not Vivado congestion reports.
- Real Vivado/RapidWright integration should continue to use the existing opt-in/public-DCP worker tests; this seam does not add broad Vivado report parsing.
