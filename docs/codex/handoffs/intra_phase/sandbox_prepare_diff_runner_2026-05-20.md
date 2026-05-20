# Sandbox Prepare/Diff Runner Refactor - 2026-05-20

## Scope

Implemented prompt 5 of the sandbox timing redesign. The sandbox runner now has two execution stages:

1. Prepare/diff stage:
   - Build one shared `SandboxPhysicalSnapshot` from the original DCP.
   - Apply and route-repair each edit candidate in parallel.
   - Snapshot the edited design and compute `SandboxPhysicalDiff`.
   - Optionally cache the edited `Design` under a budget-only memory policy.

2. Shared-union timing stage:
   - Build a batch `SandboxProbeUnionBuilder.Result` from successful candidate diffs plus fixed Vivado critical paths.
   - Measure one no-op job and one edit job per candidate over the shared union.
   - Reuse cached edited designs when available, otherwise replay apply/repair for timing.

Comparator policy was intentionally not changed in this prompt.

## Main Files

- Added `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxCandidatePreparation.java`
- Added `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxDesignCache.java`
- Updated `SandboxRunner.java` for prepare/diff plus shared-union timing stages.
- Updated `SandboxWorker.java` with `snapshotOriginal`, `prepareCandidate`, and `measurePreparedCandidate`.
- Updated `SandboxRequest.java` with `designCacheMemoryMb`.
- Updated `SandboxResult.java` to carry execution evidence.
- Plumbed `clustered_sandbox_design_cache_memory_mb` through Java action params, Python normalization, worker-client validation, schema, presets, fixtures, and tests.
- Updated `tools/phase6/tmp/replay_generic_sandbox.py` to call the current `SandboxRequest` constructor.

## Evidence Added

Plan/result maps now include:

- `sandbox_execution_stage_policy = prepare_diff_then_shared_union_timing_v1`
- `sandbox_original_snapshot_count`
- `sandbox_original_snapshot`
- `sandbox_preparation_count`
- `sandbox_candidate_preparations`
- `sandbox_probe_union`
- `sandbox_probe_union_digest`
- `sandbox_probe_union_size`
- `sandbox_design_cache_memory_mb`
- `sandbox_design_cache`
- `sandbox_measurement_job_count`

## Verification

Replay baseline after the Java/replay changes:

```powershell
python tools\phase6\tmp\replay_generic_sandbox.py --artifact-dir tools\phase6\outputs\20260520T153739103223Z\official_output\replicate.clustered.medium --summary-only --post-reject-critical-paths tools\phase6\outputs\20260520T145522674537Z\official_output\replicate.clustered.medium\logs\post_reject_critical_paths_0001.json --post-reject-path-index 1 --check-seed-pin "layer1_inst/layer1_N44_inst/data_out[132]_i_37/I0" --check-endpoint-pin "layer2_reg/data_out_reg[132]_rep__2/D" --output tools\phase6\tmp\sandbox_replay_stage5_after.json
```

Result: wrote `tools/phase6/tmp/sandbox_replay_stage5_after.json`. Current artifact still cannot prove the exact post-reject path is present:

- `present_together_in_any_measurement = false`
- `post_reject_exact_pin_sequence_present_in_sandbox_evidence = false`
- `can_prove_exact_path_present = false`

Replay lower/compile check:

```powershell
python tools\phase6\tmp\replay_generic_sandbox.py --artifact-dir tools\phase6\outputs\20260520T153739103223Z\official_output\replicate.clustered.medium --lower-only --compile always --output tools\phase6\tmp\sandbox_replay_stage5_compile.json
```

Result:

- `status = ok`
- `java_returncode = 0`
- `javac_returncode = 0`

Focused Python suite:

```powershell
python -m pytest tests/unit/test_action_presets.py tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py tests/unit/test_worker_feature_source.py -q
```

Result: `203 passed, 86 subtests passed`.

Direct Java worker compile:

```powershell
python -c "from pathlib import Path; from tests.integration.test_rw_worker_lifecycle import compile_worker; out=Path('tools/phase6/_work/rw_worker_compile_stage5_prepare_diff/classes'); out.mkdir(parents=True, exist_ok=True); compile_worker(out); print('javac_compile_ok', out.resolve())"
```

Result: `javac_compile_ok C:\fpl26\THESIS\fpl26-agent\tools\phase6\_work\rw_worker_compile_stage5_prepare_diff\classes`.

`git diff --check` reported no whitespace errors.

## Caveats

- This prompt did not change `SandboxComparator`.
- `SandboxTimingMeasurement` still consumes a transitional `SandboxTimingIntent` built from the probe union. The next stage should replace timing measurement with direct canonical probe resolution.
- Failed preparations are converted into failed edit measurements, so they cannot disappear before comparison.
- Candidate diffs only contribute probes when preparation fully succeeds. Route/apply failures remain visible as failed measurements.
- No benchmark was run for this prompt, as requested.
