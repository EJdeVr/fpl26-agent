# FF Best-First Streaming And Exact Dedupe

Date: 2026-05-21

## Scope

Added conservative best-first FF placement streaming and exact duplicate FF plan
dedupe. This seam does not dedupe by moved-sink set alone and does not add a
fixed "stop after N FF candidates" cap.

## Files Changed

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfDriverFanoutReplication.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
- `tools/phase6/tmp/planning_root_diagnostics/profile_planner_root_costs.py`
- `tests/unit/test_worker_feature_source.py`

## Implementation Notes

- Added exact FF plan key:
  - source cell
  - source net
  - driver pin
  - partition key
  - replica count
  - placement target site/BEL sequence
  - production apply method
- Exact duplicate plans are deduped before placement candidates enter the
  retained frontier.
- Same moved-sink partitions with different placement targets are still
  preserved because placement is part of the key.
- Added streaming policy `best_first_value_threshold_v1`.
- Streaming processes the prompt-3 ordered placement alternatives and stops
  only when:
  - the current root-local frontier is full, and
  - the next ordered alternative has a lower pre-assessment value score than
    the weakest kept frontier entry.
- If that value proof is absent, the loop keeps assessing alternatives.

## New Evidence

- `ff_streaming_policy`
- `ff_streaming_stopped`
- `ff_streaming_stopped_count`
- `ff_streaming_stop_reason`
- `ff_streaming_stop_reasons`
- `ff_streaming_skipped_alternative_count`
- `ff_streaming_evidence`
- `ff_exact_duplicate_plan_deduped_count`
- `ff_exact_plan_key`
- `ff_exact_plan_dedupe_policy`

The planning-root profiler now prints FF streaming stop/skipped counts and exact
dedupe counts for slow FF roots.

## LogicNets Planning-Only Evidence

Command:

```powershell
python tools/phase6/tmp/planning_root_diagnostics/profile_planner_root_costs.py --artifact tools/phase6/outputs/20260521T135234707070Z/logicnets_jscl_2025.1/replicate.clustered.medium --planning-root-budget 32 --timeout-sec 300 --sandbox off --compile-worker always --output-json tools/phase6/tmp/planning_root_diagnostics/logicnets_ff_streaming_budget32.json
```

Result:

```text
worker_status: ok
wall_time_sec: 89.147677
root_cost_count: 32
total_root_runtime_ms: 79492.3563
total_generated_candidates: 128
roots_contributing_to_final_pool: 4
max_contributing_root_rank: 29
```

Rank-8 useful FF root:

```text
before prompt 4:
  FF evaluated: 896
  accepted: 32
  final_pool: true

after prompt 4:
  FF evaluated: 836
  accepted: 32
  final_pool: true
  streaming_stopped: true
  streaming_skipped: 60
  exact duplicate plans deduped: 4
  stop reason: remaining_alternatives_below_candidate_pool_threshold
```

Interpretation:

- The useful rank-8 FF root is preserved.
- Accepted FF candidate count is unchanged at 32.
- Exact duplicate dedupe did not collapse physically distinct placement
  alternatives.
- Streaming reduced FF assessment calls for the useful root by 60, but wall time
  did not improve materially in this run. The remaining root runtime is likely
  dominated by placement search/scoring outside the measured assessment calls
  or by unrelated non-FF roots.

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
133 passed, 73 subtests passed in 1.10s
```

```powershell
python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py tests/unit/test_worker_feature_source.py -q
```

Result:

```text
207 passed, 104 subtests passed in 10.07s
```

Direct Java compile:

```powershell
python -c "from pathlib import Path; from tests.integration.test_rw_worker_lifecycle import compile_worker; p=Path('tools/phase6/tmp/planning_root_diagnostics/javac_ff_streaming_final'); p.mkdir(parents=True, exist_ok=True); compile_worker(p); print('javac_compile_ok', p.resolve())"
```

Result:

```text
javac_compile_ok C:\fpl26\THESIS\fpl26-agent\tools\phase6\tmp\planning_root_diagnostics\javac_ff_streaming_final
```

`git diff --check` passed.

Process check after diagnostics:

```text
No live java, javaw, vivado, or benchmark/RW-worker Python processes were found.
```

## Not Done

No benchmark was run.

The next runtime investigation should measure where rank-8 spends time outside
`controlledFfPlanAssessment`, especially placement search and
`scoreFfDriverCandidate`. Do not replace this with random FF placement caps or
moved-sink-only dedupe.
