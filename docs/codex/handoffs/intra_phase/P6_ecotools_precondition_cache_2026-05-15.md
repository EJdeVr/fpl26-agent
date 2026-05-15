# P6 ECOTools Precondition Cache - 2026-05-15

## Scope

Implemented Prompt 22: cache the ECOTools topology edit precondition for one loaded immutable RapidWright `Design` during clustered-replication apply.

This is a runtime-only seam. It does not change ECOTools uniqueness semantics, source/boundary/placement/path-impact gates, replication certificates, equivalence, route, hold, pulse, Fmax promotion, Vivado attempts, or equivalent-driver sandbox pruning.

## Code Changes

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
  - Added `EcotoolsPreconditionCache`, scoped to one apply call and one loaded `Design` plus source checkpoint identity.
  - The cache computes `ecotoolsTopologyEditPrecondition(...)` once before topology mutation and records hits, misses, scan milliseconds, cached result, design identity/object id, and invalidation status.
  - Clustered apply now uses the cache for:
    - the pre-mutation ECOTools guard,
    - FF controlled-clone precondition,
    - LUT clone apply precondition,
    - equivalent-driver rewire apply precondition,
    - short-cone clone apply precondition,
    - cached sink-group move callbacks.
  - The direct `moveSinkGroupToNet(...)` overload remains for sandbox-only helper use and still runs the original precondition check directly.
  - Apply responses now include `ecotools_precondition_cache`.

- `tests/unit/test_worker_feature_source.py`
  - Updated ECOTools source guard coverage to assert cached precondition ordering before mutation, cache evidence fields, invalidation after mutation, and unchanged direct sink-mover safety.

- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/test_inventory.md`
  - Documented the apply-scoped precondition cache contract and benchmark evidence.

## Verification

Unit/source/client/certificate slice:

```text
python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_worker_feature_source.py tests/unit/test_rw_worker_client.py -q
220 passed, 63 subtests passed
```

Direct Java compile:

```text
javac -cp <discover_rapidwright_jar()> -d java/rw_worker/build/classes/java/main java/rw_worker/src/main/java/**/*.java
passed outside sandbox after the known Windows RapidWright jar AccessDenied issue
```

## Focused Smokes

### ispd16_example2_2025.1 mixed clustered replication

- Run: `20260515T191744728261Z`
- Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter ispd16_example2_2025.1 --max-dcps 1 --compile-worker always`
- Summary: `tools/phase6/outputs/20260515T191744728261Z/ispd16_example2_2025.1/replicate.clustered.medium/summary.md`
- Timeline: `tools/phase6/outputs/20260515T191744728261Z/ispd16_example2_2025.1/replicate.clustered.medium/logs/timeline.md`
- Apply: `tools/phase6/outputs/20260515T191744728261Z/ispd16_example2_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_apply_0001.json`
- Result: promoted, same `+0.383732 MHz` gain as baseline `20260515T160056727322Z`.
- Gates: route/hold/pulse clean, certificate equivalence PASS, Vivado opens/RW reloads unchanged (`2/2`).
- Cache evidence:
  - `ecotools_precondition_cache_policy=apply_scoped_loaded_design_identity_v1`
  - `ecotools_precondition_cache_misses=1`
  - `ecotools_precondition_cache_hits=0`
  - `ecotools_precondition_cached_result=ok`
  - `ecotools_precondition_scan_ms=253.6892`
  - `ecotools_precondition_invalidated_after_mutation=true`
- Note: this run selected FF-driver fallback, so it only needed one precondition scan. The optimization was present and safe, but there were no duplicate ECOTools checks to remove on this path.

### logicnets_jscl_2025.1 mixed clustered replication

- Run: `20260515T193208372776Z`
- Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter logicnets_jscl_2025.1 --max-dcps 1 --compile-worker always`
- Summary: `tools/phase6/outputs/20260515T193208372776Z/logicnets_jscl_2025.1/replicate.clustered.medium/summary.md`
- Timeline: `tools/phase6/outputs/20260515T193208372776Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/timeline.md`
- Apply: `tools/phase6/outputs/20260515T193208372776Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_apply_0001.json`
- Result: promoted short-cone replication, same `+0.979493 MHz` gain as baseline `20260515T154753817002Z`.
- Gates: route/hold/pulse clean, certificate equivalence PASS, Vivado opens/RW reloads unchanged (`2/2`).
- Cache evidence:
  - `ecotools_precondition_cache_misses=1`
  - `ecotools_precondition_cache_hits=2`
  - `ecotools_precondition_cached_result=ok`
  - `ecotools_precondition_scan_ms=7.179`
  - `ecotools_precondition_invalidated_after_mutation=true`
  - `rw_clustered_replication_apply=2.775s` versus pre-cache baseline `2.849s`

## Notes

- The cache is not shared across checkpoint reloads or planning/apply calls.
- The cache is invalidated immediately after the selected mutation returns and before post-mutation validation/writes.
- The direct sandbox sink-mover path still runs the original precondition check, preserving equivalent-driver sandbox behavior.
- The unrelated pre-existing worktree change in `docs/codex/phase_briefs/P7_detour_move.md` was not touched.
