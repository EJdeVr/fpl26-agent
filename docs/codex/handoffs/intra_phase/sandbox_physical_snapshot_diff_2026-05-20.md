# Sandbox Physical Snapshot/Diff - 2026-05-20

## Scope

Added generic physical snapshot and diff primitives for future physical-diff-driven sandbox probe construction. This seam does not change production sandbox timing measurement or comparator behavior.

## Files Changed

- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxPhysicalSnapshot.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxPhysicalDiff.java`
- `tests/unit/test_clustered_replication.py`

## Implementation

`SandboxPhysicalSnapshot` captures deterministic fingerprints:

- cell name -> type/site/BEL/pin mappings/site-wire mappings,
- net name -> source pin/sink pins/PIPs/all pins,
- logical pin -> connected net.

`SandboxPhysicalDiff` compares two snapshots and reports:

- created/deleted/moved/changed cells,
- created/deleted nets,
- changed net source/sinks/PIPs,
- route-only nets,
- changed pin connectivity,
- moved sink pins,
- changed clock/control/static-style nets when visible.

Both classes use stable sorted collections for deterministic evidence and include comments documenting what physical diff cannot see: Vivado-only clock pessimism, uncertainty, constraint exceptions, unrelated global router effects, and other signoff-only behavior.

## Verification

Replay baseline before code changes:

- `python tools\phase6\tmp\replay_generic_sandbox.py --artifact-dir tools\phase6\outputs\20260520T153739103223Z\official_output\replicate.clustered.medium --summary-only --post-reject-critical-paths tools\phase6\outputs\20260520T145522674537Z\official_output\replicate.clustered.medium\logs\post_reject_critical_paths_0001.json --post-reject-path-index 1 --check-seed-pin "layer1_inst/layer1_N44_inst/data_out[132]_i_37/I0" --check-endpoint-pin "layer2_reg/data_out_reg[132]_rep__2/D" --output tools\phase6\tmp\sandbox_replay_logicnets_physical_diff_baseline.json`

Replay baseline after code changes:

- `python tools\phase6\tmp\replay_generic_sandbox.py --artifact-dir tools\phase6\outputs\20260520T153739103223Z\official_output\replicate.clustered.medium --summary-only --post-reject-critical-paths tools\phase6\outputs\20260520T145522674537Z\official_output\replicate.clustered.medium\logs\post_reject_critical_paths_0001.json --post-reject-path-index 1 --check-seed-pin "layer1_inst/layer1_N44_inst/data_out[132]_i_37/I0" --check-endpoint-pin "layer2_reg/data_out_reg[132]_rep__2/D" --output tools\phase6\tmp\sandbox_replay_logicnets_physical_snapshot_after.json`

Both replay runs preserve the current diagnostic finding:

- current sandbox score mode remains `lowest_worst_bounded_ensemble_delay`,
- no-op/best-edit scores remain `2330.0000610351562` / `2260.60009765625`,
- exact post-reject Vivado path coverage is still not proven by current artifacts.

Tests/compile:

- `python -m pytest tests/unit/test_clustered_replication.py::ClusteredReplicationPlanningTests::test_sandbox_physical_snapshot_diff_fabricated_changes -q`
  - `1 passed`
- `python -m pytest tests/unit/test_clustered_replication.py -q`
  - `30 passed, 11 subtests passed`
- `python tools\phase6\tmp\replay_generic_sandbox.py --artifact-dir tools\phase6\outputs\20260520T153739103223Z\official_output\replicate.clustered.medium --lower-only --compile always --output tools\phase6\tmp\sandbox_replay_lower_only_physical_snapshot_compile.json`
  - Java compile result `0`, Java runner result `ok`
- `python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py tests/unit/test_worker_feature_source.py -q`
  - `196 passed, 86 subtests passed`

## Test Coverage

The fabricated Java harness verifies:

- created cell detection,
- moved cell/site/BEL detection,
- created net detection,
- source/destination net sink-set change detection,
- PIP-only reroute detection,
- pin-to-net connectivity change detection,
- moved sink before/after net preservation,
- changed clock/control route visibility.

## Next Step

Use these primitives in the next seam to build canonical probe specs and a deterministic probe union. Do not connect these classes to `SandboxTimingMeasurement` until the probe model and resolver are in place.
