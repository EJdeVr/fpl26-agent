Prompt 9

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

## Add RapidWright Route Branches

Implement Prompt 9 from `docs/feature_extraction_reimplementation/implementation_plan.md`: extend the production RapidWright candidate-group enrichment path with route-branch evidence.

This prompt depends on Prompts 0 through 8. If the production contracts, feature extraction benchmark, Vivado critical-path export, candidate group builder, Vivado selector validation, Vivado path-group validation, minimal global context, RapidWright mapping bridge, or RapidWright placement geometry are missing, stop and report that the prerequisite prompt work is incomplete. Do not create a parallel feature extraction path, a benchmark-only route extractor, or a new schema family.

Do not run the full recipe portfolio benchmark. Do not run the full unit-test suite. Do not inspect broad test suites. Use focused compile checks and the feature extraction benchmark artifact as proof.

## What This Prompt Is For

Earlier prompts made Vivado responsible for timing-critical candidate group discovery and validation, then connected those candidate groups to RapidWright and added placement geometry. This prompt adds RapidWright route evidence for the specific data branches that correspond to Vivado timing pins.

After this prompt:

- The same production RapidWright enrichment method from Prompts 7 and 8 returns `route_branches` for each candidate path group where routed branch evidence can be resolved.
- `rapidwright_enrichment.json` contains route-branch diagnostics and any private route resource keys needed by later cross-group overlap work.
- `candidate_path_group_snapshot.json` contains concise `route_branches` arrays for emitted candidate groups.
- `final_feature_extraction.json` includes the enriched snapshot.
- The final LLM snapshot includes route counts and detour evidence, but not full PIP dumps.

Do not implement fanout hot-net summaries, blockers, Vivado congestion parsing, RapidWright route-pressure windows, branch splitting, cross-group context, derived evidence flags, LLM decision output, or physopt execution in this prompt.

Do not introduce runtime code or artifact names that contain implementation-sequence wording such as `phase`. Production code should be named by concepts such as candidate groups, RapidWright enrichment, route branches, and route evidence.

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
- Do not revive old flat aggregate fields such as `congestion_score`, `route_fragility_score`, `pathology_guess`, or score-based route diagnoses as LLM-facing evidence.

RapidWright's final responsibilities include placement geometry, route geometry, detour metrics, fanout/load spread, route-pressure proxy, cross-group physical overlap, hard-block endpoint context, and local site headroom. This prompt owns only route-branch evidence for already-emitted candidate groups.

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

This prompt fills `route_branches` with real RapidWright route evidence. Leave `fanout`, `blockers`, `congestion_and_pressure_overlap`, `cross_group_context`, and `derived_evidence_flags` unchanged, empty, or explicitly not computed according to the existing contracts.

## Route Branch Contract

`context.md` defines route branches as RapidWright route features for specific data branches corresponding to Vivado timing pins:

```json
"route_branches": [
  {
    "source": "RapidWright routed net/PIP traversal",
    "net": "isp_int/skidbuffer2_inst/skid_tvalid",
    "source_pin": "isp_int/skidbuffer2_inst/skid_tvalid_reg/Q",
    "sink_pin": "isp_int/ccm_inst/pipe_3_tlast_i_1/I1",
    "fanout": 206,
    "appears_in_path_count": 4,
    "routed_length_tiles": 96,
    "direct_distance_tiles": 32,
    "detour_ratio": 3.0,
    "route_tile_count": 41,
    "route_pip_count": 55,
    "alternate_routing_richness": 0.22,
    "clock_like": false
  }
]
```

Preserve these field meanings:

- `source`: always `"RapidWright routed net/PIP traversal"` for computed branch evidence.
- `net`: Vivado/RapidWright net name for the branch.
- `source_pin`: physical/data branch source pin corresponding to the Vivado export, usually the launch-side output pin such as a register `Q`.
- `sink_pin`: physical/data branch sink pin corresponding to the Vivado export, such as a LUT input or capture pin.
- `fanout`: RapidWright net fanout, using the verified `Net` API.
- `appears_in_path_count`: number of captured candidate-group timing paths that use the same `(net, source_pin, sink_pin)` branch.
- `routed_length_tiles`: approximate route length from traversed route tiles/nodes.
- `direct_distance_tiles`: Manhattan distance from branch source tile to branch sink tile.
- `detour_ratio`: `routed_length_tiles / max(1, direct_distance_tiles)`, clamped to at least `1.0` if the route-length approximation can undercount.
- `route_tile_count`: number of unique route tiles used by the branch.
- `route_pip_count`: number of PIPs used by the branch.
- `alternate_routing_richness`: final-schema field for local alternative routing availability. If you compute it in this prompt, keep it deterministic, bounded to `[0.0, 1.0]`, and document the exact calculation in code comments or implementation docs. If the implementation plan or existing schema leaves it deferred, keep an explicit not-computed status outside the concise LLM branch object rather than inventing a number.
- `clock_like`: boolean flag for branches driven by clock-like nets. Verify the exact RapidWright API before using it; `Net.isClockNet()` is the likely starting point.

Do not call any branch a timing root cause. These fields are geometric and topological evidence only.

Recipe-relevant context from `context.md`: route branch evidence lets a later LLM reason about `routing_opt` when it sees high `net_delay_percent`, high branch `detour_ratio`, meaningful `route_pip_count`, high net delay in one or a few branches, low or moderate logic levels, and congestion/pressure overlap from later prompts. This prompt must provide the branch evidence, not the recommendation.

## Route Calculations To Preserve

Use the existing RapidWright route traversal logic where possible, especially the current `TimingGraphService` branch-walk patterns, but refactor it so the output is per-candidate evidence instead of flat aggregate scores.

Required calculation details:

- Build branch records from the candidate group's captured/validated timing paths, not from global critical paths selected by RapidWright.
- Prefer the Vivado-exported branch source/sink pins from the path export when selecting the branch source and sink.
- Keep `timing_startpoint_pin` distinct from `first_data_source_pin`. `first_data_source_pin` is the physical branch launch pin for RapidWright route geometry.
- Resolve branch source and sink pins through the Prompt 7 mapping bridge. Do not silently substitute unrelated pins if the requested branch cannot be resolved.
- For each selected unique branch key `(net, source_pin, sink_pin)`, count how many candidate-group paths contain it and emit that count as `appears_in_path_count`.
- Resolve the `Net` from the exported net name first. If prior Prompt 7 mapping already established a safer normalization path for hierarchy or physical net-name consistency, use that path.
- Use RapidWright routed resources from the loaded routed DCP. Do not ask RapidWright to route or mutate the design in this prompt.
- Use `Net.getPIPs()` or the verified equivalent to obtain PIPs used by the net. Verify exact API behavior against local and official docs before implementation.
- Walk a specific source-to-sink branch rather than counting the entire multi-sink net when possible.
- A good existing pattern is: build an end-node to start-node map from net PIPs, resolve the source and sink connected nodes, then walk from the sink node back to the source node, collecting nodes and PIPs along that branch.
- Detect ambiguous routed graphs. If multiple PIPs drive the same downstream node, or a branch walk cannot reach the selected source, do not fabricate branch evidence. Record a diagnostic in `rapidwright_enrichment.json` and omit or mark the affected branch unavailable according to the established contract.
- `routed_length_tiles` should be the sum of tile-to-tile Manhattan distances along the walked branch nodes/PIPs. If source and sink resolve to the same node, the routed length may be `0` and the detour ratio should still be `1.0`.
- `direct_distance_tiles` should be the Manhattan distance between the resolved source tile and sink tile. Prefer `Tile.getManhattanDistance(Tile)` if verified.
- `detour_ratio = max(1.0, routed_length_tiles / max(1, direct_distance_tiles))`.
- `route_tile_count` should count unique route tiles in the selected branch. Include tiles from branch nodes/PIPs and include source/sink tiles consistently. Use a deterministic tile key such as tile name.
- `route_pip_count` should count unique PIPs in the selected branch, not every PIP on the full net unless the selected branch is the whole net. Use a deterministic PIP key internally.
- `fanout` should be non-negative and sourced from RapidWright net connectivity.
- `clock_like` should be source-backed and deterministic. If the API reports a clock net, set it true. Avoid broad name-only heuristics unless documented as a fallback.
- Sort emitted branches deterministically. Prefer higher `appears_in_path_count`, then worse representative path rank if available, then higher `detour_ratio`, then `net`, `source_pin`, `sink_pin`.
- Keep the LLM snapshot bounded. If a group has many branches, emit a small deterministic top-N list based on the sorted order. Put any wider diagnostics in `rapidwright_enrichment.json`, not in the LLM snapshot.

If Prompt 8 left route-derived `geometry` fields explicitly not computed, you may fill `geometry.route_bbox_tiles`, `geometry.route_centroid_xy`, and `geometry.route_detour_shape` only when they fall directly out of the branch route traversal and the existing schema has a clear place for them. Do not turn that into a broad geometry refactor. The required output for this prompt is `route_branches`.

## Required Reading

Read only the relevant parts:

- `AGENTS.md`: project objective, Vivado/RapidWright authority split, persistent sessions, checkpoint ownership, and working rules.
- `docs/feature_extraction_reimplementation/implementation_plan.md`: item 9 only, plus the immediately adjacent items 8 and 10 so you respect the boundary.
- `docs/feature_extraction_reimplementation/context.md`: authority split, candidate group snapshot shape, route branch field definitions, route-branch calculation notes, recipe-relevant evidence table, and do/do-not list.
- `docs/feature_extraction_reimplementation/prompts/prompt_07_add_rapidwright_mapping_bridge.md`: current mapping report and worker-method contract.
- `docs/feature_extraction_reimplementation/prompts/prompt_08_add_rapidwright_placement_geometry.md`: current RapidWright enrichment flow and geometry artifact updates.
- `java/rw_worker/src/main/java/com/fpl26/rw/TimingGraphService.java`: existing branch walk, detour, fanout, clock-like, PIP key, and route tile logic to refactor or reuse.
- `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupFeatureService.java` if Prompt 7 created it: production candidate-group enrichment service to extend.
- `src/fpl26_agent/sessions/rw_worker_client.py`: Python worker client method and response validation for candidate group enrichment.
- `tools/feature_extraction/feature_extraction_benchmark.py`: benchmark artifact flow that must write updated `rapidwright_enrichment.json`, `candidate_path_group_snapshot.json`, and `final_feature_extraction.json`.

Useful only if blocked:

- `java/rw_worker/src/main/java/com/fpl26/rw/RwWorkerServer.java`: worker protocol registration if the candidate-group enrichment method needs a protocol extension.
- `src/fpl26_agent/features/rapidwright_mapping.py` or the RapidWright enrichment module created by Prompt 7/8.
- Schema files from Prompt 0 if the route branch contract is too narrow.

Keep changes limited to the files required for this prompt. If you need to touch an additional file, make the reason clear in the final summary.

## API And Documentation Verification

Do not rely on memory for RapidWright APIs or routed-resource behavior. Before implementing or changing route traversal code, verify the exact methods and semantics you use against local docs and, where useful, official docs.

Local docs that are directly relevant:

- `docs/api_refs/rapidwright/routing.md`: route traversal concepts and caveats.
- `docs/api_refs/rapidwright/method_cards/physical_cells_and_nets.md`: `Design`, `Net`, and `SitePinInst` lookup/connectivity APIs.
- `docs/api_refs/rapidwright/method_cards/device_navigation.md`: `Tile`, `Node`, `Wire`, and `PIP` traversal APIs.
- `docs/api_refs/rapidwright/timing_model.md`: reminder that RapidWright timing is not Vivado signoff truth.

External documentation targets that are relevant if you need confirmation:

- RapidWright `Net` Javadoc: `https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/Net.html`
- RapidWright `SitePinInst` Javadoc: `https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/SitePinInst.html`
- RapidWright `PIP` Javadoc: `https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/PIP.html`
- RapidWright `Node` Javadoc: `https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/Node.html`
- RapidWright `Tile` Javadoc: `https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/Tile.html`
- RapidWright `DesignTools` Javadoc: `https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/DesignTools.html`
- RapidWright RWRoute timing-driven routing docs: `https://www.rapidwright.io/docs/RWRoute_timing_driven_routing.html`

Facts to verify before use:

- Whether `Net.getPIPs()` returns the routed PIPs needed for a loaded DCP.
- Whether `Net.getFanOut()` is the right source for fanout in this context.
- Whether `Net.isClockNet()` is the right source for `clock_like`.
- How to resolve `SitePinInst` and connected `Node` from a Vivado pin name with the existing mapping bridge.
- How to derive a stable PIP key from `PIP` without serializing a full PIP dump into the LLM snapshot.
- Whether `Tile.getManhattanDistance(Tile)` is available and appropriate for direct distance.
- What caveats apply to multi-source or alternate-source nets.

## Implementation Guidance

### Intended Architecture

Extend the production candidate-group RapidWright enrichment path introduced by Prompts 7 and 8.

The intended data flow is:

`candidate_path_group_snapshot` plus bounded representative/validated paths -> Prompt 7 resolved object model -> Prompt 8 placement geometry -> route branch traversal for candidate paths -> `rapidwright_enrichment.json` diagnostics and internal route keys -> concise `route_branches` in `candidate_path_group_snapshot.json`.

Do not call the old legacy `get_feature_snapshot` flat feature vector the new output. Do not emit only global `max_detour_ratio` or `mean_detour_ratio_top10`. The new output must be per candidate group and per branch.

### Likely Files To Edit

The exact file names may differ slightly depending on how Prompts 7 and 8 were implemented. Prefer the existing owner modules from those prompts.

Likely Java files:

- `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupFeatureService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/TimingGraphService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/RwWorkerServer.java` only if the worker protocol needs registration changes

Likely Python files:

- `src/fpl26_agent/sessions/rw_worker_client.py`
- `src/fpl26_agent/features/rapidwright_mapping.py` or the RapidWright enrichment module created earlier
- `src/fpl26_agent/features/contracts.py` only if route branch validation/serialization helpers belong there
- `tools/feature_extraction/feature_extraction_benchmark.py`

Likely schema files:

- `schemas/candidate_path_group_snapshot.schema.json` only if it does not already allow the route branch fields from Prompt 0

### Candidate Branch Selection

For each candidate group:

1. Use the group-local timing paths that were validated by Vivado in Prompt 4.
2. For each timing path, inspect the ordered nets and exported branch source/sink pins.
3. Build unique branch keys from `(net, source_pin, sink_pin)`.
4. Count `appears_in_path_count`.
5. Resolve each branch through the RapidWright mapping bridge.
6. Compute route evidence for resolved branches.
7. Sort and cap the emitted list deterministically.

Do not use module-prefix grouping, broad clock groups, fuzzy hierarchy, or RapidWright criticality. Candidate group identity and criticality still come from Vivado.

### Route Traversal

Reuse or refactor existing `TimingGraphService` logic where it is correct:

- routed net graph construction from PIPs,
- source/sink connected-node resolution,
- branch walk from sink node to source node,
- route tile/PIP key collection,
- fanout and clock-like net checks,
- direct tile distance,
- detour ratio clamping.

Change its output shape so it can return route evidence for each candidate group branch rather than only aggregate fields.

If the existing route logic depends on `ContestPath`, either:

- adapt it to a candidate-group path representation from the new Vivado export, or
- add a small adapter that converts bounded candidate-group path records into the existing route traversal input.

Do not let this adapter reintroduce a global top-path flat feature snapshot.

### Diagnostics And Private Route Keys

The LLM-facing branch object must not include full PIP dumps. It should contain counts and scalar evidence only.

However, later cross-group context needs real overlap objects. Preserve route resource identity in `rapidwright_enrichment.json` or another private/non-LLM artifact:

- deterministic `route_tile_keys` for each resolved branch,
- deterministic `route_pip_keys` for each resolved branch,
- unresolved branch diagnostics,
- ambiguity diagnostics,
- enough candidate/group/branch IDs to tie private keys back to LLM branch summaries.

Keep this private diagnostic data bounded to emitted candidate groups and selected branches. Do not dump the full routed design.

### Error Handling

A missing or ambiguous route branch should not silently disappear. Record a diagnostic with:

- `candidate_group_id`,
- `net`,
- `source_pin`,
- `sink_pin`,
- reason such as `net_not_resolved`, `source_pin_not_resolved`, `sink_pin_not_resolved`, `branch_walk_unavailable`, `ambiguous_routed_graph`, or `unrouted_or_zero_pip_branch`,
- whether the branch was omitted from the concise snapshot.

The whole benchmark should fail only for structural problems such as:

- RapidWright worker cannot start,
- checkpoint identity mismatch,
- malformed candidate snapshot,
- duplicate candidate group IDs,
- worker protocol failure,
- invalid JSON output,
- non-finite numeric values,
- schema validation failure for required route-branch fields.

If a branch has a real zero-PIP route and source/sink tiles resolve, emit real evidence with `route_pip_count: 0` and `detour_ratio: 1.0`. Do not treat all zero-PIP branches as errors.

### Determinism And Performance

- Keep candidate group order unchanged from the Vivado-ranked snapshot.
- Do not let branch list ordering depend on Java `HashMap` or `HashSet` iteration.
- Sort all emitted and diagnostic lists deterministically.
- Use bounded candidate groups and bounded branches per group.
- Cache per-net routed graph construction within a worker request so repeated branches on the same net do not rebuild route maps repeatedly.
- Avoid traversing all design nets unless a bounded fallback is required for a specific unresolved branch.
- JSON must remain finite and deterministic.

### Compatibility

- Preserve the existing benchmark command-line interface from Prompt 1.
- Preserve the existing `rapidwright_mapping_report.json` and placement geometry output from Prompts 7 and 8.
- Preserve existing candidate group IDs, order, selector fields, timing fields, and geometry fields.
- Do not remove old runtime code unless this prompt explicitly replaces an implemented route-branch dependency. If legacy flat feature code remains elsewhere, do not route the new feature extraction through it.
- Do not add action compatibility, allowed action lists, or physopt recommendations to the snapshot.

## Snapshot And Artifact Updates

Update `tools/feature_extraction/feature_extraction_benchmark.py` so it writes:

- updated `rapidwright_enrichment.json` containing mapping, placement geometry, route branch summaries, private route keys, and route diagnostics,
- updated `candidate_path_group_snapshot.json` with each candidate group's concise `route_branches`,
- updated `final_feature_extraction.json`.

Passing `route_branches` examples should look like:

```json
{
  "source": "RapidWright routed net/PIP traversal",
  "net": "isp_int/skidbuffer2_inst/skid_tvalid",
  "source_pin": "isp_int/skidbuffer2_inst/skid_tvalid_reg/Q",
  "sink_pin": "isp_int/ccm_inst/pipe_3_tlast_i_1/I1",
  "fanout": 206,
  "appears_in_path_count": 4,
  "routed_length_tiles": 96,
  "direct_distance_tiles": 32,
  "detour_ratio": 3.0,
  "route_tile_count": 41,
  "route_pip_count": 55,
  "clock_like": false
}
```

If `alternate_routing_richness` is implemented in this prompt, include it in the branch object and ensure it is finite and bounded. If not, keep the concise branch object aligned with the existing schema's explicit unavailable mechanism.

No branch in `candidate_path_group_snapshot.json` may include:

- full PIP names/lists,
- full route node lists,
- full netlists,
- full timing path chains,
- root-cause labels,
- recommended actions,
- route scores.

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
- `candidate_path_group_snapshot.json` contains a `route_branches` array for each emitted candidate group.
- Resolved branches contain `source`, `net`, `source_pin`, `sink_pin`, `fanout`, `appears_in_path_count`, `routed_length_tiles`, `direct_distance_tiles`, `detour_ratio`, `route_tile_count`, `route_pip_count`, and `clock_like`.
- Numeric branch fields are finite.
- Counts are non-negative integers.
- `appears_in_path_count` is positive for emitted branches.
- `detour_ratio >= 1.0`.
- `detour_ratio` matches `routed_length_tiles / max(1, direct_distance_tiles)` after clamping and rounding policy.
- `route_pip_count` matches the number of unique PIPs in the selected branch walk recorded in the private enrichment artifact.
- `route_tile_count` matches the number of unique route tiles in the selected branch walk recorded in the private enrichment artifact.
- Short direct or zero-PIP branches have ratios near `1.0` when present.
- High-detour branches have `routed_length_tiles` meaningfully larger than `direct_distance_tiles`.
- No full PIP dumps, route node lists, full path chains, root-cause labels, or recommended actions appear in the LLM snapshot.
- `rapidwright_enrichment.json` contains diagnostics for unresolved or ambiguous branches instead of silent omission.
- Candidate group IDs and order remain stable relative to the Prompt 8 output for the same timing state.
- Existing placement `geometry` fields from Prompt 8 remain present and valid.
- No fanout hot-net summary, blockers, congestion areas, route-pressure windows, cross-group relationships, or derived evidence flags are introduced by this prompt.

A regression is any missing enrichment artifact, worker protocol break, checkpoint identity mismatch, candidate ID/order instability, fake route evidence for unresolved branches, full PIP dumps in the LLM snapshot, non-finite JSON values, legacy flat route scores replacing per-branch evidence, or benchmark failure that affects this prompt's required behavior.

## Handling Failing Checks

Do not delete failing checks or benchmark validations merely to make the run pass.

Fix the implementation when a failing check still represents intended behavior. Rewrite a check only when it asserts behavior that has intentionally changed, the new intended behavior is documented, and the rewritten check provides equivalent or better coverage. Remove a check only when it is obsolete, no longer corresponds to a valid requirement, replacement coverage exists where appropriate, and the final summary explains why removal was correct.

Benchmark failures must be investigated. Do not ignore failures that affect this prompt's required behavior.

## Completion Criteria

You may finish only after:

- RapidWright route-branch enrichment is implemented end to end,
- changes are limited to the necessary files,
- all relevant route-branch requirements from `context.md` are respected,
- RapidWright route, net, pin, tile, node, and PIP API behavior used by the implementation has been verified against local docs and, where useful, official docs,
- focused compile checks pass,
- the lightweight feature extraction benchmark passes on at least one small DCP or a real environment blocker is documented,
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
