# P6 Clustered Replication Diagnostics Handoff - 2026-05-14

## Scope Completed
- Added bounded cross-tactic ranked-candidate diagnostics to the selected clustered-replication plan evidence.
- Added equivalent-driver no-gain diagnosis evidence to equivalent-driver score components and the equivalent-driver certificate topology score components.
- Added equivalent-driver-specific `no_contest_fmax_gain` diagnosis in the promotion gate without using RapidWright timing as a promotion decision input.
- Added tests covering the new source-level diagnostics and equivalent-driver no-gain reason mapping.

## Implementation
- `ReplicationCandidateEnvelope` now attaches:
  - `cross_tactic_ranked_candidate_summary`
  - `cross_tactic_ranked_candidate_summary_limit`
  - `cross_tactic_selected_candidate_rank`
  - `cross_tactic_summary_counters`
  - `cross_tactic_selected_candidate_evidence`
- The ranked summary is bounded to eight entries plus the selected candidate if it falls outside that bound.
- Cross-tactic counters now include generated, hard-reject envelope, model-eligible, Vivado-eligible, timing-estimated, timing-pruned, selectable, and planned Vivado-attempt counters per tactic.
- Equivalent-driver candidates now carry `equivalent_driver_no_gain_diagnosis` with:
  - source fanout relief,
  - route-span relief,
  - alternative fanout growth,
  - critical-sink moved status,
  - RapidWright timing expectation fields as planner evidence,
  - explicit Vivado final-truth wording.
- `EquivalentDriverRewire` preserves the bounded no-gain diagnosis map in certificate topology score components.
- `promotion_gate.py` now maps equivalent-driver no-gain certificates to concrete non-generic reasons such as:
  - `equivalent_driver_alternative_fanout_growth_dominates_source_relief`
  - `equivalent_driver_critical_sink_not_moved`
  - `equivalent_driver_source_relief_no_fmax_gain`
  - `clean_equivalent_driver_topology_no_fmax_gain`

## Safety Notes
- No route, hold, pulse-width, equivalence, or certificate gates were weakened.
- No planner ranking behavior was changed; this seam only adds diagnostics and no-gain reason refinement.
- The promotion gate still does not inspect `rw_timing` evidence. RapidWright timing remains planner/certificate evidence only.
- Diagnostics are bounded and avoid giant candidate arrays.

## Verification
- Unit/source tests:
  - `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py -q`
  - Result: `202 passed, 63 subtests passed`.
- Additional promotion-gate regression tests:
  - `python -m pytest tests/unit/test_promotion_gate.py -q`
  - Result: `34 passed, 3 subtests passed`.
- Direct Java compile:
  - RapidWright jar discovered with `fpl26_agent.config.discover_rapidwright_jar()`.
  - All `java/rw_worker/src/main/java/**/*.java` compiled with `javac`.
  - Output path: `java/rw_worker/build/classes/java/main`.
  - First sandbox compile hit a jar access-denied error; rerun outside the sandbox succeeded.

## Benchmark Status
- No Vivado benchmark smoke was run for this diagnostics-only seam.
- Existing artifacts inspected for context:
  - `tools/phase6/outputs/20260514T122917818414Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/`
  - `tools/phase6/outputs/20260514T131557108058Z/vtr_mcml_2025.1/replicate.clustered.medium/`

## Open Risks
- `hard_rejects_per_tactic` in the cross-tactic counters is envelope-scoped. Pre-envelope generation rejects remain in the existing tactic search summaries and `rejected_counts_by_reason`.
- Candidate JSON still stores the compact `CandidateResult` contract. Detailed candidate-selection evidence remains in the plan/apply/certificate/timeline artifacts.

## Next Smallest Task
- Run the next full seven-DCP diagnostics benchmark after the equivalent-driver planner/timing work settles, then verify every rejected candidate has either a concrete no-gain diagnosis or a tactic search-summary reason.
