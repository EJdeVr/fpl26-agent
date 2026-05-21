# Cheap FF Feasibility Before Placement

Date: 2026-05-21

## Scope

Added a conservative FF feasibility gate before controlled-FF placement
enumeration. The gate rejects FF roots that the existing controlled clone path
would later reject for every placement because the source FF D boundary is
site-local/unrouted and not an allowed local-LUT try-then-prove case.

This seam does not add a new config knob, does not tie planner behavior to the
sandbox cap, does not dedupe FF placements by moved-sink set, and does not use
benchmark-specific names or path-index-only pruning.

## Files Changed

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/BoundaryEvidence.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfDriverFanoutReplication.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
- `tools/phase6/tmp/planning_root_diagnostics/profile_planner_root_costs.py`
- `tests/unit/test_worker_feature_source.py`

## Implementation Notes

- Added `BoundaryEvidence.boundaryNetEvidenceWithoutTarget(...)` so FF planning
  can classify the original source FF D boundary without first enumerating clone
  placement targets.
- Added `FfFeasibility` in `FfDriverFanoutReplication` before
  `FfPlacementTargetIndex.forSource(...)`.
- The gate records:
  - movable data sink count
  - critical sink data/control/movable status
  - compatible FF placement family availability
  - D-boundary classification and data-source topology classification
  - accepted/rejected status and reason
- Site-local/unrouted D-boundary roots are rejected before placement only when
  the data source is not the existing permitted `local_lut_source` +
  `compound_ff_clone_required` try-then-prove case.
- Per-root and global diagnostics now include:
  - `ff_feasibility_check_count`
  - `ff_feasibility_rejected_count`
  - `ff_feasibility_status`
  - `ff_feasibility_rejection_reason`
  - `ff_feasibility_rejections_by_reason`
  - `ff_feasibility_evidence`

## LogicNets Planning-Only Evidence

Command:

```powershell
python tools/phase6/tmp/planning_root_diagnostics/profile_planner_root_costs.py --artifact tools/phase6/outputs/20260521T135234707070Z/logicnets_jscl_2025.1/replicate.clustered.medium --planning-root-budget 32 --timeout-sec 300 --sandbox off --output-json tools/phase6/tmp/planning_root_diagnostics/logicnets_ff_feasibility_budget32.json
```

Result:

```text
worker_status: ok
wall_time_sec: 87.438544
root_cost_count: 32
total_root_runtime_ms: 77686.0448
total_generated_candidates: 128
roots_contributing_to_final_pool: 4
max_contributing_root_rank: 29
```

Compared with the previous FF histogram run:

```text
wall_time_sec: 214.782209 -> 87.438544
absolute reduction: 127.343665s
relative reduction: 59.29%

total_root_runtime_ms: 204832.4847 -> 77686.0448
absolute reduction: 127146.4399ms
relative reduction: 62.07%
```

Key FF roots:

```text
rank 2:
  before: 44.2s, FF evaluated 416, accepted 0
  after:  0.302s, FF evaluated 0, accepted 0
  reason: ff_feasibility_site_local_or_unrouted_d_boundary_not_cloneable
  evidence: D boundary site_local_or_unrouted_boundary, data source local_mux_source

rank 8:
  before: 44.0s, FF evaluated 896, accepted 32
  after:  51.0s, FF evaluated 896, accepted 32
  status: feasibility accepted
  evidence: D boundary ordinary_routed_inter_site_net, data source ordinary_inter_site_net

rank 11:
  before: 45.4s, FF evaluated 640, accepted 0
  after:  0.046s, FF evaluated 0, accepted 0
  reason: ff_feasibility_site_local_or_unrouted_d_boundary_not_cloneable

rank 31:
  before: 47.3s, FF evaluated 248, accepted 0
  after:  0.039s, FF evaluated 0, accepted 0
  reason: ff_feasibility_site_local_or_unrouted_d_boundary_not_cloneable
```

Interpretation:

- The expensive zero-candidate FF roots are now rejected before placement
  enumeration and before controlled-FF assessment.
- The useful rank-8 FF root still survives and contributes 32 candidates.
- Runtime is still dominated by the useful rank-8 FF placement exploration and
  by remaining non-FF roots. That should be handled by later evidence-driven
  planner improvements, not by broad FF caps.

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
131 passed, 73 subtests passed in 1.08s
```

```powershell
python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py tests/unit/test_worker_feature_source.py -q
```

Result:

```text
205 passed, 104 subtests passed in 9.29s
```

Direct Java compile:

```powershell
python -c "from pathlib import Path; from tests.integration.test_rw_worker_lifecycle import compile_worker; p=Path('tools/phase6/tmp/planning_root_diagnostics/javac_ff_feasibility_final'); p.mkdir(parents=True, exist_ok=True); compile_worker(p); print('javac_compile_ok', p.resolve())"
```

Result:

```text
javac_compile_ok C:\fpl26\THESIS\fpl26-agent\tools\phase6\tmp\planning_root_diagnostics\javac_ff_feasibility_final
```

Process check after diagnostics:

```text
No live java, javaw, vivado, or python benchmark/worker processes were found.
```

## Not Done

No benchmark was run.

The remaining expensive FF work is a real accepted FF root, not the
zero-candidate site-local/unrouted D-boundary pattern fixed here. The next seam
should use root-cost evidence to decide whether rank-8-style FF placement
exploration can be streamed or bounded by value without losing viable placement
alternatives.
