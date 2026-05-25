# P6 Equivalent-Driver TimingModel Ranking Handoff - 2026-05-14

## Scope Completed
- Added pre-apply RapidWright TimingModel evidence for `equivalent_driver_rewire_v1`.
- Kept TimingModel evidence planner-only and non-signoff; promotion remains Vivado route/hold/pulse/equivalence/Fmax gated.
- Extended the shared TimingModel request shape so a moved sink group can be measured against an existing alternative driver/net instead of only a synthetic replica placement.
- Bounded equivalent-driver emitted envelopes by the global TimingModel candidate budget when TimingModel is enabled, preventing forced equivalent-driver mode from selecting an unestimated fallback candidate after timing budget exhaustion.

## Implementation Notes
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/TimingEstimateModels.java`
  - Added `CandidateDriverEndpoint`.
  - Added request fields for `candidateDriversByGroupId` and `candidateOnlySinkPinsByGroupId`.
  - Added `equivalent_driver_status` to `DriverSplitTimingEstimate`.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/TimingEstimateService.java`
  - `estimateDriverSplit(...)` can now route candidate-side moved-sink estimates through an explicit existing driver/net.
  - Added candidate-only sink estimates for alternative-net existing sinks.
  - Preserves baseline status from original source-net pins only; alternative-net/candidate-only estimates do not create a mutated-design baseline.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
  - Equivalent-driver envelopes now participate in global TimingModel allocation.
  - Added `rw_timing_equivalent_driver_status`, `rw_timing_equivalent_driver_method=pre_apply_existing_alternative_driver_v1`, moved-output evidence, existing alternative sink count, ordering score, and pruning/rank-penalty evidence.
  - Equivalent-driver candidate emission is capped to `timing_estimate_max_candidates` globally when TimingModel is enabled.
- `tests/unit/test_worker_feature_source.py`
  - Added source guards for equivalent-driver TimingModel evidence and promotion-gate isolation.

## Verification
- `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py -q`
  - Result: `197 passed, 63 subtests passed`.
- Direct Java compile:
  - Used `fpl26_agent.config.discover_rapidwright_jar()` and compiled all `java/rw_worker/src/main/java/**/*.java` to `java/rw_worker/build/classes/java/main`.
  - Result: passed outside sandbox.
  - Note: sandbox compile still produced the known RapidWright standalone jar `AccessDeniedException`, so final compile was run outside sandbox as required.

## Benchmark Smoke
- Command, run outside sandbox as required:
  - `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm equivalent_driver_rewire_v1 --filter rosetta_3d-rendering_2025.1 --max-dcps 1 --compile-worker always`
- Final output:
  - Records: `tools/phase6/outputs/phase6_recipe_benchmark_20260514T151757713581Z.json`
  - Summary: `tools/phase6/outputs/phase6_recipe_benchmark_20260514T151757713581Z.md`
  - Scenario: `tools/phase6/outputs/20260514T151757713581Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/`
- Result:
  - Plan selected `equivalent_driver_rewire_v1`.
  - Ranked candidate count: `8`.
  - Selected candidate TimingModel rank: `1`.
  - `rw_timing_model_status=complete`.
  - `rw_timing_output_model_status=complete`.
  - `rw_timing_baseline_status=pre_apply_current_topology`.
  - `rw_timing_equivalent_driver_status=complete`.
  - `rw_timing_design_state=pre_apply_planning`.
  - `rw_timing_not_post_route_signoff=true`.
  - Vivado rejected on contest Fmax regression: `270.929287 -> 237.586125 MHz`, delta `-33.343162 MHz`.
  - Fast gate was route/hold/pulse clean; no promotion occurred.

## Notes From Intermediate Smokes
- Earlier smokes (`20260514T150951100460Z`, `20260514T151454652432Z`) showed the selected equivalent-driver candidate had `rw_timing_candidate_rank=13` and `timing_estimate_max_candidates_exhausted`.
- The root cause was equivalent-driver emitting up to the timing budget per source rather than across the whole planning pass.
- The final patch moved the cap to the global equivalent-driver candidate budget; the final smoke selected a TimingModel-ranked candidate.

## Open Risks
- The final smoke shows a local TimingModel-positive equivalent-driver candidate can still regress whole-design Vivado Fmax sharply. That is not a correctness bug, but it suggests equivalent-driver scoring still needs calibration against post-Vivado outcomes before increasing Vivado attempt budgets.
- Equivalent-driver TimingModel currently treats the alternative net's existing sinks as candidate-side load evidence, but it is still a local point-to-point model and not whole-design timing.
- Mixed-mode seven-DCP validation should be rerun after the next equivalent-driver calibration seam.

## Next Smallest Task
- Calibrate equivalent-driver ranking against the new TimingModel evidence:
  - penalize cases with zero moved-output improvement despite large critical-sink local improvement,
  - compare alternative-net existing fanout/load pressure to Vivado Fmax outcomes,
  - keep Vivado as final promotion truth.
