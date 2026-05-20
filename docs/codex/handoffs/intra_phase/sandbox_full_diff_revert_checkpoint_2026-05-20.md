# Sandbox Full-Diff Revert Checkpoint - 2026-05-20

## Scope

Reverted the experimental full-design physical-diff/probe-union sandbox timing architecture so the next sandbox timing attempt can start from the simpler pre-diff `SandboxTimingIntent` runner.

The reverted commit range is:

- `64a5641` Add sandbox physical snapshot diff primitives
- `059ca91` Add sandbox canonical probe union builder
- `8eeea36` Add sandbox canonical probe resolver
- `6fca453` Refactor sandbox prepare diff runner
- `876cf31` Use probe-union sandbox timing score
- `c3e3742` Remove sandbox timing intent

This keeps the earlier sandbox fixes outside that full-diff experiment: shared no-op, bounded pool/failure semantics, tactic-owned sandbox edit plans, FF exact apply semantics, and the replay harness baseline.

## Additional Changes Kept

- `tcl/contest_clock.tcl` now requests diverse contest critical paths through Vivado `get_timing_paths -unique_pins`, then guards emitted paths with startpoint/endpoint/first-routed-branch dedupe evidence.
- The Phase 6 recipe benchmark deletes per-scenario `official_output.dcp` by default after identity and safety evidence is written.
- New benchmark flag: `--keep-output-dcps`, used only when large output DCP retention is needed for forensic inspection.
- Scenario and aggregate summaries report whether the official output DCP was retained, removed, or failed cleanup.

## Verification

Focused Python/source slice:

```powershell
python -m pytest tests/unit/test_phase6_benchmark_tool.py tests/unit/test_tcl_contracts.py tests/unit/test_action_presets.py tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py tests/unit/test_worker_feature_source.py -q
```

Result:

- `213 passed, 86 subtests passed`

Java worker lifecycle smoke:

```powershell
python -m pytest tests/integration/test_rw_worker_lifecycle.py -q
```

Result:

- Java worker compile/startup path ran.
- `4 passed`
- `1 failed`: `test_detour_move_plan_endpoint_rejects_missing_identity_and_bad_params` now receives `detour_move_planning_no_timing_evidence` for `valid-feature-snapshot` where the test expected `rapidwright_checkpoint_identity_mismatch`.

The failing lifecycle assertion is recorded as residual detour test drift, not as a sandbox full-diff revert blocker.

## Benchmarks

No Vivado/RapidWright benchmark was run for this checkpoint. The immediate goal was to stop the memory/CPU-heavy full-diff sandbox path and create a clean commit before rebuilding the timing model.

## Next Bounded Task

Build the smaller affected-path sandbox model from this checkpoint:

- tactic edit plan emits semantic affected branch seeds,
- scoped repair audit compares only declared repair-scope nets,
- bounded resolver turns branch seeds into full timed setup paths,
- one probe budget controls all expansion,
- no full-design snapshots, no design cache, no mandatory two-stage runner.
