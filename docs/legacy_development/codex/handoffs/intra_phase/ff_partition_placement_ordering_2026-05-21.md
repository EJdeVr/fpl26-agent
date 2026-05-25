# FF Partition And Placement Ordering

Date: 2026-05-21

## Scope

Added deterministic cheap ordering for FF sink partitions and FF placement
alternatives before controlled-FF assessment. This is an ordering-only seam:
it does not remove placement diversity, does not add a cap, does not dedupe
same-sink-set placements, and does not alter the existing legality/scoring
checks.

## Files Changed

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfDriverFanoutReplication.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
- `tests/unit/test_worker_feature_source.py`

## Implementation Notes

- Added FF partition ordering policy `cheap_fmax_impact_v1`.
- Added FF placement ordering policy `cheap_quality_before_assessment_v1`.
- FF partitions are ranked before `FfPlacementTargetIndex.forSource(...)`.
- Placement alternatives are ranked before `controlledFfPlanAssessment(...)`.
- Ranking inputs are cheap and deterministic:
  - critical sink moved
  - true-worst/path-index-one context as supporting signals, not sole criteria
  - slack deficit
  - fanout relief
  - sink spread/load balance
  - data-sink safety
  - boundary burden
  - placement quality
  - estimated route-span reduction
  - critical sink distance reduction
  - boundary/control risk
- Added evidence fields:
  - `ff_partition_ordering_policy`
  - `ff_placement_ordering_policy`
  - `ff_partition_rank`
  - `ff_placement_pre_assessment_rank`

## LogicNets Planning-Only Evidence

Command:

```powershell
python tools/phase6/tmp/planning_root_diagnostics/profile_planner_root_costs.py --artifact tools/phase6/outputs/20260521T135234707070Z/logicnets_jscl_2025.1/replicate.clustered.medium --planning-root-budget 32 --timeout-sec 300 --sandbox off --compile-worker always --output-json tools/phase6/tmp/planning_root_diagnostics/logicnets_ff_ordering_budget32.json
```

Result:

```text
worker_status: ok
wall_time_sec: 87.42393
root_cost_count: 32
total_root_runtime_ms: 77383.965
total_generated_candidates: 128
roots_contributing_to_final_pool: 4
max_contributing_root_rank: 29
```

Key FF evidence:

```text
rank 2:
  feasibility rejected before placement enumeration
  FF evaluated 0, accepted 0

rank 8:
  feasibility accepted
  FF evaluated 896, accepted 32
  final_pool: true
  placement frontier evidence includes ff_partition_rank and
  ff_placement_pre_assessment_rank

rank 11:
  feasibility rejected before placement enumeration
  FF evaluated 0, accepted 0

rank 31:
  feasibility rejected before placement enumeration
  FF evaluated 0, accepted 0
```

Interpretation:

- The useful rank-8 FF root is still accepted and contributes to the final
  candidate pool.
- The prompt-2 feasibility gate still removes the dead FF roots before
  placement enumeration.
- This prompt mostly improves ordering/evidence. It is not expected to reduce
  rank-8 runtime much by itself because it still assesses all legal placement
  alternatives. A later value-based streaming seam should use these ranks to
  stop once remaining work cannot affect the final candidate frontier.

## Verification

```powershell
python -m py_compile tools/phase6/tmp/planning_root_diagnostics/profile_planner_root_costs.py
```

Passed.

```powershell
python -m pytest tests/unit/test_worker_feature_source.py -q
```

Result:

```text
132 passed, 73 subtests passed in 1.13s
```

```powershell
python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py tests/unit/test_worker_feature_source.py -q
```

Result:

```text
206 passed, 104 subtests passed in 10.78s
```

Direct Java compile:

```powershell
python -c "from pathlib import Path; from tests.integration.test_rw_worker_lifecycle import compile_worker; p=Path('tools/phase6/tmp/planning_root_diagnostics/javac_ff_ordering_final'); p.mkdir(parents=True, exist_ok=True); compile_worker(p); print('javac_compile_ok', p.resolve())"
```

Result:

```text
javac_compile_ok C:\fpl26\THESIS\fpl26-agent\tools\phase6\tmp\planning_root_diagnostics\javac_ff_ordering_final
```

`git diff --check` passed.

Process check after diagnostics:

```text
No live java, javaw, vivado, or benchmark/RW-worker Python processes remained.
```

## Not Done

No benchmark was run.

The next runtime seam should be best-first/value-based FF candidate streaming,
using the newly recorded partition and placement ranks. It should not introduce
random placement caps or dedupe placements by moved-sink set alone.
