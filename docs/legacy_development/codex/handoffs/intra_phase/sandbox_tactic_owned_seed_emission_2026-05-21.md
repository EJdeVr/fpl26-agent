# Sandbox Tactic-Owned Seed Emission - 2026-05-21

## Scope

Implemented semantic affected-branch seed emission from exact sandbox edit plans.

This checkpoint does not change sandbox timing measurement, candidate selection, comparator behavior, sibling expansion, or benchmark policy. Seeds are evidence and future timing candidates only; raw branch delays are not scored.

## Changes

- Extended `SandboxAffectedBranchKind` with the missing no-op/retained counterpart kinds needed by generic LUT and short-cone plans:
  - `lut_original_o_moved_sink_noop_counterpart`
  - `shortcone_old_output_retained_sink`
  - `shortcone_old_output_moved_sink_noop_counterpart`
- Updated `ClusteredSandboxEditPlanFactory` so lowered/generic clustered plans emit tactic-owned seeds:
  - ED source-retained branches,
  - ED destination-existing burden branch,
  - ED destination-moved branches,
  - ED source-moved no-op counterparts,
  - clone output moved-sink branches for FF/LUT/short-cone style generic plans,
  - original output retained branches,
  - original output moved-sink no-op counterparts,
  - clone boundary input branches,
  - repair-scope net branch seeds.
- Updated controlled FF sandbox plan construction in `FfDriverFanoutReplication` so FF candidates emit:
  - `ff_clone_q_moved_sink`
  - `ff_original_q_retained_sink`
  - `ff_original_q_moved_sink_noop_counterpart`
  - `ff_boundary_input_to_clone`
  - `repair_scope_branch`
- Updated replay lower-only evidence with `affected_branch_seed_kind_counts` so truncated samples do not hide later seed kinds.
- Updated source-contract tests to assert the new seed kinds and factory emission hooks are wired.

## Replay Verification

VTR lower-only replay:

```powershell
python tools/phase6/tmp/replay_generic_sandbox.py --artifact-dir tools/phase6/outputs/20260520T203934865614Z/vtr_mcml_2025.1/replicate.clustered.medium --dcp tools/phase6/outputs/20260520T203934865614Z/vtr_mcml_2025.1/replicate.clustered.medium/official_output.dcp --lower-only --compile always --output tools/phase6/tmp/sandbox_replay_stage3_vtr_seed_lower.json
```

Result:

- `status = ok`
- `affected_branch_seed_count = 39`
- kind counts:
  - `ff_boundary_input_to_clone = 2`
  - `ff_clone_q_moved_sink = 10`
  - `ff_original_q_moved_sink_noop_counterpart = 10`
  - `ff_original_q_retained_sink = 13`
  - `repair_scope_branch = 4`

ED lower-only replay:

```powershell
python tools/phase6/tmp/replay_generic_sandbox.py --artifact-dir tools/phase6/outputs/20260520T122451702734Z/official_output/replicate.clustered.medium --dcp tools/phase6/outputs/20260520T122451702734Z/official_output/replicate.clustered.medium/official_output.dcp --lower-only --compile always --output tools/phase6/tmp/sandbox_replay_stage3_ed_seed_lower.json
```

Result:

- `status = ok`
- `affected_branch_seed_count = 113`
- kind counts:
  - `ed_source_retained_sink = 58`
  - `ed_destination_existing_sink = 1`
  - `ed_destination_moved_sink = 26`
  - `ed_source_moved_sink_noop_counterpart = 26`
  - `repair_scope_branch = 2`

VTR summary replay:

```powershell
python tools/phase6/tmp/replay_generic_sandbox.py --artifact-dir tools/phase6/outputs/20260520T203934865614Z/vtr_mcml_2025.1/replicate.clustered.medium --summary-only --output tools/phase6/tmp/sandbox_replay_stage3_vtr_postchange_summary.json
```

Result:

- old artifact parsing still works,
- old sandbox evidence remains unchanged,
- baseline critical-path context remains non-diverse for that old artifact.

## Tests

```powershell
python -m py_compile tools/phase6/tmp/replay_generic_sandbox.py
python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py tests/unit/test_worker_feature_source.py -q
```

Results:

- `py_compile` passed.
- `197 passed, 104 subtests passed`.

Direct Java compile:

```powershell
python -c "from pathlib import Path; import shutil, subprocess; from fpl26_agent.config import discover_rapidwright_jar; root=Path('java/rw_worker/src/main/java'); tmp=Path('tools/phase6/tmp/direct_javac_stage3_final'); shutil.rmtree(tmp, ignore_errors=True); (tmp/'classes').mkdir(parents=True); jar_copy=tmp/'rapidwright-standalone.jar'; shutil.copyfile(discover_rapidwright_jar(), jar_copy); source_list=tmp/'sources.txt'; sources=[str(p.resolve()) for p in sorted(root.rglob('*.java'))]; source_list.write_text('-cp\n'+str(jar_copy.resolve())+'\n-d\n'+str((tmp/'classes').resolve())+'\n'+'\n'.join(sources)+'\n', encoding='utf-8'); completed=subprocess.run(['javac', '@'+str(source_list)], text=True, capture_output=True); print('javac_returncode', completed.returncode); print(completed.stdout, end=''); print(completed.stderr, end=''); raise SystemExit(completed.returncode)"
```

Result:

- `javac_returncode 0`.

## Caveats

- `SandboxTimingMeasurement` still uses the current skeleton/timing-intent path. These seeds are not consumed for scoring yet.
- The ED destination-existing seed is currently net-level when the lowered plan does not expose exact pre-existing destination sink pins. The future resolver should expand that boundedly from the destination net.
- Controlled FF clone seed names use the current controlled clone naming convention. If the applier later has to uniquify a conflicting clone name, the resolver should use an identity map rather than trusting the convention blindly.
- No sibling expansion was added.
- No benchmark was run.

## Next Step

Add the bounded affected-path resolver and coverage reporting. It should consume these tactic-owned seeds, resolve only full setup-style paths, cap work by the single probe budget, and keep unresolved seeds as coverage evidence rather than timing truth.
