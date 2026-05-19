# P6 Worker Timing Context Sandbox Handoff

## Scope

Replaced the clustered-owned flattened sandbox critical-path input with a shared Java worker timing context.

The clean ownership boundary is now:

- Python/Vivado already collect contest critical paths.
- `RWWorkerClient._request(...)` attaches those paths once as top-level `timing_context`.
- `RwWorkerServer` parses `timing_context` into `WorkerTimingContext` before dispatch.
- Feature extraction, detour movement, clustered replication, and the generic sandbox consume that shared context.
- The sandbox timing corridor uses `List<WorkerCriticalPath>` plus generic edit anchors. It does not know FF/LUT/short-cone/ED tactics.

## Clean Placement And Interfaces

- `java/rw_worker/src/main/java/com/fpl26/rw/context/`
  - `WorkerTimingContext`
  - `WorkerCriticalPath`
  - `WorkerCriticalPathSegment`
  - `WorkerTimingContextParser`

  This package owns worker-level timing evidence because the critical paths belong to the request context, not to clustered replication or any one edit type.

- `RwWorkerServer`
  - Parses optional top-level `timing_context`.
  - Dispatches `WorkerTimingContext` to feature, clustered, and detour services.

- `src/fpl26_agent/sessions/rw_worker_client.py`
  - Sends `timing_context={critical_path_source, critical_paths}` at the worker protocol layer.
  - No longer nests `contest_critical_paths` inside feature, clustered, or detour params.

- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/`
  - `SandboxTimingCorridor` now stores `List<WorkerCriticalPath>` path skeletons.
  - `SandboxCorridorBuilder` resolves corridor nets from path skeleton segments and generic edit anchors.
  - The only sandbox timing mechanism remains bounded critical-corridor RapidWright TimingGraph measurement.

## Removed Stale Paths

- Removed the empty-context `SandboxPlanLowering.fromPlanJson(planJson, candidateId)` overload.
- Removed the three-argument `SandboxRequest(originalDcp, editPlans, workerCount)` constructor.
- Removed the empty-context `SandboxSelectionContext.enabled(originalDcp, workerCount)` factory.
- Removed clustered helper ownership of flattened sandbox critical-path net names.
- Updated `tools/phase6/tmp/replay_generic_sandbox.py` so timing replay requires explicit `--timing-context-json`.

This leaves no debug or production path that silently runs sandbox timing with an empty critical-path context.

## Verification

Focused source/client/clustered tests:

```powershell
python -m pytest tests/unit/test_rw_worker_client.py tests/unit/test_worker_feature_source.py::WorkerFeatureSourceTests::test_detour_move_plan_endpoint_is_read_only_minimal_planner tests/unit/test_worker_feature_source.py::WorkerFeatureSourceTests::test_generic_sandbox_package_is_tactic_agnostic_and_wired_as_final_chooser tests/unit/test_clustered_replication.py -q
```

Result:

```text
71 passed, 31 subtests passed
```

Broader unit/golden slice:

```powershell
python -m pytest tests/unit/test_action_presets.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py tests/golden/test_replication_certificate_schema.py -q
```

Result:

```text
135 passed, 65 subtests passed
```

Python compile:

```powershell
python -m py_compile tools/phase6/tmp/replay_generic_sandbox.py src/fpl26_agent/sessions/rw_worker_client.py
```

Result: passed.

Replay helper compile smoke after the API cleanup:

```powershell
python tools/phase6/tmp/replay_generic_sandbox.py --dcp C:\fpl26\THESIS\fpl26-benchmarks\Input\fpl26_contest_benchmarks\vtr_mcml_2025.1.dcp --plan-json tools/phase6/outputs/20260519T115831312596Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json --timing-context-json tools/phase6/outputs/20260519T115831312596Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/critical_paths_0001.json --worker-count 1 --lower-only --compile always --output tools/phase6/tmp/sandbox_replay_worker_context_compile_smoke.json
```

Result: `status=ok`, `timing_context_critical_path_count=20`.

Direct Java compile:

```powershell
$jar = python -c "from fpl26_agent.config import discover_rapidwright_jar; print(discover_rapidwright_jar())"; $build = "java/rw_worker/build/classes/java/main"; New-Item -ItemType Directory -Force -Path $build | Out-Null; $sources = Get-ChildItem -Path java/rw_worker/src/main/java -Recurse -Filter *.java | ForEach-Object { $_.FullName }; javac -cp $jar -d $build $sources
```

Result: exit code `0`. The known local JDK/RapidWright jar close `AccessDeniedException` still prints after compile, matching prior handoffs.

Absence check:

```powershell
rg -n "fromPlanJson\([^,\n]+,[^,\n]+\)|new SandboxRequest\([^,\n]+,[^,\n]+,[^,\n]+\)|SandboxSelectionContext\.enabled\([^,\n]+,[^,\n]+\)|criticalPathNetNames|sandboxCriticalPathNetNames|boundedWorstBranchDelayPs|bounded_affected_net_timing_model_worst_branch|full_timing_graph" java/rw_worker/src/main/java tools/phase6/tmp/replay_generic_sandbox.py
```

Result: no matches.

## Direct Sandbox Replay Evidence

No new full Vivado benchmark was run for this seam; the user asked to avoid benchmark churn. Instead, the generic sandbox replay harness was run directly on the three requested DCP families using existing benchmark plan artifacts and explicit timing context JSON.

### VTR MCML

```powershell
python tools/phase6/tmp/replay_generic_sandbox.py --dcp C:\fpl26\THESIS\fpl26-benchmarks\Input\fpl26_contest_benchmarks\vtr_mcml_2025.1.dcp --plan-json tools/phase6/outputs/20260519T115831312596Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json --timing-context-json tools/phase6/outputs/20260519T115831312596Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/critical_paths_0001.json --worker-count 2 --compile always --output tools/phase6/tmp/sandbox_replay_worker_context_vtr.json
```

Result:

- Output: `tools/phase6/tmp/sandbox_replay_worker_context_vtr.json`
- Java return code: `0`
- Context paths: `20`
- Sandbox status: `ok`
- Decision: `corridor_edit_winner`
- Winner: FF fanout candidate
- Paired no-op delay: `1291.4000244140625 ps`
- Edit delay: `50.0 ps`
- Corridor: `ok`, `64` nets, `1280` critical-path segments

### Logicnets JSCL

```powershell
python tools/phase6/tmp/replay_generic_sandbox.py --dcp C:\fpl26\THESIS\fpl26-benchmarks\Input\fpl26_contest_benchmarks\logicnets_jscl_2025.1.dcp --plan-json tools/phase6/outputs/20260519T115208346869Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json --timing-context-json tools/phase6/outputs/20260519T115208346869Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/critical_paths_0001.json --worker-count 2 --compile never --output tools/phase6/tmp/sandbox_replay_worker_context_logicnets.json
```

Result:

- Output: `tools/phase6/tmp/sandbox_replay_worker_context_logicnets.json`
- Java return code: `0`
- Context paths: `20`
- Sandbox status: `inconclusive`
- Decision: `corridor_timing_inconclusive`
- Reason: `clustered_sandbox_corridor_timing_tie`
- Paired no-op delay: `1252.699951171875 ps`
- Edit delay: `1252.699951171875 ps`
- Corridor: `ok`, `21-22` nets, `120` critical-path segments

### Rosetta 3D Rendering

```powershell
python tools/phase6/tmp/replay_generic_sandbox.py --dcp C:\fpl26\THESIS\fpl26-benchmarks\Input\fpl26_contest_benchmarks\rosetta_3d-rendering_2025.1.dcp --plan-json tools/phase6/outputs/20260519T115525319690Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json --timing-context-json tools/phase6/outputs/20260519T115525319690Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/critical_paths_0001.json --worker-count 2 --compile never --output tools/phase6/tmp/sandbox_replay_worker_context_rosetta3d.json
```

Result:

- Output: `tools/phase6/tmp/sandbox_replay_worker_context_rosetta3d.json`
- Java return code: `0`
- Context paths: `20`
- Sandbox status: `inconclusive`
- Decision: `corridor_timing_inconclusive`
- Reason: `clustered_sandbox_corridor_timing_unavailable`
- Corridor status: `corridor_timing_graph_no_max_path`
- Corridor: `12` nets, `220` critical-path segments
- No full-design RapidWright timing hang.

## Remaining Risk

- The corridor still asks RapidWright for a max path over bounded timing nets. This is intentionally not Vivado signoff.
- Rosetta ED remains inconclusive because RapidWright does not return a max path for the bounded corridor. That is now explicit evidence, not a timeout and not an affected-branch fallback.
- VTR's `50.0 ps` edit corridor proxy is still a RapidWright corridor number, not an Fmax claim. Vivado remains the promotion truth.
