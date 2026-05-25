# P6 Generic Sandbox Package Scaffold Handoff

## Scope

Prompt 6 added a tactic-agnostic Java sandbox package under `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/`. The new package is compile-tested scaffolding only: it is not wired into clustered-replication production selection yet. It models generic edit operations, loads a separate RapidWright `Design` per candidate, supports k=1 execution, repairs declared affected nets, and measures RapidWright critical-path delay after local repair.

## Created Files

Under `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/`:

- `CellCloneOp.java`
- `CellPlaceOp.java`
- `PinDisconnectOp.java`
- `PinConnectOp.java`
- `SinkMoveOp.java`
- `NetCreateOp.java`
- `NetUnrouteOp.java`
- `RouteRepairScopeSpec.java`
- `SandboxEditPlan.java`
- `SandboxRequest.java`
- `SandboxMeasurement.java`
- `SandboxResult.java`
- `SandboxComparator.java`
- `SandboxRunner.java`
- `SandboxWorker.java`
- `SandboxEditApplier.java`
- `SandboxTimingMeasurement.java`

## Behavior Added

- `SandboxRunner` accepts `SandboxRequest` and supports `workerCount == 1` only.
- `SandboxWorker` loads each candidate from `Design.readCheckpoint(originalDcp)` so no mutable `Design`, `Cell`, `Net`, `SiteInst`, or route objects are shared.
- `SandboxEditApplier` applies generic operation structs:
  - create nets,
  - clone basic primitive cells,
  - place cells,
  - disconnect/connect pins,
  - move sinks,
  - unroute declared nets.
- Route repair uses existing `RouteRepair.repairUnroutedPinsOnSelectedNetsWithRwRoute(...)` for declared affected nets only.
- `SandboxTimingMeasurement` measures post-repair `sandbox_rw_critical_path_delay_ps` through `TimingManager.calculateArrivalRequiredTimes()`, `TimingGraph.getMaxDelayPath()`, and `TimingGraph.getDelay(...)`.
- `SandboxTimingMeasurement` also records critical-path PIP/span proxy and affected destination/new-net fanout/span from routed RapidWright net state.
- `SandboxComparator` compares only sandbox-local measurements. It does not use WNS, pre-edit TimingModel, proof amount, or tactic-specific facts.

## Tactic-Agnostic Boundary

The sandbox package intentionally does not import:

- `com.fpl26.rw.edit.ff`
- `com.fpl26.rw.edit.lut`
- `com.fpl26.rw.edit.shortcone`
- `com.fpl26.rw.edit.equivalent`

It also does not import `TimingEstimateService`, `TimingModel`, or call `getWorstSlack`.

Production selection is not wired to the sandbox yet. Source checks verified no references to `com.fpl26.rw.sandbox`, `SandboxRunner`, `SandboxRequest`, or `SandboxEditPlan` from:

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/`
- `java/rw_worker/src/main/java/com/fpl26/rw/EditService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/RwWorkerServer.java`

## Docs Updated

- `docs/api_refs/API_INDEX.md`
- `docs/api_refs/API_INDEX.json`
- `docs/api_refs/rapidwright/timing_model.md`
- `docs/api_refs/rapidwright/method_cards/timing_estimation.md`
  - Updated local RapidWright timing refs to describe TimingManager/TimingGraph as diagnostics/sandbox proxy evidence, not clustered rank truth.
- `docs/codex/interface_inventory.md`
- `docs/codex/module_ownership.md`
  - Added the new sandbox package ownership and current unwired/inert status.

No internet browsing was needed; the local API refs plus installed RapidWright `javap` output confirmed the required APIs (`Design.readCheckpoint`, `TimingManager`, `TimingGraph.getMaxDelayPath`, `TimingGraph.getDelay`, `Net.unroute`, `ECOTools.connectNet`/`disconnectNetPath`).

## Verification Commands

Requested unit slice:

```powershell
python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py -q
```

Result: `149 passed, 45 subtests passed in 2.26s`.

Direct Java compile:

```powershell
$jar = python -c "from fpl26_agent.config import discover_rapidwright_jar; print(discover_rapidwright_jar())"; $build = "java/rw_worker/build/classes/java/main"; New-Item -ItemType Directory -Force -Path $build | Out-Null; $sources = Get-ChildItem -Path java/rw_worker/src/main/java -Recurse -Filter *.java | ForEach-Object { $_.FullName }; javac -cp $jar -d $build $sources
```

Result: passed cleanly outside the filesystem sandbox. The same compile inside the sandbox returned exit code `0` but printed the known Windows RapidWright jar-close `AccessDeniedException`, so the clean outside-sandbox compile is the root-level compile evidence.

Whitespace check:

```powershell
git -c safe.directory=C:/fpl26/THESIS/fpl26-agent diff --check
```

Result: no whitespace errors; only the existing Windows LF-to-CRLF warning on the touched Python test file.

## Root-Level Sandbox Evidence

Tactic import / TimingModel / WNS absence check:

```powershell
rg -n "com\.fpl26\.rw\.edit\.(ff|lut|shortcone|equivalent)|TimingEstimateService|TimingModel|getWorstSlack" java/rw_worker/src/main/java/com/fpl26/rw/sandbox
```

Result: no matches.

Production unwired check:

```powershell
rg -n "com\.fpl26\.rw\.sandbox|SandboxRunner|SandboxRequest|SandboxEditPlan" java/rw_worker/src/main/java/com/fpl26/rw/edit java/rw_worker/src/main/java/com/fpl26/rw/EditService.java java/rw_worker/src/main/java/com/fpl26/rw/RwWorkerServer.java
```

Result: no matches.

Source-level unit evidence in `tests/unit/test_worker_feature_source.py` asserts:

- all sandbox files exist,
- operation records exist,
- no tactic imports,
- no `TimingEstimateService`, `TimingModel`, or `getWorstSlack`,
- `SandboxRunner` is k=1,
- per-candidate `Design.readCheckpoint(...)` is used,
- selected-net `RouteRepair` is used,
- `TimingManager`/`getMaxDelayPath`/`getDelay` are used,
- production selection does not reference the sandbox package.

## Benchmark

No behavior benchmark was run for this prompt. The package is intentionally not called from production selection yet, and source checks prove that `ClusteredReplicationService`, `ReplicationCandidateEnvelope`, `EditService`, and `RwWorkerServer` do not reference the sandbox package. A benchmark would therefore only rerun unchanged production behavior rather than test the new sandbox package.

## Remaining Risks

- The operation applier is intentionally generic and minimal. Tactic-specific lowering from FF/LUT/short-cone/equivalent-driver candidates into `SandboxEditPlan` is left for the wiring prompt.
- Parallel execution is not implemented yet. `SandboxRunner` fails closed for `workerCount != 1`.
- RapidWright critical-path delay remains approximate and not Vivado signoff truth; it is only intended for future optional sandbox comparison after local edit/repair.

## Commit

Commit required after review.
