# Planning Root Tmp Profilers, No Benchmark

Date: 2026-05-21

## Scope

Added planning-only diagnostics under:

```text
tools/phase6/tmp/planning_root_diagnostics/
```

New scripts:

- `profile_planning_roots.py`
- `profile_planner_root_costs.py`
- shared helper `_planning_profile_common.py`

The scripts run RapidWright planning only. They do not apply candidates, invoke
Vivado signoff, or run benchmarks. Sandbox is disabled by default.

## Java Evidence Added

`ClusteredReplicationService` now emits `planner_diagnostics` on successful
clustered-replication planning responses, not only error responses.

Diagnostics include:

- `planning_root_selection`
- `planning_root_costs`
- candidate summaries
- FF/LUT/short-cone/equivalent-driver summaries
- rejected counts
- placement/cache summaries

Each `planning_root_costs` row includes root rank/key, cheap score, selected
reason, runtime, generated candidates, accepted/rejected counts, tactic
attempts, final candidate pool contribution, and best candidate score.

## Diagnostic Override

Added a diagnostic-only JVM system property:

```text
fpl26.planningRootBudgetOverride
```

The tmp scripts pass it through `--planning-root-budget`. This is not a
production preset/config field. It is for profiling root-budget curves without
changing normal action params or sandbox policy. Evidence records
`planning_root_budget_diagnostic_override`.

## Important Observation

Running the profiler with the production-derived root budget timed out at the
outer shell timeout of 420 seconds. No live Java/Python/Vivado process remained
afterward, and the stale generated `worker_home_*` diagnostics directory was
removed.

With diagnostic `--planning-root-budget 32` on:

```text
tools/phase6/outputs/20260521T135234707070Z/logicnets_jscl_2025.1/replicate.clustered.medium/
```

`profile_planning_roots.py` completed:

```text
worker_status: ok
wall_time_sec: 219.413045
critical_path_count: 49
raw_branch_evidence: 201
unique_planning_roots: 192
eligible_fmax_frontier_roots: 90
selected_roots: 32
pruned_roots: 160
root_budget: 32
candidate_object_pool_count: 32
```

`profile_planner_root_costs.py` completed:

```text
worker_status: ok
wall_time_sec: 217.52481
root_cost_count: 32
total_root_runtime_ms: 207705.5878
total_generated_candidates: 128
roots_contributing_to_final_pool: 4
max_contributing_root_rank: 29
```

Slowest roots in that run:

```text
rank 31: 47.624s, generated 0
rank 11: 46.280s, generated 0
rank 8:  45.002s, generated 32
rank 2:  44.543s, generated 0
rank 4:   8.186s, generated 50
```

This is evidence that root selection helps but the current FF/root workload can
still burn serious time, even at 32 roots. The next step should be a systematic
root-budget sweep and root-ranking/value analysis, not benchmark retries and
not random tactic-internal caps.

## Outputs

Machine-readable reports were written under the ignored tmp diagnostics folder:

```text
tools/phase6/tmp/planning_root_diagnostics/logicnets_profile_planning_roots_budget32_20260521.json
tools/phase6/tmp/planning_root_diagnostics/logicnets_profile_planner_root_costs_budget32_20260521.json
```

## Verification

```powershell
python -m py_compile tools/phase6/tmp/planning_root_diagnostics/profile_planning_roots.py tools/phase6/tmp/planning_root_diagnostics/profile_planner_root_costs.py tools/phase6/tmp/planning_root_diagnostics/_planning_profile_common.py
```

Result: passed.

```powershell
python -c "from pathlib import Path; from tests.integration.test_rw_worker_lifecycle import compile_worker; p=Path('tools/phase6/tmp/planning_root_diagnostics/javac_planning_root_profiler_compile_check'); p.mkdir(parents=True, exist_ok=True); compile_worker(p); print('javac_compile_ok', p.resolve())"
```

Result:

```text
javac_compile_ok C:\fpl26\THESIS\fpl26-agent\tools\phase6\tmp\planning_root_diagnostics\javac_planning_root_profiler_compile_check
```

```powershell
python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py -q
```

Result:

```text
74 passed, 31 subtests passed
```

Missing artifact checks:

```powershell
python tools/phase6/tmp/planning_root_diagnostics/profile_planning_roots.py --artifact tools/phase6/tmp/planning_root_diagnostics/does_not_exist --timeout-sec 5
python tools/phase6/tmp/planning_root_diagnostics/profile_planner_root_costs.py --artifact tools/phase6/tmp/planning_root_diagnostics/does_not_exist --timeout-sec 5
```

Both failed cleanly with:

```text
ERROR: artifact directory not found: ...
```

## Not Done

No benchmark was run.

The scripts are not a sweet-spot sweep yet. They provide the per-root data needed
to build one in the next bounded seam.
