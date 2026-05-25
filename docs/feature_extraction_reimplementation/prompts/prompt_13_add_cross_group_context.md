Prompt 13

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

## Add Cross-Group Context

Implement Prompt 13 from `docs/feature_extraction_reimplementation/implementation_plan.md`: add `features/cross_group.py` and populate `candidate_path_group_snapshot.cross_group_context`.

This prompt depends on Prompts 0 through 12. If the production contracts, feature extraction benchmark, Vivado critical-path export, candidate group builder, Vivado selector validation, Vivado path-group validation, minimal global context, RapidWright mapping, placement geometry, route branches, fanout/blockers, congestion/route-pressure overlap, or branch splitting are missing, stop and report the prerequisite gap. Do not create a parallel extractor, benchmark-only context builder, or new schema family.

Do not run the full recipe portfolio benchmark. Do not run the full unit-test suite. Do not inspect broad test suites. Use focused compile checks and the feature extraction benchmark artifact as proof.

## What This Prompt Is For

Earlier prompts emit top-K deterministic candidate path groups in current criticality order. Each group already has stable IDs, Vivado timing, validated selectors, generated Vivado path-group names, RapidWright physical evidence, route branches, fanout/blocker evidence, congestion/pressure overlap, and optional branch splitting.

This prompt adds the relationship evidence that lets a later LLM decide whether a secondary candidate group may reasonably be included alongside the current most critical group in a single post-route `phys_opt_design -path_groups {...}` command. It does not recommend any action. It only reports overlap evidence.

After this prompt:

- `candidate_path_group_snapshot.cross_group_context.reference_group_id` equals `candidate_path_group_snapshot.current_most_critical_group_id`.
- Relationships are computed only between the current most critical emitted group and each other emitted candidate group.
- No all-vs-all matrix is produced.
- Relationships include shared data sources, shared nets, route PIP/tile overlap, shared Vivado congestion areas, shared RapidWright pressure regions, and timing comparison fields.
- Relationship fields are source-backed by existing candidate group data and private RapidWright/Vivado diagnostics from earlier prompts.
- Candidate group IDs, selectors, timing, ranking, and group ordering are not changed by cross-group context.
- The feature extraction benchmark writes an updated `candidate_path_group_snapshot.json` and `final_feature_extraction.json` containing the cross-group context.

Do not implement derived evidence flags, LLM decision output, runtime measurement replacement, legacy feature removal, physopt execution, previous-attempt history, or multi-action planning in this prompt.

Do not introduce runtime code or artifact names that contain implementation-sequence wording such as `phase`. Name production code by concepts such as cross-group context, relationships, overlap evidence, route overlap, and shared regions.

## Relevant Context

Preserve these architecture constraints from `context.md`:

- One target device and one target clock domain are assumed.
- Vivado owns timing truth and Vivado path-group semantics.
- Vivado identifies what is timing-important.
- RapidWright explains what Vivado-identified timing-critical candidate groups physically look like.
- RapidWright must not decide criticality and must not replace Vivado timing.
- The LLM receives evidence, not deterministic root-cause labels or heuristic scores.
- The snapshot contains top-K deterministic candidate path groups in current criticality order.
- All emitted groups are first-class candidate groups. Do not split the model into `anchor_candidate_group` and `related_candidate_groups`.
- The only special top-level field is `current_most_critical_group_id`, which identifies the group containing the current absolute worst setup path.
- Group IDs are stable across iterations and do not depend on criticality rank.
- Cross-group context is computed only between the group named by `current_most_critical_group_id` and each other emitted group.
- Do not send full netlists, all paths, all constraints, full PIP dumps, all route-pressure windows, or all high-fanout nets.
- Do not emit root-cause labels, recommended actions, action scores, vague congestion labels, or legacy flat feature fields.

RapidWright's final responsibilities include placement geometry, route geometry, detour metrics, fanout/load spread, route-pressure proxy, cross-group physical overlap, hard-block endpoint context, and local site headroom. This prompt owns only the cross-group physical overlap subset and must use the already emitted top-K groups.

The snapshot shape remains:

```json
{
  "schema_version": "llm_physopt_candidate_path_group_snapshot_v2",
  "iteration": 7,
  "target_clock": "clk_fpl26contest",
  "current_most_critical_group_id": "pg_13af0e919c",
  "candidate_path_groups": [],
  "cross_group_context": {}
}
```

Each candidate group is still a first-class object in `candidate_path_groups`:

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

This prompt fills only the top-level `cross_group_context`. It must not move fields out of `candidate_path_groups` or add secondary-group summaries that duplicate full candidate group objects.

## Cross-Group Context Contract

`context.md` defines cross-group context as:

```json
"cross_group_context": {
  "reference_group_id": "pg_13af0e919c",
  "definition": "Relationships are measured only between the current most critical group and each other emitted candidate group.",
  "relationships": [
    {
      "other_candidate_group_id": "pg_8ab22c1a93",
      "relationship_reasons": [
        "shared_first_data_source_pin",
        "shared_net",
        "shared_route_pips",
        "shared_vivado_congestion_area"
      ],
      "timing_comparison": {
        "reference_worst_slack_ns": -1.686,
        "other_worst_slack_ns": -1.421,
        "other_tns_ns": -4.1
      },
      "shared_data_sources": [
        "isp_int/skidbuffer2_inst/skid_tvalid_reg/Q"
      ],
      "shared_nets": [
        "isp_int/skidbuffer2_inst/skid_tvalid"
      ],
      "route_overlap": {
        "shared_route_pip_count": 19,
        "shared_route_tile_count": 14,
        "reference_fraction_route_pips_shared": 0.35,
        "other_fraction_route_pips_shared": 0.28
      },
      "shared_physical_regions": {
        "vivado_congestion_area_ids": [
          "vivado_cong_0"
        ],
        "rapidwright_pressure_region_ids": [
          "rw_pressure_0"
        ]
      }
    }
  ]
}
```

Preserve these field meanings:

- `reference_group_id`: exactly the current `current_most_critical_group_id`.
- `definition`: use the neutral wording from `context.md`; do not use "anchor".
- `relationships`: bounded deterministic list comparing the reference group to each other emitted candidate group.
- `other_candidate_group_id`: candidate group ID for the other emitted group.
- `relationship_reasons`: deterministic list of short reason labels supported by non-empty overlap evidence.
- `timing_comparison.reference_worst_slack_ns`: `timing.worst_slack_ns` from the reference candidate group.
- `timing_comparison.other_worst_slack_ns`: `timing.worst_slack_ns` from the other candidate group.
- `timing_comparison.other_tns_ns`: `timing.tns_ns` from the other candidate group.
- `shared_data_sources`: shared exact data-source pins, usually `selector.first_data_source_pin`.
- `shared_nets`: shared exact net names from candidate route/fanout/path evidence.
- `route_overlap.shared_route_pip_count`: count of unique route PIP identity keys shared by the reference and other candidate group.
- `route_overlap.shared_route_tile_count`: count of unique route tile identity keys shared by the reference and other candidate group.
- `route_overlap.reference_fraction_route_pips_shared`: `shared_route_pip_count / reference_unique_route_pip_count`, using the real reference denominator from private route diagnostics.
- `route_overlap.other_fraction_route_pips_shared`: `shared_route_pip_count / other_unique_route_pip_count`, using the real other-group denominator from private route diagnostics.
- `shared_physical_regions.vivado_congestion_area_ids`: Vivado congestion area IDs that both groups overlap.
- `shared_physical_regions.rapidwright_pressure_region_ids`: RapidWright route-pressure region IDs that both groups overlap.

If no secondary groups are emitted, still emit:

```json
"cross_group_context": {
  "reference_group_id": "pg_...",
  "definition": "Relationships are measured only between the current most critical group and each other emitted candidate group.",
  "relationships": []
}
```

If there are candidate groups but `current_most_critical_group_id` does not reference one of them, treat that as a prompt-related error. Do not guess a reference group by rank.

## Relationship Reasons

Use a small stable reason vocabulary. At minimum support the labels from `context.md`:

- `shared_first_data_source_pin`
- `shared_net`
- `shared_route_pips`
- `shared_vivado_congestion_area`
- `shared_rapidwright_pressure_region`

You may also support `shared_route_tiles` if route-tile overlap is computed separately from route-PIP overlap and the existing contracts allow the reason label. Do not add action-oriented labels such as `good_for_routing_opt`, `replicate_together`, `same_root_cause`, or `recommended_secondary_group`.

Recommended ordering for `relationship_reasons`:

1. `shared_first_data_source_pin`
2. `shared_net`
3. `shared_route_pips`
4. `shared_route_tiles`
5. `shared_vivado_congestion_area`
6. `shared_rapidwright_pressure_region`

Only emit a reason when the corresponding evidence is non-empty or positive:

- `shared_first_data_source_pin`: `shared_data_sources` is non-empty.
- `shared_net`: `shared_nets` is non-empty.
- `shared_route_pips`: `route_overlap.shared_route_pip_count > 0`.
- `shared_route_tiles`: `route_overlap.shared_route_tile_count > 0`.
- `shared_vivado_congestion_area`: `shared_physical_regions.vivado_congestion_area_ids` is non-empty.
- `shared_rapidwright_pressure_region`: `shared_physical_regions.rapidwright_pressure_region_ids` is non-empty.

Do not include heuristic or explanatory prose inside `relationship_reasons`. The fields themselves are the evidence.

## Data Sources And Calculations

Build cross-group relationships from existing prompt outputs. Do not re-query all design paths or scan the full design when emitted candidate group evidence already contains the needed bounded data.

### Reference Group

Find the reference group by exact ID:

```text
snapshot.current_most_critical_group_id
```

The reference group should also have `contains_current_absolute_worst_path: true`, but the ID is the authority. If the ID and flag disagree, report a validation failure in the benchmark output and fix the upstream inconsistency rather than guessing.

Relationship iteration order must follow the existing `candidate_path_groups` order, skipping the reference group. This keeps the relationships aligned with current criticality order without creating rank-based IDs.

### Shared Data Sources

Use selector fields, not fuzzy hierarchy:

- Compare `selector.first_data_source_pin`.
- If future selectors support multiple data sources, intersect the explicit data-source set. Do not derive sources from module prefixes.
- Do not conflate `timing_startpoint_pin` with `first_data_source_pin`. They are intentionally distinct.

For the current single-source selector shape, `shared_data_sources` is either:

```json
["<same first_data_source_pin>"]
```

or:

```json
[]
```

Sort deterministically if more than one source can appear.

### Shared Nets

Construct each candidate group's bounded net set from existing evidence in this preference order:

1. Nets from `route_branches[].net`.
2. Nets from private route diagnostics in `rapidwright_enrichment.json` tied to the same candidate group.
3. Nets from per-group fanout evidence such as `fanout.top_hot_nets[].net`.
4. Nets from validated Vivado path records if earlier prompts retain them in a private artifact.

Use exact canonical net names. Do not match by substring, module prefix, wildcard, or hierarchy heuristic.

`shared_nets` is the sorted intersection of the reference net set and the other group's net set. Keep it bounded. If the intersection is unexpectedly large, cap it deterministically and record the full count in private diagnostics rather than dumping a huge list into the LLM-facing snapshot.

### Route PIP And Tile Overlap

Use private route resource identity created by earlier RapidWright enrichment, especially Prompt 9 route-branch diagnostics:

- deterministic `route_pip_keys` for each resolved branch,
- deterministic `route_tile_keys` for each resolved branch,
- candidate/group/branch IDs tying private keys back to LLM branch summaries,
- unresolved or ambiguous branch diagnostics.

For each candidate group, build:

- `group_route_pip_keys`: unique set of private PIP keys across the group's resolved branches.
- `group_route_tile_keys`: unique set of private route tile keys across the group's resolved branches.

Then compute:

```text
shared_route_pip_count = count(reference_pip_keys intersect other_pip_keys)
shared_route_tile_count = count(reference_tile_keys intersect other_tile_keys)
reference_fraction_route_pips_shared = shared_route_pip_count / reference_pip_key_count
other_fraction_route_pips_shared = shared_route_pip_count / other_pip_key_count
```

Rules:

- Fractions must be finite and in `[0.0, 1.0]`.
- Do not divide by a fabricated denominator.
- If a group has a real resolved zero-PIP route and private diagnostics prove `group_route_pip_keys` was computed as an empty set, then the shared count is `0` and the fraction should be `0.0`.
- If route keys are unavailable because route extraction failed, do not silently emit zero as if there was no overlap. Record an explicit diagnostic and either fail the benchmark for this prompt or use an existing schema-supported not-computed status.
- Do not put full PIP keys, full tile keys, route node lists, or full branch paths into the LLM-facing snapshot.

PIP keys must be deterministic. A reasonable key is based on the RapidWright PIP's tile name plus start/end wire identity, but the implementation agent must verify the exact available RapidWright API before using it.

Tile keys must be deterministic. A reasonable key is the RapidWright tile name. If coordinate-based keys are already used by Prompt 9 or 11, reuse them consistently.

### Shared Physical Regions

Use existing per-group overlap fields from Prompt 11. Do not recompute Vivado congestion semantics here.

For Vivado congestion:

- Read each candidate group's `congestion_and_pressure_overlap.vivado.areas[].area_id`.
- Intersect reference area IDs with the other group's area IDs.
- Emit sorted IDs in `shared_physical_regions.vivado_congestion_area_ids`.
- Every emitted ID must exist in `global_context.vivado_congestion_summary.areas[].area_id` when Vivado congestion was collected.
- If Vivado congestion was not collected, emit an empty list and keep any not-collected reason in the existing global/per-group diagnostics. Do not invent `congestion_available`.

For RapidWright route pressure:

- Read each candidate group's `congestion_and_pressure_overlap.rapidwright_pressure.regions[].region_id`.
- Intersect reference region IDs with the other group's region IDs.
- Emit sorted IDs in `shared_physical_regions.rapidwright_pressure_region_ids`.
- Every emitted ID must exist in `global_context.rapidwright_routing_pressure_summary.top_pressure_regions[].region_id` when route pressure was computed.
- Remember that RapidWright route pressure is a post-route routed-resource usage proxy, not Vivado congestion.

### Timing Comparison

Use existing Vivado timing aggregates from candidate groups:

```json
"timing_comparison": {
  "reference_worst_slack_ns": -1.686,
  "other_worst_slack_ns": -1.421,
  "other_tns_ns": -4.1
}
```

Do not compute new timing truth in this prompt. Vivado selector validation and timing aggregation are owned by earlier prompts. If required timing fields are missing for an emitted group, treat that as a prerequisite/schema failure rather than fabricating values.

## Required Reading

Read these files before implementation:

- `agents.md`: project-level authority split, contest-clock focus, schema discipline, and narrow-change expectations.
- `docs/feature_extraction_reimplementation/implementation_plan.md`: Prompt 13 boundary.
- `docs/feature_extraction_reimplementation/context.md`: cross-group context contract, top-level snapshot shape, Vivado/RapidWright authority split, and do/do-not list.
- `docs/feature_extraction_reimplementation/prompts/prompt_09_add_rapidwright_route_branches.md`: private route PIP/tile key expectations.
- `docs/feature_extraction_reimplementation/prompts/prompt_11_add_congestion_and_route_pressure_separately.md`: per-group congestion/pressure overlap and region ID contracts.
- `docs/feature_extraction_reimplementation/prompts/prompt_12_add_branch_splitting.md`: final emitted candidate group set after branch splitting.

Inspect only the source files that exist and are directly relevant in the current checkout:

- `src/fpl26_agent/features/candidate_groups.py`: candidate group assembly and snapshot ordering.
- `src/fpl26_agent/features/cross_group.py`: create this if it does not exist.
- The RapidWright enrichment owner created by earlier prompts, likely under `src/fpl26_agent/features/` and/or `java/rw_worker/src/main/java/com/fpl26/rw/`.
- `tools/feature_extraction/feature_extraction_benchmark.py`: benchmark orchestration and artifact writing.
- Existing schema files such as `schemas/candidate_path_group_snapshot.schema.json`, only if schema updates are needed for the `cross_group_context` fields.

Useful local API references when touching the overlap data sources:

- `docs/api_refs/rapidwright/design_netlist.md`: `Net`, physical net and route PIP concepts.
- `docs/api_refs/rapidwright/device_model.md`: `Tile`, `PIP`, coordinates, and deterministic tile/resource traversal.
- `docs/api_refs/rapidwright/routing.md`: route traversal and PIP/route resource caveats.
- `docs/api_refs/vivado/congestion_and_qor.md`: Vivado congestion source and report caveats.

Do not require broad test-suite inspection. Do not enumerate unrelated legacy directories just to avoid them. Keep changes narrowly scoped to Prompt 13 and justify any additional file changes in the final summary.

## API And Documentation Verification

Before implementing any API-dependent logic, verify exact behavior against local docs and authoritative sources. Do not rely on memory for RapidWright or Vivado APIs.

Use local `docs/api_refs` first. When needed, consult official docs or upstream API references such as:

- RapidWright documentation index: `https://www.rapidwright.io/docs/index.html`
- RapidWright `Net` Javadoc: `https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/Net.html`
- RapidWright `Tile` Javadoc: `https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/Tile.html`
- RapidWright `PIP` Javadoc: `https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/PIP.html`
- AMD UG835 `report_design_analysis`: `https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/report_design_analysis`

Verify these facts before using them:

- How route PIPs are represented in the current RapidWright version.
- Which PIP methods provide a stable tile and start/end wire identity.
- Which tile methods provide stable tile names and coordinates.
- Whether earlier enrichment already stores private route PIP/tile keys and what format they use.
- How Vivado congestion and RapidWright route-pressure region IDs are represented by Prompt 11 outputs.

This prompt should not need new Vivado timing commands. If the implementation appears to require one, stop and reconsider whether that belongs to earlier timing/validation seams.

## Implementation Guidance

Prefer a focused production module:

```text
src/fpl26_agent/features/cross_group.py
```

The exact file names may differ depending on earlier prompt implementations. Use the existing owner modules if they already exist, but keep cross-group relationship logic separate from candidate grouping, Vivado validation, route-branch extraction, and congestion parsing.

Suggested public entry point:

```python
def build_cross_group_context(
    *,
    snapshot: Mapping[str, Any],
    rapidwright_enrichment: Mapping[str, Any] | None,
    global_context: Mapping[str, Any] | None,
) -> dict[str, Any]:
    ...
```

Adapt the signature to the project types from earlier prompts. The important boundary is:

```text
candidate_path_group_snapshot + private route/resource diagnostics + global region summaries
-> cross_group_context
-> updated candidate_path_group_snapshot
```

Do not make the cross-group module launch Vivado, launch RapidWright, reload DCPs, mutate checkpoints, create path groups, or run physopt. It should compute relationships from data already produced by the feature extraction pipeline.

### Recommended Internal Helpers

Keep helpers small and deterministic:

- `find_reference_group(snapshot)`: validate and return the reference group.
- `candidate_group_ids(snapshot)`: return emitted group IDs in order.
- `group_data_sources(group)`: return exact data-source pins.
- `group_net_names(group, enrichment)`: return bounded exact net names.
- `group_route_resource_keys(group, enrichment)`: return route PIP/tile key sets plus diagnostics.
- `group_region_ids(group)`: return Vivado congestion and RapidWright pressure region ID sets.
- `build_relationship(reference, other, ...)`: return one relationship object.
- `validate_cross_group_context(snapshot, global_context, cross_group_context, diagnostics)`: enforce invariants.

If the project has typed dataclasses or Pydantic-like contracts from earlier prompts, use those instead of raw dictionaries where they are already established.

### Data Flow

1. Receive the snapshot after candidate groups have been ranked, validated, enriched, and optionally branch-split.
2. Locate the reference group by `current_most_critical_group_id`.
3. Build bounded evidence sets for the reference group.
4. For each other emitted group in `candidate_path_groups` order:
   - build its evidence sets,
   - compute intersections,
   - compute route overlap counts and fractions,
   - compute shared region IDs,
   - copy timing comparison fields from existing group timing,
   - derive `relationship_reasons` only from actual overlap evidence,
   - emit one concise relationship object.
5. Attach the result to `snapshot.cross_group_context`.
6. Write any detailed diagnostics to a private benchmark artifact, not to the LLM-facing snapshot.

### Diagnostics

Add a small private diagnostic artifact if one does not already exist, for example:

```json
{
  "schema_version": "cross_group_context_diagnostics_v1",
  "reference_group_id": "pg_13af0e919c",
  "groups": [
    {
      "candidate_group_id": "pg_13af0e919c",
      "net_count": 6,
      "route_pip_key_count": 55,
      "route_tile_key_count": 41,
      "vivado_congestion_area_count": 1,
      "rapidwright_pressure_region_count": 1,
      "diagnostics": []
    }
  ],
  "relationships": [
    {
      "other_candidate_group_id": "pg_8ab22c1a93",
      "shared_net_count_total": 1,
      "shared_route_pip_count": 19,
      "shared_route_tile_count": 14,
      "diagnostics": []
    }
  ]
}
```

Keep diagnostics bounded and deterministic. They may contain counts, capped samples, and missing-data reasons. They must not contain full PIP dumps, full tile dumps, all paths, or full netlists.

### Error Handling

Treat these as prompt-related failures:

- `current_most_critical_group_id` missing.
- `current_most_critical_group_id` not found in `candidate_path_groups`.
- Duplicate candidate group IDs.
- Missing `timing.worst_slack_ns` or `timing.tns_ns` for an emitted group.
- Dangling Vivado congestion area IDs that are not present in global Vivado congestion summary when that summary was collected.
- Dangling RapidWright pressure region IDs that are not present in global RapidWright pressure summary when that summary was computed.
- Non-finite numbers.
- Fractions outside `[0.0, 1.0]`.
- Relationship objects involving non-reference pairs.
- LLM-facing full PIP/tile/netlist dumps.

Handle these explicitly:

- If only one candidate group is emitted, emit an empty `relationships` list.
- If no route PIP/tile keys exist because a route branch has a real zero-PIP route, emit real zero overlap only when private diagnostics prove the route resource set was computed.
- If route PIP/tile keys are unavailable due to unresolved mapping or ambiguous traversal, record the missing-data reason and do not pretend the overlap is zero. Follow the existing contract for unavailable fields; if no such contract exists, make the benchmark fail so the missing prerequisite is visible.
- If Vivado congestion was not collected, shared Vivado congestion area IDs should be empty and the reason should remain in existing global/per-group diagnostics.
- If RapidWright route pressure was not computed, shared RapidWright pressure region IDs should be empty and the reason should remain in existing global/per-group diagnostics.

### Determinism And Performance

- Do not change `candidate_path_groups` order.
- Do not change candidate group IDs or generated Vivado path group names.
- Relationship order follows candidate group order, excluding the reference group.
- Sort lists such as `shared_data_sources`, `shared_nets`, region IDs, diagnostics, and reason labels deterministically.
- Do not let Java `HashMap` or Python `set` iteration order leak into JSON output.
- Keep `shared_nets` and diagnostics bounded. If a count exceeds the display cap, emit a deterministic sample and a private total count.
- Reuse private route keys from earlier enrichment instead of re-traversing routes where possible.
- Avoid full-design scans. The input is already top-K emitted candidate groups.
- JSON must remain finite and deterministic.

## Snapshot And Artifact Updates

Update the feature extraction benchmark flow so it writes:

- updated `candidate_path_group_snapshot.json` with top-level `cross_group_context`,
- updated `final_feature_extraction.json` containing the same snapshot,
- optional bounded private `cross_group_context_diagnostics.json`, or an equivalent section in an existing private diagnostics artifact.

Do not add any of these to the LLM-facing snapshot:

- `anchor_candidate_group`
- `related_candidate_groups`
- all-vs-all relationship matrices
- `root_cause`
- `recommended_action`
- `routing_score`
- `action_score`
- `congestion_score`
- `route_fragility_score`
- `pathology_guess`
- full PIP lists
- full tile lists
- full netlists
- full sibling group summaries duplicated inside relationships

If schema validation exists from Prompt 0, update only the narrow cross-group context portion needed for this prompt. Do not revive or adapt the old flat `feature_snapshot.schema.json` as the new LLM-facing contract.

## Testing And Benchmark Requirements

Do not run the full recipe portfolio benchmark. Do not run the full unit-test suite.

Run focused syntax/compile checks for touched Python modules and Java worker code if this prompt touches Java:

```powershell
python -m compileall -q src\fpl26_agent tools\feature_extraction
```

If Java worker files are changed, run the smallest existing Gradle compile/build command available for the worker. Do not run unrelated long integration suites unless a local project command is already known to be lightweight.

Then run the feature extraction benchmark on one small DCP:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --compile-worker auto --max-paths 200 --nworst 10 --top-k-candidate-groups 5 --selector-validation-max-paths 30 --selector-validation-nworst 30 --path-group-validation-max-paths 20 --path-group-validation-nworst 20
```

If that passes and runtime is reasonable, run the same benchmark on:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter amd_mini-isp_2025.1 --max-dcps 1 --compile-worker auto --max-paths 200 --nworst 10 --top-k-candidate-groups 5 --selector-validation-max-paths 30 --selector-validation-nworst 30 --path-group-validation-max-paths 20 --path-group-validation-nworst 20
```

If this prompt adds an explicit flag such as `--emit-cross-group-diagnostics`, include it in the benchmark command and document it in the final summary.

Inspect the newest benchmark output directory. Passing behavior requires:

- `candidate_path_group_snapshot.json` exists.
- `candidate_path_group_snapshot.current_most_critical_group_id` references an emitted candidate group.
- `candidate_path_group_snapshot.cross_group_context.reference_group_id` equals `current_most_critical_group_id`.
- `cross_group_context.definition` uses neutral reference-group wording, not anchor terminology.
- `relationships` contains exactly one relationship for each emitted candidate group other than the reference group, unless the snapshot has only one group, in which case it is empty.
- Every `other_candidate_group_id` references an emitted candidate group and is not the reference group.
- No relationship compares two non-reference groups.
- `relationship_reasons` contains only approved evidence labels and each label is supported by the corresponding non-empty/positive evidence field.
- `timing_comparison.reference_worst_slack_ns` equals the reference group's `timing.worst_slack_ns`.
- `timing_comparison.other_worst_slack_ns` equals the other group's `timing.worst_slack_ns`.
- `timing_comparison.other_tns_ns` equals the other group's `timing.tns_ns`.
- `shared_data_sources` contains exact shared data-source pins only.
- `shared_nets` contains exact shared net names only and is bounded.
- `shared_route_pip_count` and `shared_route_tile_count` are non-negative integers.
- Route-overlap fractions are finite and in `[0.0, 1.0]`.
- Route-overlap fractions match the private route-key denominators when route keys are available.
- Every `vivado_congestion_area_id` exists in the global Vivado congestion summary and appears in both compared candidate groups' per-group Vivado overlap.
- Every `rapidwright_pressure_region_id` exists in the global RapidWright route-pressure summary and appears in both compared candidate groups' per-group RapidWright pressure overlap.
- Candidate group IDs, candidate group order, selector hashes, and generated Vivado path group names are unchanged by adding cross-group context.
- `final_feature_extraction.json` contains the same cross-group context as `candidate_path_group_snapshot.json`.
- No anchor/related split, all-vs-all matrix, root-cause label, action recommendation, action score, legacy flat feature field, full PIP dump, full route-tile dump, or full netlist appears in the LLM-facing artifacts.
- Any private diagnostics are bounded, deterministic, and explain missing route/region data without pretending missing data is zero overlap.

A regression is any missing or malformed `cross_group_context`, any all-vs-all relationship matrix, any relationship not involving the reference group, unsupported relationship reasons, dangling region IDs, non-finite or out-of-range fractions, hidden route-key failures represented as zero overlap, candidate ID/order instability, legacy flat fields in the LLM snapshot, or a benchmark failure that affects this prompt's required behavior.

## Handling Failing Checks

Do not delete failing checks or benchmark validations merely to make the run pass.

A failing check should generally be preserved and the implementation fixed when it still represents intended behavior.

A check may be rewritten only when:

- it asserts behavior that has intentionally changed,
- the new intended behavior is documented,
- the rewritten check provides equivalent or better coverage,
- and the reason for the rewrite is explained.

A check may be removed only when:

- it is obsolete,
- it no longer corresponds to a valid requirement,
- replacement coverage exists where appropriate,
- and the final summary explains why removal was correct.

Benchmark failures must be investigated. Do not ignore or hand-wave failures in relationship construction, route overlap, region ID validation, schema validation, or artifact writing.

## Completion Criteria

You may finish only after:

- `cross_group_context` construction is implemented end to end.
- The implementation computes only reference-to-other relationships from `current_most_critical_group_id`.
- No all-vs-all matrix or anchor/related object model is introduced.
- Relationship fields preserve the schema and calculation details from `context.md`.
- Shared data sources, nets, route PIPs/tiles, and region IDs are source-backed by emitted groups and private diagnostics.
- Candidate group order and IDs remain stable.
- Changes are limited to the necessary files for Prompt 13.
- RapidWright route-key/tile/PIP APIs and Vivado congestion/region assumptions used by the implementation have been verified against local docs and, where useful, official docs.
- Focused compile checks pass.
- The lightweight feature extraction benchmark passes on at least one small DCP, or a real environment blocker is documented.
- Benchmark outputs and logs are inspected for the invariants above.
- No prompt-related regressions remain unexplained.
- No stale TODOs remain in implemented code paths.
- The final response summarizes what changed, how it was verified, what local/API docs or external sources were used, and what remains intentionally deferred.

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
