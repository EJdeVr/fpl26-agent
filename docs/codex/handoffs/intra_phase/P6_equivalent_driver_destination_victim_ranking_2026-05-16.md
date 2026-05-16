# P6 Equivalent-Driver Destination Victim Ranking

Date: 2026-05-16

## Scope

Improved equivalent-driver ranking evidence without changing the one-sandbox
policy or using provenance/undo information. The planner now records measured
current-DCP facts about the destination net that would receive moved sinks, and
ED TimingModel ordering uses a conservative two-net maximin benefit rather than
allowing moved-sink-only benefit to hide zero whole-output improvement.

## Root Cause Addressed

The raw original rosetta 3D ED candidate had:

- `rw_timing_output_improvement_ps = 0.0`
- `rw_timing_critical_sink_improvement_ps = 537.2`
- old effective benefit/rank positive because critical/moved-sink-only terms
  dominated

That made the planner treat a destination-damaging ED rewire as promising even
though the modeled output max path did not improve.

## Files Changed

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationCandidateEnvelope.java`
- `tests/unit/test_worker_feature_source.py`

## Implementation

- Added `CriticalPathTouchIndex` from the existing critical path JSON.
- Added `SiteFootprint` helpers to summarize current routed source/destination
  footprints using already-loaded RapidWright net/site data.
- Added `equivalent_driver_destination_victim_evidence` with:
  - destination/source sink and PIP counts,
  - destination route footprint span,
  - post-move destination footprint span/growth,
  - moved sinks outside current destination footprint,
  - source/destination/moved/retained critical-path touch counts,
  - explicit status fields stating this is rank support only, not signoff.
- Updated ED pre-sandbox ordering so victim-risk facts break ties after the
  core moved-sink/repartition size signal. An initial local attempt placed
  victim risk too early and over-selected a one-sink move; that was corrected
  before final benchmark evidence.
- Added ED-only conservative TimingModel benefit:
  `min(output improvement, critical-sink improvement, marginal replica benefit)`.
- Added ED-only maximin normalized ordering score. Positive moved-sink-only
  evidence no longer makes the rank positive when output max improvement is
  zero.
- Preserved the existing one-sandbox behavior:
  one top ED candidate, complete sandbox required, sandbox regression/incomplete
  confidence prunes all ED for the pass.

## Tests

- `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py -q`
  - Result: `242 passed, 80 subtests passed`
- Direct Java compile with `javac` and discovered RapidWright jar
  - Result: pass
- `git diff --check`
  - Result: pass, only existing Windows CRLF warnings

## Benchmark Evidence

### Original rosetta 3D, raw ED, sandbox disabled

- Record: `tools/phase6/outputs/phase6_recipe_benchmark_20260516T191204810141Z.json`
- Plan: `tools/phase6/outputs/20260516T191204810141Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Timeline: `tools/phase6/outputs/20260516T191204810141Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/timeline.md`
- Result: rejected no-gain, `270.929287 -> 255.754476 MHz`, delta `-15.174811 MHz`
- Selected raw rewire remained `p_512_in -> ram_reg_0_255_0_0_i_5_n_6`
- New evidence:
  - `rw_timing_output_improvement_ps = 0.0`
  - `rw_timing_equivalent_driver_optimistic_benefit_ps = 537.2`
  - `rw_timing_equivalent_driver_conservative_effective_benefit_ps = 0.0`
  - `rw_timing_candidate_ordering_score = -0.2`
  - destination victim evidence present with footprint/touch fields

This confirms the raw experimental mode can still create the bad DCP, but the
rank evidence no longer claims the candidate is timing-promising.

### Fresh degraded DCP from current raw run, raw ED, sandbox disabled

- Input: `tools/phase6/outputs/20260516T191204810141Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/preserved_candidates/0001_pending_gate_candidate_scratch_1__0001_replicate-clustered-medium__equivalent_driver_source_relief_no_fmax_gain.dcp`
- Record: `tools/phase6/outputs/phase6_recipe_benchmark_20260516T192222943566Z.json`
- Plan: `tools/phase6/outputs/20260516T192222943566Z/0001_pending_gate_candidate_scratch_1__0001_replicate-clustered-medium__equivalent_driver_source_relief_no_fmax_gain/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Result: promoted, `255.754476 -> 256.081946 MHz`, delta `+0.327470 MHz`
- Selected rewire: `ram_reg_0_255_0_0_i_5_n_6 -> p_512_in`
- Conservative benefit: `164.2 ps`

### Earlier degraded DCP, raw ED, sandbox disabled

- Input: `tools/phase6/outputs/20260516T172213846680Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/preserved_candidates/0001_pending_gate_candidate_scratch_1__0001_replicate-clustered-medium__equivalent_driver_source_relief_no_fmax_gain.dcp`
- Record: `tools/phase6/outputs/phase6_recipe_benchmark_20260516T191525352636Z.json`
- Plan: `tools/phase6/outputs/20260516T191525352636Z/0001_pending_gate_candidate_scratch_1__0001_replicate-clustered-medium__equivalent_driver_source_relief_no_fmax_gain/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Result: promoted, delta `+14.012801 MHz`
- Selected rewire: `ram_reg_0_255_0_0_i_5_n_6 -> p_512_in`
- Conservative benefit: `164.2 ps`

### Worse degraded DCP, raw ED, sandbox disabled

- Input: `tools/phase6/outputs/20260516T172628870478Z/0001_pending_gate_candidate_scratch_1__0001_replicate-clustered-medium__equivalent_driver_source_relief_no_fmax_gain/replicate.clustered.medium/preserved_candidates/0001_pending_gate_candidate_scratch_1__0001_replicate-clustered-medium__equivalent_driver_source_relief_no_fmax_gain.dcp`
- Record: `tools/phase6/outputs/phase6_recipe_benchmark_20260516T191732353042Z.json`
- Plan: `tools/phase6/outputs/20260516T191732353042Z/0001_pending_gate_candidate_scratch_1__0001_replicate-clustered-medium__equivalent_driver_source_relief_no_fmax_gain/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Result: promoted, delta `+9.782568 MHz`
- Selected rewire: `ram_reg_0_255_0_0_i_5__1_n_6 -> ram_reg_0_255_0_0_i_5_n_6`
- Conservative benefit: `277.3 ps`

### Original rosetta 3D, normal sandbox enabled

- Record: `tools/phase6/outputs/phase6_recipe_benchmark_20260516T191954593429Z.json`
- Plan: `tools/phase6/outputs/20260516T191954593429Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Timeline: `tools/phase6/outputs/20260516T191954593429Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/timeline.md`
- Result: structured sandbox rejection, Fmax unchanged
- Vivado opens: 1
- RW reloads: 1
- Rejection: `equivalent_driver_post_rewire_sandbox_regression`

## Remaining Notes

- Raw no-sandbox forced ED can still apply a candidate that conservative
  TimingModel ranks below zero, because that mode deliberately disables the
  sandbox and has no other tactic in the forced pool. The Vivado promotion gate
  still rejects it. Mixed/default behavior remains protected by rank ordering
  and the sandbox.
- The new victim evidence is intentionally rank support only. It does not claim
  post-route timing, route repair success, or Vivado signoff.
