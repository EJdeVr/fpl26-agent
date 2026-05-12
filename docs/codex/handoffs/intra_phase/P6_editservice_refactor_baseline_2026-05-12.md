# P6 EditService Refactor Baseline - 2026-05-12

## Scope

Baseline checkpoint for restructuring `java/rw_worker/src/main/java/com/fpl26/rw/EditService.java` into a thin service facade plus reusable edit/replication modules.

No implementation behavior was changed in this seam. No extraction was started.

## Baseline Status

- Repo status before handoff edit: clean.
- Baseline commit: `4b0aad7 Optimize FF replication planner hot paths`.
- `EditService.java` size at baseline: 12,284 lines.
- No checkpoint commit was needed before this seam because the working tree was clean.

## Compile Baseline

Requested command:

```powershell
.\gradlew -p java\rw_worker compileJava
```

Result: failed locally because this checkout does not contain a repo-root `gradlew`.

Additional compile attempts:

```powershell
gradle -p java\rw_worker compileJava
```

Result: failed locally because `gradle` is not on `PATH`.

```powershell
.\tools\phase0\gradle.ps1 -p java\rw_worker compileJava
```

Result: blocked by PowerShell execution policy.

```powershell
powershell -ExecutionPolicy Bypass -File .\tools\phase0\gradle.ps1 -p java\rw_worker compileJava
```

Result: failed because `tools/phase0/gradle.ps1` is hard-coded to `C:\THESIS\tools\gradle-9.5.0\bin\gradle.bat`, while this workspace has Gradle under `C:\fpl26\THESIS\tools\gradle-9.5.0\bin\gradle.bat`.

```powershell
C:\fpl26\THESIS\tools\gradle-9.5.0\bin\gradle.bat -p java\rw_worker compileJava
```

Result: Gradle started, but failed because the build requests a Java 17 toolchain and only `C:\Program Files\Java\jdk-21` is installed/detected in this environment.

Fallback compile using the existing integration-test compile path:

```powershell
python -c "from pathlib import Path; from tests.integration.test_rw_worker_lifecycle import compile_worker; p=Path('tests/integration/work/baseline_editservice_refactor/classes'); p.mkdir(parents=True, exist_ok=True); compile_worker(p); print('javac_compile_ok', p.resolve())"
```

Result: pass. `javac` compiled all worker sources with the installed RapidWright standalone jar to `tests/integration/work/baseline_editservice_refactor/classes`.

## Method And Dependency Map

Generated with `rg` over `EditService.java` at baseline. Line numbers below are approximate anchors for the current file.

### Public Entrypoints

- `EditService(DcpStore store)` - line 100.
- `describeShell(EditRequest request)` - line 104.
- `clusteredReplicationPlan(String paramsJson)` - line 108.
- `clusteredReplicationApply(String paramsJson)` - line 209.
- `selectiveRerouteLocalizeUnroute(String paramsJson)` - line 568.

### Route Localization / Selective Reroute

- `selectiveRerouteLocalizeUnroute` - line 568.
- `resolveBranch` - line 732.
- `sitePinsFromVivadoPin` - line 797.
- `safeSitePinFromLogicalPin`, `sitePinFromPhysicalMapping`, `sitePinFromSiteWireName`, `sitePinFromSiteWireNet` - lines 839-923.
- Scope and route helpers: `spansMultipleSites`, `isNetPin`, `broadControlScopeMessage`, `repairModeForResolvedBranches`, `physicalSinkPinNames`, `sitePinNames`, `selectedBranchArrayJson`, `candidateScopeJson`, `routeSignatures`, `routeSignature` - lines 944-1229.
- Nested route classes: `AmbiguousRouteScopeException` - line 968; `ResolvedBranch` - line 12250.

### JSON / Error Helpers

- `intMapJson` - line 1177.
- `stringArrayJson` - line 1194.
- `optionalStringArrayField` - line 1206.
- `jsonValue` - line 7320.
- `optionalObjectMapField` - line 7385.
- `SimpleJsonParser` - line 7403.
- `jsonString` - line 7622.
- `error(...)` overloads - lines 7654 and 7658.

### Shared Net Safety / Primitive Helpers

- Generic net/source safety: `routeFixed`, `staticLike`, `clockLike`, `controlLike`, `unsafeReplicationSourceNet`, `safeVivadoRepairNet` - lines 979-1069.
- Replication action validation and generic dispatch helpers: `isClusteredReplicationAction`, `validateReplicationActionParams`, `expectedSourceObjectKind`, `workerMethodForReplicationType`, `usesEcotoolsTopologyEdit`, `sourceToReplicaForReplicationType`, `unsupportedReplicationPrimitiveReason`, `outputPinNameForCell` - lines 1242-1257 and 5447-5563.
- ECOTools precondition helpers: `ecotoolsTopologyEditPrecondition`, `isEcotoolsSharedDefinitionExempt` - lines 5473-5517.
- Static/testable safety helpers: `equivalentAlternativeNetSafetyErrorFromFacts`, `unsafeShortConeBoundaryNetReasonFromFacts` - lines 6039 and 6099.

### Clustered Replication Plan / Apply Core

- Contract/test helper methods: `replicationPlannerContractJson`, `regionAwareSinkPartitionPolicyJsonForTest`, `lutCloneResponseShapeJsonForTest`, `planClusteredReplicationCandidateFromFactsForTest` - lines 1273-1452.
- Main planner: `planClusteredReplicationCandidate` - line 1567.
- Plan JSON builders: `clusteredReplicationPlanJson` overloads - lines 2127 and 2160.
- Common plan data helpers: `preferShortConeForPlanner`, `replicationScopeData` - lines 2215-2223.
- Plan/apply model classes: `ReplicationActionParams` - line 7665; `ReplicationApplyPlan` - line 7761; `ReplicationValidationFailure` - line 10539; `ReplicationChangeSet` - line 10596.
- Identity model: `CheckpointIdentityRequest` - line 12199.

### Sink Recovery / Exact Sink Ownership

- `recoverSourceNetSinks` - line 2311.
- `recoverLogicalSinkPinsAtSite` - line 2376.
- `recoverLogicalSinkPinsAtSiteDetailed` - line 2388.
- `groupedSinkProof` - line 2496.
- `sinkLogicalPinEvidence` - line 2542.
- `correspondingSitePinNames` - line 2608.
- `replicationSinkLogicalPins` - line 2629.
- `logicalPinReachesSitePin` - line 2644.
- Site-wire helpers: `safeSiteWireName`, `sameSiteWire`, `sameSitePin` - lines 2669-2684.
- Sink model classes: `LogicalPin` - line 11763; `SinkRecoveryResult` - line 11784; `SinkLogicalPinEvidence` - line 11828; `RecoveredSinkSet` - line 11918; `SinkSiteEvidence` - line 11998.

### FF Driver Fanout Planning

- FF primitive/source support: `isSupportedFlipFlop`, `sourcePrimitiveCanFeedAllowedReplication`, `unsupportedReplicationDriverMessage` - lines 2250-2280.
- Source safety/classification: `sourceSafetyEvidence`, `ffSourceClassEvidence`, `dominantNamedSinkClass`, `dominantControlSinkMix`, `sourceClassNameHits`, `stateOrFsmName`, `validReadyProtocolName`, `enableControlName`, `resetOrClockName`, `nameTokens`, `tokenOrPrefix`, `mergeFfSourceClassEvidence` - lines 2697-2929.
- FF preconditions and assessment: `ffDriverFanoutPlanPreconditionError`, `controlledFfPlacementTargetError`, `controlledFfBoundaryPreconditionError`, `controlledFfPlanAssessment` overloads - lines 2941-3219.
- FF physical benefit and diagnosis: `controlledFfPhysicalBenefitRejectionReason`, `controlledFfPhysicalBenefitRejectionMessage`, `controlledFfDecisionFromReason`, `controlledFfPlanRejectionReason`, `largeFanoutEvidence` - lines 3330-3602.
- FF boundary cost/evidence: `largeFanoutFullSinkProofCap`, `controlledFfBoundaryCostComponents`, `controlledFfBoundaryEvidenceByPin`, `controlBoundaryNetCost`, `controlledFfBoundaryEvidence`, `boundaryNetEvidence` - lines 3697-3820.
- D-source/boundary topology: `physicalDriverCellForNet`, `possibleDriverLogicalPins`, `possibleOutputDriverLogicalPins`, `pinLooksLikeOutputDriver`, `dataSourceTopologyEvidence`, `logicalDriverCellsForNet`, `safeSiteCells`, `siteWireBelPinEvidence`, `belPinEvidence`, `siteLocalPipEvidence`, `sitePipName`, `classifyDataSource`, `primitiveSourceClass`, `plannerDecisionForDataSource`, `controlledFfSpeculativeLocalDAllowed` - lines 3862-4314.
- FF clone wiring/apply helpers: `controlledFfBoundaryPins`, `controlledFfPinMappingProofError`, `physicalPinMapping`, `ffInitValue`, `sourceEdifParentCell`, `replicaQNetName`, `uniqueCellName`, `uniqueNetName`, `boundaryNetForFfPin`, `connectControlledFfBoundaryPin`, `connectControlledFfOutputPin`, `staticNetForName`, `staticNetValue`, `ffPreconditionReason`, `controlledFfClonePreconditionError`, `applyControlledFfCloneReplication` - lines 4330-4731.
- FF evidence and placement/scoring: `ffDriverFanoutProofData`, `findEmptyFlipFlopPlacementTargetNearSinkCluster`, FF placement target alternatives, `scoreFfDriverCandidate`, `predictedRouteReduction`, `predictedCriticalSinkBenefit`, `placementTargetQuality` - lines 6257-6897.
- FF nested classes: `SinkPartitionPlan` - line 8250; `CriticalNetEvidence` - line 8767; `FfReplicationPlanCandidate` - line 8806; `FfCandidateScore` - line 8911; `ControlledFfPlanAssessment` - line 8921; `BoundaryNetCost` - line 8959; `BoundaryNetEvidence` - line 8978; `FfPlacementTargetIndex` - line 9411; `PlannerDiagnostics` - line 9675; `FfSourceClassEvidence` - line 12068.

### LUT / Equivalent / Short-Cone Tactics

- `applyLutCellReplication` - line 4904.
- `applyShortConeReplication` - line 5074.
- `applyEquivalentDriverRewire` - line 5351.
- LUT helpers: `isSupportedLutCell`, `lutInit`, `sourcePhysicalDriverPin`, `logicalPinMapping`, `connectedLutInputPins`, `connectedLutInputPinNames`, `lutInputPinNames`, `lutCellCloneProof` - lines 5567-5887.
- Short-cone helpers: `discoverShortCone`, `driverForNet`, `shortConeCellPropertyProof`, `shortConeCloneProof`, `unsafeShortConeBoundaryNetReason` - lines 5623-6072.
- Equivalent-driver helpers: `findEquivalentDriver`, `resolveEquivalentDriverCandidate`, `equivalentAlternativeNetSafetyError`, `equivalentStructuralProof`, `connectedLutInputNetByPin`, `equivalentBoundaryPins`, `equivalentDriverRewireProof` - lines 5951-6232.
- Nested classes: `EquivalentDriverCandidate` - line 10231; `DriverLookup` - line 10243; `ShortConeBuilder` - line 10265; `ShortConeModel` - line 10401; `ShortConeEdge` - line 10507.

### Placement / Geometry

- FF placement target helpers and alternatives - lines 6279-6552.
- `addUniquePlacementTarget`, `compatiblePlacementsForPhysicalFamily`, `isFabricSliceSite`, `isFabricSliceSiteType` - lines 6609-6652.
- Geometry/scoring helpers: `meanDistance`, `totalDistance`, `dominantClockRegion`, `centroidPoint`, `sinkBoundingSpan`, `targetClockRegion`, `siteClockRegion`, `bounded`, `roundedScore`, `roundedMetric` - lines 6951-7073.
- LUT/cone placement helpers: `findEmptyLutPlacementTarget`, `findEmptyLutPlacementTargetsForCone`, `findEmptyFlipFlopPlacementTarget`, `findEmptyCompatiblePlacementTarget`, `samePlacementFamily` - lines 7080-7191.
- Placement/geometry nested classes: `PlacementTarget` - line 8171; `PlacementTargetDistance` - line 9401; `IndexedPlacementTarget` - line 9523; `IndexedPlacementTargetDistance` - line 9545; `SitePoint` - line 9568; `SiteCentroid` - line 9630.

### Certificate / Proof / Post-Mutation Evidence

- Recovery after mutation failure: `recoverSourceAfterReplicationFailure` - line 7201.
- Certificate assembly: `replicationCertificate`, `candidateIdentityMap`, `replicationCertificateDigest`, `replicationPlanDigest`, `prefixedSha256` - lines 7213-7304.
- Proof helpers: `replicationProofFailureReason`, `boundaryNetNames`, `postMutationEvidence`, `groupIdForDriver`, `connectedNetNameStrict`, `pinNetEvidence`, `firstEvidenceError` - lines 10567 and 11300-11590.
- RapidWright route repair proof: `repairFanoutUnroutedPinsWithRwRoute`, `sitePinEvidenceNames`, `siteNamesFromPins`, `sitePinIdentity` - lines 11594-11652.
- Nested evidence/proof classes: `ReplicationChangeSet` - line 10596; `RwRouteRepairEvidence` - line 11665; `PinNetEvidence` - line 11707; `PostMutationEvidence` - line 12095.

### Generic Collection / Sampling Helpers

- `sampleStrings`, `sampleMaps`, `copyMapList`, `countControlLogicalSinkPins`, `uniqueStrings` - lines 12130-12186.

## Planned Extraction Order

1. Extract JSON and error helpers to `com.fpl26.rw.edit.EditJson` and `EditErrors`.
2. Extract shared net safety and primitive helpers to `com.fpl26.rw.edit.NetSafety`.
3. Extract shared model/contract classes to `com.fpl26.rw.edit.ReplicationModels` and `ReplicationContracts`.
4. Extract exact sink recovery to `com.fpl26.rw.edit.SinkRecovery`.
5. Extract placement and geometry to `com.fpl26.rw.edit.PlacementSearch`.
6. Extract raw boundary evidence and post-mutation proof to `BoundaryEvidence` and `PostMutationEvidence`.
7. Extract certificate construction and RW route repair to `ReplicationCertificateBuilder` and `RouteRepair`.
8. Extract FF-driver tactic into `com.fpl26.rw.edit.ff`.
9. Extract LUT, equivalent-driver, and short-cone tactics into their tactic packages.
10. Move clustered replication dispatch and route localization into `ClusteredReplicationService` and `RouteLocalizationService`, leaving `EditService` as a facade.

## High-Risk Seams

- Sink recovery extraction: exact logical sink ownership and grouped site-pin proof must remain byte/semantics stable.
- Placement extraction: target ordering and runtime-counter behavior must not drift.
- Boundary/post-mutation evidence extraction: certificate proof shape and changed-object accounting must remain unchanged.
- FF tactic extraction: controlled clone, fallback `FanOutOptimization`, multi-replica, source classification, and scoring must all move without behavior changes.
- Final facade extraction: checkpoint ownership, DcpStore lifecycle, and top-level error handling must remain equivalent.

## Refactor Rule

The first restructuring pass is pure movement only. Do not tune heuristics, adjust rejection reasons, alter schema shape, change certificate semantics, or modify plan/apply JSON while extracting files.

## Seam 1 Update - Utility Helper Extraction

Date: 2026-05-12.

Scope completed:

- Created `java/rw_worker/src/main/java/com/fpl26/rw/edit/EditJson.java`.
- Created `java/rw_worker/src/main/java/com/fpl26/rw/edit/EditErrors.java`.
- Created `java/rw_worker/src/main/java/com/fpl26/rw/edit/NetSafety.java`.
- Removed the moved JSON/error/net-safety helper bodies from `EditService.java`.
- Added static imports in `EditService.java` so call sites and output JSON assembly remain unchanged.

Moved to `EditJson`:

- `intMapJson`
- `stringArrayJson`
- `optionalStringArrayField`
- `jsonValue`
- `optionalObjectMapField`
- `jsonString`
- `SimpleJsonParser`

Moved to `EditErrors`:

- `error(String reason, String message)`
- `error(String reason, String message, String extraFields)`

Moved to `NetSafety`:

- `routeFixed`
- `staticLike`
- `clockLike`
- `controlLike`
- `unsafeReplicationSourceNet`
- `safeVivadoRepairNet`

Behavior intent:

- Pure movement plus import/access fixes only.
- No plan/apply JSON shape changes.
- No certificate, validation, routing, source-classification, sink-recovery, placement, or tactic behavior changes.

Verification:

```powershell
.\gradlew -p java\rw_worker compileJava
```

Result: failed locally because this checkout still has no repo-root `gradlew`.

```powershell
python -c "from pathlib import Path; from tests.integration.test_rw_worker_lifecycle import compile_worker; p=Path('tests/integration/work/editservice_util_extract/classes'); p.mkdir(parents=True, exist_ok=True); compile_worker(p); print('javac_compile_ok', p.resolve())"
```

Result: pass. The worker sources compile through the existing integration `javac` path with the installed RapidWright standalone jar.

```powershell
python -m pytest tests/unit/test_rw_worker_client.py tests/unit/test_clustered_replication.py -q
```

Result: pass, `56 passed, 27 subtests passed`.

Next extraction seam:

- Extract shared replication models/contracts only after confirming this utility-helper commit is stable.

## Seam 2 Update - Replication Models And Contracts

Date: 2026-05-12.

Scope completed:

- Created `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationModels.java`.
- Created `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationContracts.java`.
- Removed the moved shared model/helper bodies from `EditService.java`.
- Wired `ReplicationApplyPlan` through `ReplicationContracts` for selected-replica-count validation and generic sink-partition coverage validation.

Moved to `ReplicationModels`:

- `ReplicationActionParams`
- `SinkGroup`
- `PlacementTarget`
- `ReplicationValidationFailure`
- `RwRouteRepairEvidence`
- `PinNetEvidence`
- `LogicalPin`
- `SinkRecoveryResult`
- `SinkLogicalPinEvidence`
- `RecoveredSinkSet`
- `SinkSiteEvidence`

Moved to `ReplicationContracts`:

- `expectedSourceObjectKind`
- `workerMethodForReplicationType`
- `usesEcotoolsTopologyEdit`
- `sourceToReplicaForReplicationType`
- selected replica count validation
- generic partition coverage validation
- `replicationProofFailureReason`

Intentionally left in `EditService.java`:

- `ReplicationApplyPlan`: still depends on short-cone contracts, checkpoint identity, and tactic-specific plan fields. Move later with clustered replication dispatch/contracts.
- `ReplicationChangeSet`: still depends on certificate/post-mutation proof helpers, FF proof data, changed-object checks, and route-repair evidence. Move later with post-mutation/certificate seams.
- `SinkPartitionPlan`: still tightly coupled to FF sink partitioning and placement/scoring helpers. Move later with the FF partitioner.
- `FfSourceClassEvidence`, `FfCandidateScore`, `ControlledFfPlanAssessment`, `BoundaryNetEvidence`, and `BoundaryNetCost`: kept with FF planning/scoring as requested.

Behavior intent:

- Pure movement plus import/access fixes only.
- No plan/apply JSON shape changes.
- No validation semantic changes.
- No FF, LUT, equivalent-driver, short-cone, sink-recovery, placement, or certificate behavior changes.

Verification:

```powershell
.\gradlew -p java\rw_worker compileJava
```

Result: failed locally because this checkout still has no repo-root `gradlew`.

```powershell
python -c "from pathlib import Path; from tests.integration.test_rw_worker_lifecycle import compile_worker; p=Path('tests/integration/work/editservice_models_extract/classes'); p.mkdir(parents=True, exist_ok=True); compile_worker(p); print('javac_compile_ok', p.resolve())"
```

Result: pass. The worker sources compile through the existing integration `javac` path with the installed RapidWright standalone jar.

Requested Python command:

```powershell
python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_recipe_certificates.py -q
```

Result: failed immediately because `tests/unit/test_recipe_certificates.py` does not exist in this checkout.

Equivalent existing certificate test command:

```powershell
python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py -q
```

Result: pass, `61 passed, 37 subtests passed`.

Next extraction seam:

- Extract exact sink recovery only after this model/contract commit is stable. Preserve grouped-site-pin semantics exactly.

## Seam 3 Update - Sink Recovery Extraction

Date: 2026-05-12.

Scope completed:

- Created `java/rw_worker/src/main/java/com/fpl26/rw/edit/SinkRecovery.java`.
- Removed reusable exact sink-recovery bodies from `EditService.java`.
- Added static imports in `EditService.java` for the moved reusable sink/site/pin evidence helpers.

Moved to `SinkRecovery`:

- `recoverSourceNetSinks`
- `recoverLogicalSinkPinsAtSite`
- `recoverLogicalSinkPinsAtSiteDetailed`
- `groupedSinkProof`
- `sinkLogicalPinEvidence`
- `correspondingSitePinNames`
- `replicationSinkLogicalPins`
- `logicalPinReachesSitePin`
- site-pin/site-wire helpers used by exact sink recovery:
  - `safeSitePinFromLogicalPin`
  - `sitePinFromPhysicalMapping`
  - `safeSiteWireNameFromPhysicalPin`
  - `safeSiteWireNameFromLogicalPin`
  - `safeSiteWireName`
  - `sameSiteWire`
  - `sameSitePin`
  - `safeSiteCells`
  - `physicalPinMapping`
- exact pin/net evidence helpers required by sink recovery and reused by other proof paths:
  - `connectedNetNameStrict`
  - `pinNetEvidence`
  - `sitePinIdentity`

Already-moved model classes reused from `ReplicationModels`:

- `SinkRecoveryResult`
- `SinkLogicalPinEvidence`
- `RecoveredSinkSet`
- `SinkSiteEvidence`
- `PinNetEvidence`

Behavior intent:

- Pure movement plus import/access fixes only.
- Grouped site-pin behavior is intended to be unchanged.
- Ambiguity rejection remains strict.
- No rejection reasons, plan/apply JSON shape, certificate semantics, or tactic behavior were intentionally changed.

Verification:

```powershell
.\gradlew -p java\rw_worker compileJava
```

Result: failed locally because this checkout still has no repo-root `gradlew`.

```powershell
python -c "from pathlib import Path; from tests.integration.test_rw_worker_lifecycle import compile_worker; p=Path('tests/integration/work/editservice_sink_recovery_extract/classes'); p.mkdir(parents=True, exist_ok=True); compile_worker(p); print('javac_compile_ok', p.resolve())"
```

Result: pass. The worker sources compile through the existing integration `javac` path with the installed RapidWright standalone jar.

Requested Python command:

```powershell
python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_recipe_certificates.py -q
```

Result: failed immediately because `tests/unit/test_recipe_certificates.py` does not exist in this checkout.

Equivalent existing certificate test command:

```powershell
python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py -q
```

Result: pass, `61 passed, 37 subtests passed`.

Benchmark smoke:

```powershell
python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm ff_driver_fanout_replication_v1 --filter amd_mini-isp --max-dcps 1
```

First attempt result: failed before opening a DCP because Vivado exited during startup with `ERROR: [Common 17-356] Failed to install all user apps` and `load_features` failure.

Same command rerun outside the sandbox after escalation:

- Run ID: `20260512T140804319306Z`
- Status: succeeded.
- Candidate count: 1.
- Promoted: 0.
- Plan rejection: `pre_apply_valid_protocol_source`.
- `rapidwright.clustered_replication.plan.end` duration: `0.052s`.
- Behavior check: amd_mini still rejects `skid_tvalid` as valid/protocol-like before mutation, matching the intended safe FF-driver behavior.

Cleanup:

- Removed generated DCP files from the failed/successful smoke runs:
  - `tools/phase6/outputs/20260512T140740561000Z/.../official_output.dcp`
  - `tools/phase6/outputs/20260512T140804319306Z/.../official_output.dcp`
  - `tools/phase6/_work/20260512T140804319306Z/.../working_best_0.dcp`
- Verified no remaining `.dcp`/`.edf` files under the two smoke-run output/work directories.

Next extraction seam:

- Extract placement/geometry only after this sink-recovery commit is stable. Target ordering and runtime counters must remain unchanged.

## Seam 4 Update - Placement Search Extraction

Date: 2026-05-12.

Scope completed:

- Created `java/rw_worker/src/main/java/com/fpl26/rw/edit/PlacementSearch.java`.
- Removed reusable placement-search and geometry bodies from `EditService.java`.
- Added imports/static imports in `EditService.java` for the moved placement helpers and nested placement geometry/index types.
- Updated the FF planner call site to use the generic placement alternative API with `SinkPartitionPlan.replicaGroupPinSets`.

Moved to `PlacementSearch`:

- `findEmptyCompatiblePlacementTarget`
- `findEmptyFlipFlopPlacementTarget`
- `findEmptyLutPlacementTarget`
- `findEmptyLutPlacementTargetsForCone`
- `findEmptyFlipFlopPlacementTargetNearSinkCluster`
- `findFlipFlopPlacementTargetsNearSinkCluster`
- `findFlipFlopPlacementTargetAlternatives` as a generic replica-group helper that does not depend on private `SinkPartitionPlan`
- `findCompatiblePlacementTargetByRegion`
- `findCompatiblePlacementTargetsByRegion`
- `compatiblePlacementsForPhysicalFamily`
- `samePlacementFamily`
- `isFabricSliceSite`
- `isFabricSliceSiteType`
- `placementTargetMaps`
- geometry and clock-region helpers:
  - `meanDistance`
  - `totalDistance`
  - `dominantClockRegion`
  - `centroidPoint`
  - `sinkBoundingSpan`
  - `targetClockRegion`
  - `siteClockRegion`
- nested/indexed placement types:
  - `FfPlacementTargetIndex`
  - `IndexedPlacementTarget`
  - `PlacementTargetDistance`
  - `IndexedPlacementTargetDistance`
  - `SitePoint`
  - `SiteCentroid`

Already-moved model reused:

- `PlacementTarget` remains in `ReplicationModels` from Seam 2. It was not moved again.

Intentionally left in `EditService.java`:

- `defaultPlacementAlternatives` and `placementAlternativesPerPartition`: these are planner-budget helpers tied to `ReplicationActionParams` and candidate-budget policy.
- `placementTargetQuality` and `singlePlacementTargetQuality`: still depend on private `SinkPartitionPlan` and FF scoring constants. Move with FF scoring, not this pure placement seam.
- `predictedRouteReduction` and `predictedCriticalSinkBenefit`: FF scoring helpers using moved `SitePoint`/distance primitives.

Behavior intent:

- Pure movement plus import/access/signature adaptation only.
- No placement ordering changes were intended.
- No heuristic constants were tuned.
- Runtime counter calls in the planner remain in `EditService` around placement-index build and alternative search.
- Plan/apply JSON shape and rejection semantics were not intentionally changed.

Verification:

```powershell
.\gradlew -p java\rw_worker compileJava
```

Result: failed locally because this checkout still has no repo-root `gradlew`.

```powershell
python -c "from pathlib import Path; from tests.integration.test_rw_worker_lifecycle import compile_worker; p=Path('tests/integration/work/editservice_placement_extract/classes'); p.mkdir(parents=True, exist_ok=True); compile_worker(p); print('javac_compile_ok', p.resolve())"
```

Result: pass. The worker sources compile through the existing integration `javac` path with the installed RapidWright standalone jar.

```powershell
python -m pytest tests/unit/test_clustered_replication.py -q
```

Result: pass, `26 passed, 11 subtests passed`.

Benchmark smoke:

```powershell
python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm ff_driver_fanout_replication_v1 --filter rosetta_3d-rendering --max-dcps 1
```

First attempt result: failed before opening a DCP because Vivado exited during startup with `ERROR: [Common 17-356] Failed to install all user apps` and `load_features` failure.

Same command rerun outside the sandbox after escalation:

- Run ID: `20260512T142600564246Z`
- Status: succeeded.
- Candidate count: 1.
- Promoted: 0.
- Plan rejection: `large_fanout_boundary_cost_dominates_q_savings`.
- `rapidwright.clustered_replication.plan.end` duration: `6.344s`.
- Plan JSON still contains placement target evidence such as `placement_site`, `placement_bel`, `placement_targets`, and runtime counters including `placement_index_build_*` and `placement_alternative_search_*`.

Cleanup:

- Removed generated DCP files from the failed/successful smoke runs:
  - `tools/phase6/outputs/20260512T142534699502Z/.../official_output.dcp`
  - `tools/phase6/outputs/20260512T142600564246Z/.../official_output.dcp`
  - `tools/phase6/_work/20260512T142600564246Z/.../working_best_0.dcp`
- Verified no remaining `.dcp`/`.edf` files under the two smoke-run output/work directories.

Next extraction seam:

- Extract raw boundary evidence or post-mutation evidence next. Keep FF scoring/partitioning in place until the FF tactic extraction seam.

## Seam 5 Update - Boundary And Post-Mutation Evidence Extraction

Date: 2026-05-12.

Scope completed:

- Created `java/rw_worker/src/main/java/com/fpl26/rw/edit/BoundaryEvidence.java`.
- Created `java/rw_worker/src/main/java/com/fpl26/rw/edit/PostMutationEvidence.java`.
- Removed raw boundary evidence data classes/helpers and post-apply topology proof helpers from `EditService.java`.
- Moved `connectedNetNameStrict` and `pinNetEvidence` from `SinkRecovery` to `PostMutationEvidence`; `SinkRecovery` now imports them from the post-mutation evidence module.
- Kept FF-specific D/C/CE/SR interpretation and data-source classification in `EditService.java` for the later FF boundary-planner extraction.

Moved to `BoundaryEvidence`:

- `BoundaryNetEvidence`
- `BoundaryNetCost`
- raw `boundaryNetEvidence` collector, now called by the FF-specific boundary-net resolver in `EditService`
- `physicalDriverCellForNet`
- `logicalDriverCellsForNet`
- `possibleDriverLogicalPins`
- `possibleOutputDriverLogicalPins`
- `pinLooksLikeOutputDriver`
- `siteWireBelPinEvidence`
- `siteLocalPipEvidence`
- `belPinEvidence`
- generic `boundaryPin` evidence map builder

Moved to `PostMutationEvidence`:

- `PostMutationEvidence` data carrier
- `postMutationEvidence`
- `postMutationEvidenceForDrivers`
- `connectedNetNameStrict`
- `pinNetEvidence`
- `firstEvidenceError`
- sink repartition proof helpers
- changed sink partition proof helpers
- replica driver map proof helpers

Intentionally left in `EditService.java`:

- `controlledFfBoundaryPreconditionError`
- `controlledFfBoundaryEvidenceByPin`
- `controlledFfBoundaryEvidence`
- `dataSourceTopologyEvidence`
- FF-specific D/C/CE/SR, `INIT`, source-classification, and planner-decision interpretation
- route repair and certificate construction, for the next extraction seams

Behavior intent:

- Pure movement plus signature/import/access adaptation only.
- Existing post-apply sink partition proof, boundary net proof, and changed-object accounting are intended to be unchanged.
- No certificate JSON keys, validation semantics, rejection reasons, placement/search behavior, or tactic behavior were intentionally changed.

Verification:

```powershell
.\gradlew -p java\rw_worker compileJava
```

Result: failed locally because this checkout still has no repo-root `gradlew`.

```powershell
python -c "from pathlib import Path; from tests.integration.test_rw_worker_lifecycle import compile_worker; p=Path('tests/integration/work/editservice_evidence_extract/classes'); p.mkdir(parents=True, exist_ok=True); compile_worker(p); print('javac_compile_ok', p.resolve())"
```

Result: pass. The worker sources compile through the existing integration `javac` path with the installed RapidWright standalone jar.

Requested Python command:

```powershell
python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_recipe_certificates.py -q
```

Result: failed immediately because `tests/unit/test_recipe_certificates.py` does not exist in this checkout.

Equivalent existing certificate test command:

```powershell
python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py -q
```

Result: pass, `61 passed, 37 subtests passed`.

Next extraction seam:

- Extract certificate construction and RapidWright route repair next. Keep tactic-specific FF scoring/partitioning and controlled-clone apply logic in `EditService` until the FF tactic extraction seam.

## Seam 6 Update - Certificate And Route Repair Extraction

Date: 2026-05-12.

Scope completed:

- Created `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationCertificateBuilder.java`.
- Created `java/rw_worker/src/main/java/com/fpl26/rw/edit/RouteRepair.java`.
- Removed certificate assembly, certificate/plan digest helpers, and RapidWright partial-route repair helper bodies from `EditService.java`.
- Centralized route-repair site-pin identity helpers in `RouteRepair`.
- Updated `SinkRecovery` and `BoundaryEvidence` to use `RouteRepair.sitePinIdentity` / route pin-name helpers.

Moved to `ReplicationCertificateBuilder`:

- `replicationCertificate`
- `candidateIdentityMap`
- `replicationCertificateDigest`
- `replicationPlanDigest`
- `prefixedSha256`
- proof-stage map assembly
- pre-apply admission proof map assembly
- post-apply topology proof map assembly
- physical repair proof map assembly

Moved to `RouteRepair`:

- `repairFanoutUnroutedPinsWithRwRoute`
- `sitePinEvidenceNames`
- `siteNamesFromPins`
- `sitePinIdentity`

Already-moved model reused:

- `RwRouteRepairEvidence` remains in `ReplicationModels` from Seam 2. It was not moved again.

Intentionally left in `EditService.java`:

- `ReplicationChangeSet`: still couples changed-object accounting, tactic apply results, and tactic-specific proof payloads. Move later with clustered replication dispatch/tactic extraction.
- `recoverSourceAfterReplicationFailure`: still depends on `DcpStore` lifecycle and should move only when the service facade is split.
- FF/LUT/equivalent/short-cone tactic apply methods and their tactic-specific proof helpers.

Behavior intent:

- Pure movement plus signature/import/access adaptation only.
- Certificate schema/output shape is intended to be unchanged.
- Route repair behavior is intended to be unchanged.
- No validation, route cleanliness, certificate evidence, or changed-object accounting semantics were intentionally changed.

Verification:

```powershell
.\gradlew -p java\rw_worker compileJava
```

Result: failed locally because this checkout still has no repo-root `gradlew`.

```powershell
python -c "from pathlib import Path; from tests.integration.test_rw_worker_lifecycle import compile_worker; p=Path('tests/integration/work/editservice_certificate_route_extract/classes'); p.mkdir(parents=True, exist_ok=True); compile_worker(p); print('javac_compile_ok', p.resolve())"
```

Result: pass. The worker sources compile through the existing integration `javac` path with the installed RapidWright standalone jar.

Requested Python command:

```powershell
python -m pytest tests/unit/test_recipe_certificates.py tests/unit/test_clustered_replication.py -q
```

Result: failed immediately because `tests/unit/test_recipe_certificates.py` does not exist in this checkout.

Equivalent existing certificate test command:

```powershell
python -m pytest tests/unit/test_replication_certificates.py tests/unit/test_clustered_replication.py -q
```

Result: pass, `61 passed, 37 subtests passed`.

Next extraction seam:

- Extract the FF-driver replication tactic only after this certificate/route-repair commit is stable. Keep the first FF extraction conservative: classifier, partitioner, boundary planner, controlled clone applier, and scoring should move without changing planner behavior.

## Seam 7 Update - FF Source And Boundary Planning Extraction

Date: 2026-05-12.

Scope completed:

- Created `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfSourceClassifier.java`.
- Created `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfBoundaryPlanner.java`.
- Removed FF source-classification and FF D/C/CE/SR boundary-planning helper bodies from `EditService.java`.
- Updated `EditService.java` to import the FF classifier/boundary planner helpers while keeping the public worker entrypoints unchanged.

Moved to `FfSourceClassifier`:

- `ffSourceClassEvidence`
- `mergeFfSourceClassEvidence`
- dominant source/sink control-name classification helpers
- FSM/state, valid/ready/protocol, enable/control, reset/clock name checks
- name tokenization helpers
- `FfSourceClassEvidence`
- `isControlLogicalSinkPin` and the FF control-sink pin-name set used by the data-vs-control classifier

Moved to `FfBoundaryPlanner`:

- `controlledFfBoundaryPreconditionError`
- `controlledFfBoundaryEvidenceByPin`
- raw per-pin controlled FF boundary evidence wrapper
- `controlledFfBoundaryCostComponents`
- `controlBoundaryNetCost`
- `controlledFfBoundaryEvidence`
- `controlledFfBoundaryPins`
- `boundaryNetForFfPin`
- `dataSourceTopologyEvidence`
- `classifyDataSource`
- `primitiveSourceClass`
- `plannerDecisionForDataSource`
- speculative local-D admission helper
- `resetPinForPrimitive`
- FF-boundary static-net resolution helpers that are only used by `boundaryNetForFfPin`

Intentionally left in `EditService.java`:

- A tiny `controlledFfSpeculativeLocalDAllowed(ReplicationApplyPlan, String)` wrapper, because `ReplicationApplyPlan` is still private to `EditService` until the clustered-replication dispatch/model seam.
- FF placement target checks, FF scoring, sink partitioning, controlled clone apply, and fallback `FanOutOptimization` orchestration. These move in later FF tactic seams.

Behavior intent:

- Pure movement plus import/signature adaptation only.
- Source-classification decisions are intended to be unchanged.
- Boundary admission behavior is intended to be unchanged.
- No evidence keys, rejection reasons, certificate shape, route repair, or tactic behavior were intentionally changed.

Verification:

```powershell
.\gradlew -p java\rw_worker compileJava
```

Result: failed locally because this checkout still has no repo-root `gradlew`.

```powershell
python -c "from pathlib import Path; from tests.integration.test_rw_worker_lifecycle import compile_worker; p=Path('tests/integration/work/editservice_ff_boundary_extract/classes'); p.mkdir(parents=True, exist_ok=True); compile_worker(p); print('javac_compile_ok', p.resolve())"
```

Result: pass. The worker sources compile through the existing integration `javac` path with the installed RapidWright standalone jar.

Requested Python command:

```powershell
python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_recipe_certificates.py -q
```

Result: failed immediately because `tests/unit/test_recipe_certificates.py` does not exist in this checkout.

Equivalent existing certificate test command:

```powershell
python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py -q
```

Result: pass, `61 passed, 37 subtests passed`.

Benchmark smoke:

```powershell
python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm ff_driver_fanout_replication_v1 --filter amd_mini-isp --max-dcps 1
```

First attempt result: failed before opening a DCP because Vivado exited during startup with `ERROR: [Common 17-356] Failed to install all user apps` and `load_features` failure.

Same command rerun outside the sandbox after escalation:

- Run ID: `20260512T153602203841Z`
- Status: succeeded.
- Candidate count: 1.
- Promoted: 0.
- Plan rejection: `pre_apply_valid_protocol_source`.
- `rapidwright.clustered_replication.plan.end` duration: `0.049s`.
- Behavior check: amd_mini still rejects `isp_int/skidbuffer2_inst/skid_tvalid_reg` / `isp_int/skidbuffer2_inst/skid_tvalid` as valid/protocol-like before mutation.

Cleanup:

- Removed generated DCP files from the failed/successful smoke runs:
  - `tools/phase6/outputs/20260512T153540424537Z/.../official_output.dcp`
  - `tools/phase6/outputs/20260512T153602203841Z/.../official_output.dcp`
  - `tools/phase6/_work/20260512T153602203841Z/.../working_best_0.dcp`
- Verified no remaining `.dcp`/`.edf` files under the two smoke-run output/work directories.
- Removed an empty stray `C:\fpl26\THESIS\java` directory created during the initial file-add attempt; it contained no files.

Next extraction seam:

- Extract FF sink partitioning, FF scoring, and controlled clone apply into the `edit/ff` package only after this classifier/boundary-planner seam is committed and stable.

## Seam 8 Update - FF Partition, Scoring, And Clone Apply Extraction

Date: 2026-05-12.

Scope completed:

- Created `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfSinkPartitioner.java`.
- Created `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfReplicationScoring.java`.
- Created `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfControlledCloneApplier.java`.
- Removed the duplicated FF sink-partition model, FF candidate score model, FF scoring helpers, large-fanout evidence helpers, controlled FF clone mutation helpers, and FF precondition reason helper from `EditService.java`.
- Kept `EditService.applyControlledFfCloneReplication(...)` as a thin adapter because `ReplicationChangeSet`, `ReplicationApplyPlan`, and `SourceSafetyEvidence` are still private to `EditService` until the clustered-replication service/model extraction seam.
- Updated `FfBoundaryPlanner.java` to reuse `FfReplicationScoring.controlledFfPlanRejectionReason(...)` rather than carrying a duplicate rejection mapping.

Moved to `FfSinkPartitioner`:

- `SinkPartitionPlan`
- timing-region balanced FF partitioning
- bounded FF candidate partitions
- clock-region replica partitions
- sink-cluster keying, source-distance ordering, partition de-duplication, centroid/region/reason-tag summaries

Moved to `FfReplicationScoring`:

- `FfCandidateScore`
- `scoreFfDriverCandidate`
- controlled FF physical-benefit rejection reason/message helpers
- controlled FF planner-decision mapping
- controlled FF precondition-message-to-rejection-reason mapping
- large-fanout evidence and full-sink proof cap
- route-reduction, critical-sink benefit, placement-quality, numeric-component, and score-local sample helpers

Moved to `FfControlledCloneApplier`:

- controlled FF clone precondition wrapper
- multi-replica controlled FF clone mutation
- FF replica cell creation, INIT preservation, D/C/CE/SR boundary connection, Q-net creation, selected-sink reassignment, pin-mapping proof, changed-net accounting, and controlled-FF result carrier
- FF INIT default helper and FF precondition reason helper

Intentionally left in `EditService.java`:

- Controlled FF plan assessment orchestration. It still depends on `ReplicationApplyPlan` and the current planner diagnostics structure.
- The shared `moveSinkGroupToNet(...)` helper, because LUT, equivalent-driver, short-cone, and FF paths all still call or can call it. `FfControlledCloneApplier` receives it as a callback.
- `ffDriverFanoutProofData(...)` for the fallback/FanOutOptimization change-set path.
- Generic sample helpers and control-sink counting used by planner diagnostics summaries.

Behavior intent:

- Pure movement plus access/import adaptation only.
- Multi-replica controlled FF clone behavior is intended to be unchanged.
- Exact sink partition proof, changed-object tracking, fallback `FanOutOptimization`, and certificate evidence shape are intended to be unchanged.
- No scoring thresholds were tuned.

Verification:

```powershell
.\gradlew -p java\rw_worker compileJava
```

Result: failed locally because this checkout still has no repo-root `gradlew`.

```powershell
python -c "from pathlib import Path; from tests.integration.test_rw_worker_lifecycle import compile_worker; p=Path('tests/integration/work/editservice_ff_partition_scoring_apply_extract/classes'); p.mkdir(parents=True, exist_ok=True); compile_worker(p); print('javac_compile_ok', p.resolve())"
```

Result: pass. The worker sources compile through the existing integration `javac` path with the installed RapidWright standalone jar.

Requested Python command:

```powershell
python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_recipe_certificates.py tests/unit/test_rw_worker_client.py -q
```

Result: failed immediately because `tests/unit/test_recipe_certificates.py` does not exist in this checkout.

Equivalent existing certificate test command:

```powershell
python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py -q
```

Result: pass, `91 passed, 53 subtests passed`.

Benchmark verification:

```powershell
python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm ff_driver_fanout_replication_v1 --filter ispd16_example2 --max-dcps 1
```

First attempt result: failed before opening a DCP because Vivado exited during startup with `ERROR: [Common 17-356] Failed to install all user apps` and `load_features` failure.

Same command rerun outside the sandbox after escalation:

- Run ID: `20260512T162043204311Z`
- Status: succeeded.
- Candidate count: 1.
- Promoted: 1.
- Contest-clock Fmax: `107.642626 -> 108.026358 MHz`.
- Delta Fmax: `+0.383732 MHz`.
- Selected controlled FF clone: one replica, `inst_672_controlled_clone_0`.
- Planned/actual placement matched: `SLICE_X158Y298/AFF`.
- Route/hold/pulse fast gate: clean.
- Equivalence: PASS via recipe certificate.

Cleanup:

- Removed generated `.dcp`/`.edf` files from the failed sandbox run and the successful benchmark verification run:
  - `tools/phase6/outputs/20260512T162020044672Z`
  - `tools/phase6/outputs/20260512T162043204311Z`
  - `tools/phase6/_work/20260512T162043204311Z`
- Verified no remaining `.dcp`/`.edf` files under those new run/work directories.

Next extraction seam:

- Extract remaining clustered-replication dispatch/service ownership or begin moving the other tactic implementations only after this FF partition/scoring/apply seam is committed and stable.

## Seam 9 Update - FF Driver Fanout Tactic Orchestration Extraction

Date: 2026-05-12.

Scope completed:

- Created `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfDriverFanoutReplication.java`.
- Moved FF-driver fanout plan orchestration out of `EditService.java`, including:
  - supported FF primitive checks and unsupported-source messaging
  - FF-driver pre-apply plan preconditions
  - controlled FF placement-target validation
  - controlled FF plan assessment and fallback/baseline admission rules
  - controlled-vs-fallback candidate enumeration and ranking glue
  - FF fallback/baseline `FanOutOptimization` planning hooks
  - `FfReplicationPlanCandidate`
  - `ControlledFfPlanAssessment`
  - `ffDriverFanoutProofData(...)`
- Updated `EditService.planClusteredReplicationCandidate(...)` to delegate FF-specific candidate collection and ranked plan selection to `FfDriverFanoutReplication`.
- Kept generic clustered-replication dispatch, non-FF tactic handling, apply orchestration, certificate construction calls, and fallback `FanOutOptimization` mutation application in `EditService.java`.
- Updated `PlannerDiagnostics` to implement the FF tactic diagnostics bridge while preserving the existing search-summary and rejection-evidence JSON shape.

Intentionally left in `EditService.java`:

- The actual fallback `FanOutOptimization.cutFanOutOfRoutedNet(...)` apply block. It still depends on `ReplicationChangeSet`, `ReplicationApplyPlan`, `SourceSafetyEvidence`, and rollback/certificate wiring that remain service-owned until the clustered-replication service extraction seam.
- Common source safety, plan JSON construction, certificate invocation, route localization, LUT/equivalent/short-cone handling, and final apply/change-set assembly.

Behavior intent:

- Pure movement plus access/import adaptation only.
- Controlled clone remains preferred over fallback when legal.
- `FanOutOptimization` remains tagged as fallback/baseline.
- Plan/apply JSON shape is intended to remain stable.
- No FF scoring thresholds, search limits, fallback rules, or certificate rules were tuned.

Verification:

```powershell
.\gradlew -p java\rw_worker compileJava
```

Result: failed locally because this checkout still has no repo-root `gradlew`.

```powershell
python -c "from pathlib import Path; from tests.integration.test_rw_worker_lifecycle import compile_worker; p=Path('tests/integration/work/editservice_ff_driver_tactic_extract/classes'); p.mkdir(parents=True, exist_ok=True); compile_worker(p); print('javac_compile_ok', p.resolve())"
```

Result: pass. The worker sources compile through the existing integration `javac` path with the installed RapidWright standalone jar.

Requested Python command:

```powershell
python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_recipe_certificates.py tests/unit/test_rw_worker_client.py -q
```

Result: failed immediately because `tests/unit/test_recipe_certificates.py` does not exist in this checkout.

Equivalent existing certificate test command:

```powershell
python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py -q
```

Result: pass, `91 passed, 53 subtests passed`.

Benchmark verification:

```powershell
python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm ff_driver_fanout_replication_v1 --filter ispd16_example2 --max-dcps 1
```

First attempt result: failed before opening a DCP because Vivado exited during startup with `ERROR: [Common 17-356] Failed to install all user apps` and `load_features` failure.

Same command rerun outside the sandbox after escalation:

- Run ID: `20260512T170332801019Z`.
- Status: succeeded.
- Candidate count: 1.
- Promoted: 1.
- Contest-clock Fmax: `107.642626 -> 108.026358 MHz`.
- Delta Fmax: `+0.383732 MHz`.
- Route/hold/pulse fast gate: clean.
- Equivalence: PASS via recipe certificate.

Rejection smoke benchmark:

```powershell
python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm ff_driver_fanout_replication_v1 --filter amd_mini-isp --max-dcps 1
```

Run outside the sandbox after the same Vivado startup failure mode was observed on the ispd16 attempt:

- Run ID: `20260512T171619893269Z`.
- Status: succeeded.
- Candidate count: 1.
- Promoted: 0.
- Plan rejection: `pre_apply_valid_protocol_source`.
- This preserves the expected control/valid-like FF-source rejection behavior.

Cleanup:

- Removed scratch work directories for the successful benchmark runs:
  - `tools/phase6/_work/20260512T170332801019Z`
  - `tools/phase6/_work/20260512T171619893269Z`
- Removed generated DCPs not needed for unresolved evidence:
  - failed in-sandbox ispd16 `official_output.dcp`
  - rejected amd_mini `official_output.dcp`
- Kept the promoted ispd16 `official_output.dcp`/`.edf` under `tools/phase6/outputs/20260512T170332801019Z/...` as the positive benchmark evidence artifact.

Next extraction seam:

- Move the remaining clustered-replication dispatch/apply ownership into a `ClusteredReplicationService` only after this FF tactic seam is committed and stable.

## Seam 10 Update - Non-FF Clustered Replication Tactic Extraction

Date: 2026-05-12.

Scope completed:

- Created `java/rw_worker/src/main/java/com/fpl26/rw/edit/lut/LutCellReplication.java`.
- Created `java/rw_worker/src/main/java/com/fpl26/rw/edit/equivalent/EquivalentDriverRewire.java`.
- Created `java/rw_worker/src/main/java/com/fpl26/rw/edit/shortcone/ShortConeReplication.java`.
- Created `java/rw_worker/src/main/java/com/fpl26/rw/edit/shortcone/ShortConeBuilder.java`.
- Created `java/rw_worker/src/main/java/com/fpl26/rw/edit/shortcone/ShortConeModel.java`.
- Created `java/rw_worker/src/main/java/com/fpl26/rw/edit/shortcone/ShortConeEdge.java` as the short-cone edge carrier split from the monolith.
- Moved LUT-cell replication helpers out of `EditService.java`, including LUT support checks, INIT/input-pin evidence, clone proof, placement-target delegation, and the LUT mutation body.
- Moved equivalent-driver rewire helpers out of `EditService.java`, including equivalent-driver discovery, candidate resolution, structural proof, boundary-pin proof, alternative-net safety wrapping through `NetSafety`, and the mutation body.
- Moved short-cone replication helpers out of `EditService.java`, including cone discovery, topological model/edge carriers, clone/property proof, boundary safety wrapping through `NetSafety`, and the mutation body.
- Added `ReplicationModels.TacticMutationResult` as a shared non-FF tactic return carrier. `EditService.ReplicationChangeSet` remains service-owned and wraps this carrier through `ReplicationChangeSet.fromTacticResult(...)`.
- Kept small compatibility wrappers in `EditService.java` for existing package-private safety tests:
  - `equivalentAlternativeNetSafetyErrorFromFacts(...)`
  - `unsafeShortConeBoundaryNetReasonFromFacts(...)`

Intentionally left in `EditService.java`:

- Generic clustered-replication dispatch and apply orchestration.
- Private `ReplicationApplyPlan` and `ReplicationChangeSet` ownership until the service-dispatch extraction seam.
- Certificate construction calls and shared promotion/evidence wiring.
- FF-specific tactic handling and fallback `FanOutOptimization` apply handling.
- `sourcePhysicalDriverPin(...)` and generic output-pin helpers still used by shared service-owned change-set logic.

Behavior intent:

- Pure movement plus access/import adaptation only.
- No LUT/equivalent/short-cone tactic redesign.
- No FF-specific assumptions imported into non-FF tactic modules.
- Existing evidence keys, certificate shape, and mutation semantics are intended to remain stable.

Verification:

```powershell
.\gradlew -p java\rw_worker compileJava
```

Result: failed locally because this checkout still has no repo-root `gradlew`.

```powershell
python -c "from pathlib import Path; from tests.integration.test_rw_worker_lifecycle import compile_worker; p=Path('tests/integration/work/editservice_non_ff_tactics_extract/classes'); p.mkdir(parents=True, exist_ok=True); compile_worker(p); print('javac_compile_ok', p.resolve())"
```

Result: pass. The worker sources compile through the existing integration `javac` path with the installed RapidWright standalone jar.

Requested Python command:

```powershell
python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_recipe_certificates.py -q
```

Result: failed immediately because `tests/unit/test_recipe_certificates.py` does not exist in this checkout.

Equivalent existing certificate test command:

```powershell
python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py -q
```

Result: pass, `61 passed, 37 subtests passed`.

Next extraction seam:

- Move remaining clustered-replication dispatch/apply ownership into `ClusteredReplicationService` and route-localization ownership into `RouteLocalizationService`.

## Seam 11 Update - EditService Facade Split

Date: 2026-05-12.

Scope completed:

- Created `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`.
- Created `java/rw_worker/src/main/java/com/fpl26/rw/edit/RouteLocalizationService.java`.
- Replaced `EditService.java` with a thin facade that owns:
  - `DcpStore store`
  - `ClusteredReplicationService clusteredReplication`
  - `RouteLocalizationService routeLocalization`
  - `describeShell(...)`
  - `clusteredReplicationPlan(...)`
  - `clusteredReplicationApply(...)`
  - `selectiveRerouteLocalizeUnroute(...)`
- Moved clustered replication plan/apply orchestration into `ClusteredReplicationService`, including:
  - action parameter validation
  - candidate planning and plan JSON assembly
  - common apply orchestration
  - source safety and ECOTools topology preconditions
  - FF/LUT/equivalent/short-cone tactic dispatch
  - certificate and post-mutation evidence wiring
  - fallback `FanOutOptimization` apply handling
  - service-owned `ReplicationApplyPlan`, `ReplicationChangeSet`, `PlannerDiagnostics`, and related internal evidence carriers
- Moved route-localization/selective-unroute ownership into `RouteLocalizationService`, including:
  - `localizeUnroute(...)`
  - branch resolution
  - Vivado logical-pin to RapidWright `SitePinInst` mapping
  - route signatures and selected-branch evidence
  - broad control-scope checks used by route localization
- Kept package-private compatibility wrappers in `EditService.java` for existing Java contract probes that still call `EditService.*ForTest(...)` helpers.

Behavior intent:

- Pure movement plus delegation/access/import adaptation only.
- Public worker-facing `EditService` method names and signatures are unchanged.
- JSON response shape is intended to remain unchanged.
- `DcpStore` ownership and checkpoint loading/saving semantics are unchanged.
- Top-level error handling remains in the delegated service methods with the facade preserving the public entrypoints.

Verification:

```powershell
python -c "from pathlib import Path; from tests.integration.test_rw_worker_lifecycle import compile_worker; p=Path('tests/integration/work/editservice_facade_split/classes'); p.mkdir(parents=True, exist_ok=True); compile_worker(p); print('javac_compile_ok', p.resolve())"
```

Result: pass. The worker sources compile through the existing integration `javac` path with the installed RapidWright standalone jar.

Requested Java command:

```powershell
.\gradlew -p java\rw_worker compileJava
```

Result: failed locally because this checkout still has no repo-root `gradlew`.

Requested Python command:

```powershell
python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py tests/unit/test_recipe_certificates.py -q
```

Result: failed immediately because `tests/unit/test_recipe_certificates.py` does not exist in this checkout.

Equivalent existing certificate test command:

```powershell
python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py tests/unit/test_replication_certificates.py -q
```

Result: pass, `91 passed, 53 subtests passed`.

Benchmark verification:

```powershell
python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm ff_driver_fanout_replication_v1 --filter ispd16_example2 --max-dcps 1
```

First attempt result: failed before opening a DCP because Vivado exited during startup with `ERROR: [Common 17-356] Failed to install all user apps` and `load_features` failure.

Same command rerun outside the sandbox after escalation:

- Run ID: `20260512T175909742541Z`.
- Status: succeeded.
- Candidate count: 1.
- Promoted: 1.
- Contest-clock Fmax delta: `+0.383732 MHz`.
- Equivalence: PASS.
- Route/hold/pulse fast gate: clean.
- Elapsed: `703.304s`.

Cleanup:

- Removed failed in-sandbox startup run copy:
  - `tools/phase6/outputs/20260512T175848239624Z/.../official_output.dcp`
- Removed successful run scratch work directory:
  - `tools/phase6/_work/20260512T175909742541Z`
- Kept promoted ispd16 `official_output.dcp`/`.edf` under `tools/phase6/outputs/20260512T175909742541Z/...` as the positive benchmark evidence artifact.

Next extraction seam:

- Consider moving service-owned `ReplicationApplyPlan`/`ReplicationChangeSet` out of `ClusteredReplicationService` only if future tactic modules need direct shared access. The public facade split is complete.
