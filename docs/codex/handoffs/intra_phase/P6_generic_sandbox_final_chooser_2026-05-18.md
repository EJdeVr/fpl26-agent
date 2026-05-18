# P6 Generic Sandbox Final Chooser Handoff

## Scope

Prompt 7 wiring is complete. Clustered replication now uses one structural planner/ranker path and an optional generic RapidWright sandbox final chooser. Sandbox disabled selects the structural leader. Sandbox enabled lowers the final consideration set into tactic-agnostic edit operations, compares those edits plus `original_noop`, and either selects the sandbox winner or rejects with `clustered_sandbox_original_noop_wins`.

The rosetta timeout was not fixed by skipping ED cases. Root cause was the generic sandbox measuring no-op/edit variants with full-design `TimingManager`, which tried to build timing over unrelated rosetta 8192-fanout WIRE nets. The old ED-only sandbox worked because it repaired and timed only the affected source/alternative nets. The generic sandbox now measures affected-net scope: bounded `TimingManager(..., timingNets, true)` after local repair, with an explicit bounded affected-net worst-branch fallback when the bounded timing graph has no max path. Evidence fields record `sandbox_rw_timing_scope` and `sandbox_rw_timing_delay_source`.

## Changed Files

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationCandidateEnvelope.java`
  - Wired `SandboxSelectionContext`, generic sandbox selection, no-op rejection, infrastructure failure handling, sandbox diagnostics on selected plans.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
  - Passes sandbox context from action params.
  - Prioritizes root no-plan rejection reasons for sandbox infrastructure/no-op outcomes.
  - Emits root `sandbox_rejection_evidence` so sandbox no-op measurements survive rejection-summary caps.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/FinalConsiderationSetBuilder.java`
  - Uses balanced tactic quota then global structural fill for final consideration set construction.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/SandboxPlanLowering.java`
  - New lowering seam from selected clustered plan JSON into generic sandbox edit ops.
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/*`
  - Added `NetFanoutCutOp`, operation support, affected-net timing scope/source evidence, no-op affected-net union measurement, result maps.
- `tools/phase6/run_recipe_portfolio_benchmark.py`
  - Added `--clustered-sandbox-enabled` benchmark override.
- `tools/phase6/tmp/replay_generic_sandbox.py`
  - New direct sandbox replay/debug harness, intentionally unignored.
- `tools/phase6/.gitignore`
  - Keeps `tmp/` ignored except the replay script.
- `tests/unit/test_worker_feature_source.py`
  - Source checks for tactic-agnostic sandbox, affected-net timing, root sandbox evidence, no high-fanout skip guard.
- `tests/unit/test_phase6_benchmark_tool.py`
  - CLI override coverage.
- `docs/codex/interface_inventory.md`, `docs/codex/module_ownership.md`
  - Updated sandbox ownership/interface memory.

Root `.gitignore` still has an unrelated pre-existing `tools/code_health/` edit in the worktree and was not part of this handoff scope.

## Root Cause Evidence

Hung run:

- `tools/phase6/outputs/20260518T193343401247Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/timeline.md`
- `rapidwright.clustered_replication.plan.end` timed out after 600.006s.

Diagnosis:

- Direct replay of the rosetta ED plan showed apply and route repair were quick, but full timing hung.
- `--inspect-nets-only` found unrelated rosetta WIRE nets with fanout 8192 and ~24k-29k PIPs.
- Old ED sandbox did not use full-design `TimingManager`; it used affected-net repair plus bounded `TimingEstimateService.estimateDriverSplit(...)`.

Fixed replay:

- `tools/phase6/tmp/sandbox_replay_rosetta_ed_bounded_current.json`
- `original_noop`: complete/routed, delay `998.0`, scope `affected_nets`, source `bounded_affected_net_timing_model_worst_branch`
- ED edit: complete/routed, delay `1504.9998779296875`, scope `affected_nets`, source `bounded_affected_net_timing_model_worst_branch`
- Result: original no-op wins; no timeout.

## Sandbox Replay Evidence

All replay commands used `tools/phase6/tmp/replay_generic_sandbox.py` and avoided Vivado.

- FF / fanout cut:
  - `tools/phase6/tmp/sandbox_replay_write_ff_current.json`
  - Wrote `tools/phase6/tmp/sandbox_written_dcps/ff_current/...dcp`
  - delay `906.699951171875`, route status `ok`, unrouted after `0`
- LUT clone:
  - `tools/phase6/tmp/sandbox_replay_write_lut_current.json`
  - Wrote `tools/phase6/tmp/sandbox_written_dcps/lut_current/...dcp`
  - delay `2023.0`, route status `ok`, unrouted after `0`
- Short-cone-style clone lowering:
  - `tools/phase6/tmp/sandbox_replay_write_shortcone_current.json`
  - Wrote `tools/phase6/tmp/sandbox_written_dcps/shortcone_current/...dcp`
  - delay `2130.7998046875`, route status `ok`, unrouted after `0`
- Equivalent-driver sink move:
  - `tools/phase6/tmp/sandbox_replay_write_ed_current.json`
  - Wrote `tools/phase6/tmp/sandbox_written_dcps/ed_current/...dcp`
  - delay `1504.9998779296875`, route status `ok`, unrouted after `0`
- Arbitrary supported edit, one-net unroute and repair:
  - `tools/phase6/tmp/sandbox_replay_write_arbitrary_unroute_current.json`
  - Wrote `tools/phase6/tmp/sandbox_written_dcps/arbitrary_unroute_current/arbitrary_unroute_one_net.dcp`
  - delay `1525.0999755859375`, scope `affected_nets`, source `bounded_affected_net_timing_graph_max_path`, route status `ok`, unrouted after `0`

## Tests And Compile

Commands run:

```powershell
python -m pytest tests/unit/test_action_presets.py tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py -q
```

Result: `249 passed, 95 subtests passed`.

```powershell
python -m pytest tests/unit/test_phase6_benchmark_tool.py -q
```

Result: `3 passed`.

```powershell
$jar = python -c "from fpl26_agent.config import discover_rapidwright_jar; print(discover_rapidwright_jar())"; $build = "java/rw_worker/build/classes/java/main"; New-Item -ItemType Directory -Force -Path $build | Out-Null; $sources = Get-ChildItem -Path java/rw_worker/src/main/java -Recurse -Filter *.java | ForEach-Object { $_.FullName }; javac -cp $jar -d $build $sources
```

Result: passed cleanly outside the filesystem sandbox.

```powershell
git -c safe.directory=C:/fpl26/THESIS/fpl26-agent diff --check
```

Result: no whitespace errors; only Windows LF-to-CRLF warnings.

## Benchmark Evidence

All benchmark commands were run outside the sandbox with `--compile-worker always`.

- VTR default sandbox disabled:
  - Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter vtr_mcml_2025.1 --max-dcps 1 --compile-worker always`
  - Artifact: `tools/phase6/outputs/20260518T210701297050Z/vtr_mcml_2025.1/replicate.clustered.medium/`
  - Status succeeded, candidates `1`, promoted `0`
  - Plan selected structural LUT leader; sandbox logged disabled with final consideration count `8`.
- VTR sandbox enabled:
  - Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter vtr_mcml_2025.1 --max-dcps 1 --compile-worker always --clustered-sandbox-enabled`
  - Artifact: `tools/phase6/outputs/20260518T214244071226Z/vtr_mcml_2025.1/replicate.clustered.medium/`
  - Status succeeded, candidates `1`, promoted `1`
  - Sandbox candidate count `5`; original no-op delay `1291.4000244140625`; selected FF candidate delay `906.699951171875`
  - This proves the FF candidate that previously promoted is present in the sandbox set and can beat the structural LUT leader.
- Logicnets default sandbox disabled:
  - Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter logicnets_jscl_2025.1 --max-dcps 1 --compile-worker always`
  - Artifact: `tools/phase6/outputs/20260518T212036880350Z/logicnets_jscl_2025.1/replicate.clustered.medium/`
  - Status succeeded, candidates `1`, promoted `1`
- Logicnets sandbox enabled:
  - Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter logicnets_jscl_2025.1 --max-dcps 1 --compile-worker always --clustered-sandbox-enabled`
  - Artifact: `tools/phase6/outputs/20260518T213720465153Z/logicnets_jscl_2025.1/replicate.clustered.medium/`
  - Status succeeded, candidates `1`, promoted `0`
  - Root rejection `clustered_sandbox_original_noop_wins`
  - Root `sandbox_rejection_evidence`: status `ok`, candidate count `4`, rows `5`, original no-op delay `1545.60009765625`, edit candidates `2130.7998046875`
- Rosetta forced ED sandbox disabled:
  - Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm equivalent_driver_rewire_v1 --filter rosetta_3d-rendering_2025.1 --max-dcps 1 --compile-worker always`
  - Artifact: `tools/phase6/outputs/20260518T212625494486Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/`
  - Status succeeded, candidates `1`, promoted `0`
- Rosetta forced ED sandbox enabled:
  - Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm equivalent_driver_rewire_v1 --filter rosetta_3d-rendering_2025.1 --max-dcps 1 --compile-worker always --clustered-sandbox-enabled`
  - Artifact: `tools/phase6/outputs/20260518T214013140116Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/`
  - Status succeeded in `57.923s`, candidates `1`, promoted `0`
  - Root rejection `clustered_sandbox_original_noop_wins`
  - Root `sandbox_rejection_evidence`: status `ok`, candidate count `8`, rows `9`, original no-op delay `998.0`, edited ED candidate delays `1504.9998779296875` / `1551.599853515625` / `1643.8997802734375`

## Notes And Risks

- The generic sandbox still uses `worker_count=1`; k>1 remains a future extension.
- RapidWright sandbox timing is a bounded proxy, not Vivado signoff. Vivado remains the promotion gate.
- Short-cone replay verified the current plan lowering writes a routed DCP, but the specific old logicnets short-cone plan lowered as a root-like clone rather than a multi-cell cone. Full multi-cell short-cone generic lowering should be reviewed if the sandbox becomes mandatory for larger cones.
- The root `.gitignore` modification for `tools/code_health/` remains unrelated and unstaged.

## Commit

Commit required after this handoff.
