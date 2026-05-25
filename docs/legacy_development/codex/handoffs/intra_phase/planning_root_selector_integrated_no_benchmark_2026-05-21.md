# Planning Root Selector Integrated Before Expensive Planning

Date: 2026-05-21

## Scope

Integrated `PlanningRootSelector` into clustered replication planning.

The broad Vivado critical-path context is still parsed and deduped as before, but expensive FF/LUT/short-cone/ED planning now starts from selected source roots:

```java
PlanningRootSelection planningRootSelection = PlanningRootSelector.select(...);

for (PlanningRoot planningRoot : planningRootSelection.selectedRoots()) {
    for (CriticalNetEvidence rootEvidence : planningRoot.orderedEvidenceForPlanning()) {
        CriticalNetEvidence evidence = rootEvidence.withPlanningRoot(planningRoot);
        ...
    }
}
```

The old direct loop over every branch scope is gone.

## Behavior

- Root key is `source_cell | net | source_pin`.
- Root evidence remains bounded by `orderedEvidenceForPlanning()`.
- Tactic semantics are unchanged after a root/evidence enters the old planner body.
- No sandbox comparator or timing semantics were changed.
- No random caps were added inside LUT, short-cone, ED, or sandbox internals.
- Root budget remains planner-only and independent of `clusteredSandboxGlobalCandidateCap`.

## Evidence Added

Planner summaries now carry:

```json
"planning_root_selection": {
  "selection_policy": "fmax_frontier_ranked_source_root_v1",
  "raw_critical_path_count": 0,
  "raw_branch_evidence_count": 0,
  "dedup_branch_scope_count": 0,
  "unique_planning_root_count": 0,
  "eligible_fmax_frontier_root_count": 0,
  "selected_planning_root_count": 0,
  "planning_root_budget": 0,
  "pruned_root_count": 0,
  "top_selected_roots": [],
  "top_pruned_roots": []
}
```

Candidate score/summary evidence can now include:

- `planning_root_key`
- `planning_root_rank`
- `planning_root_cheap_score`
- `planning_root_selection_reason`
- `planning_root_evidence_count`
- `planning_root_critical_sink_count`
- `planning_root_best_slack_ns`
- `planning_root_best_slack_deficit_ps`

## Diagnostics

Prompt 1 root inspector rerun on latest LogicNets timeout artifact:

```powershell
python tools/phase6/tmp/planning_root_diagnostics/inspect_critical_path_roots.py --artifact tools/phase6/outputs/20260521T135234707070Z/logicnets_jscl_2025.1/replicate.clustered.medium --output tools/phase6/tmp/planning_root_diagnostics/logicnets_20260521T135234_roots_after_selector_integration.json
```

Result:

```text
emitted_path_count: 49
raw_branch_evidence_count: 274
dedup_branch_scope_count: 201
planning_root_count: 192
```

Replay summary-only compatibility:

```powershell
python tools/phase6/tmp/replay_generic_sandbox.py --artifact-dir tools/phase6/outputs/20260521T003826874090Z/logicnets_jscl_2025.1/replicate.clustered.medium --summary-only --output tools/phase6/tmp/planning_root_diagnostics/replay_logicnets_20260521T003826_after_selector_integration.json

python tools/phase6/tmp/replay_generic_sandbox.py --artifact-dir tools/phase6/outputs/20260521T004955209575Z/vtr_mcml_2025.1/replicate.clustered.medium --summary-only --output tools/phase6/tmp/planning_root_diagnostics/replay_vtr_20260521T004955_after_selector_integration.json
```

Both old artifacts parsed.

## Verification

```powershell
python -m pytest tests/unit/test_worker_feature_source.py -q
```

Result:

```text
130 passed, 73 subtests passed
```

```powershell
python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py tests/unit/test_worker_feature_source.py -q
```

Result:

```text
204 passed, 104 subtests passed
```

Direct Java compile:

```powershell
python -c "from pathlib import Path; from tests.integration.test_rw_worker_lifecycle import compile_worker; p=Path('tools/phase6/tmp/planning_root_diagnostics/javac_planning_root_selector_integrated'); p.mkdir(parents=True, exist_ok=True); compile_worker(p); print('javac_compile_ok', p.resolve())"
```

Result:

```text
javac_compile_ok C:\fpl26\THESIS\fpl26-agent\tools\phase6\tmp\planning_root_diagnostics\javac_planning_root_selector_integrated
```

## Not Done

No benchmark was run in this seam.

Next step should be a planning-only/profile script that can run a root-budget sweep against a DCP without full benchmark signoff, then a single LogicNets benchmark only after the planning evidence looks sane.
