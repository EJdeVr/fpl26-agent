# Sandbox Replay Harness Baseline - 2026-05-20

## Scope

Updated `tools/phase6/tmp/replay_generic_sandbox.py` as a diagnostic harness for the current sandbox artifact shape. This seam is diagnostic only and does not change Java sandbox timing semantics.

## Changes

- Added `--artifact-dir` inference for scenario/log directories.
- Added `--summary-only` artifact parsing that does not compile or run Java.
- Added current sandbox summary extraction:
  - score/timing mode,
  - no-op and best edit scores,
  - sandbox decision,
  - per-measurement worst path/probe fields,
  - resolved/unresolved burden and downstream counts.
- Added post-reject critical-path coverage checks:
  - `--post-reject-critical-paths`,
  - `--post-reject-path-index`,
  - `--check-seed-pin`,
  - `--check-endpoint-pin`,
  - `--check-path-pin`.

## Verification

Commands run:

- `python -m py_compile tools\phase6\tmp\replay_generic_sandbox.py`
- `python tools\phase6\tmp\replay_generic_sandbox.py --artifact-dir tools\phase6\outputs\20260520T153739103223Z\official_output\replicate.clustered.medium --summary-only --post-reject-critical-paths tools\phase6\outputs\20260520T145522674537Z\official_output\replicate.clustered.medium\logs\post_reject_critical_paths_0001.json --post-reject-path-index 1 --check-seed-pin "layer1_inst/layer1_N44_inst/data_out[132]_i_37/I0" --check-endpoint-pin "layer2_reg/data_out_reg[132]_rep__2/D" --output tools\phase6\tmp\sandbox_replay_logicnets_current_summary.json`

Output artifact:

- `tools/phase6/tmp/sandbox_replay_logicnets_current_summary.json`

## Findings

For `tools/phase6/outputs/20260520T153739103223Z/official_output/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`:

- `sandbox_score_mode`: `lowest_worst_bounded_ensemble_delay`
- `sandbox_timing_mode`: `bounded_relief_burden_ensemble_worst_rw_delay`
- `noop_score_ps`: `2330.0000610351562`
- `best_edit_score_ps`: `2260.60009765625`
- `sandbox_delta_ps`: `-69.39996337890625`
- `sandbox_decision_kind`: `bounded_ensemble_edit_winner`
- `sandbox_candidate_count`: `5`
- `sandbox_parallel_candidate_count`: `6`

Post-reject path check for the Vivado path from `20260520T145522674537Z`:

- seed `layer1_inst/layer1_N44_inst/data_out[132]_i_37/I0` appears in sandbox evidence.
- endpoint `layer2_reg/data_out_reg[132]_rep__2/D` does not appear in sandbox evidence.
- start/clone pins from the post-reject path do not appear in sandbox evidence.
- exact post-reject pin sequence is not present.
- the harness therefore cannot prove that the sandbox evaluated the exact path that caused the Vivado rejection.

## Caveat

Current sandbox artifacts log aggregate probe counts and worst probe/path ids, not a full materialized probe list. String coverage can prove presence of logged terms, but exact path coverage requires either an explicit probe list or a probe id containing both seed and endpoint.
