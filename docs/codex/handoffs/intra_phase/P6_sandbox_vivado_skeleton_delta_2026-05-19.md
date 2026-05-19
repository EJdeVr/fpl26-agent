# P6 Sandbox Vivado Skeleton Delta Handoff

## Scope

Replaced the generic sandbox timing decision metric with paired Vivado critical-path skeleton timing.

The sandbox now uses one timing mode:

- `vivado_path_skeleton_delta`

For each candidate, `SandboxRunner` creates a paired no-op measurement with the same generic timing anchors, then measures:

- no-op Vivado skeleton worst delay
- edited Vivado skeleton worst delay after sandbox apply and route repair
- edit delta in ps

The sandbox chooses an edit only when the paired edit delay improves by more than the epsilon deadband. A tie, invalid skeleton measurement, cap miss, route failure, or unresolved edit path makes the optional sandbox inconclusive and the structural leader proceeds. There is no full-design timing fallback, affected-branch proxy fallback, or corridor max-path selector.

## Clean Placement

- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxTimingMeasurement.java`
  - Owns bounded Vivado path skeleton selection and measurement.
  - Builds a bounded RapidWright TimingGraph from selected skeleton nets plus generic edit anchors.
  - Uses `TimingGraph.getTimingEdgeOfPath(orderedPinNames)` and sums edge delays.
  - Suppresses RapidWright debug stdout/stderr around that API so worker JSON stays clean.

- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxComparator.java`
  - Owns the one comparator: paired no-op/edit skeleton delta.
  - Uses a 2 ps deadband.
  - Emits `vivado_skeleton_edit_winner`, `vivado_skeleton_noop_winner`, or `vivado_skeleton_timing_inconclusive`.

- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxMeasurement.java`
  - Carries only decision evidence, measurement validity evidence, route/apply status, and cap failure details.

- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/SandboxRunner.java`
  - Creates the paired no-op/edit jobs using the same timing anchors.

- Deleted `SandboxCorridorBuilder.java`.

## Removed/Stale Behavior

Removed from sandbox selection:

- bounded corridor `getMaxDelayPath()` timing
- affected-branch timing proxy
- `sandbox_rw_critical_path_delay_ps`
- corridor risk/tie-break fields such as destination fanout/span and route footprint

The remaining structural burden evidence belongs to the structural ranker, not sandbox timing.

## Verification

Focused sandbox source test:

```powershell
python -m pytest tests/unit/test_worker_feature_source.py -q -k generic_sandbox
```

Result:

```text
2 passed, 121 deselected
```

Clustered recipe unit slice:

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
$jar = python -c "from fpl26_agent.config import discover_rapidwright_jar; print(discover_rapidwright_jar())"; $classes = "tools/phase6/tmp/_javac_skeleton_check"; New-Item -ItemType Directory -Force -Path $classes | Out-Null; $sources = Get-ChildItem -Path java/rw_worker/src/main/java -Recurse -Filter *.java | ForEach-Object { $_.FullName }; javac -cp $jar -d $classes $sources
```

Result: exit code `0`. The known local JDK/RapidWright jar close `AccessDeniedException` printed after compilation, matching prior handoffs.

Absence/source check:

```powershell
rg -n "SandboxCorridorBuilder|sandbox_rw_critical_path_delay_ps|sandboxCorridor|sandbox_corridor|bounded_affected|affected_branch|full_timing_graph|getMaxDelayPath\(" java/rw_worker/src/main/java tests/unit/test_worker_feature_source.py tools/phase6/tmp/replay_generic_sandbox.py
```

Result: only negative assertions in `tests/unit/test_worker_feature_source.py`.

## Direct Sandbox Replay Evidence

No full Vivado benchmark was run for this seam. The user asked to use benchmarks conservatively, and this change is specifically verified by the generic sandbox replay harness.

### Logicnets JSCL

```powershell
python tools/phase6/tmp/replay_generic_sandbox.py --dcp C:/fpl26/THESIS/fpl26-benchmarks/Input/fpl26_contest_benchmarks/logicnets_jscl_2025.1.dcp --plan-json tools/phase6/outputs/20260519T115208346869Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json --timing-context-json tools/phase6/outputs/20260519T115208346869Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/critical_paths_0001.json --worker-count 2 --compile always --output tools/phase6/tmp/sandbox_replay_skeleton_logicnets.json
```

Result:

- Output: `tools/phase6/tmp/sandbox_replay_skeleton_logicnets.json`
- Status: `ok`
- Decision: `vivado_skeleton_edit_winner`
- Winner: LUT replication candidate
- No-op delay: `2171.699951171875 ps`
- Edit delay: `2062.2999725341797 ps`
- Delta: `-109.3999786376953 ps`
- Resolved paths: `6`
- Unresolved paths: `0`
- Edited path touched: `true`

### VTR MCML

```powershell
python tools/phase6/tmp/replay_generic_sandbox.py --dcp C:/fpl26/THESIS/fpl26-benchmarks/Input/fpl26_contest_benchmarks/vtr_mcml_2025.1.dcp --plan-json tools/phase6/outputs/20260519T115831312596Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json --timing-context-json tools/phase6/outputs/20260519T115831312596Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/critical_paths_0001.json --worker-count 2 --compile never --output tools/phase6/tmp/sandbox_replay_skeleton_vtr.json
```

Result:

- Output: `tools/phase6/tmp/sandbox_replay_skeleton_vtr.json`
- Status: `ok`
- Decision: `vivado_skeleton_edit_winner`
- Winner: FF replication candidate
- No-op delay: `9534.300003051758 ps`
- Edit delay: `9241.999969482422 ps`
- Delta: `-292.300033569336 ps`
- Resolved paths: `1`
- Unresolved paths: `0`
- Edited path touched: `true`

### Rosetta 3D Rendering

```powershell
python tools/phase6/tmp/replay_generic_sandbox.py --dcp C:/fpl26/THESIS/fpl26-benchmarks/Input/fpl26_contest_benchmarks/rosetta_3d-rendering_2025.1.dcp --plan-json tools/phase6/outputs/20260519T115525319690Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json --timing-context-json tools/phase6/outputs/20260519T115525319690Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/critical_paths_0001.json --worker-count 2 --compile never --output tools/phase6/tmp/sandbox_replay_skeleton_rosetta3d.json
```

Result:

- Output: `tools/phase6/tmp/sandbox_replay_skeleton_rosetta3d.json`
- Status: `ok`
- Decision: `vivado_skeleton_edit_winner`
- Winner: equivalent-driver rewire candidate
- No-op delay: `2629.199920654297 ps`
- Edit delay: `2048.999969482422 ps`
- Delta: `-580.199951171875 ps`
- Resolved paths: `2`
- Unresolved paths: `0`
- Edited path touched: `true`
- No full-design RapidWright timing hang.

## Remaining Risk

- Skeleton timing is still RapidWright timing on a bounded subset, not Vivado signoff.
- It intentionally does not discover a new unrelated worst path. Vivado promotion remains the final truth.
- `TimingGraph.getTimingEdgeOfPath(...)` prints debug text, so `SandboxTimingMeasurement` suppresses stdout/stderr around that call. That tiny section is synchronized to avoid cross-thread stream corruption.
