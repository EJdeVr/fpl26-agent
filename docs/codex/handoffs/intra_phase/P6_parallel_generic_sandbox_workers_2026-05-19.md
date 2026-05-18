# P6 Parallel Generic Sandbox Workers Handoff

## Scope

Prompt 9 is implemented. The generic clustered-replication sandbox now supports bounded `clustered_sandbox_worker_count > 1` execution through a fixed Java executor. Each sandbox job loads its own RapidWright `Design` from the original DCP; only immutable `SandboxRequest` / `SandboxEditPlan` inputs and result records are shared between workers. Results are sorted deterministically by candidate order and candidate id after completion.

The unrelated root `.gitignore` edit (`tools/code_health/`) was present before this prompt and was not part of this change.

## Main Changes

- `SandboxRunner` now runs original/no-op plus edit candidates either serially or through `Executors.newFixedThreadPool(workerCount)`, capped by the job count.
- `SandboxWorker` records per-candidate start/end/duration and failure classification while continuing to load a separate `Design.readCheckpoint(...)` per measurement.
- `SandboxMeasurement` and `SandboxResult` now emit:
  - `candidate_order`
  - `started_at_epoch_ms`
  - `ended_at_epoch_ms`
  - `duration_ms`
  - `failure_classification`
  - `worker_count`
  - `execution_mode`
  - `parallel_candidate_count`
- `SandboxComparator` now deterministically prefers original/no-op on exact measurement ties.
- `ReplicationCandidateEnvelope` and `ClusteredReplicationService` propagate the new sandbox execution/failure evidence into selected plans and sandbox rejection evidence.
- Python hard caps now allow sandbox worker count up to `4`; presets still default to `1`.
- `tools/phase6/run_recipe_portfolio_benchmark.py` now accepts `--clustered-sandbox-worker-count`.
- Repo memory updated in `repo_map.md`, `interface_inventory.md`, `dependency_map.md`, and `test_inventory.md`.

## Verification

Focused source/unit checks:

```powershell
python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_phase6_benchmark_tool.py -q
```

Result:

```text
153 passed, 66 subtests passed
```

Required Prompt 9 unit slice plus benchmark-tool contract coverage:

```powershell
python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py tests/unit/test_phase6_benchmark_tool.py -q
```

Result:

```text
195 passed, 86 subtests passed
```

Direct Java compile:

```powershell
$jar = python -c "from fpl26_agent.config import discover_rapidwright_jar; print(discover_rapidwright_jar())"; $build = "java/rw_worker/build/classes/java/main"; New-Item -ItemType Directory -Force -Path $build | Out-Null; $sources = Get-ChildItem -Path java/rw_worker/src/main/java -Recurse -Filter *.java | ForEach-Object { $_.FullName }; javac -cp $jar -d $build $sources
```

Result: exit code `0`. `javac` still prints the known RapidWright jar close diagnostic:

```text
java.nio.file.AccessDeniedException: ...\rapidwright-2025.2.1-standalone-win64.jar
```

Whitespace check:

```powershell
git -c safe.directory=C:/fpl26/THESIS/fpl26-agent diff --check
```

Result: exit code `0`; only line-ending warnings.

## Sandbox Replay Evidence

Repeated direct generic-sandbox replay with worker count 2:

```powershell
python tools/phase6/tmp/replay_generic_sandbox.py --dcp C:\fpl26\THESIS\fpl26-benchmarks\Input\fpl26_contest_benchmarks\vtr_mcml_2025.1.dcp --plan-json tools/phase6/outputs/20260518T214244071226Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json --worker-count 2 --compile never
```

Artifacts:

- `tools/phase6/tmp/sandbox_replay_20260518T230610351243Z.json`
- `tools/phase6/tmp/sandbox_replay_20260518T230633825758Z.json`

Both runs selected the same FF candidate, emitted `worker_count=2`, `execution_mode=bounded_thread_pool`, `parallel_candidate_count=2`, and produced identical key measurements:

- original/no-op delay: `1291.4000244140625 ps`
- FF edited candidate delay: `906.699951171875 ps`
- both complete/routed with `failure_classification=none`

## Benchmark Evidence

Both requested benchmark smokes were run outside the sandbox with generic sandbox enabled and worker count 2.

Logicnets:

```powershell
python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter logicnets_jscl_2025.1 --max-dcps 1 --compile-worker always --clustered-sandbox-enabled --clustered-sandbox-worker-count 2
```

Result:

- Status: `succeeded`
- Candidates: `1`
- Promoted: `0`
- Valid planner rejection: `clustered_sandbox_original_noop_wins`
- Artifact root: `tools/phase6/outputs/20260518T231112338477Z/logicnets_jscl_2025.1/replicate.clustered.medium/`
- Plan/rejection evidence: `logs/rw_clustered_replication_plan_0001.json`
- Sandbox evidence: `sandbox_worker_count=2`, `sandbox_execution_mode=bounded_thread_pool`, `sandbox_parallel_candidate_count=5`, `sandbox_candidate_count=4`, `sandbox_selected_candidate_id=original_noop`, `sandbox_status=ok`

VTR:

```powershell
python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter vtr_mcml_2025.1 --max-dcps 1 --compile-worker always --clustered-sandbox-enabled --clustered-sandbox-worker-count 2
```

Result:

- Status: `succeeded`
- Candidates: `1`
- Promoted: `1`
- Artifact root: `tools/phase6/outputs/20260518T231326149813Z/vtr_mcml_2025.1/replicate.clustered.medium/`
- Plan evidence: `logs/rw_clustered_replication_plan_0001.json`
- Sandbox evidence: `sandbox_worker_count=2`, `sandbox_execution_mode=bounded_thread_pool`, `sandbox_parallel_candidate_count=6`, `sandbox_candidate_count=5`, `sandbox_noop_won=false`, `sandbox_status=ok`, selected delay `906.699951171875 ps`

## Risks

- RapidWright internals do not provide an explicit blanket guarantee for arbitrary shared-object mutation across threads, so this implementation intentionally does not share mutable RapidWright design objects. Each worker loads and owns an independent design instance.
- The replay and benchmarks prove deterministic output for the tested DCP/candidate set. Future widening to larger worker counts should keep the same request-order result sorting and no-shared-design-object invariant.
- `SandboxRunner` collects futures in submission order for deterministic result assembly. That is intentionally simple and safe; if throughput becomes a bottleneck, a completion-service variant can be added while still sorting results before comparison/logging.

## Commit

Commit this handoff with the Prompt 9 implementation changes.
