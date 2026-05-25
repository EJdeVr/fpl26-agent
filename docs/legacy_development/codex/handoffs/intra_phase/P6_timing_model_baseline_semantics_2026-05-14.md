# P6 TimingModel Baseline Semantics Handoff - 2026-05-14

## Scope Completed
- Fixed the RapidWright TimingModel artifact contract so driver-split estimates are explicitly pre-apply planner evidence, never post-route signoff evidence.
- Confirmed `TimingEstimateService` call sites are limited to FF/LUT/short-cone planner scoring/ranking paths.
- Confirmed `RouteRepair`, Python clustered-replication route repair, and `promotion_gate.py` do not invoke or consume RW timing evidence.

## Files Changed
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/TimingEstimateModels.java`
  - Added `DESIGN_STATE_PRE_APPLY_PLANNING`, baseline-status constants, and estimate/request fields for design state, not-post-route-signoff, and baseline status.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/TimingEstimateService.java`
  - Marked `estimateDriverSplit(...)` as immutable pre-apply planner evidence and records whether the pre-apply baseline was complete or incomplete.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/TimingEstimatePruning.java`
  - Carries design-state, not-post-route-signoff, and baseline-status evidence into pruning diagnostics.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfReplicationScoring.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/lut/LutReplicationScoring.java`
  - Add top-level `rw_timing_design_state`, `rw_timing_not_post_route_signoff`, and `rw_timing_baseline_status` for both measured and skipped/unavailable estimates.
- `src/fpl26_agent/validation/recipe_certificates.py`
  - Rejects short-cone RW timing evidence if it is explicitly marked post-route/post-apply while preserving the not-signoff truth contract.
- `tests/unit/test_worker_feature_source.py`
- `tests/unit/test_replication_certificates.py`
- `tests/p6_replication_fixtures.py`
  - Added source/certificate coverage for pre-apply-only RW timing evidence and route-repair/promotion-gate isolation.
- `docs/codex/repo_map.md`
- `docs/codex/test_inventory.md`
  - Updated repo memory for the clarified TimingModel contract and new coverage.

## Grounding Inspected
- `docs/sources/0_RW-TimingModel.pdf`: TimingModel is a lightweight approximate model for faster timing-driven algorithms, not signoff.
- `docs/sources/0_RWroute_explained.pdf`: RWRoute is routing/partial-routing machinery with QoR/runtime tradeoffs, not Vivado promotion truth.
- RapidWright TimingModel Javadoc: `TimingModel` calculates net delay using the lightweight FPT'19 model.
- RapidWright Implementation Basics: RWRoute uses the lightweight timing model, supports partial routing, and the docs explicitly note RapidWright does not estimate hold time.
- Local API refs under `docs/api_refs/rapidwright/` and `docs/api_refs/vivado/` reaffirm that Vivado remains route/hold/pulse/timing signoff authority.

## Verification
- `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_replication_certificates.py -q`
  - `135 passed, 34 subtests passed`
- `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_replication_certificates.py tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py -q`
  - `191 passed, 61 subtests passed`
- `.\gradlew -p java\rw_worker compileJava`
  - Not available in this checkout: repo root has no `gradlew`.

## Outcome
- Invalid mutated-design "original" TimingModel baselines cannot become promotion or route-repair gates in current code.
- RWRoute evidence remains route-clean evidence only: unrouted pins before/after, repair mode, timing-driven flag, and soft-preserve flag.
- TimingModel evidence remains bounded planner/ranking/pruning evidence and is explicitly marked as pre-apply, not post-route signoff.

## Next Suggested Seam
- Implement the scoring/admission revamp on top of this clarified contract: legal/proof-clean candidates should reach pre-apply TimingModel ranking, while Vivado remains the only promotion authority.
