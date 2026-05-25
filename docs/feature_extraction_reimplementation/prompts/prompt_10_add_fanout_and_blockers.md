Prompt 10

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

## Add Fanout And Blockers

Implement Prompt 10 from `docs/feature_extraction_reimplementation/implementation_plan.md`: add candidate-group fanout/load evidence and blocker/property evidence to the production feature extraction path.

This prompt depends on Prompts 1 through 9. If the production contracts, feature extraction benchmark, Vivado critical-path export, candidate group builder, Vivado selector validation, Vivado path-group validation, minimal global context, RapidWright mapping bridge, RapidWright placement geometry, or RapidWright route branches are missing, stop and report that the prerequisite prompt work is incomplete. Do not create a parallel feature extraction path, benchmark-only collector, or new schema family.

Do not run the full recipe portfolio benchmark. Do not run the full unit-test suite. Do not inspect broad test suites. Use focused compile checks and the feature extraction benchmark artifact as proof.

## What This Prompt Is For

Earlier prompts made Vivado responsible for timing-critical candidate group discovery and validation, then used RapidWright for mapping, placement geometry, and route-branch evidence. This prompt adds the evidence needed for high-fanout load reasoning, critical-cell style reasoning, critical-pin safety, restructuring safety, and optimization blocker awareness.

After this prompt:

- Each emitted candidate path group has a real `fanout` object.
- Each emitted candidate path group has a real `blockers` object.
- The same production RapidWright enrichment method from Prompts 7 through 9 computes fanout/load geometry for candidate-group nets.
- A Vivado-backed blocker collection path queries the relevant properties on candidate-group cells/nets/pins.
- `rapidwright_enrichment.json` contains fanout diagnostics and any detailed private load geometry needed for inspection.
- The benchmark writes updated `candidate_path_group_snapshot.json`, `global_context.json` where appropriate, and `final_feature_extraction.json`.

Do not implement Vivado congestion parsing, RapidWright route-pressure windows, congestion/pressure overlap, branch splitting, cross-group context, derived evidence flags, LLM decision output, or physopt execution in this prompt.

Do not introduce runtime code or artifact names that contain implementation-sequence wording such as `phase`. Production code should be named by concepts such as candidate groups, fanout evidence, blocker properties, and RapidWright enrichment.

## Relevant Context

Preserve these architecture constraints from `context.md`:

- One target device and one target clock domain are assumed.
- Vivado owns timing truth and Vivado path-group semantics.
- Vivado identifies what is timing-important.
- RapidWright explains what Vivado-identified timing-critical candidate groups physically look like.
- RapidWright must not decide criticality and must not replace Vivado timing.
- Candidate path groups are deterministic, bounded sets of setup timing paths in the target clock that share an exact canonical selector.
- Candidate group IDs are stable hashes of canonical selector JSON and must not depend on current rank.
- `generated_vivado_path_group_name` equals `candidate_group_id`.
- The snapshot contains top-K first-class `candidate_path_groups` in current criticality order.
- Do not split the snapshot into `anchor_candidate_group` and `related_candidate_groups`.
- Do not compute all-vs-all cross-group context in this prompt.
- Do not emit root-cause labels, action recommendations, action scores, or legacy flat feature fields.
- Do not send full netlists, all paths, all constraints, full PIP dumps, or all high-fanout nets.

RapidWright's final responsibilities include placement geometry, route geometry, detour metrics, fanout/load spread, route-pressure proxy, cross-group physical overlap, hard-block endpoint context, and local site headroom. This prompt owns the fanout/load spread subset. Vivado should own blocker properties where they are Vivado design properties.

The per-candidate group snapshot shape remains:

```json
{
  "candidate_group_id": "pg_13af0e919c",
  "generated_vivado_path_group_name": "pg_13af0e919c",
  "original_vivado_clock_group": "clk_fpl26contest",
  "current_rank": 1,
  "contains_current_absolute_worst_path": true,
  "selector": {},
  "timing": {},
  "geometry": {},
  "route_branches": [],
  "fanout": {},
  "congestion_and_pressure_overlap": {},
  "blockers": {},
  "derived_evidence_flags": {}
}
```

This prompt fills `fanout` and `blockers` with real evidence. Leave `congestion_and_pressure_overlap`, `cross_group_context`, and `derived_evidence_flags` unchanged, empty, or explicitly not computed according to the existing contracts.

## Fanout Contract

`context.md` defines per-group fanout as RapidWright connectivity/load geometry:

```json
"fanout": {
  "source": "RapidWright netlist/connectivity",
  "hot_net_count": 1,
  "max_fanout": 206,
  "sink_cluster_score_max": 0.37,
  "top_hot_nets": [
    {
      "net": "isp_int/skidbuffer2_inst/skid_tvalid",
      "fanout": 206,
      "load_bbox_area_tiles2": 9800,
      "critical_group_coverage": 4,
      "driver_to_load_centroid_distance_tiles": 44
    }
  ]
}
```

Preserve these field meanings:

- `source`: `"RapidWright netlist/connectivity"` for computed fanout evidence.
- `hot_net_count`: number of candidate-group nets considered hot according to the configured high-fanout threshold, excluding clock-like nets unless the existing contract explicitly includes them.
- `max_fanout`: maximum fanout among candidate-group nets considered by this group.
- `sink_cluster_score_max`: maximum deterministic sink-cluster spread/separability score among the group's hot nets. Keep it finite and bounded to `[0.0, 1.0]`.
- `top_hot_nets`: bounded deterministic list of the highest-value high-fanout nets in the group.
- `top_hot_nets[].net`: net name.
- `top_hot_nets[].fanout`: RapidWright net fanout.
- `top_hot_nets[].load_bbox_area_tiles2`: area of the bbox covering resolved load/sink tiles for that net, using `(xmax - xmin + 1) * (ymax - ymin + 1)`.
- `top_hot_nets[].critical_group_coverage`: number of captured/validated candidate-group timing paths or branches using this net.
- `top_hot_nets[].driver_to_load_centroid_distance_tiles`: Manhattan distance from the resolved driver/source tile to the centroid of resolved load/sink tiles.

Fanout evidence is not a root-cause label. It is evidence that later LLM reasoning can use for `critical_cell_opt` when high fanout, wide load bbox, high route delay on a high-fanout net, or shared source/net evidence appears. It can also inform `restruct_opt` and `critical_pin_opt` safety through blockers, but this prompt must not recommend actions.

## Fanout Calculations To Preserve

Compute fanout for candidate-group nets, not for arbitrary RapidWright critical paths.

Required calculation details:

- Use the candidate group's captured/validated timing paths and route branches from earlier prompts to determine which nets belong to the group.
- Prefer nets that appear in the group's `route_branches`; fall back to ordered nets from the candidate-group path records only when route-branch evidence is unavailable and the net resolves unambiguously.
- Use RapidWright `Net.getFanOut()` or a verified equivalent for fanout.
- Use RapidWright `Net.getSinkPins()` or a verified equivalent to collect load locations.
- Use RapidWright source pin/source tile APIs or the source pin resolved by the Prompt 7 mapping bridge for the driver location.
- Compute load bbox from resolved sink/load tiles. If no sink tiles resolve, mark load geometry unavailable for that hot net instead of fabricating an area.
- Compute load bbox area with inclusive tile coordinates: `(xmax - xmin + 1) * (ymax - ymin + 1)`.
- Compute load centroid as the average x/y coordinate of resolved sink/load tiles. Name it only in private diagnostics if needed; the LLM-facing fanout object uses `driver_to_load_centroid_distance_tiles`, not a naked centroid.
- Compute `driver_to_load_centroid_distance_tiles` as Manhattan distance from the driver/source tile to the load centroid. If the implementation stores fractional centroid coordinates, use a deterministic rounding policy and document it.
- Reuse or refactor the existing deterministic `sinkClusterScore` logic in `TimingGraphService` if it remains appropriate. It already describes a pure-geometry split of placed sink tile locations into two deterministic clusters seeded by farthest-apart tiles, then normalizes centroid separation with balance and compactness penalties to `[0.0, 1.0]`.
- Do not emit all high-fanout nets. Sort deterministically and cap the `top_hot_nets` list.
- Recommended sort for `top_hot_nets`: higher `critical_group_coverage`, then higher `fanout`, then larger `load_bbox_area_tiles2`, then net name.
- Keep detailed unresolved-load diagnostics in `rapidwright_enrichment.json`, not in the LLM snapshot.

High-fanout threshold:

- Use the existing feature extraction configuration if it has `high_fanout_min`.
- If the new feature extraction benchmark has its own config surface, keep the threshold configurable rather than hard-coded.
- Do not hide the threshold. Include it in `rapidwright_enrichment.json` diagnostics or benchmark metadata so results are reproducible.

## Blocker Contract

`context.md` defines per-group blockers as Vivado properties plus RapidWright object metadata where available:

```json
"blockers": {
  "source": "Vivado properties + RapidWright object metadata",
  "dont_touch_cells": 0,
  "mark_debug_nets": 0,
  "lock_pins_luts": 2,
  "loc_fixed_cells": 1,
  "bel_fixed_cells": 0,
  "pblocks_overlapped": [
    "pblock_compute"
  ]
}
```

Preserve these field meanings:

- `source`: `"Vivado properties + RapidWright object metadata"` when computed.
- `dont_touch_cells`: count of candidate-group cells with `DONT_TOUCH` set/true.
- `mark_debug_nets`: count of candidate-group nets with `MARK_DEBUG` set/true.
- `lock_pins_luts`: count of candidate-group LUT cells with a non-empty `LOCK_PINS` property.
- `loc_fixed_cells`: count of candidate-group cells with fixed LOC placement according to a verified Vivado property such as `IS_LOC_FIXED`.
- `bel_fixed_cells`: count of candidate-group cells with fixed BEL placement according to a verified Vivado property such as `IS_BEL_FIXED`.
- `pblocks_overlapped`: bounded deterministic list of pblocks that overlap candidate-group cells or candidate-group geometry when this can be queried reliably.

The final architecture also has global fields:

```json
"global_fanout_context": {
  "source": "RapidWright netlist/connectivity",
  "num_nets_fanout_gt_100": 17,
  "num_nets_fanout_gt_500": 2,
  "top_high_fanout_nets": [
    {
      "net": "u_top/u_ctrl/enable_all",
      "fanout": 942,
      "load_bbox_area_tiles2": 38422,
      "appears_in_critical_sample": true
    }
  ]
}
```

and:

```json
"optimization_blockers": {
  "source": "Vivado properties + RapidWright DCP metadata where available",
  "dont_touch_objects_in_target_clock": 12,
  "mark_debug_objects_in_target_clock": 31,
  "lock_pins_luts_in_target_clock": 88,
  "loc_fixed_cells_in_target_clock": 18,
  "bel_fixed_cells_in_target_clock": 6,
  "num_pblocks_touching_target_clock_logic": 2
}
```

This prompt should update these global fields only if it can do so with real source-backed, honestly scoped data. If true target-clock membership is not robustly available, keep explicit scope/status fields and do not silently substitute whole-design counts under `*_in_target_clock` names. The per-group `fanout` and `blockers` objects are the required deliverables.

## Blocker Collection Rules

Use Vivado for Vivado properties:

- Query `DONT_TOUCH` on candidate-group cells.
- Query `MARK_DEBUG` on candidate-group nets.
- Query `LOCK_PINS` on candidate-group LUT cells.
- Query fixed placement using verified properties such as `IS_LOC_FIXED` and `IS_BEL_FIXED`.
- Query pblocks only if the repository can do it reliably with the current open checkpoint. If pblock overlap is not reliable in this prompt, emit an explicit unavailable status in the enrichment diagnostics and use an empty list only when that means "queried and none found."

Important blocker details from `context.md`:

- These fields are safety/evidence fields, not deterministic action blockers.
- They help later reasoning about `critical_pin_opt`, `restruct_opt`, `critical_cell_opt`, and safety.
- `LOCK_PINS` count matters because locked LUT pins can limit critical-pin optimization.
- `DONT_TOUCH` and `MARK_DEBUG` counts matter because optimization may be constrained.
- LOC/BEL fixed cells matter because placement optimization may have limited freedom.

Also add logic/pin context if it is not already present and the source is reliable:

- LUT count for candidate-group logic.
- LUT input-size histogram.
- late-arriving LUT input examples only if Vivado export supports it with verified source fields.
- `LOCK_PINS` count.
- `DONT_TOUCH` and `MARK_DEBUG` counts.

If the schema from Prompt 1 does not yet have a place for LUT count, LUT input histogram, or late-arriving LUT input examples, add a small explicit subobject under `blockers` or a clearly named `logic_pin_context` only if that fits the established contract without broad schema churn. Do not invent a root-cause section.

## Required Reading

Read only the relevant parts:

- `AGENTS.md`: project objective, Vivado/RapidWright authority split, persistent sessions, checkpoint ownership, and working rules.
- `docs/feature_extraction_reimplementation/implementation_plan.md`: item 10 only, plus adjacent items 9 and 11 so you respect the boundary.
- `docs/feature_extraction_reimplementation/context.md`: authority split, global fanout/blocker fields, per-group `fanout`, per-group `blockers`, recipe-relevant evidence table, fanout/blocker implementation notes, and do/do-not list.
- `docs/feature_extraction_reimplementation/prompts/prompt_06_add_minimal_global_context.md`: current global fanout/blocker placeholders and scoping cautions.
- `docs/feature_extraction_reimplementation/prompts/prompt_09_add_rapidwright_route_branches.md`: current route branch output, which is the best starting point for group fanout nets.
- `java/rw_worker/src/main/java/com/fpl26/rw/TimingGraphService.java`: existing fanout, hot-net, and sink-cluster helper logic.
- `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupFeatureService.java` if Prompt 7 created it: production candidate-group enrichment service to extend.
- `src/fpl26_agent/sessions/vivado_session.py`: repository pattern for running bounded Tcl through persistent Vivado sessions.
- `tools/feature_extraction/feature_extraction_benchmark.py`: benchmark artifact flow that must write updated `rapidwright_enrichment.json`, `candidate_path_group_snapshot.json`, `global_context.json` where appropriate, and `final_feature_extraction.json`.

Useful only if blocked:

- `src/fpl26_agent/features/global_context.py` if Prompt 6 created it.
- `src/fpl26_agent/features/rapidwright_mapping.py` or the RapidWright enrichment module created by earlier prompts.
- Schema files from Prompt 1 if `fanout` or `blockers` fields are too narrow.

Keep changes limited to the files required for this prompt. If you need to touch an additional file, make the reason clear in the final summary.

## API And Documentation Verification

Do not rely on memory for RapidWright or Vivado APIs. Before implementing or changing collector code, verify the exact methods and semantics you use against local docs and, where useful, official docs.

Local docs that are directly relevant:

- `docs/api_refs/rapidwright/method_cards/physical_cells_and_nets.md`: `Design`, `Net`, `Cell`, `SitePinInst`, and sink-pin APIs.
- `docs/api_refs/rapidwright/method_cards/device_navigation.md`: tile coordinate APIs and device traversal.
- `docs/api_refs/rapidwright/eco_edits.md`: fanout replication context and `FanOutOptimization` note, useful as background only.
- `docs/api_refs/vivado/eco_placement_and_legalization.md`: `LOC`, `BEL`, `IS_LOC_FIXED`, and `IS_BEL_FIXED`.
- `docs/api_refs/vivado/pblocks_and_constraints.md`: pblock commands and cautions.
- `docs/api_refs/vivado/method_cards/local_placement_repair.md`: fixed placement property examples.

External documentation targets that are relevant if you need confirmation:

- RapidWright `Net` Javadoc: `https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/Net.html`
- RapidWright `SitePinInst` Javadoc: `https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/SitePinInst.html`
- RapidWright `Tile` Javadoc: `https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/Tile.html`
- AMD UG912 property reference: `https://docs.amd.com/r/en-US/ug912-vivado-properties`
- AMD UG912 `DONT_TOUCH`: `https://docs.amd.com/r/2024.2-English/ug912-vivado-properties/DONT_TOUCH`
- AMD UG912 `MARK_DEBUG`: `https://docs.amd.com/r/2024.1-English/ug912-vivado-properties/MARK_DEBUG`
- AMD UG912 `LOCK_PINS`: `https://docs.amd.com/r/en-US/ug912-vivado-properties/LOCK_PINS`
- AMD UG912 `LOC`: `https://docs.amd.com/r/2024.1-English/ug912-vivado-properties/LOC`
- AMD UG912 `BEL`: `https://docs.amd.com/r/en-US/ug912-vivado-properties/BEL`
- AMD UG835 Tcl command docs for any query command you use, such as `get_cells`, `get_nets`, `get_pblocks`, `get_property`, `list_property`, or `report_property`.

Facts to verify before use:

- Whether `Net.getFanOut()` is the right source for net fanout in the loaded DCP.
- Whether `Net.getSinkPins()` is the right source for sink/load tile locations.
- How to get driver/source tile from a RapidWright `Net` or from the resolved branch source pin.
- How the current RapidWright version exposes cell properties, if you choose to use RapidWright as supplementary metadata.
- Whether Vivado property values are boolean strings, empty strings, or Tcl booleans for each property you count.
- Whether `LOCK_PINS` should be considered present only when non-empty.
- Whether `IS_LOC_FIXED` and `IS_BEL_FIXED` are available in the installed Vivado version for the open implemented DCP.
- How to query pblock membership/overlap without mutating the design.

## Implementation Guidance

### Intended Architecture

Split ownership cleanly:

- RapidWright enrichment computes candidate-group `fanout` and load geometry.
- Vivado collection computes candidate-group `blockers` from properties.
- The benchmark merges both into the same candidate snapshot.

Do not collect blocker properties in the Java worker just because it is nearby unless those properties are verified in RapidWright and match Vivado. Vivado is the safer source for `DONT_TOUCH`, `MARK_DEBUG`, `LOCK_PINS`, `IS_LOC_FIXED`, `IS_BEL_FIXED`, and pblock membership.

The intended data flow is:

`candidate_path_group_snapshot` plus Prompt 9 route branches -> RapidWright resolved candidate nets and loads -> group `fanout` -> Vivado property query for candidate group cells/nets/pins -> group `blockers` -> updated `rapidwright_enrichment.json`, `candidate_path_group_snapshot.json`, and `final_feature_extraction.json`.

### Likely Files To Edit

The exact file names may differ depending on earlier prompt implementations. Prefer the existing owner modules.

Likely Java files:

- `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupFeatureService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/TimingGraphService.java`

Likely Python files:

- `src/fpl26_agent/sessions/rw_worker_client.py`
- `src/fpl26_agent/features/rapidwright_mapping.py` or the RapidWright enrichment module created earlier
- `src/fpl26_agent/features/global_context.py` if updating global fanout/blockers
- a new focused module such as `src/fpl26_agent/features/vivado_blockers.py` if no owner exists
- `tools/feature_extraction/feature_extraction_benchmark.py`

Likely schema files:

- `schemas/candidate_path_group_snapshot.schema.json` only if it does not already allow the fanout/blocker fields from Prompt 1.
- `schemas/global_context.schema.json` only if updating global fanout/blockers requires a narrow schema adjustment.

### RapidWright Fanout Enrichment

For each candidate group:

1. Build the set of group nets from `route_branches` and/or validated path records.
2. Resolve each net with the Prompt 7 mapping bridge.
3. Read fanout using the verified RapidWright API.
4. Compute load bbox and driver-to-load centroid distance from resolved sink/load tiles.
5. Compute sink-cluster score deterministically.
6. Select hot nets using the configured threshold.
7. Emit bounded `top_hot_nets`.
8. Emit diagnostics for unresolved nets, unresolved sinks, or missing driver tiles in `rapidwright_enrichment.json`.

Private enrichment diagnostics may include:

- high-fanout threshold,
- resolved load tile count,
- unresolved load count,
- bbox coordinates,
- load centroid coordinates,
- driver tile key,
- reason when a hot net cannot provide load geometry.

The concise LLM snapshot should not include all loads or all sink pins.

### Vivado Blocker Query

Use `VivadoSession.run_tcl(...)` or the feature extraction Tcl helper pattern from earlier prompts.

The query should be bounded to emitted candidate groups. Pass candidate group IDs plus candidate group cells/nets/pins into Tcl using safe quoting helpers already established by the repo. Avoid broad whole-design scans unless explicitly producing global fields with honest scope.

For each group:

- Query candidate-group cells for `DONT_TOUCH`.
- Query candidate-group nets for `MARK_DEBUG`.
- Query candidate-group LUT cells for non-empty `LOCK_PINS`.
- Query candidate-group cells for `IS_LOC_FIXED`.
- Query candidate-group cells for `IS_BEL_FIXED`.
- Query pblocks overlapped by candidate-group cells or geometry only if reliable.

Use defensive Tcl helpers:

- treat missing objects as diagnostics, not zero counts,
- normalize boolean-like values consistently,
- keep property access behind `catch`,
- write machine-readable records or JSON-compatible output,
- fail for malformed Tcl output rather than silently using zeros.

### Global Context Updates

If Prompt 6 left `global_fanout_context` or `optimization_blockers` as not computed, this prompt may update them.

Do so only with honest scope:

- `global_fanout_context` can be whole-design RapidWright connectivity if clearly labeled as whole-design, or target-clock scoped only if target-clock membership is robustly known.
- `optimization_blockers.*_in_target_clock` must remain target-clock scoped. If only candidate-group or critical-sample scoped data is available, do not put it under `*_in_target_clock` without an explicit scope name or status.
- If true global collection would be too expensive, keep global fields explicitly not computed and rely on per-group fields for this prompt.

### Error Handling

A missing object in one candidate group should not automatically fail the entire benchmark. Preserve diagnostics and continue for other groups when possible.

The whole benchmark should fail for:

- Vivado session unavailable,
- RapidWright worker unavailable,
- checkpoint identity mismatch,
- malformed candidate snapshot,
- duplicate candidate group IDs,
- invalid Java/Python worker protocol response,
- malformed Tcl blocker output,
- non-finite numeric values,
- schema validation failure for required `fanout` or `blockers` fields.

Do not convert unresolved blocker queries into misleading zeros. Use explicit diagnostics.

### Determinism And Performance

- Preserve candidate group order from the Vivado-ranked snapshot.
- Sort emitted hot nets deterministically.
- Sort `pblocks_overlapped` by name.
- Cap `top_hot_nets` and any private diagnostics.
- Cache per-net sink/load geometry within the worker request.
- Keep JSON finite and reproducible.
- Avoid full-design property scans unless intentionally producing global fields.

### Compatibility

- Preserve the benchmark CLI from Prompt 1.
- Preserve mapping, placement geometry, and route branch artifacts from Prompts 7 through 9.
- Preserve candidate group IDs, order, selectors, timing, geometry, and `route_branches`.
- Do not route the new evidence through the old legacy flat feature vector.
- Do not add action compatibility, allowed action lists, root-cause fields, recommended actions, or action scores.

## Snapshot And Artifact Updates

Update `tools/feature_extraction/feature_extraction_benchmark.py` so it writes:

- updated `rapidwright_enrichment.json` containing mapping, placement geometry, route branches, fanout/load diagnostics, and route diagnostics,
- blocker/property diagnostics, either in a dedicated artifact if one already exists or in `rapidwright_enrichment.json`/final metadata under a clear Vivado source section,
- updated `candidate_path_group_snapshot.json` with each candidate group's `fanout` and `blockers`,
- updated `global_context.json` only if real global fanout/blocker fields are computed,
- updated `final_feature_extraction.json`.

No fanout or blocker section may include:

- all design nets,
- all sink pins,
- all constraints,
- root-cause labels,
- recommended actions,
- action scores,
- legacy pathology fields.

## Testing And Benchmark Requirements

Do not run the full recipe portfolio benchmark. Do not run the full unit-test suite.

Use lightweight verification centered on the feature extraction benchmark.

First run focused compile checks:

```powershell
python -m compileall -q src\fpl26_agent tools\feature_extraction
```

If Java changed, rely on the feature extraction benchmark with `--compile-worker auto` to compile the worker. If a narrow worker compile command is already documented and faster, you may run it too, but it is not a substitute for benchmark artifact verification.

Run the feature extraction benchmark on one small DCP first:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --compile-worker auto --max-paths 200 --nworst 10 --top-k-candidate-groups 5 --selector-validation-max-paths 30 --selector-validation-nworst 30 --path-group-validation-max-paths 20 --path-group-validation-nworst 20
```

If that passes and runtime is reasonable, also run:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter amd_mini-isp_2025.1 --max-dcps 1 --compile-worker auto --max-paths 200 --nworst 10 --top-k-candidate-groups 5 --selector-validation-max-paths 30 --selector-validation-nworst 30 --path-group-validation-max-paths 20 --path-group-validation-nworst 20
```

Inspect the generated output directory. Passing behavior requires:

- `candidate_path_group_snapshot.json` contains `fanout` and `blockers` for each emitted candidate group.
- `fanout.source` is `"RapidWright netlist/connectivity"` when computed.
- `fanout.hot_net_count`, `fanout.max_fanout`, and each `top_hot_nets[].fanout` are non-negative integers.
- `fanout.sink_cluster_score_max` is finite and in `[0.0, 1.0]`.
- `top_hot_nets` is bounded and sorted deterministically.
- `top_hot_nets[].load_bbox_area_tiles2` matches the inclusive bbox area formula when load geometry is available.
- `top_hot_nets[].critical_group_coverage` is positive.
- `top_hot_nets[].driver_to_load_centroid_distance_tiles` is finite and non-negative when source/load geometry is available.
- Known high-fanout nets from the small DCPs are detected when they intersect emitted candidate groups.
- `blockers.source` is `"Vivado properties + RapidWright object metadata"` when computed.
- Blocker counts are non-negative integers.
- `LOCK_PINS` and `DONT_TOUCH` counts match direct Vivado spot checks on the same sample objects or the benchmark's own Tcl diagnostics.
- `pblocks_overlapped` is a deterministic list. If pblock overlap is not implemented, the artifact has an explicit unavailable/not-collected diagnostic rather than silently pretending none exist.
- Existing geometry and route branch fields from earlier prompts remain valid.
- No congestion areas, route-pressure windows, branch splitting, cross-group relationships, derived evidence flags, root-cause labels, recommendations, action scores, or legacy flat feature fields are introduced by this prompt.

A regression is any missing enrichment artifact, worker protocol break, checkpoint identity mismatch, candidate ID/order instability, fake fanout/load geometry for unresolved objects, misleading zero blocker counts for failed property queries, non-finite JSON values, broad full-design dumps in the LLM snapshot, or benchmark failure that affects this prompt's required behavior.

## Handling Failing Checks

Do not delete failing checks or benchmark validations merely to make the run pass.

Fix the implementation when a failing check still represents intended behavior. Rewrite a check only when it asserts behavior that has intentionally changed, the new intended behavior is documented, and the rewritten check provides equivalent or better coverage. Remove a check only when it is obsolete, no longer corresponds to a valid requirement, replacement coverage exists where appropriate, and the final summary explains why removal was correct.

Benchmark failures must be investigated. Do not ignore failures that affect this prompt's required behavior.

## Completion Criteria

You may finish only after:

- candidate-group fanout enrichment is implemented end to end,
- candidate-group blocker collection is implemented end to end,
- changes are limited to the necessary files,
- all relevant fanout/blocker requirements from `context.md` are respected,
- RapidWright fanout/load APIs and Vivado property queries used by the implementation have been verified against local docs and, where useful, official docs,
- focused compile checks pass,
- the lightweight feature extraction benchmark passes on at least one small DCP or a real environment blocker is documented,
- `rapidwright_enrichment.json`, `candidate_path_group_snapshot.json`, `global_context.json` where updated, and `final_feature_extraction.json` are inspected for the invariants above,
- no prompt-related regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
- and the final response summarizes what changed, how it was verified, which docs or sources were used, and what remains intentionally deferred.

## Implementation guidance
Important implementation guidance:

This prompt was generated with the assistance of an LLM. Treat it as authoritative guidance for the current implementation task, but do not treat every statement as absolute truth without applying engineering judgment. Your own engineering judgment is leading over the literal wording of this prompt when there is a clear conflict, ambiguity, or evidence from the codebase that the prompt is incomplete or slightly incorrect.

However, this does not give permission to invent broad reimplementations, expand the scope beyond the current seam without justification, or ignore established repository rules. Do not deviate from the rules, constraints, or workflows defined in AGENTS.md. Use judgment to implement the intended seam correctly, not to redesign unrelated systems.

Before doing any implementation work, check whether previous agents documented any deviations here:

docs/feature_extraction_reimplementation/implementation_deviations.md

If this file exists, read it and account for any relevant prior deviations before continuing. If it does not exist, create it only if you need to document a deviation yourself.

If you deviate from this prompt in any way, even for a justified reason, briefly document the deviation in:

docs/feature_extraction_reimplementation/implementation_deviations.md

The deviation note should be short but specific. It should explain what was changed or not followed, why the deviation was necessary, and what evidence supports the decision. Do this before continuing with implementation work that depends on the deviation, so future agents can understand the altered path.

Implement everything explicitly requested in this prompt. Do not treat any requested item as optional or defer it unless the prompt itself explicitly says otherwise.

In addition, if you identify missing behavior that is necessary for the feature extraction reimplementation to be correct, complete, or compatible with future seams, use your engineering judgment to decide whether to implement it now. If that behavior is not already implemented and is not specifically assigned to a later implementation stage, implement it as part of the current work rather than leaving a gap for future agents.

Do not leave required or necessary behavior unimplemented based on assumptions. If something appears necessary for the current seam, or necessary to prevent the current seam from becoming incomplete or inconsistent with later seams, and there is no explicit evidence that it belongs to a specific later stage, implement it now.

For additional context, consult the implementation overview for each seam here:

docs/feature_extraction_reimplementation/implementation_plan.md

If more context is needed, review the surrounding prompts here:

docs/feature_extraction_reimplementation/prompts

Use the current prompt, the implementation plan, the implementation deviations file, and the neighboring prompts together to determine the correct scope. However, do not use ambiguity as a reason to skip required work. Resolve reasonable ambiguities using the existing architecture, tests, benchmarks, implementation intent, and your engineering judgment.

You may edit the feature extraction benchmark in any way you reasonably determine is necessary to support the current implementation. This includes adding extra log data, generating additional artifacts, fixing benchmark bugs, improving diagnostic output, or making the benchmark compatible with the new implementation changes. Benchmark edits should support verification and debugging; they should not hide failures, weaken correctness checks, or make incomplete implementations appear valid.

You may not stop until you are confident that everything that should be implemented up to this point is fully implemented. Do not allow uncertain, partial, placeholder, or “maybe later” implementations to propagate forward unless there is explicit evidence that the work is intentionally assigned to a specific later seam.

Feature extraction benchmark logs, artifacts, and test results must provide strong evidence that the current implementation is correct, complete, and functioning as intended. The implementation must not be considered complete if benchmark outputs contain suspicious or clearly invalid behavior, including but not limited to:

- Values that always appear to be zero without a valid explanation.
- Metrics, fields, or extraction paths that are only partially implemented.
- Edge cases or unresolved cases being collected into buckets and then ignored.
- Placeholder logic that makes benchmarks appear to pass without proving correctness.
- Silent failures, swallowed exceptions, or default values masking missing functionality.
- Artifacts that do not clearly demonstrate that the implementation works end-to-end.

Do not treat “we collected the unresolved cases” as completion. Any unresolved cases must either be properly handled, explicitly justified as out of scope with evidence from the implementation plan, neighboring prompts, or documented deviations, or converted into actionable failures/tests so they cannot be silently ignored.

Before ending the task, verify the implementation against the relevant tests, benchmarks, logs, and artifacts. Inspect outputs critically rather than assuming success from passing commands alone. Passing tests are not sufficient if the produced feature extraction outputs are obviously incomplete, degenerate, or inconsistent with the intended behavior.

Only finish once you are fully confident that the implementation for this seam is complete, correct, consistent with AGENTS.md, and supported by concrete evidence from the codebase, tests, benchmarks, logs, and generated artifacts.
