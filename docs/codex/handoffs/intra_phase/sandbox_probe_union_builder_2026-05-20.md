# Sandbox Probe Union Builder - 2026-05-20

## Scope

Added canonical sandbox probe specs and deterministic probe union construction. This seam does not modify `SandboxRunner`, `SandboxWorker`, `SandboxTimingMeasurement`, or production sandbox scoring.

## Files Changed

- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxProbeSpec.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxProbeUnionBuilder.java`
- `tests/unit/test_clustered_replication.py`

## Implementation

`SandboxProbeSpec` defines canonical probe kinds:

- `vivado_critical_path`
- `changed_net_branch`
- `reroute_only_branch`
- `moved_sink_downstream`
- `retained_source_downstream`
- `created_driver_path`
- `boundary_burden`
- `destination_existing_burden`
- `site_move_input_output`

Probe stable keys exclude contributor candidate ids. Contributors are merged as provenance only, so de-duplicated probes can still explain which candidates contributed them without changing scoring identity.

`SandboxProbeUnionBuilder` builds a deterministic union from:

- fixed top-K `WorkerCriticalPath` entries, kept first in timing-context order,
- candidate `SandboxPhysicalDiff` contributions.

Diff-derived probes are de-duplicated by stable key and capped per kind using deterministic round-robin by net/seed/cell group. Vivado critical paths are included before diff-derived probes and use their own top-K cap.

## Verification

Replay baseline before code changes:

- `python tools\phase6\tmp\replay_generic_sandbox.py --artifact-dir tools\phase6\outputs\20260520T153739103223Z\official_output\replicate.clustered.medium --summary-only --post-reject-critical-paths tools\phase6\outputs\20260520T145522674537Z\official_output\replicate.clustered.medium\logs\post_reject_critical_paths_0001.json --post-reject-path-index 1 --check-seed-pin "layer1_inst/layer1_N44_inst/data_out[132]_i_37/I0" --check-endpoint-pin "layer2_reg/data_out_reg[132]_rep__2/D" --output tools\phase6\tmp\sandbox_replay_logicnets_probe_union_baseline.json`

Replay baseline after code changes:

- `python tools\phase6\tmp\replay_generic_sandbox.py --artifact-dir tools\phase6\outputs\20260520T153739103223Z\official_output\replicate.clustered.medium --summary-only --post-reject-critical-paths tools\phase6\outputs\20260520T145522674537Z\official_output\replicate.clustered.medium\logs\post_reject_critical_paths_0001.json --post-reject-path-index 1 --check-seed-pin "layer1_inst/layer1_N44_inst/data_out[132]_i_37/I0" --check-endpoint-pin "layer2_reg/data_out_reg[132]_rep__2/D" --output tools\phase6\tmp\sandbox_replay_logicnets_probe_union_after.json`

Both replay runs preserve the current diagnostic finding:

- current sandbox score mode remains `lowest_worst_bounded_ensemble_delay`,
- no-op/best-edit scores remain `2330.0000610351562` / `2260.60009765625`,
- exact post-reject Vivado path coverage is still not proven by current artifacts.

Tests/compile:

- `python -m pytest tests/unit/test_clustered_replication.py::ClusteredReplicationPlanningTests::test_sandbox_probe_union_is_stable_deduped_and_round_robin_capped -q`
  - `1 passed`
- `python -m pytest tests/unit/test_clustered_replication.py -q`
  - `31 passed, 11 subtests passed`
- `python tools\phase6\tmp\replay_generic_sandbox.py --artifact-dir tools\phase6\outputs\20260520T153739103223Z\official_output\replicate.clustered.medium --lower-only --compile always --output tools\phase6\tmp\sandbox_replay_lower_only_probe_union_compile.json`
  - Java compile result `0`, Java runner result `ok`
- `python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py tests/unit/test_worker_feature_source.py -q`
  - `197 passed, 86 subtests passed`

## Test Coverage

The fabricated Java harness verifies:

- Vivado top-K paths are first in the union and capped independently,
- duplicate canonical probes merge contributor ids,
- per-kind caps are honored,
- round-robin selection preserves multiple changed-net groups,
- created-driver probes are marked edit-only,
- probe union digest and ordering are stable across repeated builds.

## Next Step

Add `SandboxProbeResolver` in the next seam. Do not wire these classes into `SandboxRunner` or `SandboxTimingMeasurement` until resolution semantics are tested.
