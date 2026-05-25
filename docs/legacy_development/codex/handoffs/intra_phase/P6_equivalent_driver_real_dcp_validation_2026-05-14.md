# P6 Equivalent-Driver Real-DCP Validation Handoff - 2026-05-14

## Scope Completed
- Validated forced `equivalent_driver_rewire_v1` on two real DCPs:
  - `rosetta_3d-rendering_2025.1`
  - `rosetta_digit-recognition_2025.1`
- Both runs produced real equivalent-driver candidates; no synthetic intermediate DCP state was needed.
- Found and fixed a certificate validator bug exposed by `rosetta_digit-recognition_2025.1`.

## Code Fix
- File: `src/fpl26_agent/validation/recipe_certificates.py`
- Previous behavior:
  - The common P6 certificate validator required total `candidate_sink_count <= max_candidate_sinks`.
  - That was too strict for clustered fanout proofs and contradicted the equivalent-driver planner/apply policy.
- New behavior:
  - Full sink proof is capped by `max_candidate_sinks * max_sink_groups`.
  - Every non-original moved group remains capped by `max_candidate_sinks`.
  - This preserves moved-group safety while allowing large original groups to remain on the source driver.
- Tests added in `tests/unit/test_replication_certificates.py`:
  - Large equivalent-driver full proof with bounded moved group passes.
  - Over-cap moved group fails.
  - Full proof above grouped cap fails.

## Verification
- Unit/source tests:
  - `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py tests/unit/test_action_presets.py -q`
  - Result: `202 passed, 63 subtests passed`.
- Direct certificate validation on emitted real-DCP certificates, without checkpoint identity re-fingerprinting:
  - `rosetta_3d-rendering_2025.1`: `p6_clustered_replication_valid`.
  - `rosetta_digit-recognition_2025.1`: `p6_clustered_replication_valid`.
- Note:
  - The rejected scratch DCPs had already been removed from `_work`, so full checkpoint-identity revalidation against the candidate DCP could not be rerun post hoc.
  - The JSON/certificate artifacts were retained and validated structurally/semantically with the fixed validator.

## Benchmark Smokes
- Commands were run outside the sandbox as required.

### rosetta_3d-rendering_2025.1
- Command:
  - `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm equivalent_driver_rewire_v1 --filter rosetta_3d-rendering_2025.1 --max-dcps 1 --compile-worker always`
- Records:
  - `tools/phase6/outputs/phase6_recipe_benchmark_20260514T152252889440Z.json`
  - `tools/phase6/outputs/phase6_recipe_benchmark_20260514T152252889440Z.md`
  - `tools/phase6/outputs/20260514T152252889440Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/`
- Outcome:
  - Candidate count: `1`.
  - Promoted: `0`.
  - Vivado opens: `3`.
  - Rejected by final contest Fmax: `270.929287 -> 237.586125 MHz`, delta `-33.343162 MHz`.
  - Reject reason: `no_contest_fmax_gain`.
  - Fast gate: route/hold/pulse clean.
  - Equivalence: `NOT_RUN` because Fmax failed first.
- Planner/apply evidence:
  - Search: `bounded_ranked_equivalent_driver_rewire_v2`.
  - Ranked candidates: `8`.
  - Selected rank: `1`.
  - Moved sinks: `29`.
  - Changed cells: `0`.
  - Changed nets: `2`.
  - Alternative existing sinks: `18`.
  - `rw_timing_model_status=complete`.
  - `rw_timing_equivalent_driver_status=complete`.
  - `rw_timing_candidate_ordering_score=0.308629`.
  - `rw_timing_effective_benefit_ps=537.2`.
  - `rw_timing_output_improvement_ps=0.0`.
  - `rw_timing_equivalent_driver_moved_output_improvement_ps=0.0`.
  - Certificate validates with the fixed validator.

### rosetta_digit-recognition_2025.1
- Command:
  - `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm equivalent_driver_rewire_v1 --filter rosetta_digit-recognition_2025.1 --max-dcps 1 --compile-worker always`
- Records:
  - `tools/phase6/outputs/phase6_recipe_benchmark_20260514T152508155901Z.json`
  - `tools/phase6/outputs/phase6_recipe_benchmark_20260514T152508155901Z.md`
  - `tools/phase6/outputs/20260514T152508155901Z/rosetta_digit-recognition_2025.1/replicate.clustered.medium/`
- Outcome:
  - Candidate count: `1`.
  - Promoted: `0`.
  - Vivado opens: `3`.
  - Rejected by final contest Fmax: `366.972477 -> 356.506239 MHz`, delta `-10.466238 MHz`.
  - Reject reason: `no_contest_fmax_gain`.
  - Fast gate: route/hold/pulse clean.
  - Equivalence: `NOT_RUN` because Fmax failed first.
- Planner/apply evidence:
  - Search: `bounded_ranked_equivalent_driver_rewire_v2`.
  - Ranked candidates: `8`.
  - Selected rank: `1`.
  - Admission tier: `MODEL_ELIGIBLE`.
  - Total source sinks: `135`.
  - Original group sinks: `117`.
  - Moved alternative group sinks: `18`.
  - Changed cells: `0`.
  - Changed nets: `2`.
  - Alternative existing sinks: `41`.
  - `rw_timing_model_status=complete`.
  - `rw_timing_equivalent_driver_status=complete`.
  - `rw_timing_candidate_ordering_score=0.274863`.
  - `rw_timing_effective_benefit_ps=309.3`.
  - `rw_timing_output_improvement_ps=-17.4`.
  - `rw_timing_equivalent_driver_moved_output_improvement_ps=0.0`.
  - Certificate validates with the fixed grouped sink cap.

## Baseline Comparison
- Old `rosetta_digit-recognition_2025.1` run:
  - `tools/phase6/outputs/20260514T122749173722Z/rosetta_digit-recognition_2025.1/replicate.clustered.medium/`
  - Rejected at apply with `replication_change_scope_invalid`.
  - Apply message: `candidate sink count exceeds max_candidate_sinks`.
- New `rosetta_digit-recognition_2025.1` run:
  - No apply-invalid cap rejection.
  - Candidate reaches Vivado fast gate and contest Fmax.
  - Certificate validates after fixing the validator cap semantics.
- Old `rosetta_3d-rendering_2025.1` run:
  - Also rejected by `no_contest_fmax_gain` with the same `-33.343162 MHz` Fmax regression.
  - New run has richer bounded candidate, TimingModel, and certificate evidence.

## Assessment
- Safety gates held:
  - No route/hold/pulse failure.
  - No apply-invalid mutation in the new smokes.
  - No weakened certificate or equivalence rules.
  - Vivado Fmax remained final promotion truth.
- The two rejections are evidence-backed, but the planner quality is still questionable:
  - Both selected candidates had zero moved-output improvement in the equivalent-driver TimingModel.
  - `rosetta_digit-recognition_2025.1` also had negative `rw_timing_output_improvement_ps=-17.4`.
  - The ranker still overvalues local critical-sink improvement relative to moved-output/no-load-benefit evidence.

## Open Risks
- Equivalent-driver ranking needs calibration before raising attempt budgets:
  - Penalize zero moved-output improvement more strongly.
  - Penalize negative output improvement even if local critical sink benefit is large.
  - Revisit alternative-net existing fanout/load growth as a stronger ranking penalty.
- Rejected scratch DCP cleanup prevents full post-hoc certificate identity validation. If future debugging needs this, preserve rejected candidate DCPs until after certificate validation or write the full validation result before cleanup.

## Next Smallest Task
- Calibrate equivalent-driver TimingModel/ranking:
  - Make moved-output improvement and alternative-net load pressure first-class rank terms.
  - Keep strongly bounded Vivado attempts.
  - Re-run forced equivalent-driver smokes on these two DCPs and at least one additional DCP with direct or induced equivalent-driver opportunities.
