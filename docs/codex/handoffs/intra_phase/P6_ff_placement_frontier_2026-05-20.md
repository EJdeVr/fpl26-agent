# P6 FF Placement Frontier Handoff - 2026-05-20

## Scope Completed

Implemented a capped FF placement frontier so FF replication keeps a small set of nondominated placement alternatives per oriented sink partition instead of collapsing to the single best local structural placement before sandbox.

The frontier uses existing evidence only:

- maximize critical-sink distance relief
- maximize predicted route-span relief
- maximize placement quality
- minimize boundary route cost

The change is intended to preserve real tradeoffs for sandbox comparison without reintroducing proof-amount ranking, RapidWright full-design timing, FanOutOptimization fallback timing, or benchmark-specific placement preferences.

## Files Touched

- `configs/action_presets.yaml`
- `schemas/replication_certificate.schema.json`
- `src/fpl26_agent/recipes/clustered_replication.py`
- `src/fpl26_agent/sessions/rw_worker_client.py`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationModels.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/FinalConsiderationSetBuilder.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/PlacementSearch.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/SinkPartitioning.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfControlledCloneApplier.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfDriverFanoutReplication.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfReplicationScoring.java`
- `tests/p6_replication_fixtures.py`
- `tests/integration/test_controller_phase6_replication.py`
- `tests/integration/test_rw_worker_clustered_replication_contract.py`
- `tests/unit/test_action_presets.py`
- `tests/unit/test_clustered_replication.py`
- `tests/unit/test_rw_worker_client.py`
- `tests/unit/test_worker_feature_source.py`

## Implementation Notes

- Added config/schema field `ff_placement_frontier_cap_per_partition`, defaulted to `4` in clustered small/medium presets.
- Added FF frontier diagnostics to `ff_search_summary`, including generated/valid/kept/dominated/cap-drop counts and kept target evidence.
- Added nondominated frontier selection in `FfDriverFanoutReplication`.
- Added an empty-site placement-target side stream for exact controlled FF clone candidates when normal occupied-site search is enabled. This was needed because historical promoting VTR placements were not in the occupied-site candidate stream.
- Added site-level deduplication inside the FF frontier so same-site alternate BEL variants do not consume multiple sandbox slots before distinct placement sites.
- Updated sandbox pool priority fill to allow two priority entries per family, so two nondominated FF placement variants can reach sandbox.

## Tests Run

```powershell
python -m pytest tests/unit/test_action_presets.py tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py tests/unit/test_worker_feature_source.py -q
```

Result:

```text
198 passed, 86 subtests passed
```

Direct Java compile:

```powershell
$env:PYTHONPATH='src'
$jar = python -c "from fpl26_agent.config import discover_rapidwright_jar; print(discover_rapidwright_jar())"
$sources = Get-ChildItem java\rw_worker\src\main\java -Recurse -Filter *.java | ForEach-Object { $_.FullName }
javac -cp $jar -d java\rw_worker\build\classes\java\main $sources
```

Result: passed after running outside the filesystem sandbox because the sandboxed command could not read the RapidWright jar.

## Benchmarks Run

### VTR MCML

Artifact:

```text
tools/phase6/outputs/20260520T121038481923Z/vtr_mcml_2025.1/replicate.clustered.medium/
```

Outcome:

- status: succeeded
- promoted: 0
- reject reason: `clean_topology_no_fmax_gain`
- Fmax delta: `-5.241078 MHz`
- selected edit: FF replication at `SLICE_X57Y87/AFF`
- sandbox mode: `vivado_path_ensemble_rw_exact_delta`
- sandbox jobs: `5` edit candidates + `1` shared no-op
- sandbox path ensemble size: `1`
- sandbox delta for selected FF: `-662.900040 ps`

Important evidence:

- FF frontier generated `128` valid placement candidates and kept `6`.
- The historical promoting-style candidate `SLICE_X57Y81/AFF` entered the final sandbox pool.
- Sandbox measured both `SLICE_X57Y87/AFF` and `SLICE_X57Y81/AFF` at the exact same RW skeleton delay: `8871.399963 ps`.
- Vivado rejected the selected `SLICE_X57Y87/AFF` candidate despite the strong RW skeleton delta.
- FanOutOptimization fallback was not used: `fanout_optimization_fallback_candidates = 0`, `fanout_optimization_fallback_status = not_planned`.

Interpretation:

The frontier fix achieved its direct goal: the old placement family is no longer absent from the sandbox. The remaining VTR failure is that the fixed RW skeleton timing cannot distinguish two FF placement variants that Vivado later treats differently.

### Logicnets JSCL

Artifact:

```text
tools/phase6/outputs/20260520T121733691357Z/logicnets_jscl_2025.1/replicate.clustered.medium/
```

Outcome:

- status: succeeded
- promoted: 0
- reject reason: `large_fanout_boundary_cost_dominates_q_savings`
- Fmax delta: `-24.619838 MHz`
- selected edit: FF replication at `SLICE_X42Y265/AFF`
- sandbox path ensemble size: `18`
- sandbox delta: `-57.699951 ps`
- FF frontier generated `3116`, valid `1740`, kept `70`, dominated drops `112`, cap drops `8`
- FanOutOptimization fallback was not used: `fanout_optimization_fallback_candidates = 0`, `fanout_optimization_fallback_status = not_planned`.

Interpretation:

The benchmark stayed structurally valid but did not promote. This run confirms the frontier can increase FF placement diversity without sandbox infrastructure failures, but it also shows the sandbox timing model can still select an FF edit that Vivado rejects on full signoff.

### Rosetta Regressed ED-Only

Initial attempt against an older preserved regressed DCP failed because that DCP lacked a readable EDIF for RapidWright.

Successful artifact:

```text
tools/phase6/outputs/20260520T122451702734Z/official_output/replicate.clustered.medium/
```

Input:

```text
tools/phase6/outputs/20260519T231242401231Z/rosetta_3d_rendering_regressed_2025_1/replicate.clustered.medium/official_output.dcp
```

Outcome:

- status: succeeded
- promoted: 0
- reject reason: `equivalent_driver_alternative_fanout_growth_dominates_source_relief`
- Fmax delta: `-14.033872 MHz`
- sandbox path ensemble size: `4`
- sandbox jobs: `5` ED candidates + `1` shared no-op
- no-op RW delay: `2736.799957 ps`
- all ED candidates measured `2048.999969 ps`
- sandbox delta: `-687.799988 ps`

Interpretation:

This run is unaffected by the FF frontier change. It confirms the earlier ED limitation remains: the selected ED candidates all collapse to identical RW skeleton timing, so the sandbox cannot distinguish destination burden that Vivado later penalizes.

## Remaining Limitations

- VTR now proves the candidate-frontier problem is fixed for the historical `SLICE_X57Y81/AFF` placement, but not the sandbox model limitation. RW exact skeleton timing ties `SLICE_X57Y87/AFF` and `SLICE_X57Y81/AFF`.
- Logicnets and Rosetta both show the same broader pattern: the sandbox can correctly measure improvement on the fixed old path ensemble while Vivado rejects full-design side effects.
- No benchmark-specific placement preference was added.
- No FanOutOptimization fallback was used in the benchmarked FF runs.

## Suggested Next Bounded Task

Do not keep widening FF search until the sandbox can distinguish placement variants it already sees. The next clean task is to improve sandbox comparison tie handling for equal RW skeleton delays using already-ranked structural order or explicit inconclusive behavior, without adding alternate timing modes or ED/FF-specific timing heuristics.
