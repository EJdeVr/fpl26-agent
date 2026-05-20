# Sandbox Scoped Repair Audit - 2026-05-21

## Scope

Added a local repair-scope audit for the clustered sandbox.

This checkpoint does not change sandbox comparator policy, timing measurement semantics, benchmark policy, design caching, or runner staging. The audit is evidence for the next bounded affected-path resolver and is intentionally scoped to declared repair nets only.

## Changes

- Added `SandboxRepairScopeAudit`.
  - Captures source pin, sink set, and PIP set for only `repairScope.affectedNetNames()`.
  - Compares after-apply/before-repair against after-repair.
  - Logs unresolved pins from route repair evidence.
  - Emits bounded `repair_scope_branch` seeds for changed scoped branches.
  - Does not call `design.getNets()` or scan unrelated nets.
- Updated `SandboxWorker`.
  - Captures repair-scope fingerprints after apply and before repair.
  - Runs the audit after repair.
  - Adds `repair_scope_audit` under each measurement's `route_repair_evidence`.
  - Carries audit-produced branch seeds forward in the candidate plan for future timing resolver work.
- Updated `replay_generic_sandbox.py`.
  - Staged replay now mirrors the worker audit path.
  - `--skip-timing` replay can inspect repair audit evidence without running RapidWright timing.
- Removed broad static `repair_scope_branch` seed emission from tactic plan factories.
  - Static plan seeds now represent exact edit semantics.
  - Repair-scope branch seeds now come from actual scoped route changes.
- Updated `interface_inventory.md` to document the sandbox repair-scope audit contract.

## Replay Verification

Pre-change compatibility replay:

```powershell
python tools/phase6/tmp/replay_generic_sandbox.py --artifact-dir tools/phase6/outputs/20260520T203934865614Z/vtr_mcml_2025.1/replicate.clustered.medium --summary-only --output tools/phase6/tmp/sandbox_replay_stage4_vtr_prechange_summary.json
```

Result:

- old VTR artifact parsed successfully.

VTR staged repair-audit replay:

```powershell
python tools/phase6/tmp/replay_generic_sandbox.py --artifact-dir tools/phase6/outputs/20260520T203934865614Z/vtr_mcml_2025.1/replicate.clustered.medium --dcp tools/phase6/outputs/20260520T203934865614Z/vtr_mcml_2025.1/replicate.clustered.medium/official_output.dcp --skip-timing --compile always --output tools/phase6/tmp/sandbox_replay_stage4_vtr_repair_audit.json
```

Result:

- `status = ok`
- no-op audit: `status = not_run`
- edit audit:
  - `status = ok`
  - `scanned_net_count = 4`
  - `changed_net_count = 4`
  - `changed_branch_seed_count = 109`
  - `unrouted_pin_count_before = 5591`
  - `unrouted_pin_count_after = 0`

Lower-only seed verification after moving repair seeds to the audit:

```powershell
python tools/phase6/tmp/replay_generic_sandbox.py --artifact-dir tools/phase6/outputs/20260520T203934865614Z/vtr_mcml_2025.1/replicate.clustered.medium --dcp tools/phase6/outputs/20260520T203934865614Z/vtr_mcml_2025.1/replicate.clustered.medium/official_output.dcp --lower-only --compile never --output tools/phase6/tmp/sandbox_replay_stage4_vtr_seed_lower.json
python tools/phase6/tmp/replay_generic_sandbox.py --artifact-dir tools/phase6/outputs/20260520T122451702734Z/official_output/replicate.clustered.medium --dcp tools/phase6/outputs/20260520T122451702734Z/official_output/replicate.clustered.medium/official_output.dcp --lower-only --compile never --output tools/phase6/tmp/sandbox_replay_stage4_ed_seed_lower.json
```

Results:

- VTR static semantic seed count: `35`
  - `ff_boundary_input_to_clone = 2`
  - `ff_clone_q_moved_sink = 10`
  - `ff_original_q_moved_sink_noop_counterpart = 10`
  - `ff_original_q_retained_sink = 13`
- ED static semantic seed count: `111`
  - `ed_source_retained_sink = 58`
  - `ed_destination_existing_sink = 1`
  - `ed_destination_moved_sink = 26`
  - `ed_source_moved_sink_noop_counterpart = 26`

## Tests

Focused repair-audit slice:

```powershell
python -m pytest tests/unit/test_clustered_replication.py::ClusteredReplicationPlanningTests::test_sandbox_repair_scope_audit_compares_only_scoped_nets tests/unit/test_worker_feature_source.py::WorkerFeatureSourceTests::test_generic_sandbox_package_is_tactic_agnostic_and_wired_as_final_chooser -q
```

Result:

- `2 passed`

Requested suite:

```powershell
python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_worker_feature_source.py -q
```

Result:

- `156 passed, 84 subtests passed`

Replay syntax:

```powershell
python -m py_compile tools/phase6/tmp/replay_generic_sandbox.py
```

Result:

- passed.

Direct Java compile:

```powershell
python -c "from pathlib import Path; import shutil, subprocess; from fpl26_agent.config import discover_rapidwright_jar; root=Path('java/rw_worker/src/main/java'); tmp=Path('tools/phase6/tmp/direct_javac_stage4_final'); shutil.rmtree(tmp, ignore_errors=True); (tmp/'classes').mkdir(parents=True); jar_copy=tmp/'rapidwright-standalone.jar'; shutil.copyfile(discover_rapidwright_jar(), jar_copy); source_list=tmp/'sources.txt'; sources=[str(p.resolve()) for p in sorted(root.rglob('*.java'))]; source_list.write_text('-cp\n'+str(jar_copy.resolve())+'\n-d\n'+str((tmp/'classes').resolve())+'\n'+'\n'.join(sources)+'\n', encoding='utf-8'); completed=subprocess.run(['javac', '@'+str(source_list)], text=True, capture_output=True); print('javac_returncode', completed.returncode); print(completed.stdout, end=''); print(completed.stderr, end=''); raise SystemExit(completed.returncode)"
```

Result:

- `javac_returncode 0`

## Caveats

- Audit-generated seeds are not consumed by `SandboxTimingMeasurement` yet.
- PIP-only route changes are conservatively represented as bounded changed branches on the changed scoped net because exact per-sink PIP attribution is not cheap here.
- The audit is not a global collateral detector.
- No full physical snapshot, design cache, two-stage runner, or benchmark was added.

## Next Step

Add the bounded affected-path resolver. It should consume semantic seeds plus audit-produced repair seeds, resolve only full setup-style paths, report coverage by seed kind, and keep unresolved seeds as evidence rather than timing truth.
