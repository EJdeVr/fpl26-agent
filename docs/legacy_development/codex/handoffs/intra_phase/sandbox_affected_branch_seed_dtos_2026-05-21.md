# Sandbox Affected Branch Seed DTOs - 2026-05-21

## Scope

Added the inert data structure needed for the next bounded affected-path sandbox timing model.

This checkpoint does not change sandbox timing, candidate selection, comparator behavior, or benchmark policy. Existing `SandboxTimingIntent` skeleton behavior remains in place.

## Changes

- Added `SandboxAffectedBranchKind` with compact lower-snake JSON values for the planned seed families:
  - Vivado critical paths,
  - FF clone/original/boundary branches,
  - LUT clone/original/boundary branches,
  - short-cone output/boundary branches,
  - ED source/destination branches,
  - repair-scope branches.
- Added `SandboxAffectedBranchSeed` with normalized fields for:
  - seed key,
  - kind,
  - source role/pin,
  - sink pin,
  - net,
  - no-op counterpart pin/net,
  - contributor candidate,
  - tactic family,
  - priority class.
- Added deterministic `stableKey()`, `stableDigest()`, and `toMap()` evidence serialization.
- Extended `SandboxEditPlan` to carry `List<SandboxAffectedBranchSeed> affectedBranchSeeds`.
- Updated current plan factories to pass an empty seed list for now:
  - `ClusteredSandboxEditPlanFactory`
  - controlled FF sandbox plan construction.
- Updated `tools/phase6/tmp/replay_generic_sandbox.py` to show `affected_branch_seed_count` and `affected_branch_seed_sample` in lowered edit-plan diagnostics.

## Replay Verification

VTR post-change summary replay:

```powershell
python tools/phase6/tmp/replay_generic_sandbox.py --artifact-dir tools/phase6/outputs/20260520T203934865614Z/vtr_mcml_2025.1/replicate.clustered.medium --summary-only --check-seed-pin "u_calc/dropSpin/scattererReflector/squareRoot1_6/one__7_q_reg[6]/Q" --check-path-pin "u_calc/dropSpin/scattererReflector/squareRoot1_6/one__7_q[6]" --check-endpoint-pin "u_calc/dropSpin/scattererReflector/scatterer_0/pipeReg36/o_uxQuotient_reg[17]/D" --output tools/phase6/tmp/sandbox_replay_stage2_vtr_post_dto.json
```

Result:

- replay parsed the old artifact successfully,
- VTR baseline limitation is unchanged: bit-6 sibling seed/path evidence is still absent from old timing context,
- old artifacts have no seed evidence, as expected.

LogicNets post-change summary replay:

```powershell
python tools/phase6/tmp/replay_generic_sandbox.py --artifact-dir tools/phase6/outputs/20260520T153739103223Z/official_output/replicate.clustered.medium --summary-only --output tools/phase6/tmp/sandbox_replay_stage2_logicnets_post_dto.json
```

Result:

- replay parsed successfully,
- no production timing behavior changed.

Lowering/compile replay:

```powershell
python tools/phase6/tmp/replay_generic_sandbox.py --artifact-dir tools/phase6/outputs/20260520T203934865614Z/vtr_mcml_2025.1/replicate.clustered.medium --dcp tools/phase6/outputs/20260520T203934865614Z/vtr_mcml_2025.1/replicate.clustered.medium/official_output.dcp --lower-only --compile always --output tools/phase6/tmp/sandbox_replay_stage2_vtr_lower_compile.json
```

Result:

- `status = ok`,
- lowered VTR plan reports `affected_branch_seed_count = 0`,
- Java compile result returned `0`.

## Tests

```powershell
python -m py_compile tools/phase6/tmp/replay_generic_sandbox.py
python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py tests/unit/test_worker_feature_source.py -q
```

Results:

- `py_compile` passed.
- `197 passed, 101 subtests passed`.

Direct Java compile:

```powershell
python -c "from pathlib import Path; import shutil, subprocess; from fpl26_agent.config import discover_rapidwright_jar; root=Path('java/rw_worker/src/main/java'); tmp=Path('tools/phase6/tmp/direct_javac_stage2_localjar'); shutil.rmtree(tmp, ignore_errors=True); (tmp/'classes').mkdir(parents=True); jar_copy=tmp/'rapidwright-standalone.jar'; shutil.copyfile(discover_rapidwright_jar(), jar_copy); source_list=tmp/'sources.txt'; sources=[str(p.resolve()) for p in sorted(root.rglob('*.java'))]; source_list.write_text('-cp\n'+str(jar_copy.resolve())+'\n-d\n'+str((tmp/'classes').resolve())+'\n'+'\n'.join(sources)+'\n', encoding='utf-8'); completed=subprocess.run(['javac', '@'+str(source_list)], text=True, capture_output=True); print('javac_returncode', completed.returncode); print(completed.stdout, end=''); print(completed.stderr, end=''); raise SystemExit(completed.returncode)"
```

Result:

- `javac_returncode 0`.

## Caveats

- Seed generation is intentionally not implemented yet; factories pass empty lists.
- Timing measurement still uses the current skeleton/intent behavior.
- No benchmark was run.
- The next step should emit tactic-owned semantic affected branch seeds from FF/LUT/short-cone/ED sandbox plan construction without changing scoring yet.
