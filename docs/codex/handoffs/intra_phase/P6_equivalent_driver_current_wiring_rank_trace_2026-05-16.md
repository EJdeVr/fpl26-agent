# P6 Equivalent-Driver Current-Wiring Rank Trace

Date: 2026-05-16

## Scope

Added diagnostic-only equivalent-driver pre-sandbox rank evidence for the
synthetic current-wiring baseline candidate. This seam does not change
equivalent-driver candidate generation, ranking order, sandbox policy, apply
behavior, certificates, or Vivado gates.

## Files Changed

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationCandidateEnvelope.java`
- `tests/unit/test_worker_feature_source.py`

## Implementation

- Added `EQUIVALENT_DRIVER_PRE_SANDBOX_RANK_TRACE_LIMIT = 16`.
- After sorting equivalent-driver pre-sandbox candidates, annotate each
  candidate evidence map with:
  - `pre_sandbox_candidate_rank`
  - `pre_sandbox_ranked_candidate_count`
  - `current_wiring_candidate_pre_sandbox_rank`
  - `current_wiring_candidate_pre_sandbox_ranked_count`
  - `pre_sandbox_rank_trace_policy`
  - bounded `pre_sandbox_ranked_candidate_trace`
- Copied those fields into the equivalent-driver envelope and candidate
  evidence under `equivalent_driver_*` names.
- Updated the ranker policy string to include
  `current_wiring_rank_trace_v1`.

## Verification

- `python -m pytest tests/unit/test_worker_feature_source.py -q`
  - Result: `121 passed, 19 subtests passed`
- `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py -q`
  - Result: `242 passed, 80 subtests passed`
- Direct Java compile with discovered RapidWright jar
  - Result: pass outside sandbox after the known sandbox jar-close
    `AccessDeniedException`.

## Benchmark Evidence

### Fresh degraded DCP from current raw ED run

- Record: `tools/phase6/outputs/phase6_recipe_benchmark_20260516T203022804856Z.json`
- Plan: `tools/phase6/outputs/20260516T203022804856Z/0001_pending_gate_candidate_scratch_1__0001_replicate-clustered-medium__equivalent_driver_source_relief_no_fmax_gain/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Result: promoted, `255.754476 -> 256.081946 MHz`, delta `+0.327470 MHz`
- Selected rewire: `ram_reg_0_255_0_0_i_5_n_6 -> p_512_in`
- Selected candidate pre-sandbox rank: `4 / 58`
- Current-wiring baseline pre-sandbox rank: `58 / 58`

### Original rosetta 3D, raw ED, sandbox disabled

- Record: `tools/phase6/outputs/phase6_recipe_benchmark_20260516T203255553034Z.json`
- Plan: `tools/phase6/outputs/20260516T203255553034Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Result: rejected no-gain, `270.929287 -> 255.754476 MHz`, delta `-15.174811 MHz`
- Selected raw candidate final cross-rank winner was pre-sandbox rank `10 / 58`
- Current-wiring baseline pre-sandbox rank: `58 / 58`

### Earlier degraded DCP

- Record: `tools/phase6/outputs/phase6_recipe_benchmark_20260516T203520444543Z.json`
- Plan: `tools/phase6/outputs/20260516T203520444543Z/0001_pending_gate_candidate_scratch_1__0001_replicate-clustered-medium__equivalent_driver_source_relief_no_fmax_gain/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Result: promoted, `255.819903 -> 269.832704 MHz`, delta `+14.012801 MHz`
- Selected rewire: `ram_reg_0_255_0_0_i_5_n_6 -> p_512_in`
- Selected candidate pre-sandbox rank: `1 / 58`
- Current-wiring baseline pre-sandbox rank: `58 / 58`

### Worse degraded DCP

- Record: `tools/phase6/outputs/phase6_recipe_benchmark_20260516T203728143046Z.json`
- Plan: `tools/phase6/outputs/20260516T203728143046Z/0001_pending_gate_candidate_scratch_1__0001_replicate-clustered-medium__equivalent_driver_source_relief_no_fmax_gain/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Result: promoted, `242.424242 -> 252.206810 MHz`, delta `+9.782568 MHz`
- Selected rewire: `ram_reg_0_255_0_0_i_5__1_n_6 -> ram_reg_0_255_0_0_i_5_n_6`
- Selected candidate pre-sandbox rank: `3 / 58`
- Current-wiring baseline pre-sandbox rank: `58 / 58`

### Original rosetta 3D, normal sandbox enabled

- Record: `tools/phase6/outputs/phase6_recipe_benchmark_20260516T203938084463Z.json`
- Plan: `tools/phase6/outputs/20260516T203938084463Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Result: structured sandbox rejection, Fmax unchanged
- Sandboxed leader pre-sandbox rank: `1 / 58`
- Current-wiring baseline pre-sandbox rank: `58 / 58`

## Finding

The new logs prove that the synthetic current-wiring baseline currently acts as
a pre-sandbox structural abstain guard only. It loses to every complete
positive-planner-score mutation in these rosetta 3D ED cases. In raw forced
no-sandbox mode, the final candidate can still be selected after TimingModel
even if its conservative ED TimingModel ordering score is negative, because the
baseline is not carried into the post-TimingModel/cross-rank decision.

Production sandbox behavior remains protected: the sandbox-enabled original
run pruned the ED candidate with `equivalent_driver_post_rewire_sandbox_regression`
and left Fmax unchanged.

## Remaining Question

If current wiring should be an abstain option after TimingModel confidence, the
next seam should compare the synthetic baseline against ED candidates after
conservative TimingModel scoring as well. That would be a behavior change for
raw forced no-sandbox ED, so it was not included in this diagnostic-only seam.
