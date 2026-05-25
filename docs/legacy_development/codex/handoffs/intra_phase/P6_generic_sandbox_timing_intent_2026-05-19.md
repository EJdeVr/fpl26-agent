# P6 Generic Sandbox Timing Intent Handoff

## Scope

Generalized the generic sandbox timing contract beyond clustered replication.

The old `SandboxTimingCorridor` DTO has been removed. The sandbox now consumes `SandboxTimingIntent`, which describes edit semantics without naming tactics:

- affected nets
- rerouted nets
- moved cells
- moved pins
- moved sink pins
- created/destination nets
- burdened existing nets
- boundary nets
- explicit `PathPinRemap`
- explicit `NetRemap`

This keeps the single timing model:

- `vivado_path_skeleton_delta`

There is still no full-design RapidWright timing fallback, no corridor max-path fallback, and no affected-branch proxy.

## Clean Placement

- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxTimingIntent.java`
  - Owns the generic timing intent contract.

- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/PathPinRemap.java`
  - Describes logical path pin replacement, for example source cell output to clone output.

- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/NetRemap.java`
  - Describes net replacement/burden semantics for future rewires.

- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxPlanProvider.java`
  - Defines the generic provider seam for future non-clustered sandboxable edits.

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/SandboxPlanLowering.java`
  - Clustered replication now lowers into the generic timing intent fields.

- `tools/phase6/tmp/replay_generic_sandbox.py`
  - Adds synthetic generic sandbox plans for reroute and site-move testing without Vivado startup.

## Behavior Changes

- `SandboxTimingMeasurement` selects Vivado skeletons by generic intent anchors/remaps.
- Site-move-like plans can mark moved cells/pins and affected nets.
- Reroute-only plans can mark rerouted/affected nets.
- Clustered replication plans now emit explicit pin remaps for cloned pins and net remaps for replica/destination nets.
- `SandboxEditApplier` now supports moving an already placed cell by unplacing before placement; same-site/same-BEL placement is treated as idempotent.

## Verification

Source test:

```powershell
python -m pytest tests/unit/test_worker_feature_source.py -q -k generic_sandbox
```

Result:

```text
2 passed, 121 deselected
```

Clustered unit slice:

```powershell
python -m pytest tests/unit/test_clustered_replication.py -q
```

Result:

```text
27 passed, 11 subtests passed
```

Replay helper compile:

```powershell
python -m py_compile tools/phase6/tmp/replay_generic_sandbox.py
```

Result: passed.

Direct Java compile:

```powershell
$jar = python -c "from fpl26_agent.config import discover_rapidwright_jar; print(discover_rapidwright_jar())"; $classes = "tools/phase6/tmp/_javac_intent_check"; New-Item -ItemType Directory -Force -Path $classes | Out-Null; $sources = Get-ChildItem -Path java/rw_worker/src/main/java -Recurse -Filter *.java | ForEach-Object { $_.FullName }; javac -cp $jar -d $classes $sources
```

Result: exit code `0`. The known local JDK/RapidWright jar close `AccessDeniedException` printed after compilation, matching prior handoffs.

## Clustered Replay Evidence

### Logicnets JSCL

```powershell
python tools/phase6/tmp/replay_generic_sandbox.py --dcp C:/fpl26/THESIS/fpl26-benchmarks/Input/fpl26_contest_benchmarks/logicnets_jscl_2025.1.dcp --plan-json tools/phase6/outputs/20260519T115208346869Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json --timing-context-json tools/phase6/outputs/20260519T115208346869Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/critical_paths_0001.json --worker-count 2 --compile always --output tools/phase6/tmp/sandbox_replay_intent_logicnets.json
```

Result:

- Status: `ok`
- Decision: `vivado_skeleton_edit_winner`
- No-op delay: `2171.699951171875 ps`
- Edit delay: `2062.2999725341797 ps`
- Delta: `-109.3999786376953 ps`
- Resolved paths: `6`
- Unresolved paths: `0`
- Edited path touched: `true`

### VTR MCML

```powershell
python tools/phase6/tmp/replay_generic_sandbox.py --dcp C:/fpl26/THESIS/fpl26-benchmarks/Input/fpl26_contest_benchmarks/vtr_mcml_2025.1.dcp --plan-json tools/phase6/outputs/20260519T115831312596Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json --timing-context-json tools/phase6/outputs/20260519T115831312596Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/critical_paths_0001.json --worker-count 2 --compile never --output tools/phase6/tmp/sandbox_replay_intent_vtr.json
```

Result:

- Status: `ok`
- Decision: `vivado_skeleton_edit_winner`
- No-op delay: `9534.300003051758 ps`
- Edit delay: `9241.999969482422 ps`
- Delta: `-292.300033569336 ps`
- Resolved paths: `1`
- Unresolved paths: `0`
- Edited path touched: `true`

### Rosetta 3D Rendering

```powershell
python tools/phase6/tmp/replay_generic_sandbox.py --dcp C:/fpl26/THESIS/fpl26-benchmarks/Input/fpl26_contest_benchmarks/rosetta_3d-rendering_2025.1.dcp --plan-json tools/phase6/outputs/20260519T115525319690Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json --timing-context-json tools/phase6/outputs/20260519T115525319690Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/critical_paths_0001.json --worker-count 2 --compile never --output tools/phase6/tmp/sandbox_replay_intent_rosetta3d.json
```

Result:

- Status: `ok`
- Decision: `vivado_skeleton_edit_winner`
- No-op delay: `2629.199920654297 ps`
- Edit delay: `2048.999969482422 ps`
- Delta: `-580.199951171875 ps`
- Resolved paths: `2`
- Unresolved paths: `0`
- Edited path touched: `true`

## Synthetic Generic Edit Evidence

All synthetic evidence used `vtr_mcml_2025.1` and existing Vivado timing context from the clustered run.

### Reroute-Only

```powershell
python tools/phase6/tmp/replay_generic_sandbox.py --dcp C:/fpl26/THESIS/fpl26-benchmarks/Input/fpl26_contest_benchmarks/vtr_mcml_2025.1.dcp --synthetic-plan reroute_first_critical_net --timing-context-json tools/phase6/outputs/20260519T115831312596Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/critical_paths_0001.json --worker-count 2 --compile never --output tools/phase6/tmp/sandbox_replay_synthetic_reroute_vtr.json
```

Result:

- Status: `ok`
- Decision: `vivado_skeleton_edit_winner`
- Route repair: `partial_repair_run`
- Unrouted pins after repair: `0`
- No-op delay: `9534.300003051758 ps`
- Edit delay: `9492.299987792969 ps`
- Delta: `-42.000015258789 ps`
- Resolved paths: `1`
- Edited path touched: `true`

### Same-Site Placement Intent

```powershell
python tools/phase6/tmp/replay_generic_sandbox.py --dcp C:/fpl26/THESIS/fpl26-benchmarks/Input/fpl26_contest_benchmarks/vtr_mcml_2025.1.dcp --synthetic-plan same_site_move_first_critical_cell --timing-context-json tools/phase6/outputs/20260519T115831312596Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/critical_paths_0001.json --worker-count 2 --compile never --output tools/phase6/tmp/sandbox_replay_synthetic_same_site_move_vtr.json
```

Result:

- Status: `ok`
- Decision: `vivado_skeleton_timing_inconclusive`
- Reason: `clustered_sandbox_vivado_skeleton_timing_tie`
- Route repair: `not_run`
- No-op delay: `9534.300003051758 ps`
- Edit delay: `9534.300003051758 ps`
- Delta: `0 ps`
- Resolved paths: `1`
- Edited path touched: `true`

### Real Cell Move To Empty Compatible Site

```powershell
python tools/phase6/tmp/replay_generic_sandbox.py --dcp C:/fpl26/THESIS/fpl26-benchmarks/Input/fpl26_contest_benchmarks/vtr_mcml_2025.1.dcp --synthetic-plan move_first_critical_cell_to_empty_site --timing-context-json tools/phase6/outputs/20260519T115831312596Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/critical_paths_0001.json --worker-count 2 --compile never --output tools/phase6/tmp/sandbox_replay_synthetic_real_move_vtr.json
```

Result:

- Status: `ok`
- Decision: `vivado_skeleton_edit_winner`
- Cell placement count: `1`
- Net unroute count: `1`
- Route repair: `partial_repair_run`
- Unrouted pins after repair: `0`
- No-op delay: `9534.300003051758 ps`
- Edit delay: `9492.299987792969 ps`
- Delta: `-42.000015258789 ps`
- Resolved paths: `1`
- Edited path touched: `true`

## Remaining Risk

- The sandbox is still not a global timing oracle and intentionally does not discover unrelated new worst paths.
- Synthetic moves prove the generic operation/intent/timing path works, not that arbitrary moves are safe or performance-positive.
- Future non-clustered production actions should implement `SandboxPlanProvider` and fill `SandboxTimingIntent`; they should not add timing-mode branches inside the sandbox.
