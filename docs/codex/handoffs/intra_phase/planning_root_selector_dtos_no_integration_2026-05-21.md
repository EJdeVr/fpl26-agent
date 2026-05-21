# Planning Root Selector DTOs, Not Integrated Yet

Date: 2026-05-21

## Scope

Added inert planning-root selector scaffolding in `ClusteredReplicationService.java`.
This checkpoint does not change candidate generation behavior.

The existing planner still iterates:

```java
for (CriticalNetEvidence evidence : criticalNetEvidence)
```

and does not call `PlanningRootSelector.select(...)` yet.

## Added

- `PlanningRootKey`
  - Groups by `source_cell | net | source_pin`.
  - Intentionally excludes `sink_pin` from the root key.
- `PlanningRoot`
  - Aggregates sink evidence under a source root.
  - Tracks critical sink pins, path indices, best slack, slack deficit, true-worst/path-index-1 flags, near-critical count, sink count, cheap score, rank, selection reason, and prune reason.
  - Provides bounded deterministic `orderedEvidenceForPlanning()`.
- `PlanningRootSelection`
  - Carries selected/pruned roots and summary evidence.
- `PlanningRootSelector`
  - Aggregates branch evidence into source roots.
  - Ranks by cheap fmax-impact signals.
  - Uses planner-only budget:

```text
planning_root_budget = max(16, min(unique_root_count, maxCandidateObjects * 4))
```

The budget is independent of `clusteredSandboxGlobalCandidateCap`.

## Test Cleanup

Updated a stale short-cone source assertion so it no longer expects the reverted/aggressive short-cone topology budget cap. The test now guards that the planner loop does not contain those short-cone cap fields.

## Verification

```powershell
python -m pytest tests/unit/test_worker_feature_source.py -q
```

Result:

```text
129 passed, 73 subtests passed
```

```powershell
python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_worker_feature_source.py tests/unit/test_rw_worker_client.py -q
```

Result:

```text
203 passed, 104 subtests passed
```

Direct Java compile:

```powershell
python -c "from pathlib import Path; from tests.integration.test_rw_worker_lifecycle import compile_worker; p=Path('tools/phase6/tmp/planning_root_diagnostics/javac_planning_root_selector'); p.mkdir(parents=True, exist_ok=True); compile_worker(p); print('javac_compile_ok', p.resolve())"
```

Result:

```text
javac_compile_ok C:\fpl26\THESIS\fpl26-agent\tools\phase6\tmp\planning_root_diagnostics\javac_planning_root_selector
```

## Next Step

Integrate the selector in a later prompt by adding diagnostics first, then switching expensive planning to selected source roots while preserving broad Vivado timing context.

Do not tie root selection to sandbox caps. Do not add tactic-specific emergency caps.
