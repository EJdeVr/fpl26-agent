# Sandbox Probe Resolver - 2026-05-20

## Scope

Added canonical probe resolution support for the physical-diff-driven sandbox timing path. This seam does not modify `SandboxRunner`, `SandboxWorker`, `SandboxTimingMeasurement`, comparator behavior, candidate scoring, or benchmark behavior.

## Files Changed

- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxEditIdentityMap.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxProbeResolver.java`
- `tests/unit/test_clustered_replication.py`

## Implementation

`SandboxEditIdentityMap` is a compact, deterministic identity/remap record. It keeps only the metadata needed to resolve the same canonical probe in either the original/no-op design or an edited design:

- original cell to clone cell
- original net to replacement net
- moved sink pin to original net
- moved sink pin to edited net
- equivalent-driver source net to destination net

`SandboxProbeResolver` resolves `SandboxProbeSpec` instances against either a `SandboxPhysicalSnapshot` or a concrete RapidWright `Design`. It returns structured evidence only and does not rank or score candidates.

Resolution statuses:

- `resolved`
- `absent_in_noop_edit_only`
- `absent_in_edit_deleted`
- `unresolved`

The resolver maps exact logical pin paths through the identity map when available. For example, a moved-sink FF clone probe can resolve to the original FF driver in no-op and the clone driver in the edited design. Edit-only load probes are explicitly absent in no-op instead of being treated as unresolved failures.

## Verification

Replay baseline after code changes:

- `python tools\phase6\tmp\replay_generic_sandbox.py --artifact-dir tools\phase6\outputs\20260520T153739103223Z\official_output\replicate.clustered.medium --summary-only --post-reject-critical-paths tools\phase6\outputs\20260520T145522674537Z\official_output\replicate.clustered.medium\logs\post_reject_critical_paths_0001.json --post-reject-path-index 1 --check-seed-pin "layer1_inst/layer1_N44_inst/data_out[132]_i_37/I0" --check-endpoint-pin "layer2_reg/data_out_reg[132]_rep__2/D" --output tools\phase6\tmp\sandbox_replay_logicnets_probe_resolver_after.json`
  - wrote `tools/phase6/tmp/sandbox_replay_logicnets_probe_resolver_after.json`
  - current artifact parsing still works
  - current production sandbox evidence remains unchanged

Focused resolver harness:

- `python -m pytest tests/unit/test_clustered_replication.py::ClusteredReplicationPlanningTests::test_sandbox_probe_resolver_maps_canonical_probes_without_scoring -q`
  - `1 passed`

Clustered replication test file:

- `python -m pytest tests/unit/test_clustered_replication.py -q`
  - `32 passed, 11 subtests passed`

Focused cross-boundary suite:

- `python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py tests/unit/test_worker_feature_source.py -q`
  - `198 passed, 86 subtests passed`

Replay Java compile:

- sandboxed `python tools\phase6\tmp\replay_generic_sandbox.py --artifact-dir tools\phase6\outputs\20260520T153739103223Z\official_output\replicate.clustered.medium --lower-only --compile always --output tools\phase6\tmp\sandbox_replay_lower_only_probe_resolver_compile.json`
  - `status=ok`, Java runner return code `0`, `javac_returncode=0`
  - sandbox emitted the known RapidWright jar close `AccessDeniedException` diagnostic despite return code `0`
- escalated rerun of the same command with output `tools\phase6\tmp\sandbox_replay_lower_only_probe_resolver_compile_escalated.json`
  - `status=ok`, Java runner return code `0`, `javac_returncode=0`, `javac_stderr=""`

## Test Coverage

The fabricated Java harness verifies:

- the same moved-sink canonical probe resolves to the original driver/net in no-op,
- the same probe resolves to the clone driver/replacement net in edit,
- exact path pins are remapped through identity metadata,
- edit-only created-driver probes are absent in no-op and resolvable in edit,
- missing no-op objects produce `unresolved` with a reason,
- missing edited objects produce `absent_in_edit_deleted` with a reason exposed through `toMap()`.

## Boundaries

No benchmarks were run for this seam. No production sandbox timing semantics were changed. `SandboxTimingIntent` still drives the current production timing path until the later runner/timing integration seams replace it with physical-diff probe union measurement.

## Next Step

Wire preparation and timing stages to use `SandboxPhysicalSnapshot`, `SandboxPhysicalDiff`, `SandboxProbeUnionBuilder`, and `SandboxProbeResolver` in a later seam. That step must be separate because it changes `SandboxRunner`/`SandboxWorker` and production timing semantics.
