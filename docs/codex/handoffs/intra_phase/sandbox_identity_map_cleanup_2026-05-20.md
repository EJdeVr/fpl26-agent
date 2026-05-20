# Sandbox Identity Map Cleanup - 2026-05-20

## Scope
Prompt 7 removed the remaining production `SandboxTimingIntent` timing-source boundary. Sandbox edit plans now carry exact edit operations, `RouteRepairScopeSpec`, and optional `SandboxEditIdentityMap` metadata only. Timing probe selection remains owned by the physical-diff probe union.

## Files Changed
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxEditPlan.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxEditIdentityMapFactory.java`
- Deleted `SandboxTimingIntent.java`, `BurdenProbePath.java`, `PathPinRemap.java`, and `NetRemap.java`.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredSandboxEditPlanFactory.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/SandboxPlanLowering.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/lut/LutCellReplicationPlanner.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/shortcone/ShortConeReplicationPlanner.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfDriverFanoutReplication.java`
- `tools/phase6/tmp/replay_generic_sandbox.py`
- `tests/unit/test_worker_feature_source.py`
- Memory updates: `docs/codex/interface_inventory.md`, `docs/codex/test_inventory.md`, `docs/codex/repo_map.md`.

## What Changed
- `SandboxEditPlan` replaced `SandboxTimingIntent timingIntent` with `SandboxEditIdentityMap identityMap`.
- Tactic sandbox factories no longer build affected/rerouted/moved/burden path lists for timing.
- `SandboxEditIdentityMapFactory` merges explicit identity maps with identity derivable from exact ops:
  - `CellCloneOp` source-to-clone cell names,
  - `SinkMoveOp` moved sink original/edited nets,
  - `ControlledFfCloneOp` replica-group sink original source nets.
- The replay harness reports `identity_map` diagnostics instead of `timing_intent`.

## Verification
- Replay baseline before edits:
  - `python tools\phase6\tmp\replay_generic_sandbox.py --artifact-dir tools\phase6\outputs\20260520T153739103223Z\official_output\replicate.clustered.medium --summary-only --post-reject-critical-paths tools\phase6\outputs\20260520T145522674537Z\official_output\replicate.clustered.medium\logs\post_reject_critical_paths_0001.json --post-reject-path-index 1 --check-seed-pin "layer1_inst/layer1_N44_inst/data_out[132]_i_37/I0" --check-endpoint-pin "layer2_reg/data_out_reg[132]_rep__2/D" --output tools\phase6\tmp\sandbox_replay_stage7_baseline.json`
  - status: `summary_only`
- Replay after edits:
  - `python tools\phase6\tmp\replay_generic_sandbox.py --artifact-dir tools\phase6\outputs\20260520T153739103223Z\official_output\replicate.clustered.medium --worker-count 1 --compile always --output tools\phase6\tmp\sandbox_replay_stage7_identity_run.json`
  - status: `ok`
  - score mode: `physical_diff_probe_union_worst_rw_delay`
  - no-op score: `2330.0000610351562`
  - best edit score: `2285.60009765625`
  - delta: `-44.39996337890625`
  - probe union: `544`, `sha256:7c8d5074d979bd2ad3729cda67cc5be28b09aeac5c86f4c27a4663dd982d543b`
  - lowered plan evidence has `identity_map`; it does not have `timing_intent`.
- Focused tests:
  - `python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py tests/unit/test_worker_feature_source.py -q`
  - `200 passed, 86 subtests passed`
- Direct Java compile:
  - `python -c "from pathlib import Path; from tests.integration.test_rw_worker_lifecycle import compile_worker; out=Path('tools/phase6/_work/rw_worker_compile_stage7_identity_plan/classes'); out.mkdir(parents=True, exist_ok=True); compile_worker(out); print('javac_compile_ok', out.resolve())"`
  - passed
- Source hygiene:
  - `rg` finds no production/replay references to `SandboxTimingIntent`, `BurdenProbePath`, `PathPinRemap`, `NetRemap`, `withTimingIntent`, `timingIntent()`, or old burden/remap timing fields.
  - `git diff --check` passed with only line-ending warnings.

## Benchmarks
No benchmarks were run. This prompt explicitly scoped verification to replay, tests, and compile.

## Remaining Risks
`SandboxEditIdentityMap` is intentionally minimal identity metadata, not a timing source. RapidWright bounded probe-union timing can still disagree with Vivado signoff when the real regression comes from global router, clock/constraint, or other effects outside the local physical diff.
