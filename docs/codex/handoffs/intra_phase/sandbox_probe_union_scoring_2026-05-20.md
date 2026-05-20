# Sandbox Probe-Union Scoring

Date: 2026-05-20

## Scope

Prompt 6 replaced intent-derived sandbox timing decisions with one probe-union scoring rule:

```text
score_ps = max RapidWright delay over the shared bounded probe union
```

No-op is option zero. Edit candidates and no-op are compared by the same `sandbox_score_ps`; `sandbox_delta_ps` is only derived evidence versus the shared no-op score.

## Changes

- `SandboxTimingMeasurement` now takes `List<SandboxProbeSpec>` plus a `SandboxEditIdentityMap` and computes the worst resolved probe delay. It no longer selects candidate-specific paths from `SandboxTimingIntent`.
- `SandboxMeasurement`, `SandboxResult`, and `ReplicationCandidateEnvelope` now emit probe-union score evidence:
  - `sandbox_score_mode = physical_diff_probe_union_worst_rw_delay`
  - `sandbox_score_ps`
  - `probe_union_digest`
  - `probe_union_size`
  - `worst_probe_kind`
  - `worst_probe_key`
  - `worst_probe_delay_ps`
- `SandboxComparator` now treats no-op as the shared candidate-zero score, chooses the lowest edit score only if it beats no-op by epsilon, reports tie as inconclusive, and still fails the comparison if any intentionally sandboxed edit measurement fails.
- `SandboxRunner`/`SandboxWorker` pass the shared probe union into no-op and edit measurements; they do not rebuild timing intent overlays.
- Added `SandboxEditIdentityMapFactory` so `SandboxEditIdentityMap` remains a pure metadata record while production/replay can derive identity maps from `SandboxEditPlan`.
- Updated `tools/phase6/tmp/replay_generic_sandbox.py` to build a physical-diff probe union in stage replay and report the new score fields.

Removed legacy timing/evidence paths from production and replay:

- `sandbox_vivado_skeleton_worst_delay_ps`
- `sandbox_worst_rw_path_delay_ps`
- `sandbox_worst_ensemble_delay_ps`
- `sandbox_relief_worst_delay_ps`
- `sandbox_burden_worst_delay_ps`
- `selected_path_touched_edit`
- candidate-specific burden/downstream discovery inside timing measurement

## Verification

Replay summary:

```powershell
python tools\phase6\tmp\replay_generic_sandbox.py --artifact-dir tools\phase6\outputs\20260520T153739103223Z\official_output\replicate.clustered.medium --summary-only --post-reject-critical-paths tools\phase6\outputs\20260520T145522674537Z\official_output\replicate.clustered.medium\logs\post_reject_critical_paths_0001.json --post-reject-path-index 1 --check-seed-pin "layer1_inst/layer1_N44_inst/data_out[132]_i_37/I0" --check-endpoint-pin "layer2_reg/data_out_reg[132]_rep__2/D" --output tools\phase6\tmp\sandbox_replay_stage6_summary.json
```

Replay execution:

```powershell
python tools\phase6\tmp\replay_generic_sandbox.py --artifact-dir tools\phase6\outputs\20260520T153739103223Z\official_output\replicate.clustered.medium --worker-count 1 --compile always --output tools\phase6\tmp\sandbox_replay_stage6_run.json
```

Result:

- status: `ok`
- score mode: `physical_diff_probe_union_worst_rw_delay`
- decision kind: `physical_diff_probe_union_edit_winner`
- no-op score: `2330.0000610351562`
- best edit score: `2285.60009765625`
- delta: `-44.39996337890625`
- probe union size: `544`
- probe union digest: `sha256:7c8d5074d979bd2ad3729cda67cc5be28b09aeac5c86f4c27a4663dd982d543b`
- measurement jobs: `2`
- all measurements had the same probe union digest
- legacy skeleton/touched-edit keys absent from replay measurements

Focused tests:

```powershell
python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py tests/unit/test_worker_feature_source.py -q
```

Result: `200 passed, 86 subtests passed`

Direct Java compile:

```powershell
python -c "from pathlib import Path; from tests.integration.test_rw_worker_lifecycle import compile_worker; out=Path('tools/phase6/_work/rw_worker_compile_stage6_probe_score/classes'); out.mkdir(parents=True, exist_ok=True); compile_worker(out); print('javac_compile_ok', out.resolve())"
```

Result: `javac_compile_ok C:\fpl26\THESIS\fpl26-agent\tools\phase6\_work\rw_worker_compile_stage6_probe_score\classes`

## Caveats

This still uses RapidWright local timing over a bounded probe union. Vivado signoff remains promotion truth. The new model removes candidate-specific timing selection and legacy intent burden scoring, but it can still disagree with Vivado when the regression is caused by clock/constraint effects or unrelated global router behavior outside the physical diff probe union.
