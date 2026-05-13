# P6 Short-Cone Forced Benchmarks Follow-Up - 2026-05-13

## Context
- Continued from `P6_short_cone_forced_benchmarks_2026-05-13.md`.
- Goal: run forced `short_cone_replication_v1` on `amd_mini-isp_2025.1` and `rosetta_digit-recognition_2025.1`, then reassess all five forced short-cone benchmark outcomes.
- TimingModel remains no-mutation comparative planner evidence only. No post-RWRoute timing probe was added or used.

## Source/Contract Inspection
- Re-inspected `ShortConeReplicationPlanner`, `ShortConeReplicationScoring`, `ShortConeReplication`, LUT/FF planner and scoring references, `TimingEstimateService`, and `TimingEstimatePruning`.
- Confirmed the active flow is still ranked candidate search, strict source/boundary admission, bounded TimingModel evidence for ranking/pruning only, and controlled short-cone apply with strict post-apply proof if mutation starts.

## New Benchmark Runs
- `20260513T172652929731Z` / `amd_mini-isp_2025.1` / `replicate.clustered.medium`
  - Outcome: rejected before mutation.
  - Reason: `short_cone_discovery_failed`.
  - Evidence: 2 short-cone sources searched, 0 cones admitted, 40 discovery rejections. Representative samples name control-like boundary input nets `isp_int/ccm_inst/ccm_tvalid` and `isp_int/ccm_inst/pipe_0_tvalid` with fanout and sink-site counts.
- `20260513T172759544318Z` / `rosetta_digit-recognition_2025.1` / `replicate.clustered.medium`
  - Outcome: rejected before mutation.
  - Reason: `short_cone_source_control_like`.
  - Evidence: 4 short-cone sources searched, 12 cones discovered, 12 rejected by source class, 6 discovery failures. Representative samples classify URAM address/control fanout as `state_or_fsm_short_cone_driver` with `pre_apply_short_cone_state_or_fsm_source`; the remaining discovery samples hit control-like boundary net `ap_enable_reg_pp0_iter0_reg`.

## Five-Benchmark Confidence Check
- `ispd16_example2_2025.1` (`20260513T170720911428Z`) remains the strongest ranked-search evidence case: 40 cones, 60 partitions, 4800 placements, and 1440 candidate topologies were rejected by `short_cone_clone_count_no_marginal_benefit` or `short_cone_boundary_cost_unfavorable`. Under current caps, no admitted short-cone topology had enough output-side benefit to justify its cone/boundary cost.
- `vtr_mcml_2025.1` (`20260513T171239383439Z`) rejected before mutation because supported short-cone discovery exceeded `max_cone_cells`; under the current bounded-cone contract, the tactic has no legal cone to apply.
- `rosetta_3d-rendering_2025.1` (`20260513T171504357591Z`) rejected before mutation on control-like boundary evidence (`ap_enable_reg_pp0_iter1`) plus broad-control/unrecoverable/unsupported scopes; no safe data short-cone candidate was admitted.
- `amd_mini-isp_2025.1` (`20260513T172652929731Z`) rejected before mutation because both short-cone candidates require cloning logic across valid/enable-style boundary nets. This is a safety/admission rejection, not a missed placement or timing-ranking issue.
- `rosetta_digit-recognition_2025.1` (`20260513T172759544318Z`) rejected before mutation because the candidates are FSM/state or control-boundary logic around URAM/training enable fanout. This is out of scope for the current data short-cone tactic.

## Caps Assessment
- I am satisfied the current `replicate.clustered.medium` short-cone caps are reasonable for this controlled tactic: `max_cone_cells=12`, `max_cone_depth=4`, `max_changed_cells=18`, `max_changed_nets=24`, and `placement_search_radius_tiles=30` already allow meaningful local cone copies while keeping certificate proof, repair scope, and runtime bounded.
- The two new rejections and two of the previous three are not cap-starved data cones; they are source/boundary safety rejects. Widening caps would not make those safe.
- `vtr_mcml` is the only cap-dominated case. Raising cone size/depth there would move this tactic toward broader combinational cloning, with higher certificate/repair risk and no artifact evidence that the wider cone is data-safe or Fmax-positive. I would not tune global caps from that single design without a separate bounded experiment.

## Verification
- First runs:
  - `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm short_cone_replication_v1 --filter amd_mini-isp_2025.1 --max-dcps 1 --compile-worker always` -> succeeded, pre-mutation rejection.
  - `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm short_cone_replication_v1 --filter rosetta_digit-recognition_2025.1 --max-dcps 1 --compile-worker always` -> succeeded, pre-mutation rejection.
- `python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py tests/unit/test_worker_feature_source.py -q` -> passed, 176 tests, 61 subtests.
- Regenerated detailed artifacts after a cleanup mistake:
  - `amd_mini-isp_2025.1` rerun `20260513T172652929731Z` -> succeeded, same pre-mutation rejection.
  - `rosetta_digit-recognition_2025.1` rerun `20260513T172759544318Z` -> succeeded, same pre-mutation rejection.

## Artifact/Cleanup Notes
- The known sandbox-only Vivado `load_features` startup issue was avoided by running the requested benchmarks outside the sandbox with approval.
- No apply, certificate, or equivalence artifacts were produced for these runs because both final outcomes rejected before mutation.
- Removed generated `.dcp`/`.edf` binaries from the regenerated new-run output/work directories using an extension-only filter. Confirmed zero remaining `.dcp`/`.edf` files under the two final new run IDs while retaining JSON/MD/candidate/plan/timeline artifacts.

## Remaining Gaps
- No forced short-cone benchmark in this five-design set reached clean topology plus no-gain, so the certificate-backed no-gain diagnosis path remains unit-tested but not benchmark-exercised here.
- The only actionable future experiment is a separate, explicitly scoped cap-sensitivity run for `vtr_mcml` if we want to learn whether larger bounded cones are ever worth their repair/certificate risk. I would not change default caps from the current evidence.
