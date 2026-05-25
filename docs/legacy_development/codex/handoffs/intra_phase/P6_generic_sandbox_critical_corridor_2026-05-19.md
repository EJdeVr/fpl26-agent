# P6 Generic Sandbox Critical Corridor Handoff

## Scope

Implemented generic critical-corridor sandbox timing for clustered replication.

The sandbox no longer uses full-design RapidWright timing for selection and no longer uses the affected-net TimingModel branch proxy. Each `SandboxEditPlan` now carries tactic-agnostic semantic timing anchors, and the sandbox builds the same bounded corridor rule for every edit:

- current critical-path net names supplied by the clustered planner,
- source nets,
- created or destination nets,
- boundary input nets,
- moved sink pins resolved on the edited/no-op design,
- victim existing nets.

The sandbox package remains tactic-agnostic. Tactic-specific knowledge is limited to lowering a selected plan JSON into generic edit ops and generic anchor roles.

## Changed Files

- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxTimingCorridor.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxCorridorBuilder.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxEditPlan.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxTimingMeasurement.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxRunner.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxWorker.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxComparator.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxResult.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxMeasurement.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/SandboxPlanLowering.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationCandidateEnvelope.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
- `tools/phase6/tmp/replay_generic_sandbox.py`
- `tests/unit/test_worker_feature_source.py`

## Behavior

- Sandbox timing source is now `bounded_critical_corridor_timing_graph_max_path` when complete.
- Corridor failures report `bounded_critical_corridor_timing_unavailable` and structured corridor status/caps.
- No-op/edit are measured in paired comparison groups using the same corridor anchors.
- A strict edit improvement selects the edit.
- A strict edit regression lets no-op win.
- An exact timing tie is inconclusive, so structural ranking proceeds to Vivado.
- If all corridor timing is unavailable, sandbox is inconclusive, so structural ranking proceeds to Vivado.
- Infrastructure exceptions still fail as `clustered_sandbox_infrastructure_failure`.

## Verification

Source/test checks:

```powershell
python -m pytest tests/unit/test_worker_feature_source.py::WorkerFeatureSourceTests::test_generic_sandbox_package_is_tactic_agnostic_and_wired_as_final_chooser tests/unit/test_clustered_replication.py -q
```

Result:

```text
28 passed, 11 subtests passed
```

Direct Java compile:

```powershell
$jar = python -c "from fpl26_agent.config import discover_rapidwright_jar; print(discover_rapidwright_jar())"; $build = "java/rw_worker/build/classes/java/main"; New-Item -ItemType Directory -Force -Path $build | Out-Null; $sources = Get-ChildItem -Path java/rw_worker/src/main/java -Recurse -Filter *.java | ForEach-Object { $_.FullName }; javac -cp $jar -d $build $sources
```

Result: exit code `0`. The local JDK still prints a javac shutdown `AccessDeniedException` for the RapidWright jar, matching prior behavior, but compilation succeeds.

Source absence proof:

```powershell
rg -n "TimingModel|bounded_affected|full_timing_graph|new TimingManager\(design\)|affectedNetUnion|model\.calcDelay|boundedWorstBranchDelayPs" java/rw_worker/src/main/java/com/fpl26/rw/sandbox java/rw_worker/src/main/java/com/fpl26/rw/edit/SandboxPlanLowering.java tools/phase6/tmp/replay_generic_sandbox.py
```

Result: no matches.

Replay harness smoke:

```powershell
python tools/phase6/tmp/replay_generic_sandbox.py --dcp C:\fpl26\THESIS\fpl26-benchmarks\Input\fpl26_contest_benchmarks\vtr_mcml_2025.1.dcp --plan-json tools/phase6/outputs/20260519T001101824789Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json --worker-count 2 --compile always --output tools/phase6/tmp/sandbox_replay_corridor_vtr.json
```

Result: completed and wrote `tools/phase6/tmp/sandbox_replay_corridor_vtr.json`. The direct replay has no Vivado critical-path spine input, so the edited VTR fanout-cut timing is intentionally inconclusive instead of falling back to branch proxy timing.

## Benchmarks

All benchmark commands were run outside the filesystem sandbox because Vivado startup failed inside the sandbox with `Failed to install all user apps`.

### VTR MCML

```powershell
python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter vtr_mcml_2025.1 --max-dcps 1 --compile-worker always --clustered-sandbox-enabled --clustered-sandbox-worker-count 6
```

Artifact root:

- `tools/phase6/outputs/20260519T115831312596Z/vtr_mcml_2025.1/replicate.clustered.medium/`

Result:

- Status: `succeeded`
- Outcome: `PROMOTED`
- Fmax delta: `+0.155375 MHz`
- Selected tactic: `ff_driver_fanout_replication_v1`
- Sandbox status: `ok`
- Sandbox decision: `corridor_edit_winner`
- Selected corridor delay: `50.0 ps`
- No-op paired delay for FF candidate: `1291.4000244140625 ps`
- Equivalence: `PASS`

### Logicnets JSCL

```powershell
python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter logicnets_jscl_2025.1 --max-dcps 1 --compile-worker always --clustered-sandbox-enabled --clustered-sandbox-worker-count 6
```

Artifact root:

- `tools/phase6/outputs/20260519T115208346869Z/logicnets_jscl_2025.1/replicate.clustered.medium/`

Result:

- Status: `succeeded`
- Outcome: `PROMOTED`
- Fmax delta: `+0.979493 MHz`
- Selected tactic: `lut_cell_replication_v1`
- Sandbox status: `inconclusive`
- Sandbox decision: `corridor_timing_inconclusive`
- Sandbox reason: `clustered_sandbox_corridor_timing_tie`
- All four LUT no-op/edit pairs measured `1252.699951171875 ps`
- Structural leader proceeded to Vivado and promoted
- Equivalence: `PASS`

This fixes the previous false no-op rejection where the affected-branch proxy made every LUT edit look worse.

### Rosetta 3D Rendering Forced ED

```powershell
python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm equivalent_driver_rewire_v1 --filter rosetta_3d-rendering_2025.1 --max-dcps 1 --compile-worker always --clustered-sandbox-enabled --clustered-sandbox-worker-count 6
```

Artifact root:

- `tools/phase6/outputs/20260519T115525319690Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/`

Result:

- Status: `succeeded`
- Outcome: `REJECTED`
- Reject reason: `equivalent_driver_source_relief_no_fmax_gain`
- Vivado Fmax delta: `-33.343162 MHz`
- Selected tactic before Vivado: `equivalent_driver_rewire_v1`
- Sandbox status: `inconclusive`
- Sandbox decision: `corridor_timing_inconclusive`
- Sandbox reason: `clustered_sandbox_corridor_timing_unavailable`
- Corridor timing rows stayed bounded at 12 nets per pair and did not hit the previous full-design timing hang.

## Notes

- Full `test_worker_feature_source.py` still has unrelated stale source-contract failures predating this seam (`StructuralRankEvidence.java`, old LUT `selectPlanJson`, and placement proof token expectations). The focused generic sandbox source test and clustered config tests pass.
- VTR still reports a very small `50.0 ps` edited corridor delay for the FF fanout-cut winner. The paired no-op/edit comparison is consistent and Vivado promotion confirms the candidate, but the number should be treated as a RapidWright corridor proxy, not signoff truth.

## Next Risks

- The corridor can still be non-discriminating when the edited path ties no-op exactly. That now proceeds structurally instead of rejecting.
- Rosetta ED corridor timing remains unavailable because RapidWright does not return a bounded max path for those corridor nets; this is handled as inconclusive rather than timeout or no-op win.
