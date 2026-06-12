# Chunk 1 Prompt: RapidWright Internal Evidence

You are implementing **chunk 1** of the feature-enrichment work for `fpl26-agent`. This chunk must make the Java RapidWright worker compute the missing internal evidence blocks per candidate group:

```text
worst_path_structure
critical_net_reuse
```

This chunk is not responsible for the final LLM-facing prompt projection. It must, however, produce correct internal RapidWright enrichment artifacts that later chunks can validate, merge, cache, and project. A field merely existing is not enough: the values must be traceable to the current worst seed path and covered seed paths, must be calculated from the intended RapidWright/Vivado evidence, and must make physical/timing sense.

Do not handwave failures into broad `unavailable`, `could_not_calculate`, or zero buckets unless the zero/default case is explicitly valid and can be explained from the input data. Prefer fail-fast validation for malformed inputs. If a design object is genuinely absent in RapidWright, record a precise diagnostic internally if the existing enrichment style supports it, but do not silently hide implementation mistakes.

## First Read

Before editing, read these files in this order:

1. `AGENTS.md`
   - Follow the architecture and testing contract.
   - Keep changes scoped to current runtime code.
   - Do not edit legacy docs or generated benchmark output.

2. `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupEnrichmentEngine.java`
   - This is the owner for this chunk.
   - It already maps groups, selects `worstSeedPath`, computes `worst_path_geometry`, computes `worst_path_routing`, computes route branches, computes fanout, and computes overlap.
   - Add the new computations here; do not create a parallel enrichment flow.

3. `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupModels.java`
   - Extend `SeedPathInput`.
   - Add result models for the new evidence.
   - Extend `CandidateGroupEnrichmentResult` with lists parallel to `groups`.

4. `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupInputParser.java`
   - Parse new covered seed path fields from `covered_seed_paths[]`.

5. `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupJsonWriter.java`
   - Emit the two new blocks in each enrichment group.

6. `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupMapper.java`
   - Reuse `cellNameFromPin(...)`, `coordinateFromTile(...)`, `tileKey(...)`, and existing resolved maps.
   - Do not duplicate pin/cell name parsing logic unless a helper needs to be promoted.

7. `java/rw_worker/src/main/java/com/fpl26/rw/FanoutFeatureService.java`
   - Reuse or extract its sink/load geometry mechanics for net load bbox/spread.
   - Do not reimplement a separate fanout/load scan with subtly different behavior.

8. `java/rw_worker/src/main/java/com/fpl26/rw/DcpAnalysisCache.java`
   - Use `analysisCache.cellByName(...)` and `analysisCache.netByName(...)` for lookups.
   - Preserve analysis cache metrics behavior.

9. `src/fpl26_agent/features/enrichment/rapidwright_mapping.py`
   - Read how `covered_seed_paths` are built and what fields already exist.
   - In particular, `_representative_seed_path_payload(...)` emits `ordered_pins`, `ordered_cells`, `ordered_nets`, `net_source_pins`, and `net_sink_pins`.

10. `src/fpl26_agent/features/extraction.py`
    - Understand where RapidWright enrichment artifacts flow into the production benchmark wrapper.

11. `tools/benchmark/run_recipe_portfolio_benchmark.py`
    - This chunk must be validated through this production wrapper.

## Online Documentation To Verify First

Use current RapidWright Javadocs before implementing. Confirm method names/signatures against the version available in this workspace if the local dependency differs.

Required references:

- `Design.getCell(String)`:
  https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/Design.html

- `Cell.getType()`, `Cell.getBEL()`, `Cell.getBELName()`, `Cell.getSite()`, `Cell.getTile()`:
  https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/Cell.html

- `BEL.isLUT()`, `BEL.isFF()`, `BEL.isCarry()`:
  https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/BEL.html

- `Net.getFanOut()`, `Net.getSinkPins()`:
  https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/Net.html

- `SitePinInst.getTile()`:
  https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/SitePinInst.html

- `Tile.getColumn()`, `Tile.getRow()`:
  https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/Tile.html

The relevant documented behavior to rely on:

- A RapidWright `Cell` corresponds to a logical leaf cell and maps to a physical BEL.
- `Cell.getType()` returns the Unisim/EDIF cell type.
- `Cell.getBEL()` returns the BEL object when placed, and `Cell.getBELName()` returns the BEL name.
- `Cell.getTile()` returns the tile where the cell is placed.
- `BEL.isLUT()`, `BEL.isFF()`, and `BEL.isCarry()` directly classify common SLICE BEL categories.
- `Net.getFanOut()` returns fanout.
- `Net.getSinkPins()` returns sink pins only, not source pins.
- `SitePinInst.getTile()` returns the tile where that site pin resides.
- `Tile.getColumn()` and `Tile.getRow()` return absolute tile coordinates.

## Required Internal Output

Each candidate group in the RapidWright enrichment JSON must contain:

```json
"worst_path_structure": {
  "cell_type_counts": {
    "lut": 0,
    "ff": 0,
    "carry": 0,
    "dsp": 0,
    "bram": 0,
    "uram": 0,
    "srl": 0,
    "muxf": 0,
    "other": 0
  },
  "longest_lut_chain": 0,
  "longest_carry_chain": 0,
  "hard_block_counts_on_path": {
    "dsp": 0,
    "bram": 0,
    "uram": 0
  },
  "startpoint_cell_type": "ff",
  "endpoint_cell_type": "ff"
}
```

and:

```json
"critical_net_reuse": {
  "top_net_path_fraction": 0.0,
  "top_net_fanout": 0,
  "top_net_load_bbox_tiles": {
    "xmin": 0,
    "xmax": 0,
    "ymin": 0,
    "ymax": 0
  },
  "top_net_load_spread_tiles": 0
}
```

The internal bbox may use existing Java `BBox` keys (`xmin`, `xmax`, `ymin`, `ymax`). Later chunks can normalize to the final LLM-facing `min_x`, `max_x`, `min_y`, `max_y`.

## Work Item 1: Extend Seed Path Input

Current `SeedPathInput` parses fields needed for geometry/routing. Extend it to include:

```text
orderedNets
netSourcePins
netSinkPins
```

Parse these from:

```text
covered_seed_paths[].ordered_nets
covered_seed_paths[].net_source_pins
covered_seed_paths[].net_sink_pins
```

Those fields already exist on the Python side. This is not new data collection.

Rules:

- `ordered_nets` should be required for this chunk unless there is a concrete compatibility reason to support old artifacts.
- If `net_source_pins` and `net_sink_pins` are parsed, validate that their lengths match `ordered_nets` when present.
- Do not infer nets from route branches for `critical_net_reuse`; route branch observations are capped and may not cover all covered seed paths.
- Keep constructor validation strict. A malformed covered seed path should fail feature extraction rather than produce misleading zeros.

## Work Item 2: Add WorstPathStructureService

Add a modular helper, for example:

```java
final class WorstPathStructureService {
    WorstPathStructureResult compute(
        Design design,
        DcpAnalysisCache analysisCache,
        GroupMapping group,
        SeedPathInput worstSeedPath
    ) { ... }
}
```

Call it from `CandidateGroupEnrichmentEngine` immediately after selecting `worstSeedPath`, alongside `geometryService.computeForSeedPath(...)` and `routeBranchService.computeWorstPathRoute(...)`.

### Data Source

Use:

```text
worstSeedPath.orderedPins
```

Do not use:

```text
routeBranches.branches
routeBranchObservations
branch walking
Vivado re-query
```

Reason: ordered timing pins represent the actual current worst timing path structure. Route branch evidence is physical-route support evidence and can be capped, sorted, or incomplete for structural logic classification.

### Ordered Cell Derivation

Derive timing-path cell sequence by:

1. Iterating `worstSeedPath.orderedPins`.
2. Calling `CandidateGroupMapper.cellNameFromPin(pinName)`.
3. Dropping null/blank cell names.
4. Preserving path order.
5. Deduplicating adjacent repeated cell names so multiple pins on the same primitive do not inflate counts or chains.

Do not globally deduplicate non-adjacent cell names unless you prove repeated non-adjacent occurrences are impossible or meaningless. A timing path should normally not revisit a cell, but adjacent dedupe is the safe minimum that prevents pin-level inflation.

Resolve each cell:

1. Try `group.resolvedCellsByName.get(cellName)`.
2. Fall back to `analysisCache.cellByName(design, cellName)`.
3. If still missing, classify as `other` only if the path pin is syntactically a cell pin but RapidWright cannot resolve it. Consider adding a precise diagnostic if the local style supports it.

### Classification

Implement one shared classifier for this service. If useful, also reuse it later from `PlacementGeometryService` in a separate cleanup, but do not refactor unrelated behavior too broadly in this chunk.

Classification priority must be deterministic:

```text
dsp   -> type/site/BEL contains DSP
bram  -> type/site/BEL contains RAMB, BRAM, or FIFO
uram  -> type/site/BEL contains URAM
carry -> BEL.isCarry() or type/site/BEL contains CARRY
srl   -> type contains SRL
muxf  -> type/site/BEL contains MUXF
lut   -> BEL.isLUT() or type/site/BEL contains LUT
ff    -> BEL.isFF() or type starts with FD
other -> fallback
```

Use multiple evidence strings:

- `cell.getType()`
- `cell.getBELName()`
- `cell.getBEL().getName()` or `cell.getBEL().getBELType()` if useful and available
- `cell.getSite().getSiteTypeEnum().name()` when available

Handle nulls explicitly. Do not let null type/BEL/site crash unless the object state violates a required invariant. The fallback category for an otherwise resolved but unfamiliar primitive is `other`.

### Statistics

Compute:

- `cell_type_counts`: count every ordered adjacent-deduped cell by classification.
- `longest_lut_chain`: longest consecutive run of `lut` classifications in the ordered cell sequence.
- `longest_carry_chain`: longest consecutive run of `carry` classifications.
- `hard_block_counts_on_path`: counts for `dsp`, `bram`, `uram`.
- `startpoint_cell_type`: classify the cell from `worstSeedPath.timingStartpointPin`.
- `endpoint_cell_type`: classify the cell from `worstSeedPath.timingEndpointPin`.

Be careful that FF endpoints should not be counted as LUT-chain cells. The chain metrics are based on the ordered classified cell sequence, so if start/end FFs appear in `orderedPins`, they should naturally break LUT/carry runs.

## Work Item 3: Add CriticalNetReuseService

Add a modular helper, for example:

```java
final class CriticalNetReuseService {
    CriticalNetReuseResult compute(
        Design design,
        DcpAnalysisCache analysisCache,
        GroupMapping group,
        EnrichmentOptions options
    ) { ... }
}
```

Call it from `CandidateGroupEnrichmentEngine` once per group.

### Data Source

Use:

```text
group.input.coveredSeedPaths[].orderedNets
```

Do not use:

```text
routeBranches.branches
route_branch_details
FanoutResult.topHotNets
```

Reasons:

- Route branches are capped by evaluation and emit limits.
- `FanoutResult.topHotNets` is filtered by high-fanout threshold and emitted cap.
- This field asks for the most repeated critical net across covered seed paths, not the hottest high-fanout net that survived another feature extractor.

### Net Selection

For every covered seed path:

1. Read `orderedNets`.
2. Deduplicate nets within that path so a net contributes at most once per path.
3. Count path appearances per net.
4. Resolve candidate nets through `analysisCache.netByName(design, netName)`.
5. Compute fanout via `net.getFanOut()`.

Select top net by:

1. descending path appearance count
2. descending `fanout`
3. ascending stable net name

`top_net_path_fraction` is:

```text
topNetPathCount / coveredSeedPathCount
```

If no covered seed path has any ordered net, or no candidate net resolves, emit the explicit zero/default result:

```json
{
  "top_net_path_fraction": 0.0,
  "top_net_fanout": 0,
  "top_net_load_bbox_tiles": {"xmin": 0, "xmax": 0, "ymin": 0, "ymax": 0},
  "top_net_load_spread_tiles": 0
}
```

This zero/default is acceptable only for truly empty/unresolved input. It is not acceptable as a catch-all for implementation errors.

### Load Geometry

Compute load geometry from the selected net:

1. `net.getSinkPins()`
2. For each sink pin, `sinkPin.getTile()`
3. For each tile, use `tile.getColumn()` and `tile.getRow()`
4. Accumulate bbox:
   - `xmin`
   - `xmax`
   - `ymin`
   - `ymax`

Reuse or extract the existing mechanics from `FanoutFeatureService.computeHotNetEvidence(...)`:

- sink scan limit
- unresolved load handling
- bbox accumulation
- exact/sampled status if kept internally

Prefer extracting a small shared helper, for example:

```java
final class LoadGeometryService {
    LoadGeometryResult compute(Net net, int maxSinkPins) { ... }
}
```

Then update `FanoutFeatureService` to use it. This prevents two implementations of the same sink bbox logic.

Use `options.maxHotNetSinkPins` as the scan cap unless you add and justify a dedicated option. Avoid adding new config unless necessary.

For `top_net_load_spread_tiles`, use Manhattan bbox span:

```text
(xmax - xmin) + (ymax - ymin)
```

Reason: existing geometry features reason in tile-space Manhattan distances (`PlacementGeometryService.manhattanDistance(...)`), so this scalar is comparable to other placement/routing numbers.

If the selected net has zero resolved sink tiles but nonzero fanout, do not silently report a compact zero bbox as though it were real. Either:

- fail with a clear exception if this violates expected RapidWright behavior for placed/routed DCPs, or
- emit an internal diagnostic and a documented zero/default only if existing feature extraction style requires non-fatal handling.

The preferred behavior is strict: a selected resolved net with sinks but no load tiles should be treated as suspicious and investigated.

## Work Item 4: Extend Models And JSON Writer

In `CandidateGroupModels.java`, add result classes such as:

```text
WorstPathStructureResult
CriticalNetReuseResult
LoadGeometryResult
CellTypeCounts
```

Keep them small and immutable where practical, following local Java style.

Extend `CandidateGroupEnrichmentResult` with:

```text
List<WorstPathStructureResult> worstPathStructures
List<CriticalNetReuseResult> criticalNetReuseResults
```

These lists must be parallel to:

```text
groups
geometries
worstPathGeometries
routeBranchResults
worstPathRouteResults
fanoutResults
overlapResults
```

In `CandidateGroupJsonWriter.appendEnrichmentGroup(...)`, emit:

```text
worst_path_structure
critical_net_reuse
```

Placement:

- `worst_path_structure` should be a sibling after `worst_path_geometry` or immediately after `worst_path_routing`; exact internal order is less important than stable output.
- `critical_net_reuse` should be a sibling near `fanout` or route branch evidence. Later chunks will project it into final `group_routing.critical_net_reuse`.

Keep internal `source`, diagnostics, scan status, and limits only if they are useful for artifact inspection. Later projection will strip them, but this chunk's artifact should be sufficiently inspectable to verify values.

## Work Item 5: Schema Version

Because the RapidWright enrichment JSON contract changes, bump:

```text
CandidateGroupConstants.ENRICHMENT_SCHEMA_VERSION
```

Use a new version string that clearly indicates the enrichment payload is no longer the same contract, for example:

```text
rapidwright_enrichment_v2
```

Later Python chunks must update `RAPIDWRIGHT_ENRICHMENT_SCHEMA` to match. In this chunk, if Python validation still expects v1 and therefore the production benchmark fails before Python is updated, you must either:

- include the minimal matching Python schema constant update needed for the benchmark wrapper to consume the artifact, or
- explicitly keep the schema version unchanged and document why this chunk is intentionally internal-only.

Preferred: update the Java schema and the Python schema constant together if needed for the benchmark to run end-to-end.

## Caveats

- Do not walk timing branches again to classify logic. The path pins already exist.
- Do not use emitted route branch evidence for net recurrence. It is capped and sorted for route evidence.
- Do not use `top_hot_nets` for `critical_net_reuse`. High-fanout filtering is not recurrence.
- Do not treat `from_count` or `to_count` as top-source/top-endpoint dominance. That belongs to a later Python projection chunk.
- Do not add broad "unavailable" fields unless a current local contract genuinely requires them.
- Do not mask malformed payloads. If `covered_seed_paths[].ordered_nets` is required and absent, fail clearly.
- Do not degrade existing `fanout`, `route_branches`, `worst_path_geometry`, or `worst_path_routing` output.
- Do not let load geometry helper extraction change existing `FanoutFeatureService` semantics without verifying before/after artifact values.
- Preserve cache metric behavior by using `DcpAnalysisCache` for cell/net lookups.

## Verification Requirements

You must verify both existence and correctness of the new values.

Minimum local verification:

1. Compile Java worker.
2. Run any existing Java/worker compile command used by this repo.
3. Run a production benchmark wrapper that exercises feature extraction.

Use a real benchmark through the production wrapper, not a hand-built main method:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --runtime loop --planner scripted --filter vexriscv_re-place_2025.1 --scenarios physopt.design --max-dcps 1 --max-iterations 1 --compile-worker always
```

If Vivado/RapidWright/DCPs are unavailable in the environment, report that as an environment blocker. Do not claim real benchmark validation from a dry run.

After the benchmark, inspect the produced RapidWright enrichment artifact under the benchmark output directory. Confirm every emitted candidate group has:

```text
worst_path_structure
critical_net_reuse
```

Then verify final values, not just keys:

- `cell_type_counts` sum should equal the number of ordered adjacent-deduped worst-path cells used by `WorstPathStructureService`.
- `hard_block_counts_on_path` should equal the subset of `cell_type_counts` for `dsp`, `bram`, and `uram`.
- `longest_lut_chain` should be no larger than `cell_type_counts.lut`.
- `longest_carry_chain` should be no larger than `cell_type_counts.carry`.
- `startpoint_cell_type` should match the RapidWright classification of `timing_startpoint_pin`'s cell.
- `endpoint_cell_type` should match the RapidWright classification of `timing_endpoint_pin`'s cell.
- `top_net_path_fraction` should equal `topNetPathCount / coveredSeedPathCount`.
- `top_net_fanout` should equal `Net.getFanOut()` for the selected repeated net.
- `top_net_load_bbox_tiles` should enclose all inspected resolved sink pin tiles for the selected repeated net.
- `top_net_load_spread_tiles` should equal `(xmax - xmin) + (ymax - ymin)`.

If you extract a shared load-geometry helper and modify `FanoutFeatureService`, compare at least one benchmark artifact's existing fanout/load fields before and after, or otherwise prove from code that the output semantics are unchanged.

## Exit Criteria

This chunk is complete only when:

- Java compiles.
- The production benchmark wrapper runs far enough to produce RapidWright enrichment artifacts.
- Every candidate group in the enrichment artifact includes `worst_path_structure`.
- Every candidate group in the enrichment artifact includes `critical_net_reuse`.
- The new values are manually or programmatically checked against their source data.
- Existing enrichment fields still appear and retain their meaning.
- Any schema version changes needed for production benchmark execution are made consistently.
- No errors are hidden behind vague unavailable/default buckets.

Do not continue into the final LLM projection work in this chunk. That is chunk 3.
