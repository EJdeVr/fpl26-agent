Prompt 8

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

## Add RapidWright Placement Geometry

Implement Prompt 8 from `docs/feature_extraction_reimplementation/implementation_plan.md`: extend the production RapidWright candidate-group enrichment path with placement geometry fields.

This seam depends on Prompts 1 through 7. If the production contracts, benchmark shell, Vivado critical-path export, candidate group builder, Vivado selector validation, Vivado path-group validation, minimal global context, or RapidWright mapping bridge are missing, stop and report that the prerequisite prompts are incomplete. Do not create a parallel feature extraction path or a benchmark-only geometry extractor.

Do not run the full recipe portfolio benchmark. Do not run the full unit-test suite. Do not inspect broad test suites. Use focused compile checks and the feature extraction benchmark artifact as proof.

## What This Seam Is For

Prompt 7 proved that Vivado-exported candidate group objects can be resolved in RapidWright. Prompt 8 uses those resolved cells, pins, sites, and tiles to add placement-only evidence to each candidate path group.

After this seam:

- The same production RapidWright enrichment method from Prompt 7 returns placement geometry in addition to the mapping report.
- The benchmark writes an updated `rapidwright_enrichment.json`.
- The benchmark writes an updated `candidate_path_group_snapshot.json` whose emitted candidate groups include a real `geometry` object.
- The final combined feature extraction artifact includes the enriched snapshot.
- Geometry fields use explicit populations: launch pin, capture pins, endpoint midpoint, interior logic cells, endpoint/cell mix, and local CLB headroom.

Do not implement route-branch detour features, routed length, direct route distance, route PIP count as branch evidence, fanout enrichment, blockers, congestion parsing, RapidWright route-pressure windows, branch splitting, cross-group context, derived evidence flags, LLM decision output, or physopt execution in this prompt.

Do not introduce runtime code or artifact names that contain `phase` wording. Production code should be named by concepts such as candidate groups, RapidWright enrichment, mapping, and placement geometry.

## Relevant Context

From `context.md`, preserve these requirements:

- One target device and one target clock domain are assumed.
- Vivado owns timing truth and candidate group criticality.
- RapidWright explains what Vivado-identified timing-critical candidate groups physically look like.
- RapidWright must not decide what is critical.
- Candidate group IDs are stable hashes of canonical selector JSON and must not depend on rank.
- The snapshot contains top-K first-class `candidate_path_groups` in current criticality order.
- Do not split the data model into `anchor_candidate_group` and `related_candidate_groups`.
- Do not emit root-cause labels, action recommendations, action scores, or legacy flat feature fields.
- Do not use old `congestion_score`, `route_fragility_score`, or `pathology_guess` semantics.
- Avoid naked `centroid_xy`. Every centroid must name its population.

RapidWright's final responsibilities include placement geometry, route geometry, detour metrics, fanout/load spread, route-pressure proxy, physical overlap, hard-block endpoint context, and local site headroom. This prompt owns only the placement geometry subset.

The per-candidate group final snapshot shape includes:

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

This prompt fills `geometry` with real RapidWright placement evidence. Leave other later-prompt sections unchanged, empty, or explicitly not computed according to the existing contracts.

The full final geometry object from `context.md` is:

```json
{
  "source": "RapidWright routed DCP",
  "launch_data_pin_xy": [72, 108],
  "capture_data_pin_centroid_xy": [128.4, 121.7],
  "capture_data_pin_spread_tiles": 42,
  "source_to_capture_centroid_distance_tiles": 77,
  "endpoint_midpoint_xy": [100.2, 114.9],
  "cell_bbox_tiles": {
    "xmin": 72,
    "xmax": 131,
    "ymin": 84,
    "ymax": 126,
    "area_tiles2": 2580
  },
  "route_bbox_tiles": {
    "xmin": 70,
    "xmax": 144,
    "ymin": 80,
    "ymax": 140,
    "area_tiles2": 4575
  },
  "interior_logic_centroid_xy": [94.0, 112.0],
  "route_centroid_xy": [109.8, 113.6],
  "logic_placement_balance": {
    "definition": "Interior logic cells only; excludes launch/capture endpoints.",
    "along_launch_to_capture_fraction": 0.39,
    "perpendicular_offset_tiles": 3.1,
    "source_side_cell_fraction": 0.62,
    "sink_side_cell_fraction": 0.38
  },
  "route_detour_shape": {
    "route_centroid_perpendicular_offset_tiles": 18.0,
    "route_bbox_area_tiles2": 4575
  },
  "clock_region_span": 2,
  "clb_site_headroom_in_expanded_bbox": 0.59,
  "hard_block_endpoint_mix": {
    "clb": 0.5,
    "bram": 0.5,
    "dsp": 0.0,
    "uram": 0.0
  },
  "hard_block_route_crossing_score": 0.012
}
```

For this prompt, implement the placement subset:

- `source`
- `launch_data_pin_xy`
- `capture_data_pin_centroid_xy`
- `capture_data_pin_spread_tiles`
- `source_to_capture_centroid_distance_tiles`
- `endpoint_midpoint_xy`
- `cell_bbox_tiles`
- `interior_logic_centroid_xy`
- `logic_placement_balance`
- `clock_region_span`
- `clb_site_headroom_in_expanded_bbox`
- `hard_block_endpoint_mix`

Route-derived fields are deferred unless the existing contracts require an explicit status:

- `route_bbox_tiles`
- `route_centroid_xy`
- `route_detour_shape`
- `hard_block_route_crossing_score`

Do not fake those route-derived fields. If a schema currently requires them, emit explicit not-computed diagnostics instead of synthetic numbers, and keep them out of LLM evidence calculations until the route-branch prompt.

## Geometry Field Definitions

Use RapidWright tile coordinates consistently. Prefer tile column as `x` and tile row as `y`, after verifying the exact APIs on the installed RapidWright version.

Required placement fields:

- `source`: exactly `"RapidWright routed DCP"`.
- `launch_data_pin_xy`: tile coordinate of the physical/data launch pin from `selector.first_data_source_pin`.
- `capture_data_pin_centroid_xy`: average tile coordinate of the capture endpoint pins. Use the endpoint set from `selector.timing_endpoint_pins` and any resolved `capture_data_pin` data if already available.
- `capture_data_pin_spread_tiles`: spatial spread of capture pins. Define this deterministically as the maximum Manhattan distance between any two resolved capture endpoint tiles. If there is only one capture endpoint, this is `0`.
- `source_to_capture_centroid_distance_tiles`: Manhattan distance from `launch_data_pin_xy` to `capture_data_pin_centroid_xy`. If the centroid is fractional, use the Manhattan distance in double precision and round only if the contract requires an integer.
- `endpoint_midpoint_xy`: midpoint between launch data pin coordinate and capture centroid coordinate.
- `cell_bbox_tiles`: bounding box over resolved candidate-group timing path cells. Use `{xmin, xmax, ymin, ymax, area_tiles2}` with `area_tiles2 = (xmax - xmin + 1) * (ymax - ymin + 1)`.
- `interior_logic_centroid_xy`: average tile coordinate of interior timing-path logic cells only. Exclude launch and capture endpoint cells.
- `logic_placement_balance.definition`: `"Interior logic cells only; excludes launch/capture endpoints."`
- `logic_placement_balance.along_launch_to_capture_fraction`: projection of `interior_logic_centroid_xy` onto the launch-to-capture vector. `0.0` means projected at launch side, `0.5` centered, and `1.0` projected at capture side. Clamp to `[0.0, 1.0]` only after computing the projection so extreme skew is handled deterministically.
- `logic_placement_balance.perpendicular_offset_tiles`: Euclidean perpendicular distance from the interior logic centroid to the direct launch-to-capture line. If launch and capture are the same coordinate, use distance from the centroid to that coordinate.
- `logic_placement_balance.source_side_cell_fraction`: fraction of interior logic cells whose projection fraction is `< 0.5`.
- `logic_placement_balance.sink_side_cell_fraction`: fraction of interior logic cells whose projection fraction is `>= 0.5`.
- `clock_region_span`: number of distinct RapidWright clock regions touched by resolved candidate-group cells, or a deterministic span metric if the existing contracts already define one. If you choose distinct count, document it in code or the report.
- `clb_site_headroom_in_expanded_bbox`: approximate local CLB placement freedom in an expanded candidate-group bbox. Count CLB-like sites in the expanded bbox, count occupied CLB-like sites using the current design, and compute `(available - occupied) / available`, bounded to `[0.0, 1.0]`. If no CLB-like sites are available, emit an explicit unavailable/zero-availability diagnostic rather than a misleading high value.
- `hard_block_endpoint_mix`: endpoint/cell mix involving `clb`, `bram`, `dsp`, and `uram`. Fractions should sum to `1.0` when at least one classified endpoint exists. If none can be classified, use explicit diagnostics and zero fractions.

Endpoint and interior-cell caveats:

- Endpoint-only paths must not produce a misleading interior logic centroid. If no interior logic cells exist, emit `interior_logic_centroid_xy` as unavailable or null according to the schema and set balance fields with explicit diagnostics.
- Do not classify launch/capture cells as interior logic for centroid or balance calculations.
- If a launch pin or capture pin cannot be resolved, keep the unresolved information from the mapping report and mark dependent geometry fields unavailable for that candidate group instead of fabricating coordinates.
- Use explicit source/status fields on optional or unavailable subsections.

## Required Reading

Read only the relevant parts:

- `AGENTS.md`: scoped edits and Vivado/RapidWright authority split.
- `docs/feature_extraction_reimplementation/implementation_plan.md`: item 8 only.
- `docs/feature_extraction_reimplementation/context.md`: geometry field definitions, RapidWright authority, candidate group shape, and do/do-not list.
- `docs/feature_extraction_reimplementation/prompts/prompt_07_add_rapidwright_mapping_bridge.md`: current mapping report contract and worker method.
- `src/fpl26_agent/sessions/rw_worker_client.py`: existing worker client method from Prompt 7 and response validation style.
- `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupFeatureService.java`: extend the Prompt 7 service if it exists.
- `java/rw_worker/src/main/java/com/fpl26/rw/GeometryService.java`: useful placement helper patterns, CLB-like site filtering, bbox/headroom examples, and old fields to avoid.
- `java/rw_worker/src/main/java/com/fpl26/rw/TimingGraphService.java`: useful only for existing bbox and tile/clock-region helper patterns.
- `tools/feature_extraction/feature_extraction_benchmark.py`: write `rapidwright_enrichment.json` and update the final snapshot artifact.

Useful only if blocked:

- `docs/api_refs/rapidwright/placement.md`
- `docs/api_refs/rapidwright/device_model.md`
- `docs/api_refs/rapidwright/design_netlist.md`
- `docs/api_refs/rapidwright/method_cards/placement_and_move_checks.md`

Limit edits to the files needed for this prompt. If you must touch an additional file, keep the change small and explain why in the final summary.

## Documentation And API Checks

Do not rely on memory for RapidWright placement APIs. Verify exact methods against local docs and, where useful, official RapidWright docs or Javadocs before implementation.

Verify at least:

- how Prompt 7 stores resolved cells, pins, nets, sites, and tiles for reuse,
- `Cell.getSite()`, `Cell.getTile()`, and any placement lock/fixed APIs you read,
- `Site.getTile()`, `Site.getClockRegion()`, `Site.getSiteTypeEnum()`, `Site.getInstanceX()`, and `Site.getInstanceY()` if used,
- `Tile.getColumn()`, `Tile.getRow()`, `Tile.getName()`, and `Tile.getManhattanDistance(Tile)` or your chosen coordinate-distance equivalent,
- `Design.getDevice().getAllSites()` or any device-site enumeration method used for CLB headroom,
- `Design.getSiteInstFromSite(Site)` for occupancy,
- any clock-region identity method used for `clock_region_span`.

Relevant documentation targets include:

- local `docs/api_refs/rapidwright/*.md`,
- RapidWright Implementation Basics placement docs: `https://www.rapidwright.io/docs/Implementation_Basics.html`,
- RapidWright `Design` Javadoc: `https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/Design.html`,
- RapidWright `Cell` Javadoc: `https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/Cell.html`,
- RapidWright `Site` Javadoc: `https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/Site.html`,
- RapidWright `Tile` Javadoc: `https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/Tile.html`,
- RapidWright `Device` Javadoc: `https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/Device.html`.

You may use additional official docs, upstream source, or API references if a method or behavior is unclear. Do not browse unrelated pages.

## Implementation

Create or edit:

- `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupFeatureService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/GeometryService.java` if shared placement helpers belong there
- `src/fpl26_agent/sessions/rw_worker_client.py`
- `src/fpl26_agent/features/rapidwright_mapping.py` or a renamed RapidWright enrichment module if Prompt 7 introduced one
- `tools/feature_extraction/feature_extraction_benchmark.py`
- schema files from Prompt 1 only if the existing contracts are too narrow for `geometry`

### RapidWright Enrichment Flow

Extend the same worker method from Prompt 7 rather than adding a second unrelated method. The data flow should be:

`candidate_path_group_snapshot` + Prompt 7 bounded lookup payload -> RapidWright resolved object model -> mapping report + placement geometry -> `rapidwright_enrichment.json` -> enriched `candidate_path_group_snapshot.json`.

The worker should continue to verify checkpoint identity through `DcpStore` before reading the resident `Design`.

The enrichment result should preserve candidate group order and candidate IDs exactly. It should attach geometry by stable `candidate_group_id`.

### Placement Geometry Calculation

Implement candidate-group geometry using only resolved objects from Prompt 7 and verified RapidWright APIs.

Suggested helper structure:

- `CandidateGroupFeatureService.enrichCandidateGroups(...)`: parses request, verifies checkpoint, coordinates mapping and geometry.
- `CandidateGroupFeatureService.resolveMapping(...)`: Prompt 7 behavior, preserved.
- `CandidateGroupFeatureService.computePlacementGeometry(...)`: new Prompt 8 behavior.
- `GeometryService` helper methods for bbox, centroid, projection, clock region span, CLB headroom, and endpoint classification.

Use deterministic calculations:

- Sort or preserve stable input order before iterating sets.
- For centroids, average all resolved coordinates in the named population.
- For bboxes, include each resolved tile once unless the field explicitly counts repeated path appearances.
- For endpoint mix, classify each resolved endpoint/capture cell once per endpoint pin unless the contract already defines a different population.
- Bound fractions to `[0.0, 1.0]`.
- Use finite numeric values only.

Do not hide mapping problems. If a geometry field depends on unresolved launch/capture/cell objects:

- include explicit unavailable status or diagnostics for that field,
- preserve the unresolved mapping evidence,
- continue enriching other groups where possible.

### Snapshot And Artifact Updates

Update `tools/feature_extraction/feature_extraction_benchmark.py` so it writes:

- updated `rapidwright_mapping_report.json` if Prompt 7 still writes it separately,
- `rapidwright_enrichment.json` containing mapping plus placement geometry,
- updated `candidate_path_group_snapshot.json` with each candidate group's `geometry`,
- updated `final_feature_extraction.json`.

The public LLM snapshot should remain concise. Do not include full lists of all cells, all sites, all tiles, or all PIPs. Keep detailed mapping diagnostics in the mapping/enrichment artifacts where needed.

## Error Handling And Determinism

Whole-run failures are appropriate for:

- RapidWright worker failure,
- checkpoint identity mismatch,
- malformed candidate group payload,
- missing mapping data needed to perform any geometry computation,
- invalid JSON output,
- non-finite geometry values.

Per-group geometry gaps should be explicit diagnostics where other groups can still be enriched.

Preserve determinism:

- candidate group order from the snapshot,
- stable object iteration order,
- stable rounding policy for floating coordinates,
- finite JSON only,
- no random IDs in artifacts.

Use a clear rounding policy for output floats, such as preserving Java double output or rounding to a fixed small number of decimal places. Apply it consistently.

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

- `rapidwright_enrichment.json` exists.
- `candidate_path_group_snapshot.json` contains `geometry` for each emitted candidate group.
- `final_feature_extraction.json` includes the enriched snapshot.
- `geometry.source` is `RapidWright routed DCP`.
- Geometry fields use named populations and do not contain naked `centroid_xy`.
- `launch_data_pin_xy`, `capture_data_pin_centroid_xy`, `endpoint_midpoint_xy`, `cell_bbox_tiles`, and `logic_placement_balance` are present when their source objects resolved.
- Unavailable geometry fields have explicit status/reason and preserve mapping diagnostics.
- `cell_bbox_tiles.area_tiles2` matches the bbox formula.
- `interior_logic_centroid_xy` excludes launch and capture endpoint cells.
- Endpoint-only groups do not report misleading interior centroids or balance metrics.
- `logic_placement_balance.along_launch_to_capture_fraction` is in `[0.0, 1.0]` when available.
- `source_side_cell_fraction` and `sink_side_cell_fraction` are in `[0.0, 1.0]` and sum to approximately `1.0` when interior logic exists.
- `clb_site_headroom_in_expanded_bbox` is in `[0.0, 1.0]` or explicitly unavailable.
- `hard_block_endpoint_mix` has `clb`, `bram`, `dsp`, and `uram` fractions and sums to approximately `1.0` when endpoints are classified.
- No route branch fields, detour ratios, fanout hot nets, congestion areas, route-pressure regions, cross-group relationships, derived evidence flags, root-cause labels, action recommendations, or legacy flat scores are introduced by this seam.

A regression is any missing enrichment artifact, checkpoint identity mismatch, candidate ID/order instability, fake geometry for unresolved objects, naked centroid fields, route/fanout/congestion feature leakage, non-finite JSON value, or benchmark failure that affects this prompt's required behavior.

## Handling Failing Checks

Do not delete failing checks or benchmark validations merely to make the run pass.

Fix the implementation when a failing check still represents intended behavior. Rewrite a check only when it asserts behavior that has intentionally changed, the new intended behavior is documented, and the rewritten check provides equivalent or better coverage. Remove a check only when it is obsolete, no longer corresponds to a valid requirement, replacement coverage exists where appropriate, and the final summary explains why removal was correct.

Benchmark failures must be investigated. Do not ignore failures that affect this prompt's required behavior.

## Completion Criteria

You may finish only after:

- RapidWright placement geometry enrichment is implemented end to end,
- changes are limited to the necessary files,
- all relevant placement-geometry requirements from `context.md` are respected,
- RapidWright placement/device APIs used by the implementation have been verified,
- compile checks pass,
- the lightweight feature extraction benchmark passes on at least one small DCP,
- `rapidwright_enrichment.json`, `candidate_path_group_snapshot.json`, and `final_feature_extraction.json` are inspected for the invariants above,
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
