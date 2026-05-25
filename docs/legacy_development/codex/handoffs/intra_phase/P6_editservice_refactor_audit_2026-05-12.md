# P6 EditService Refactor Audit - 2026-05-12

## Scope And Sources

- Current HEAD audited: `f534d85 Split EditService facade from edit services`.
- Refactor baseline used for before/after diff: `01748ae Document EditService refactor baseline`.
- Git diff inspected: `01748ae..HEAD -- java/rw_worker/src/main/java/com/fpl26/rw/EditService.java java/rw_worker/src/main/java/com/fpl26/rw/edit`.
- Files inspected:
  - `java/rw_worker/src/main/java/com/fpl26/rw/EditService.java`
  - all files under `java/rw_worker/src/main/java/com/fpl26/rw/edit/`
  - `docs/codex/handoffs/intra_phase/P6_editservice_refactor_baseline_2026-05-12.md`
  - latest ispd16 benchmark artifacts from run `20260512T175909742541Z`

## Ownership After Refactor

- `EditService.java`: public worker facade. Owns the public constructor, `describeShell(...)`, `clusteredReplicationPlan(...)`, `clusteredReplicationApply(...)`, `selectiveRerouteLocalizeUnroute(...)`, and compatibility wrappers for existing Java contract probes.
- `edit/ClusteredReplicationService.java`: clustered replication plan/apply orchestration, action param validation, tactic dispatch, common candidate/certificate assembly, fallback FanOutOptimization apply path, and service-owned apply/change-set carriers.
- `edit/RouteLocalizationService.java`: selective reroute localization/unroute flow, branch resolution, route signatures, Vivado-pin to RapidWright site-pin mapping, and route-local broad-control scope checks.
- `edit/ff/`: FF-driver data-fanout tactic:
  - `FfDriverFanoutReplication.java`
  - `FfSourceClassifier.java`
  - `FfSinkPartitioner.java`
  - `FfBoundaryPlanner.java`
  - `FfControlledCloneApplier.java`
  - `FfReplicationScoring.java`
- `edit/lut/LutCellReplication.java`: LUT-cell clone tactic.
- `edit/equivalent/EquivalentDriverRewire.java`: equivalent-driver rewire tactic.
- `edit/shortcone/`: short-cone tactic and cone model:
  - `ShortConeReplication.java`
  - `ShortConeBuilder.java`
  - `ShortConeModel.java`
  - `ShortConeEdge.java`
- Shared modules:
  - JSON/errors: `EditJson.java`, `EditErrors.java`
  - generic net safety: `NetSafety.java`
  - shared data/contracts: `ReplicationModels.java`, `ReplicationContracts.java`
  - sink recovery: `SinkRecovery.java`
  - placement/geometry: `PlacementSearch.java`
  - boundary evidence: `BoundaryEvidence.java`
  - post-mutation proof: `PostMutationEvidence.java`
  - certificate construction: `ReplicationCertificateBuilder.java`
  - RapidWright route repair evidence: `RouteRepair.java`

## Audit Results

- `EditService.java` is now a thin facade and still exposes the same worker-facing public methods.
- Clustered replication plan/apply dispatch lives in `ClusteredReplicationService`.
- Route localization lives in `RouteLocalizationService`.
- FF-driver logic is under `edit/ff/`.
- LUT, equivalent-driver, and short-cone tactic code is under tactic-specific packages.
- Shared proof/evidence code is centralized in the shared `edit` modules rather than duplicated across tactic packages.
- Shared helpers are mostly tactic-neutral. Two intentional schema/evidence compatibility cases remain:
  - `PostMutationEvidence` still knows FF INIT defaults for post-apply replica evidence.
  - `ReplicationCertificateBuilder` still emits FF-specific optional proof keys when planner score evidence contains them.
- Plan/apply JSON shape was checked against the earlier positive ispd16 run `20260512T170332801019Z`; recursive key sets matched for both plan and apply JSON:
  - plan keys: unchanged
  - apply keys: unchanged
- The latest post-refactor ispd16 run `20260512T175909742541Z` promoted a clean FF-driver candidate:
  - Fmax delta: `+0.383732 MHz`
  - equivalence: PASS
  - route/hold/pulse fast gate: clean

## Verification

Requested Java command:

```powershell
.\gradlew -p java\rw_worker compileJava
```

Result: failed because this checkout has no repo-root `gradlew`.

Worker compile fallback:

```powershell
python -c "from pathlib import Path; from tests.integration.test_rw_worker_lifecycle import compile_worker; p=Path('tests/integration/work/editservice_audit/classes'); p.mkdir(parents=True, exist_ok=True); compile_worker(p); print('javac_compile_ok', p.resolve())"
```

Result: pass.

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

Additional Java contract probe:

```powershell
python -m pytest tests/integration/test_rw_worker_clustered_replication_contract.py -q
```

Result: pass, `11 passed, 1 skipped, 13 subtests passed`.

Benchmark:

- Not rerun during this audit because it was already run after the final facade extraction.
- Latest post-extraction run inspected: `20260512T175909742541Z`.
- Status: succeeded, `1` candidate, `1` promoted, equivalence PASS, route/hold/pulse clean.

## Remaining Cleanup Items

- `ClusteredReplicationService.java` is still large because it owns private `ReplicationApplyPlan`, `ReplicationChangeSet`, `PlannerDiagnostics`, and common apply/certificate wiring. This is acceptable after the pure movement pass; extract those only when future tactic modules need direct shared access.
- `CheckpointIdentityRequest` exists separately in `ClusteredReplicationService` and `RouteLocalizationService`. It can be shared later, but keeping local copies avoids changing behavior during the facade split.
- Source-shape tests in `tests/unit/test_worker_feature_source.py` still inspect old monolithic `EditService.java` internals; those tests should be updated separately if they are kept as source-shape guards.
