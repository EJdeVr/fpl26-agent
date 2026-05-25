# P6 ED Generation / Sandbox Pool Boundary - 2026-05-20

## Scope

Prompt 7 cleaned up the boundary between equivalent-driver candidate generation and the optional sandbox pool. The goal was to undo ED generation changes that had been introduced only to improve sandbox pool diversity, while keeping sandbox pool diversity under `FinalConsiderationSetBuilder`.

## What Changed

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/SinkPartitioning.java`
  - Removed the destination-aware ED partition helper path:
    - `destinationAwareCandidatePartitions`
    - `destinationNearestPartitions`
    - destination-distance helper logic
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
  - Restored ED candidate generation to source-global sink partitions ranked across equivalent destinations.
  - Removed the per-destination ED skyline/cap helpers that were added as sandbox-pool support.
  - Kept generic sandbox family evidence fields, because those are pool/evidence fields rather than ED generation policy.
  - Updated ED pre-sandbox evidence policy text to `source_global_sink_partitions_ranked_across_destinations_v1`.
- `tests/unit/test_worker_feature_source.py`
  - Added source checks proving the removed destination-aware ED generation and skyline helpers are not present.
  - Added source check for the restored source-global ED partition policy string.

The sandbox pool diversity policy remains in `FinalConsiderationSetBuilder`; ED generation no longer has sandbox-specific partition diversity logic.

## Verification

Focused tests:

```text
python -m pytest tests/unit/test_clustered_replication.py -q
29 passed, 11 subtests passed

python -m pytest tests/unit/test_worker_feature_source.py -q
123 passed, 55 subtests passed
```

Direct Java compile passed:

```text
javac -cp <RapidWright standalone jar> -d java/rw_worker/build/classes/java/main <all java/rw_worker sources>
```

The first disabled benchmark attempt failed before opening a DCP because Vivado could not initialize user apps inside the filesystem sandbox. The same command succeeded when rerun with approved outside-sandbox execution.

## Benchmark Evidence

Regressed Rosetta ED-only, sandbox disabled:

```text
python tools/phase6/run_recipe_portfolio_benchmark.py --benchmarks-root tools/phase6/tmp/regressed_rosetta_3d_k96 --scenarios replicate.clustered.medium --clustered-replication-algorithm equivalent_driver_rewire_v1 --filter rosetta_3d_rendering_regressed_2025_1 --max-dcps 1 --compile-worker always --include-output-dcps --clustered-sandbox-worker-count 1
```

- Output: `tools/phase6/outputs/20260519T223117357289Z/rosetta_3d_rendering_regressed_2025_1/replicate.clustered.medium/`
- `sandbox_enabled=false`
- `sandbox_executed=false`
- `selected_by=structural_leader`
- Result: promoted `+10.486206 MHz`
- Final consideration pool: 5 ED candidates

Regressed Rosetta ED-only, sandbox enabled:

```text
python tools/phase6/run_recipe_portfolio_benchmark.py --benchmarks-root tools/phase6/tmp/regressed_rosetta_3d_k96 --scenarios replicate.clustered.medium --clustered-replication-algorithm equivalent_driver_rewire_v1 --filter rosetta_3d_rendering_regressed_2025_1 --max-dcps 1 --compile-worker always --clustered-sandbox-enabled --clustered-sandbox-worker-count 6 --include-output-dcps
```

- Output: `tools/phase6/outputs/20260519T222642837987Z/rosetta_3d_rendering_regressed_2025_1/replicate.clustered.medium/`
- `sandbox_enabled=true`
- `sandbox_executed=true`
- `sandbox_candidate_count=5`
- `sandbox_parallel_candidate_count=6`
- `selected_by=sandbox_final_chooser`
- Result: promoted `+0.327470 MHz`

Artifact comparison showed both runs built the exact same final ED pool:

```text
same_final_pool=True
1 ed|...i_5_n_6|...i_5__0_n_6, sinks=26, destination growth=26, outside=17
2 ed|...i_5_n_6|...p_512_in,     sinks=26, destination growth=26, outside=0
3 ed|...i_5_n_6|...i_5__1_n_6, sinks=26, destination growth=26, outside=26
4 ed|...i_5_n_6|...i_5__0_n_6, sinks=18, destination growth=18, outside=13
5 ed|...i_5_n_6|...p_512_in,     sinks=18, destination growth=18, outside=0
```

This proves the benchmark difference came from sandbox final selection, not ED generation drift.

## Interpretation

- The ED generation rollback succeeded: sandbox-disabled and sandbox-enabled runs now share the same emitted ED candidate pool.
- Sandbox-enabled Rosetta still chose a lower-ranked 18-sink candidate because the fixed-ensemble RW timing made all five ED edits look like timing improvements, and the chooser selected candidate #5. That is a sandbox chooser/model limitation, not an ED generation mutation.
- The structural leader remains better on this regressed Rosetta DCP after the rollback (`+10.486206 MHz` versus sandbox winner `+0.327470 MHz`), so a separate sandbox-comparator quality review is still warranted.

## Remaining Risks

- The final consideration summaries do not currently expose `equivalent_driver_partitioner_policy`; source checks prove the policy string is restored, and the two Rosetta artifacts prove pool identity, but plan evidence could be made clearer in a later logging-only seam.
- No commit was made in this seam.
