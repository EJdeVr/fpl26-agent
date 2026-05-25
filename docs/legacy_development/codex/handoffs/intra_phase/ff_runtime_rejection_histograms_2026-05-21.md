# FF Runtime Rejection Histograms

Date: 2026-05-21

## Scope

Added evidence-only FF runtime diagnostics. This seam does not change FF
candidate generation, candidate scoring, planner ranking, sandbox behavior, or
dedupe policy.

## Files Changed

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
- `tools/phase6/tmp/planning_root_diagnostics/profile_planner_root_costs.py`

## Java Evidence Added

Each `planning_root_costs` row now includes FF-specific deltas:

- `ff_raw_partition_count`
- `ff_oriented_partition_count`
- `ff_bounded_partition_count`
- `ff_sink_partitions_evaluated`
- `ff_placement_alternatives_generated`
- `ff_placement_alternatives_valid`
- `ff_placement_frontier_kept_count`
- `ff_placement_frontier_dropped_dominated_count`
- `ff_placement_frontier_dropped_cap_count`
- `ff_assessment_calls`
- `ff_assessment_ms`
- `ff_rejections_by_reason`
- `ff_dominant_rejection_reason`
- `ff_dominant_rejection_count`

The global FF summary also includes
`controlled_ff_rejections_by_reason`.

## LogicNets Planning-Only Evidence

Command:

```powershell
python tools/phase6/tmp/planning_root_diagnostics/profile_planner_root_costs.py --artifact tools/phase6/outputs/20260521T135234707070Z/logicnets_jscl_2025.1/replicate.clustered.medium --planning-root-budget 32 --timeout-sec 300 --sandbox off --compile-worker always --output-json tools/phase6/tmp/planning_root_diagnostics/logicnets_ff_histograms_budget32.json
```

Result:

```text
worker_status: ok
wall_time_sec: 214.782209
root_cost_count: 32
total_root_runtime_ms: 204832.4847
total_generated_candidates: 128
roots_contributing_to_final_pool: 4
max_contributing_root_rank: 29
```

Slow FF roots:

```text
rank 2:
  runtime_ms=44214.2801
  ff_eval=416 accepted=0 rejected=416
  dominant=site_local_or_unrouted_d_boundary:416
  partitions=8/8/8
  placement_generated=416 placement_valid=0 frontier_kept=0
  assessment_calls=416 assessment_ms=234.4694

rank 8:
  runtime_ms=44047.4975
  ff_eval=896 accepted=32 rejected=0
  partitions=16/14/14
  placement_generated=896 placement_valid=896 frontier_kept=32
  assessment_calls=896 assessment_ms=511.1051

rank 11:
  runtime_ms=45365.4659
  ff_eval=640 accepted=0 rejected=640
  dominant=site_local_or_unrouted_d_boundary:640
  partitions=10/10/10
  placement_generated=640 placement_valid=0 frontier_kept=0
  assessment_calls=640 assessment_ms=202.421

rank 31:
  runtime_ms=47288.3256
  ff_eval=248 accepted=0 rejected=248
  dominant=site_local_or_unrouted_d_boundary:248
  partitions=5/5/5
  placement_generated=248 placement_valid=0 frontier_kept=0
  assessment_calls=248 assessment_ms=85.1329
```

Interpretation:

- The expensive zero-candidate FF roots are not random failures. They all
  evaluate many placement alternatives, then reject every one with
  `site_local_or_unrouted_d_boundary`.
- The useful FF root at rank 8 is qualitatively different: all 896 placements
  are valid, the frontier keeps 32, and 32 candidates are generated.
- The next runtime seam should add a cheap pre-assessment filter or boundary
  feasibility screen for site-local/unrouted D-boundary failures. It should not
  broadly shrink FF search or dedupe by moved sinks.

## Verification

```powershell
python -m py_compile tools/phase6/tmp/planning_root_diagnostics/profile_planner_root_costs.py
```

Passed.

```powershell
python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py tests/unit/test_worker_feature_source.py -q
```

Result:

```text
204 passed, 104 subtests passed in 8.72s
```

Direct Java compile:

```powershell
python -c "from pathlib import Path; from tests.integration.test_rw_worker_lifecycle import compile_worker; p=Path('tools/phase6/tmp/planning_root_diagnostics/javac_ff_histograms_final'); p.mkdir(parents=True, exist_ok=True); compile_worker(p); print('javac_compile_ok', p.resolve())"
```

Result:

```text
javac_compile_ok C:\fpl26\THESIS\fpl26-agent\tools\phase6\tmp\planning_root_diagnostics\javac_ff_histograms_final
```

## Not Done

No benchmark was run.

No FF planner behavior changed. The next bounded seam should use this evidence
to reject or demote site-local/unrouted D-boundary FF roots before expensive
full placement assessment, while preserving roots like rank 8 that produce real
FF candidates.
