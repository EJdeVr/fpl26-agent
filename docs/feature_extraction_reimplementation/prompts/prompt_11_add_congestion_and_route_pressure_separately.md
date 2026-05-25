Prompt 11

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

## Add Congestion And Route Pressure Separately

Implement Prompt 11 from `docs/feature_extraction_reimplementation/implementation_plan.md`: add Vivado congestion, RapidWright route-pressure, and per-candidate-group overlap evidence as separate evidence objects in the production feature extraction path.

This prompt depends on Prompts 0 through 10. If the production contracts, feature extraction benchmark, Vivado critical-path export, candidate group builder, Vivado selector/path-group validation, minimal global context, RapidWright mapping bridge, placement geometry, route branches, fanout, or blockers are missing, stop and report the prerequisite gap. Do not create a parallel extractor, benchmark-only collector, or new schema family.

Do not run the full recipe portfolio benchmark. Do not run the full unit-test suite. Do not inspect broad test suites. Use focused compile checks and the feature extraction benchmark artifact as proof.

## What This Prompt Is For

The old extractor had a flat `congestion_score` that was really a RapidWright-derived route-pressure proxy. The new architecture must separate:

- Vivado congestion reported by `report_design_analysis -congestion`.
- RapidWright post-route routed-resource pressure computed from the actual DCP.
- Per-group overlap between each emitted candidate path group and those two region sets.

After this prompt:

- `global_context.vivado_congestion_summary` is either a real parsed Vivado congestion summary or an explicit not-collected object with a reason.
- `global_context.rapidwright_routing_pressure_summary` is a real RapidWright route-pressure proxy summary, explicitly labeled as not Vivado congestion.
- Each emitted candidate path group has `congestion_and_pressure_overlap.vivado`.
- Each emitted candidate path group has `congestion_and_pressure_overlap.rapidwright_pressure`.
- `rapidwright_enrichment.json` contains private route-pressure diagnostics needed to audit the summary and per-group overlap.
- The benchmark writes updated `global_context.json`, `candidate_path_group_snapshot.json`, and `final_feature_extraction.json`.
- Legacy flat congestion semantics such as `congestion_score` are not adapted into the new LLM-facing snapshot.

Do not implement branch splitting, cross-group context, derived evidence flags, LLM decision output, runtime measurement replacement, legacy feature removal, or physopt execution in this prompt.

Do not introduce runtime code or artifact names that contain implementation-sequence wording such as `phase`. Name production code by concepts such as Vivado congestion, route pressure, pressure regions, and overlap evidence.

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
- Do not emit root-cause labels, action recommendations, action scores, vague congestion labels, or legacy flat feature fields.
- Do not send full netlists, all paths, all constraints, full PIP dumps, or all route-pressure windows.

RapidWright's final responsibilities include placement geometry, route geometry, detour metrics, fanout/load spread, route-pressure proxy, cross-group physical overlap, hard-block endpoint context, and local site headroom. This prompt owns the route-pressure proxy and overlap portion only. Vivado owns Vivado congestion.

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

This prompt fills `congestion_and_pressure_overlap` with real evidence and updates the two global summary fields. Leave `cross_group_context` and `derived_evidence_flags` unchanged, empty, or explicitly not computed according to the existing contracts.

## Vivado Congestion Contract

`context.md` defines `vivado_congestion_summary` as a Vivado source-backed global context field:

```json
"vivado_congestion_summary": {
  "source": "report_design_analysis -congestion",
  "collected": true,
  "stage": "initial_estimated_router_congestion",
  "definition": "Vivado-reported congestion area; level is tool-reported square side length, not low/medium/high.",
  "num_reported_congestion_areas": 2,
  "max_congestion_level": 5,
  "areas": [
    {
      "area_id": "vivado_cong_0",
      "level": 5,
      "direction": "E",
      "bbox_tiles": {
        "xmin": 40,
        "xmax": 44,
        "ymin": 100,
        "ymax": 104
      },
      "routing_utilization_percent": 97.3
    }
  ]
}
```

If Vivado congestion is not collected or cannot be parsed reliably, emit an explicit status object:

```json
"vivado_congestion_summary": {
  "source": "report_design_analysis -congestion",
  "collected": false,
  "reason": "not_run"
}
```

Use a more specific reason when appropriate, such as `report_failed`, `parser_unreliable`, `unsupported_report_format`, or `no_reported_congestion_areas`, but do not invent area data.

Field requirements:

- `source`: exactly `"report_design_analysis -congestion"`.
- `collected`: boolean. `true` only when real report data was collected and parsed.
- `stage`: the source report stage, such as `"initial_estimated_router_congestion"`, when identifiable. Do not guess a stage if the parser cannot identify it.
- `definition`: keep the explicit definition from `context.md`: Vivado-reported congestion area; level is the tool-reported square side length, not low/medium/high.
- `num_reported_congestion_areas`: count of emitted areas.
- `max_congestion_level`: maximum numeric `level` among emitted areas, or omit when not collected.
- `areas`: bounded deterministic list of parsed regions.
- `areas[].area_id`: deterministic IDs such as `vivado_cong_0`, assigned after sorting or preserving a documented report order.
- `areas[].level`: positive integer congestion level from Vivado.
- `areas[].direction`: source direction such as `N`, `S`, `E`, `W`, or the report's normalized direction value. Do not collapse into medium/high labels.
- `areas[].bbox_tiles`: numeric `{xmin, xmax, ymin, ymax}` parsed from the congestion window tiles.
- `areas[].routing_utilization_percent`: numeric congestion/utilization percentage when the report provides it.

`context.md` explicitly says: no `congestion_available` field.

AMD's congestion definition to preserve: a congested area is the smallest square covering adjacent INT/CLB tiles where directional interconnect utilization is close to or over 100%; the congestion level is the positive integer side length of that square. Do not replace this with a normalized score.

## RapidWright Route-Pressure Contract

`context.md` defines `rapidwright_routing_pressure_summary` as a post-route resource-use proxy:

```json
"rapidwright_routing_pressure_summary": {
  "source": "routed_dcp",
  "computed": true,
  "definition": "Post-route routed-resource usage proxy; not Vivado congestion.",
  "window_size_tiles": [5, 5],
  "top_pressure_regions": [
    {
      "region_id": "rw_pressure_0",
      "bbox_tiles": {
        "xmin": 39,
        "xmax": 43,
        "ymin": 99,
        "ymax": 103
      },
      "used_pips_in_window": 184,
      "unique_nets_crossing_window": 71
    }
  ]
}
```

Field requirements:

- `source`: `"routed_dcp"`.
- `computed`: boolean. `true` only when RapidWright actually computed the summary from the loaded routed DCP.
- `definition`: exactly state that this is a post-route routed-resource usage proxy and not Vivado congestion.
- `window_size_tiles`: two integers, initially `[5, 5]` unless configuration already exposes a different explicit window size.
- `top_pressure_regions`: bounded deterministic list of the highest-pressure windows.
- `top_pressure_regions[].region_id`: deterministic IDs such as `rw_pressure_0`, assigned after sorting.
- `top_pressure_regions[].bbox_tiles`: numeric `{xmin, xmax, ymin, ymax}`.
- `top_pressure_regions[].used_pips_in_window`: number of routed PIPs whose tile falls inside the window.
- `top_pressure_regions[].unique_nets_crossing_window`: number of distinct routed nets with at least one PIP inside the window.

If route pressure cannot be computed, emit:

```json
"rapidwright_routing_pressure_summary": {
  "source": "routed_dcp",
  "computed": false,
  "definition": "Post-route routed-resource usage proxy; not Vivado congestion.",
  "reason": "..."
}
```

Use an explicit reason such as `rapidwright_unavailable`, `no_routed_pips`, `tile_coordinates_unavailable`, or `worker_error`.

Route-pressure calculation requirements:

- Compute from the actual post-route DCP loaded in RapidWright.
- Use routed PIPs and their tile coordinates. Verify `Net.getPIPs()`, `PIP.getTile()`, tile coordinate APIs, and net iteration APIs before implementing.
- Use an explicit policy for which nets are included. The default should be all routed non-null nets with PIPs from the loaded DCP unless existing feature extraction configuration already has a narrower documented policy. If clock/static nets are excluded, record that policy in private diagnostics and keep it deterministic.
- A pressure window counts PIPs by the PIP's tile coordinate.
- A pressure window counts unique nets by net name for nets with at least one PIP in the window.
- Use inclusive bbox coordinates. A `[5, 5]` window at `(xmin, ymin)` covers `xmin..xmin+4` and `ymin..ymin+4`.
- Sort `top_pressure_regions` deterministically, for example by higher `used_pips_in_window`, then higher `unique_nets_crossing_window`, then `xmin`, then `ymin`.
- Cap the emitted list. The LLM snapshot should see the top windows only, not a full device heat map.
- Keep full or sampled private diagnostics in `rapidwright_enrichment.json` if needed for auditing, but do not emit full PIP dumps in the LLM-facing snapshot.

Do not call this Vivado congestion. Do not mix it with Vivado congestion into a single score.

## Per-Group Overlap Contract

`context.md` defines per-candidate-group overlap as:

```json
"congestion_and_pressure_overlap": {
  "vivado": {
    "source": "overlap with vivado_congestion_summary areas",
    "collected": true,
    "areas": [
      {
        "area_id": "vivado_cong_0",
        "level": 5,
        "direction": "E",
        "fraction_route_pips_inside": 0.31,
        "num_path_cells_inside": 3,
        "num_path_route_pips_inside": 17
      }
    ]
  },
  "rapidwright_pressure": {
    "source": "overlap with RapidWright pressure windows",
    "computed": true,
    "regions": [
      {
        "region_id": "rw_pressure_0",
        "path_group_pips_inside_region": 17,
        "fraction_worst_path_pips_inside": 0.31
      }
    ]
  }
}
```

Vivado overlap field requirements:

- `source`: `"overlap with vivado_congestion_summary areas"`.
- `collected`: match whether Vivado congestion areas were collected.
- `areas`: bounded list of actual overlap with emitted `vivado_congestion_summary.areas`.
- `areas[].area_id`: must reference a real `vivado_congestion_summary.areas[].area_id`.
- `areas[].level`: copied from the referenced Vivado area.
- `areas[].direction`: copied from the referenced Vivado area.
- `areas[].fraction_route_pips_inside`: `num_path_route_pips_inside / total_group_route_pips_considered`, finite and in `[0.0, 1.0]`. If no group route PIPs are available, use `0.0` only with a diagnostic explaining no route PIPs were available; do not imply measured absence.
- `areas[].num_path_cells_inside`: count of candidate-group cells whose resolved tile coordinates fall inside the Vivado area's bbox.
- `areas[].num_path_route_pips_inside`: count of candidate-group route PIPs whose tile coordinates fall inside the Vivado area's bbox.

RapidWright pressure overlap field requirements:

- `source`: `"overlap with RapidWright pressure windows"`.
- `computed`: match whether RapidWright pressure regions were computed.
- `regions`: bounded list of actual overlap with emitted `rapidwright_routing_pressure_summary.top_pressure_regions`.
- `regions[].region_id`: must reference a real `rapidwright_routing_pressure_summary.top_pressure_regions[].region_id`.
- `regions[].path_group_pips_inside_region`: count of candidate-group route PIPs inside the pressure region.
- `regions[].fraction_worst_path_pips_inside`: fraction of the current group's worst-path route PIPs inside the region. If the implementation only has route PIPs for route branches rather than a complete worst-path PIP set, use the best available representative worst-path route-branch PIP set, document that in private diagnostics, and do not fabricate coverage when no PIPs are available.

Overlap calculation requirements:

- Use route PIP keys/tile coordinates produced by Prompt 9 route-branch enrichment where possible.
- Use resolved group cell tile coordinates from Prompt 7/8 mapping/geometry for `num_path_cells_inside`.
- Count unique PIPs for each candidate group and for the worst-path subset.
- Use deterministic PIP keys internally, such as the existing tile plus start/end wire key pattern from `TimingGraphService`.
- Do not emit PIP names or full PIP lists in `candidate_path_group_snapshot.json`.
- It is acceptable to keep private region membership diagnostics in `rapidwright_enrichment.json` as long as the LLM snapshot remains compact.
- If Vivado congestion is not collected, still emit a `vivado` overlap object with `collected: false`, a `reason`, and no fake areas.
- If RapidWright pressure is not computed, still emit a `rapidwright_pressure` object with `computed: false`, a `reason`, and no fake regions.

Acceptance from `context.md`:

- No `congestion_available` field.
- No medium/high labels unless they are source-native and defined.
- Vivado congestion and RapidWright pressure are never mixed into one score.
- Per-group overlap refers to actual region IDs.

## Files To Inspect

Read only the prompt-specific context needed for this work:

- `docs/feature_extraction_reimplementation/implementation_plan.md`: Prompt 11 and the adjacent Prompt 10/12 boundaries.
- `docs/feature_extraction_reimplementation/context.md`: authority split, `vivado_congestion_summary`, `rapidwright_routing_pressure_summary`, `congestion_and_pressure_overlap`, route-branch fields, do/do-not list, and acceptance criteria for congestion/pressure separation.
- `docs/feature_extraction_reimplementation/prompts/prompt_09_add_rapidwright_route_branches.md`: route PIP key, route tile, and private diagnostics expectations.
- `docs/feature_extraction_reimplementation/prompts/prompt_10_add_fanout_and_blockers.md`: current enrichment flow and artifact expectations.
- `tools/feature_extraction/feature_extraction_benchmark.py`: benchmark entry point and artifact writing, if present from Prompt 1.
- `src/fpl26_agent/sessions/vivado_session.py`: persistent Vivado session and `run_tcl()` usage for adding a report command.
- `src/fpl26_agent/sessions/rw_worker_client.py`: worker request/response validation and feature extraction client protocol, if this file still owns the client seam.
- `java/rw_worker/src/main/java/com/fpl26/rw/TimingGraphService.java`: existing PIP keys, route tile logic, and route-branch traversal utilities.
- `java/rw_worker/src/main/java/com/fpl26/rw/GeometryService.java`: old pressure/congestion proxy implementation to replace conceptually, not to expose as `congestion_score`.
- `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupFeatureService.java`, if created by earlier prompts: preferred owner for candidate group RapidWright enrichment.

Likely files to edit or create:

- `src/fpl26_agent/features/vivado_congestion.py` or the existing feature module that owns Vivado global context collection.
- `src/fpl26_agent/features/global_context.py` if global context assembly was created by Prompt 6.
- `src/fpl26_agent/sessions/rw_worker_client.py` if the worker response contract needs to include pressure summaries.
- `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupFeatureService.java` or the existing candidate-group enrichment owner for pressure windows and overlap.
- `java/rw_worker/src/main/java/com/fpl26/rw/RwWorkerServer.java` only if worker dispatch/protocol must be extended.
- `tools/feature_extraction/feature_extraction_benchmark.py` to run the new collectors and write artifacts.
- Schema files from Prompt 0 only if they do not already allow the global summary and overlap fields from `context.md`.

Keep changes narrowly scoped to Prompt 11. If you touch additional files, explain why in your final summary.

## API And Documentation Verification

Before implementation, verify exact behavior locally and, where useful, online. Do not rely on memory for Vivado Tcl or RapidWright APIs.

Use these local references:

- `docs/api_refs/vivado/congestion_and_qor.md`: `report_design_analysis -congestion` project guidance and caveats.
- `docs/api_refs/vivado/session_and_checkpointing.md`: persistent Tcl session/checkpoint behavior if needed.
- `docs/api_refs/rapidwright/routing.md`: routed PIP, wire, node, and route inspection APIs.
- `docs/api_refs/rapidwright/method_cards/physical_cells_and_nets.md`: `Design.getNets()`, `Design.getNet()`, `Net.getPIPs()`, and pin/net inspection.
- `docs/api_refs/rapidwright/method_cards/device_navigation.md`: `Tile`, `Node`, `Wire`, and `PIP` coordinate/traversal APIs.

Useful official references:

- AMD UG835 `report_design_analysis`: `https://docs.amd.com/r/2023.1-English/ug835-vivado-tcl-commands/report_design_analysis`
- AMD UG906 congestion overview: `https://docs.amd.com/r/2025.1-English/ug906-vivado-design-analysis/Congestion`
- AMD UG906 congestion metrics: `https://docs.amd.com/r/en-US/ug906-vivado-design-analysis/Congestion-Metrics-for-7-Series-and-UltraScale-Device-Families`
- AMD congestion area and level definition: `https://docs.amd.com/r/2024.2-English/ug1388-acap-system-integration-validation-methodology/Congestion-Area-and-Level-Definition`
- RapidWright `Net` Javadoc: `https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/Net.html`
- RapidWright `PIP` Javadoc: `https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/PIP.html`
- RapidWright `Tile` Javadoc: `https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/Tile.html`

Verify at least:

- Whether your installed Vivado supports a structured format for `report_design_analysis -congestion`. Prefer structured output if reliable.
- If only text output is available, verify the exact table labels and congestion-window format before parsing.
- That `report_design_analysis -congestion` is valid after placed/implemented designs and understand that AMD documents it as whole-design congestion, not cell-scoped congestion.
- How Vivado expresses direction, congestion level, congestion utilization, and congestion window tiles in the installed version.
- Whether the report's congestion window tile names can be parsed into numeric X/Y coordinates for overlap.
- Whether `Net.getPIPs()` returns the routed PIPs needed for the loaded DCP.
- How to obtain PIP tile coordinates from `PIP.getTile()`.
- How to derive stable tile/PIP keys without serializing full PIP dumps into the LLM snapshot.

## Implementation Guidance

### Architecture

Keep ownership explicit:

- Vivado collection computes `vivado_congestion_summary`.
- RapidWright enrichment computes `rapidwright_routing_pressure_summary`.
- Candidate-group enrichment computes `congestion_and_pressure_overlap` by intersecting each group with the global Vivado congestion areas and RapidWright pressure windows.

Do not revive old LLM-facing flat fields such as:

- `congestion_score`
- `route_fragility_score`
- `pathology_guess`
- action scores
- root-cause labels
- recommended actions

The old Java `GeometryService.congestionScore(...)` may be useful as a warning about the old semantics, but it should not be adapted into the new field as if it were Vivado congestion.

### Vivado Congestion Collection

Add a small Vivado collector that:

1. Runs `report_design_analysis -congestion` through the existing persistent Vivado session.
2. Uses a structured report mode if the installed Vivado version reliably supports one.
3. Otherwise parses only the narrow fields required by the contract.
4. Emits `collected: false` with a reason if parsing is not reliable.
5. Writes raw or lightly normalized report text to a benchmark log artifact for debugging.
6. Emits only compact parsed fields into `global_context.json`.

Parsing expectations:

- Recognize relevant congestion tables and the stage they represent when possible.
- Parse `Direction`, `Congestion Level`, congestion/utilization percentage, and congestion window.
- Normalize bbox coordinates into `{xmin, xmax, ymin, ymax}`.
- Preserve source-native direction and level. Do not map levels to low/medium/high.
- Keep output bounded and deterministic.

If the report has no congestion areas, prefer a real collected object with `collected: true`, `num_reported_congestion_areas: 0`, `max_congestion_level: 0`, and `areas: []` only if the report successfully ran and the parser can confidently identify that there are no areas. Otherwise use `collected: false` with a reason.

### RapidWright Route-Pressure Summary

Extend the existing production RapidWright enrichment method from earlier prompts:

1. Iterate routed nets in the loaded DCP.
2. Collect routed PIPs and their tile coordinates.
3. Build bounded sliding or sparse windows with `window_size_tiles`, initially `[5, 5]`.
4. For each window, count `used_pips_in_window` and `unique_nets_crossing_window`.
5. Sort deterministically and emit top regions only.
6. Include private diagnostics in `rapidwright_enrichment.json`, such as total routed nets considered, total PIPs considered, skipped net counts, window size, emitted region count, and reason when not computed.

Performance requirements:

- Avoid an O(device_tiles * all_pips) full-grid scan when sparse PIP data can generate candidate windows.
- Bound emitted regions and private samples.
- Keep JSON finite and deterministic.
- Do not dump all PIPs, all nets, or a full heat map into the LLM snapshot.

### Per-Group Overlap

For each emitted candidate group:

1. Use existing resolved route branch PIP/tile evidence from Prompts 7 through 9.
2. Build the candidate group's unique route-PIP set and route-tile coordinate set.
3. Build the group's worst-path or representative worst-path PIP set from available route-branch diagnostics.
4. Intersect group PIPs and group cells with Vivado congestion bbox areas.
5. Intersect group PIPs with RapidWright pressure region bboxes.
6. Emit only regions with meaningful overlap, unless an empty list is needed to show that the computation ran and found none.

Use exact region IDs from the global summaries. A per-group overlap area must never reference an ID that does not exist in the corresponding global summary.

When data is missing, keep it explicit:

- If group PIPs are unavailable, record a diagnostic such as `group_route_pips_unavailable`.
- If group cell coordinates are unavailable, set `num_path_cells_inside` only when real cell-coordinate evidence exists; otherwise omit the area or add a private diagnostic rather than fabricating `0`.
- If no overlap exists after successful computation, emit `areas: []` or `regions: []` with collected/computed true.

### Error Handling

- Vivado report failure should not crash the entire feature extraction if the benchmark can still produce a truthful snapshot; emit `collected: false` with a clear reason and save the report error in logs.
- RapidWright worker failure for route pressure should mark the RapidWright pressure summary and per-group pressure overlap as not computed, unless the overall feature extraction contract treats worker failure as fatal.
- Schema validation failures, non-finite values, impossible fractions, or dangling region IDs are prompt-related failures and must be fixed.
- Do not silently convert unresolved data into zeros that look like real absence.

### Determinism

- Region IDs must be deterministic for the same input DCP and configuration.
- Candidate group order and IDs must remain determined by earlier prompts, not by pressure or congestion rank.
- JSON output must be deterministic, finite, and stable across repeat runs on the same DCP.
- Sort areas/regions before assigning IDs unless preserving an explicitly documented source report order.

## Benchmark Artifacts

Update `tools/feature_extraction/feature_extraction_benchmark.py` so it writes:

- `vivado_congestion_report.txt` or equivalent raw report log when Vivado congestion is attempted.
- `rapidwright_enrichment.json` with route-pressure diagnostics and per-group overlap diagnostics.
- `global_context.json` containing `vivado_congestion_summary` and `rapidwright_routing_pressure_summary`.
- `candidate_path_group_snapshot.json` with each candidate group's `congestion_and_pressure_overlap`.
- `final_feature_extraction.json` combining the global context and snapshot.

No LLM-facing artifact may include:

- `congestion_available`
- legacy `congestion_score`
- a combined congestion/pressure score
- low/medium/high congestion labels invented by this code
- root-cause labels
- recommended actions
- full PIP dumps
- full route-pressure heat maps

## Testing And Benchmark Requirements

Do not run the full recipe portfolio benchmark. Do not run the full unit-test suite.

Use focused compile checks for touched Python and Java code. For example:

```powershell
python -m compileall -q src\fpl26_agent tools\feature_extraction
```

If Java worker code changes, run the narrow worker compile/build command established by the earlier prompts or by the feature extraction benchmark's `--compile-worker auto` path.

Run the lightweight feature extraction benchmark on one small DCP:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --compile-worker auto --max-paths 200 --nworst 10 --top-k-candidate-groups 5 --selector-validation-max-paths 30 --selector-validation-nworst 30 --path-group-validation-max-paths 20 --path-group-validation-nworst 20
```

If time and tools permit, run the same benchmark on:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter amd_mini-isp_2025.1 --max-dcps 1 --compile-worker auto --max-paths 200 --nworst 10 --top-k-candidate-groups 5 --selector-validation-max-paths 30 --selector-validation-nworst 30 --path-group-validation-max-paths 20 --path-group-validation-nworst 20
```

If this prompt adds explicit benchmark flags such as `--collect-vivado-congestion auto` or `--route-pressure-window-size 5`, include them in the benchmark command and document them in the prompt-specific final summary.

Inspect the newest benchmark output directory. Passing behavior requires:

- `global_context.json` exists and has `vivado_congestion_summary`.
- `global_context.json` has no `congestion_available`.
- If Vivado congestion was collected, `vivado_congestion_summary.source` is `"report_design_analysis -congestion"`, `areas` is a list, IDs are deterministic, levels are integers, bbox coordinates are numeric, and `routing_utilization_percent` values are finite when present.
- If Vivado congestion was not collected, `vivado_congestion_summary.collected` is `false` and has a clear reason.
- `global_context.json` has `rapidwright_routing_pressure_summary.source == "routed_dcp"` when computed.
- `rapidwright_routing_pressure_summary.definition` explicitly says it is not Vivado congestion.
- `rapidwright_routing_pressure_summary.window_size_tiles` is present when computed.
- `top_pressure_regions` is bounded, deterministic, and contains finite non-negative counts.
- Each candidate group in `candidate_path_group_snapshot.json` has `congestion_and_pressure_overlap.vivado` and `.rapidwright_pressure`.
- Every per-group Vivado `area_id` references a real global Vivado congestion area.
- Every per-group RapidWright `region_id` references a real global RapidWright pressure region.
- Fractions are finite and in `[0.0, 1.0]`.
- No legacy `congestion_score`, `route_fragility_score`, `pathology_guess`, root-cause label, action recommendation, or action score appears in the new LLM-facing snapshot.
- `rapidwright_enrichment.json` contains enough private diagnostics to explain computed or skipped pressure/overlap fields without dumping full PIP lists.

A regression is any missing required summary, dangling overlap region ID, mixed Vivado/RapidWright congestion semantics, fake zero values for failed collection, non-finite JSON values, candidate ID/order instability, full PIP/heat-map dumps in the LLM snapshot, or a benchmark failure that affects this prompt's required behavior.

## Handling Failing Checks

Do not delete failing checks or benchmark validations merely to make the run pass.

Preserve and fix a failing check when it still represents intended behavior, reveals a regression, exposes missing compatibility, or covers an edge case this prompt should handle.

Rewrite a check only when it asserts intentionally changed behavior, the new intended behavior is documented, the rewritten check gives equivalent or better coverage, and the reason is explained.

Remove a check only when it is obsolete, no longer corresponds to a valid requirement, replacement coverage exists where appropriate, and the final summary explains why removal was correct.

Benchmark failures must be investigated. Do not ignore or hand-wave failures in Vivado congestion parsing, RapidWright pressure computation, overlap references, schema validation, or artifact writing.

## Completion Criteria

You may finish only after:

- Vivado congestion summary collection is implemented or explicitly and truthfully reports not collected.
- RapidWright route-pressure summary computation is implemented or explicitly and truthfully reports not computed.
- Per-candidate-group congestion/pressure overlap is implemented.
- Legacy flat congestion semantics are not used as LLM-facing congestion evidence.
- Changes are limited to the necessary files for Prompt 11.
- All relevant congestion/pressure requirements from `context.md` are respected.
- Vivado `report_design_analysis -congestion` behavior and RapidWright PIP/net/tile APIs used by the implementation have been verified against local docs and, where useful, official docs.
- Focused compile checks pass.
- The lightweight feature extraction benchmark passes on at least one small DCP, or any environment blocker is clearly reported.
- Benchmark outputs and logs are inspected for the invariants above.
- No prompt-related regressions remain unexplained.
- No stale TODOs remain in implemented code paths.
- The final response summarizes what changed, how correctness was proved, what docs/API references were used, and what remains intentionally deferred.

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
