# P6 Equivalent-Driver Two-Net Ranking Follow-Up

Date: 2026-05-16

## Scope

Fixed the equivalent-driver bad-DCP experiment regression root cause without
using provenance or hidden "undo" information. The planner now ranks
equivalent-driver rewires as a two-net repartition problem using measured
current-DCP facts about the destination net, and it includes the input wiring as
a no-mutation baseline candidate.

If the no-mutation baseline wins, equivalent-driver contributes no mutation
candidate for that source/pass. If a real mutation wins, the normal one-sandbox
policy is unchanged.

## Root Cause

The better rewire direction was not rejected; it was outranked. The old
pre-sandbox ordering was too moved-sink/source focused and did not sufficiently
account for the selected/destination net that receives the moved sinks.

A second issue was in ED TimingModel ordering evidence: candidate-only existing
sinks on the selected net were mixed into the post-rewire output max delay even
though they had no before/after regression pair. That made ranking compare the
source net before-delay against absolute delay on an existing destination net,
which is not a valid two-net benefit.

## Files Changed

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/equivalent/EquivalentDriverRewire.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationCandidateEnvelope.java`
- `schemas/replication_certificate.schema.json`
- `tests/unit/test_worker_feature_source.py`
- `tests/unit/test_replication_certificates.py`

## Implementation

- Added destination-net burden evidence:
  - selected net existing sink count,
  - selected net existing PIP count,
  - selected net post-move sink count,
  - source/selected route-tree PIP counts,
  - destination victim regression status.
- Changed ED pre-sandbox ranking to prefer, after complete structural evidence
  and moved-sink benefit, lower measured destination burden:
  - lower post-move selected-net sink count,
  - lower existing selected-net sink count,
  - lower selected-net PIP count,
  - then planner score and deterministic names.
- Added current/input wiring as a no-mutation baseline candidate. It wins only
  when no real ED mutation has complete usable evidence and positive planner
  score; when it wins, ED emits no mutation candidate.
- Fixed ED TimingModel ordering so candidate-only existing selected-net sinks
  are logged separately but not used as output-after benefit/rank evidence.
- Emitted flattened and nested evidence for the selected net and current-wiring
  baseline in plan/candidate JSON.
- Extended the certificate schema to accept the new equivalent-driver no-gain
  diagnosis fields.

## Tests

- `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py -q`
  - Result: `242 passed, 80 subtests passed`
- Direct Java compile:
  - Discovered RapidWright jar with `fpl26_agent.config.discover_rapidwright_jar()`
  - Compiled `java/rw_worker/src/main/java/**/*.java` to
    `java/rw_worker/build/classes/java/main`
  - Result: pass
- `git diff --check`
  - Result: pass, only existing CRLF warnings from Git on Windows

## Benchmark Evidence

### Original DCP, Raw ED, Sandbox Disabled

Command:

```text
python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm equivalent_driver_rewire_v1 --filter rosetta_3d-rendering_2025.1 --max-dcps 1 --compile-worker always --disable-equivalent-driver-sandbox --keep-rejected-candidates
```

Artifacts:

- Record: `tools/phase6/outputs/phase6_recipe_benchmark_20260516T182107597084Z.json`
- Plan: `tools/phase6/outputs/20260516T182107597084Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Timeline: `tools/phase6/outputs/20260516T182107597084Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/timeline.md`
- Preserved degraded DCP: `tools/phase6/outputs/20260516T182107597084Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/preserved_candidates/0001_pending_gate_candidate_scratch_1__0001_replicate-clustered-medium__equivalent_driver_source_relief_no_fmax_gain.dcp`

Result:

- Input Fmax: 270.929287 MHz
- Candidate Fmax: 255.754476 MHz
- Delta: -15.174811 MHz
- Rejection: `equivalent_driver_source_relief_no_fmax_gain`
- Selected rewire: `p_512_in` -> `ram_reg_0_255_0_0_i_5_n_6`
- Destination burden: 50 existing sinks, 65 post-move sinks, 239 PIPs
- Current-wiring baseline present, did not win

This confirms raw no-sandbox ED can still create a bad but legal experiment DCP.

### Fresh Degraded DCP, Raw ED, Sandbox Disabled

Command used the preserved DCP from `20260516T182107597084Z` as
`--benchmarks-root`.

Artifacts:

- Record: `tools/phase6/outputs/phase6_recipe_benchmark_20260516T182339555691Z.json`
- Plan: `tools/phase6/outputs/20260516T182339555691Z/0001_pending_gate_candidate_scratch_1__0001_replicate-clustered-medium__equivalent_driver_source_relief_no_fmax_gain/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Timeline: `tools/phase6/outputs/20260516T182339555691Z/0001_pending_gate_candidate_scratch_1__0001_replicate-clustered-medium__equivalent_driver_source_relief_no_fmax_gain/replicate.clustered.medium/logs/timeline.md`

Result:

- Input Fmax: 255.754476 MHz
- Candidate Fmax: 256.081946 MHz
- Delta: +0.327470 MHz
- Outcome: promoted
- Selected rewire: `ram_reg_0_255_0_0_i_5_n_6` ->
  `ram_reg_0_255_0_0_i_5__0_n_6`
- Destination burden: 58 existing sinks, 76 post-move sinks, 386 PIPs
- Current-wiring baseline present, did not win

This checkpoint was only weakly recoverable by the single selected ED move.

### Original First-Degraded DCP, Raw ED, Sandbox Disabled

Command used the preserved DCP from the earlier bad-DCP experiment run
`20260516T172213846680Z`.

Artifacts:

- Record: `tools/phase6/outputs/phase6_recipe_benchmark_20260516T182833217309Z.json`
- Plan: `tools/phase6/outputs/20260516T182833217309Z/0001_pending_gate_candidate_scratch_1__0001_replicate-clustered-medium__equivalent_driver_source_relief_no_fmax_gain/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Timeline: `tools/phase6/outputs/20260516T182833217309Z/0001_pending_gate_candidate_scratch_1__0001_replicate-clustered-medium__equivalent_driver_source_relief_no_fmax_gain/replicate.clustered.medium/logs/timeline.md`

Result:

- Input Fmax: 255.819903 MHz
- Candidate Fmax: 265.181649 MHz
- Delta: +9.361746 MHz
- Outcome: promoted
- Selected rewire: `ram_reg_0_255_0_0_i_5_n_6` ->
  `ram_reg_0_255_0_0_i_5__0_n_6`
- Destination burden: 58 existing sinks, 81 post-move sinks, 386 PIPs
- Current-wiring baseline present, did not win

This is the root-case fix: the better direction is no longer buried below the
higher-burden alternative.

### Worse Degraded DCP, Raw ED, Sandbox Disabled

Command used the preserved DCP from the second bad-DCP experiment run
`20260516T172628870478Z`.

Artifacts:

- Record: `tools/phase6/outputs/phase6_recipe_benchmark_20260516T182620980070Z.json`
- Plan: `tools/phase6/outputs/20260516T182620980070Z/0001_pending_gate_candidate_scratch_1__0001_replicate-clustered-medium__equivalent_driver_source_relief_no_fmax_gain/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Timeline: `tools/phase6/outputs/20260516T182620980070Z/0001_pending_gate_candidate_scratch_1__0001_replicate-clustered-medium__equivalent_driver_source_relief_no_fmax_gain/replicate.clustered.medium/logs/timeline.md`

Result:

- Input Fmax: 242.424242 MHz
- Candidate Fmax: 252.206810 MHz
- Delta: +9.782568 MHz
- Outcome: promoted
- Selected rewire: `ram_reg_0_255_0_0_i_5__1_n_6` ->
  `ram_reg_0_255_0_0_i_5_n_6`
- Destination burden: 39 existing sinks, 62 post-move sinks, 173 PIPs
- Current-wiring baseline present, did not win

### Original DCP, Normal Sandbox Enabled

Command:

```text
python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm equivalent_driver_rewire_v1 --filter rosetta_3d-rendering_2025.1 --max-dcps 1 --compile-worker always
```

Artifacts:

- Record: `tools/phase6/outputs/phase6_recipe_benchmark_20260516T183041707877Z.json`
- Plan: `tools/phase6/outputs/20260516T183041707877Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Timeline: `tools/phase6/outputs/20260516T183041707877Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/timeline.md`

Result:

- Input Fmax: 270.929287 MHz
- Output Fmax: 270.929287 MHz
- Delta: 0.0 MHz
- No apply roundtrip
- Rejection: `equivalent_driver_post_rewire_sandbox_regression`
- Vivado opens: 1
- RW reloads: 1

This confirms default sandbox behavior still blocks the raw bad ED move.

## Remaining Observation

The normal sandbox remains conservative. On degraded inputs, raw Vivado
roundtrips can improve Fmax, while the RW post-rewire sandbox may still predict
a moved-sink regression and prune ED before apply. That is a separate sandbox
confidence/modeling issue, not the ranker root cause fixed here. The one-sandbox
policy was intentionally left unchanged.

## Next Possible Task

If ED recovery from degraded DCPs should work under the normal sandbox, inspect
`EquivalentDriverPostRewireSandboxTiming` and compare sandbox route/timing
against the successful raw Vivado repair on:

- `20260516T182833217309Z`
- `20260516T182620980070Z`

Do not add extra sandbox runs; first determine why the single sandbox predicts
regression when final Vivado repair improves Fmax.
