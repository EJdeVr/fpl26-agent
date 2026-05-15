# P6 Lightweight Placement Bucket Aggregation - 2026-05-15

## Scope

Implemented Prompt 18: reduce placement bucket overhead by separating rejected-target bucket counting from full `PlacementTargetEvidence` materialization.

This is a runtime/evidence seam only. It does not change placement legality, ranking rules, TimingModel budgets, Vivado attempts, certificates, equivalence, route, hold, pulse, or promotion gates. Equivalent-driver sandbox policy is unchanged.

## Code Changes

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/PlacementSearch.java`
  - Added `lightweightPlacementBucketProbe(...)` to classify rejected targets before full BEL-local evidence is materialized.
  - Added summary-only pin/site-wire compatibility helpers for rejected-target bucket accounting.
  - Added `PlacementBucketCollector.recordLightweight(...)` so rejected targets update aggregate counts and capped samples without building full evidence maps.
  - Updated FF/LUT region search and FF/LUT index builders to use the lightweight probe first.
  - Preserved full evidence materialization for legal targets, selected/returned alternatives, and bounded rejected samples.

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
  - Updated emitted `placement_bucket_collection_mode` to `lightweight_rejected_bucket_counts_full_legal_evidence_capped_samples`.

- `tests/unit/test_worker_feature_source.py`
  - Added source coverage for the lightweight rejected-bucket path and updated placement-index source checks.

- `docs/codex/interface_inventory.md`
- `docs/codex/test_inventory.md`
  - Documented the runtime-only bucket accounting contract and verification evidence.

## Verification

Unit/source tests:

```text
python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_action_presets.py tests/unit/test_replication_certificates.py -q
189 passed, 47 subtests passed
```

Direct Java compile:

```text
javac -cp <discover_rapidwright_jar()> -d java/rw_worker/build/classes/java/main java/rw_worker/src/main/java/**/*.java
passed
```

## Focused Smoke

### rosetta_digit-recognition_2025.1 mixed

- Run: `20260515T180710137494Z`
- Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter rosetta_digit-recognition_2025.1 --max-dcps 1 --compile-worker always`
- Summary: `tools/phase6/outputs/20260515T180710137494Z/rosetta_digit-recognition_2025.1/replicate.clustered.medium/summary.md`
- Timeline: `tools/phase6/outputs/20260515T180710137494Z/rosetta_digit-recognition_2025.1/replicate.clustered.medium/logs/timeline.md`
- Plan: `tools/phase6/outputs/20260515T180710137494Z/rosetta_digit-recognition_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Apply: `tools/phase6/outputs/20260515T180710137494Z/rosetta_digit-recognition_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_apply_0001.json`
- Result: same structured no-promotion path as the prior baseline/cache run: selected LUT source `grp_DigitRec_Pipeline_VITIS_LOOP_182_3_fu_822/ram_reg_uram_0_i_2`, selected net `grp_DigitRec_Pipeline_VITIS_LOOP_182_3_fu_822/ADDR_A[10]`, selected target `SLICE_X112Y9/B6LUT`, then rejected by `route_repair_changed_criticality_unfavorably` with `-13.365688 MHz`.
- Vivado opens/RW reloads: 3/2, unchanged.
- Bucket evidence: `placement_bucket_collection_mode=lightweight_rejected_bucket_counts_full_legal_evidence_capped_samples`; rejected samples include `placement_evidence_materialization=lightweight_bucket_sample`.
- Bucket counts stayed aligned with the post-placement-index-cache run: considered `2,960,104`, legal `1,585,532`, rejected `1,374,572`, failure buckets `clock_region_mismatch=380,632`, `occupied_bel=73,246`, `site_wire_unavailable=920,694`.
- Runtime comparison:
  - pre-cache baseline `20260515T161616228319Z`: plan `94.334s`, LUT index build `53,270.9525ms`, LUT index builds `4`
  - placement-index-cache run `20260515T174536769485Z`: plan `69.882s`, LUT index build `27,870.3236ms`, LUT index builds `2`
  - lightweight bucket run `20260515T180710137494Z`: plan `47.210s`, LUT index build `14,355.3633ms`, LUT index builds `2`

The total controller runtime was higher than the immediate prior cache smoke because Vivado checkpoint open/repair/save times varied upward, but the RapidWright planner segment improved and the selected candidate/outcome did not regress.

## Notes

- This seam intentionally keeps full evidence for legal and selected targets. The optimization only avoids full map construction for rejected targets that only need aggregate bucket counts plus capped samples.
- The unrelated pre-existing worktree change in `docs/codex/phase_briefs/P7_detour_move.md` was not touched.
