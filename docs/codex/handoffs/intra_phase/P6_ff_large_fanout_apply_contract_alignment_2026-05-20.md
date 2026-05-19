# P6 FF Large-Fanout Apply Contract Alignment - 2026-05-20

## Scope

Prompt 8 aligned FF candidate emission with an existing final apply/promotion rejection contract. The motivating failure was the logicnets sandbox run at `tools/phase6/outputs/20260519T202322198451Z`, where sandbox selected an FF candidate and the final promotion path rejected it with `critical_sink_not_moved_for_large_fanout`.

## Root Cause

The failure condition was knowable during FF candidate generation:

- replication type: `ff_driver_fanout_replication_v1`
- `large_fanout_mode=bounded_full_partition_proof`
- `large_fanout_full_sink_count=110`
- `large_fanout_moved_sink_count=28`
- `critical_sink_moved_to_replica=false`

Java FF scoring had softened that case when it had a load-relief/path-impact proof, allowing it to enter the selectable/sandbox pool. Python promotion-gate no-gain diagnosis already treats the same large-fanout/non-critical split as `critical_sink_not_moved_for_large_fanout`.

This was not a `MODEL_ELIGIBLE` / `VIVADO_ELIGIBLE` issue. It was a mismatch between FF candidate emission and the final apply/promotion contract.

## Code Changes

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfReplicationScoring.java`
  - `controlledFfPhysicalBenefitRejectionReason(...)` now hard-rejects any bounded large-fanout FF split that does not move the critical sink.
  - The rejected candidate is not emitted as a selectable FF candidate and therefore cannot enter the sandbox pool.
- `tests/unit/test_worker_feature_source.py`
  - Updated the source-level contract test to assert that large-fanout/non-critical FF splits are hard-rejected before sandbox selection.

No sandbox admission-tier filter, timing fallback, or soft-risk heuristic was added.

## Verification

Tests:

```text
python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py -q
84 passed, 41 subtests passed

python -m pytest tests/unit/test_worker_feature_source.py -q
123 passed, 55 subtests passed
```

Direct Java compile:

```text
javac -cp <RapidWright standalone jar> -d java/rw_worker/build/classes/java/main <all java/rw_worker sources>
passed
```

The first in-sandbox compile attempt hit the known RapidWright jar access issue; rerunning the same compile outside the filesystem sandbox passed.

## Benchmark Evidence

Logicnets clustered medium, sandbox enabled:

```text
python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter logicnets_jscl_2025.1 --max-dcps 1 --compile-worker always --clustered-sandbox-enabled --clustered-sandbox-worker-count 6
```

- Output: `tools/phase6/outputs/20260519T224008216954Z/logicnets_jscl_2025.1/replicate.clustered.medium/`
- Result: succeeded, promoted `+0.979493 MHz`
- `sandbox_enabled=true`
- `sandbox_executed=true`
- `sandbox_status=inconclusive`
- `sandbox_candidate_count=5`
- `sandbox_parallel_candidate_count=6`
- `selected_by=structural_leader`

The final sandbox pool contained LUT/short-cone candidates only:

```text
1 lut_cell_replication_v1
2 short_cone_replication_v1
3 lut_cell_replication_v1
4 short_cone_replication_v1
5 short_cone_replication_v1
```

The old bad FF candidate digest from the rejected artifact was absent from the new plan. The run did not select an FF candidate and was not rejected by `critical_sink_not_moved_for_large_fanout`.

## Remaining Risk

This seam intentionally aligns FF emission with the existing promotion-gate diagnosis. It does not claim all sandbox-selected candidates will promote; Vivado remains final signoff. It only prevents this known structurally invalid large-fanout/non-critical FF split from reaching sandbox/final apply.
