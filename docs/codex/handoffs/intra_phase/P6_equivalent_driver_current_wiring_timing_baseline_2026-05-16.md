# P6 Equivalent-Driver Current-Wiring Timing Baseline

Date: 2026-05-16

## Scope

Changed equivalent-driver selection so the current-wiring no-op baseline is
compared at the timing-aware decision point, not only during pre-sandbox
structural ranking. This is a behavior change for equivalent-driver candidates
only. It does not weaken structural proof, sandbox confidence, certificates,
route/hold/pulse gates, or Vivado promotion gates.

## Root Cause

The synthetic current-wiring candidate previously lost during pre-sandbox
ranking to any complete positive planner-score mutation. TimingModel could
later mark that mutation as non-beneficial, but the no-op baseline was no
longer in the race. That allowed raw forced no-sandbox ED to apply a mutation
whose conservative ED TimingModel score was negative.

## Implementation

- Added an ED-only post-TimingModel current-wiring comparison in
  `ReplicationCandidateEnvelope.selectPlanJson`.
- Current wiring is represented as:
  - baseline score `0.0`,
  - no route growth,
  - no changed objects,
  - policy `no_op_abstain_compared_after_conservative_ed_timing_v1`.
- An equivalent-driver mutation now beats current wiring only when conservative
  ED TimingModel evidence is complete and positive:
  - `rw_timing_candidate_ordering_score > 0.0`,
  - `rw_timing_effective_benefit_ps > 0.0`.
- Complete non-positive ED TimingModel evidence prunes the ED mutation with:
  `equivalent_driver_current_wiring_timing_baseline_wins`.
- If ED sandbox is disabled and conservative TimingModel evidence is
  incomplete, the ED mutation cannot prove it beats current wiring and is
  pruned with:
  `equivalent_driver_current_wiring_timing_baseline_confidence_incomplete`.
- If ED sandbox is enabled and conservative TimingModel evidence is incomplete,
  the existing one-sandbox confidence policy remains available for the
  rank-leader. No extra sandbox runs were added.
- Top-level planner rejection now reports the ED current-wiring timing-baseline
  reason when it dominates the rejected candidate pool.

## Files Changed

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationCandidateEnvelope.java`
- `tests/unit/test_worker_feature_source.py`

## Verification

- `python -m pytest tests/unit/test_worker_feature_source.py -q`
  - Result: `121 passed, 19 subtests passed`
- `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py -q`
  - Result: `242 passed, 80 subtests passed`
- Direct Java compile with discovered RapidWright jar
  - Result: pass outside sandbox after the known sandbox jar-close
    `AccessDeniedException`.

## Benchmark Evidence

### Original rosetta 3D, raw ED, sandbox disabled

- Record: `tools/phase6/outputs/phase6_recipe_benchmark_20260516T205418676870Z.json`
- Plan: `tools/phase6/outputs/20260516T205418676870Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Result: rejected before apply, Fmax unchanged `270.929287 -> 270.929287 MHz`
- Rejection: `equivalent_driver_current_wiring_timing_baseline_wins`
- Apply calls: `0`
- Vivado opens: `1`
- Evidence:
  - ED candidate pre-sandbox rank: `1 / 58`
  - current-wiring pre-sandbox rank: `58 / 58`
  - `rw_timing_candidate_ordering_score = -0.2`
  - `rw_timing_effective_benefit_ps = 0.0`
  - `equivalent_driver_current_wiring_timing_baseline_comparison_status = current_wiring_timing_baseline_wins`

### Fresh degraded DCP from current raw ED run

- Record: `tools/phase6/outputs/phase6_recipe_benchmark_20260516T205541710958Z.json`
- Plan: `tools/phase6/outputs/20260516T205541710958Z/0001_pending_gate_candidate_scratch_1__0001_replicate-clustered-medium__equivalent_driver_source_relief_no_fmax_gain/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Result: promoted, `255.754476 -> 256.081946 MHz`, delta `+0.327470 MHz`
- Selected rewire: `ram_reg_0_255_0_0_i_5_n_6 -> p_512_in`
- Evidence:
  - ED candidate pre-sandbox rank: `4 / 58`
  - current-wiring pre-sandbox rank: `58 / 58`
  - `rw_timing_candidate_ordering_score = 0.263015`
  - `rw_timing_effective_benefit_ps = 164.2`
  - comparison status: `candidate_beats_current_wiring_timing_baseline`

### Earlier degraded DCP

- Record: `tools/phase6/outputs/phase6_recipe_benchmark_20260516T205741476782Z.json`
- Plan: `tools/phase6/outputs/20260516T205741476782Z/0001_pending_gate_candidate_scratch_1__0001_replicate-clustered-medium__equivalent_driver_source_relief_no_fmax_gain/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Result: promoted, `255.819903 -> 269.832704 MHz`, delta `+14.012801 MHz`
- Selected rewire: `ram_reg_0_255_0_0_i_5_n_6 -> p_512_in`
- Evidence:
  - ED candidate pre-sandbox rank: `1 / 58`
  - current-wiring pre-sandbox rank: `58 / 58`
  - `rw_timing_candidate_ordering_score = 0.263015`
  - `rw_timing_effective_benefit_ps = 164.2`
  - comparison status: `candidate_beats_current_wiring_timing_baseline`

### Worse degraded DCP

- Record: `tools/phase6/outputs/phase6_recipe_benchmark_20260516T205940909655Z.json`
- Plan: `tools/phase6/outputs/20260516T205940909655Z/0001_pending_gate_candidate_scratch_1__0001_replicate-clustered-medium__equivalent_driver_source_relief_no_fmax_gain/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Result: promoted, `242.424242 -> 252.206810 MHz`, delta `+9.782568 MHz`
- Selected rewire: `ram_reg_0_255_0_0_i_5__1_n_6 -> ram_reg_0_255_0_0_i_5_n_6`
- Evidence:
  - ED candidate pre-sandbox rank: `3 / 58`
  - current-wiring pre-sandbox rank: `58 / 58`
  - `rw_timing_candidate_ordering_score = 0.373569`
  - `rw_timing_effective_benefit_ps = 277.3`
  - comparison status: `candidate_beats_current_wiring_timing_baseline`

### Original rosetta 3D, sandbox enabled

- Record: `tools/phase6/outputs/phase6_recipe_benchmark_20260516T210139263843Z.json`
- Plan: `tools/phase6/outputs/20260516T210139263843Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Result: rejected before apply, Fmax unchanged `270.929287 -> 270.929287 MHz`
- Rejection: `equivalent_driver_current_wiring_timing_baseline_wins`
- Apply calls: `0`
- Vivado opens: `1`
- Evidence:
  - ED candidate pre-sandbox rank: `1 / 58`
  - current-wiring pre-sandbox rank: `58 / 58`
  - `rw_timing_candidate_ordering_score = -0.2`
  - `rw_timing_effective_benefit_ps = 0.0`
  - comparison status: `current_wiring_timing_baseline_wins`

## Outcome

The known bad original raw ED mutation is now blocked before apply because it
does not beat doing nothing under conservative ED TimingModel evidence. The
restorative degraded-DCP ED runs still promote because their candidates have
positive conservative TimingModel evidence and pass the current-wiring timing
baseline comparison.

Production sandbox-enabled behavior remains safe and bounded. In the original
rosetta case, the new timing-baseline check prunes before the sandbox is
needed, avoiding the earlier sandbox regression roundtrip while preserving the
same no-promotion outcome.
