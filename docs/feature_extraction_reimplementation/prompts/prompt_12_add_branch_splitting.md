Prompt 12

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

## Add Branch Splitting

Implement Prompt 12 from `docs/feature_extraction_reimplementation/implementation_plan.md`: add deterministic `through_branch_split` candidate selectors for source-to-endpoint candidate groups that are too broad or mixed.

This prompt depends on Prompts 0 through 11. If the production contracts, feature extraction benchmark, Vivado critical-path export, candidate group builder, Vivado selector validation, Vivado path-group validation, minimal global context, RapidWright mapping, placement geometry, route branches, fanout/blockers, or congestion/pressure overlap are missing, stop and report the prerequisite gap. Do not create a parallel extractor, benchmark-only splitter, or new schema family.

Do not run the full recipe portfolio benchmark. Do not run the full unit-test suite. Do not inspect broad test suites. Use focused compile checks and the feature extraction benchmark artifact as proof.

## What This Prompt Is For

Earlier prompts create exact `source-to-endpoint` candidate groups, validate those selectors in Vivado, and enrich them with RapidWright geometry, route-branch evidence, fanout, blockers, congestion, and route-pressure overlap. This prompt uses that evidence to split only the groups that are broad or mixed into narrower `through_branch_split` candidate groups.

After this prompt:

- The candidate group builder can detect when an exact source-to-endpoint group is too broad or physically/timing-wise mixed.
- Broad or mixed parent groups can be replaced by one or more validated `through_branch_split` child groups.
- Split selectors use one or two exact `through_data_pins`, not fuzzy hierarchy, module prefixes, wildcards, or full path chains.
- Split selectors are canonical and hash-stable in exactly the same way as source-to-endpoint selectors.
- The split group containing the current absolute worst setup path is emitted in the top-K list and referenced by `current_most_critical_group_id`.
- Split candidates are validated with the same Vivado capped selector query and generated path-group validation used by earlier prompts.
- The benchmark writes a branch-splitting diagnostic artifact and an updated `candidate_path_group_snapshot.json`.

Do not implement cross-group context, derived evidence flags, LLM decision output, runtime measurement replacement, legacy feature removal, physopt execution, or multi-action planning in this prompt.

Do not introduce runtime code or artifact names that contain implementation-sequence wording such as `phase`. Name production code by concepts such as candidate groups, selector splitting, through anchors, branch-split diagnostics, and Vivado validation.

## Relevant Context

Preserve these architecture constraints from `context.md`:

- One target device and one target clock domain are assumed.
- Vivado owns timing truth and Vivado path-group semantics.
- Vivado identifies what is timing-important.
- RapidWright explains what Vivado-identified timing-critical candidate groups physically look like.
- RapidWright must not decide criticality and must not replace Vivado timing.
- A candidate path group is a deterministic, bounded set of setup timing paths in the target clock that share an exact canonical selector.
- A candidate path group is not simply Vivado's original clock path group.
- Candidate group IDs are stable hashes of canonical selector JSON and must not depend on current rank.
- `generated_vivado_path_group_name` equals `candidate_group_id`.
- The snapshot contains top-K first-class `candidate_path_groups` in current criticality order.
- Do not split the snapshot into `anchor_candidate_group` and `related_candidate_groups`.
- Do not compute all-vs-all cross-group context in this prompt.
- Do not emit root-cause labels, recommended actions, action scores, or legacy flat feature fields.
- Do not send full netlists, all paths, all constraints, full PIP dumps, full route-node lists, or full exact path chains.

The top-level snapshot remains:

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

All emitted candidate groups remain in `candidate_path_groups`, ordered from most to least critical. Branch-split groups are not a separate structural class.

Each candidate group remains shaped like:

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

This prompt changes the candidate group construction logic so `selector.group_kind` may be either:

- `exact_source_to_endpoint`
- `through_branch_split`

No other new group kind belongs in this prompt.

## Selector Contract

`context.md` defines a candidate selector as:

```json
{
  "selector_schema_version": "candidate_path_selector_v1",
  "target_clock": "clk_fpl26contest",
  "group_kind": "exact_source_to_endpoint",
  "timing_startpoint_pin": "u_top/u0/src_reg/C",
  "first_data_source_pin": "u_top/u0/src_reg/Q",
  "through_data_pins": [],
  "timing_endpoint_pins": [
    "u_top/u1/dst_reg/D"
  ],
  "selector_policy": "setup_same_clock_exact_pins"
}
```

Preserve these meanings:

- `timing_startpoint_pin`: Vivado timing startpoint identity from the timing path export.
- `first_data_source_pin`: physical/data branch launch pin used for RapidWright route geometry, usually register `Q` or equivalent data output.
- `timing_endpoint_pins`: Vivado timing endpoint pin or explicit endpoint set.
- `capture_data_pin`: physical/data branch sink pin when useful; often same as timing endpoint but not always semantically identical.
- `through_data_pins`: optional exact through pins used to split a broad source-to-endpoint family into branches.

Keep `timing_startpoint_pin` distinct from `first_data_source_pin`. Do not overload a single "source" field.

A split selector must look like:

```json
{
  "selector_schema_version": "candidate_path_selector_v1",
  "target_clock": "clk_fpl26contest",
  "group_kind": "through_branch_split",
  "selector_policy": "setup_same_clock_exact_pins",
  "timing_startpoint_pin": "isp_int/skidbuffer2_inst/skid_tvalid_reg/C",
  "first_data_source_pin": "isp_int/skidbuffer2_inst/skid_tvalid_reg/Q",
  "through_data_pins": [
    "isp_int/ccm_inst/pipe_3_tlast_i_1/I1"
  ],
  "timing_endpoint_pins": [
    "isp_int/demosaic_inst/ram_reg_bram_1/ENBWREN"
  ],
  "canonical_selector_json_sha256_prefix": "13af0e919c",
  "generated_group_path_tcl": "group_path -name pg_13af0e919c -from [get_pins {isp_int/skidbuffer2_inst/skid_tvalid_reg/Q}] -through [get_pins {isp_int/ccm_inst/pipe_3_tlast_i_1/I1}] -to [get_pins {isp_int/demosaic_inst/ram_reg_bram_1/ENBWREN}]",
  "validation": {
    "source": "Vivado get_timing_paths",
    "max_paths_requested": 30,
    "nworst_requested": 30,
    "queried_path_count": 4,
    "truncated_by_cap": false,
    "absolute_worst_path_rank_in_selector": 1
  }
}
```

The canonical hash input for a split selector includes `group_kind: "through_branch_split"` and the ordered `through_data_pins` list. It must not include current rank, timing values, generated Tcl, validation data, benchmark metadata, or parent group diagnostics.

`candidate_group_id = "pg_" + sha256(canonical_selector_json)[0:10]` unless Prompt 1 deliberately chose a 12-hex prefix. Use the existing helper and existing prefix length. `generated_vivado_path_group_name` must equal `candidate_group_id`.

## Broad Or Mixed Group Detection

Only split a source-to-endpoint parent group when evidence says it is too broad or mixed. Do not split every group by default.

Use the existing selector validation, path records, route branches, geometry, fanout, and pressure evidence. A group is potentially too broad when one or more of these are true:

- `selector.validation.queried_path_count` hits the cap.
- `selector.validation.truncated_by_cap` is true.
- The captured paths have low shared cells or low shared nets across the group.
- The group has a large route bbox or cell bbox relative to the emitted candidate set.
- Paths in the group have different first branches.
- Paths in the group have different top delay contributors.
- One shared source fans out into separable endpoint or branch families.

Implementation expectations:

- Make broad/mixed detection deterministic and explainable in diagnostics.
- Prefer existing exact fields over new heuristics. For example, use validation path count/cap, `route_branches[].appears_in_path_count`, geometry bboxes, fanout `top_hot_nets`, and per-path ordered pins/nets/cells where available.
- Thresholds should come from existing feature extraction configuration if available. If you add thresholds, keep them explicit in config or benchmark arguments and record them in `branch_splitting_report.json`.
- Do not use root-cause language. A broad/mixed decision is a grouping-quality decision, not a timing diagnosis.
- If there is not enough evidence to split a parent safely, keep the parent group and record why no split was attempted.

Suggested diagnostic fields for each inspected parent:

```json
{
  "candidate_group_id": "pg_parent",
  "selector_group_kind": "exact_source_to_endpoint",
  "broad_group_reasons": [
    "selector_validation_truncated_by_cap",
    "different_first_branches",
    "high_fanout_branch_family"
  ],
  "split_attempted": true,
  "split_children": [
    "pg_child"
  ],
  "parent_retained": false,
  "reason": "validated_split_children_replace_parent"
}
```

Keep this diagnostic in a benchmark/private artifact, not as a new LLM-facing root-cause section.

## Through Anchor Selection

If a source-to-endpoint parent group is broad or mixed, choose up to one or two exact through anchors. Start with one anchor unless two are clearly needed and the implementation can validate the ordered chain reliably.

Good through anchors from `context.md`:

- Branch pin exported by Vivado timing path: stable relative to the timing path.
- High-delay branch net: useful for route/detour/fanout evidence.
- High logic-delay LUT input pin: useful for pin/restructuring evidence.
- Common branch point across multiple failing paths: captures a real timing family.

Anchor selection requirements:

- Prefer exact pins already exported by Vivado timing-path data or selector validation path data.
- Prefer branch sink pins from `route_branches[].sink_pin` when they correspond to a meaningful route branch and resolve in Vivado.
- If high route-delay, high detour, high fanout, or congestion/pressure evidence points to a net, choose an exact exported branch pin on that net for `through_data_pins`. Do not change the selector schema to `through_nets` in this prompt unless the existing contracts already support it.
- Prefer anchors that appear in multiple failing paths in the parent, because they describe a path family rather than a one-off implementation artifact.
- Prefer anchors that split the parent into fewer, more coherent paths while still capturing the parent group's worst path when intended.
- Do not use module prefixes, fuzzy hierarchy, broad wildcards, generated route resource names, PIP names, or full timing path chains.

Avoid full exact path chains such as:

```tcl
-through net1 -through lut1 -through net2 -through lut2 -through net3
```

They overfit one implementation and can become useless after a small physopt change.

Deterministic anchor ranking should consider, in order:

1. Whether the anchor appears on the current absolute worst path when splitting that parent.
2. Higher parent path coverage for that anchor.
3. Higher associated branch `appears_in_path_count`.
4. Higher associated branch `detour_ratio` or `route_pip_count`, if available.
5. Higher associated net fanout or `top_hot_nets[].critical_group_coverage`, if available.
6. More coherent local validation result after split.
7. Stable anchor pin name as a final tie-breaker.

Keep the exact ranking policy in code comments or a small diagnostics object. Do not hide it in incidental ordering from dictionaries or sets.

## Split Candidate Validation

Every generated split candidate must be validated by Vivado before it can replace a parent or be emitted.

Use the Prompt 4 capped selector validation query with ordered `-through` selectors:

```tcl
get_timing_paths \
    -setup \
    -from [get_pins {first_data_source_pin}] \
    -through [get_pins {through_data_pin_0}] \
    -to   [get_pins {timing_endpoint_pin}] \
    -max_paths 30 \
    -nworst 30
```

If there are two through pins, use separate ordered `-through` clauses in the same order as `selector.through_data_pins`. AMD UG835 documents that `get_timing_paths -through` can be specified in sequence and that through-point order is important.

Validation must record:

- `source: "Vivado get_timing_paths"`
- `max_paths_requested`
- `nworst_requested`
- `queried_path_count`
- `truncated_by_cap`
- `absolute_worst_path_rank_in_selector` when it can be determined

`truncated_by_cap` is true exactly when `queried_path_count == max_paths_requested`.

Split validation acceptance:

- The split selector must resolve all `-from`, ordered `-through`, and `-to` pins exactly.
- The setup query must return at least one path.
- If the split is intended to capture the parent group's worst path, that path must be included or `absolute_worst_path_rank_in_selector` must show it is captured.
- The split must be narrower or more coherent than the parent according to real evidence such as lower path count, no cap truncation, higher shared branch/path coverage, lower bbox spread, or fewer mixed first branches.
- The split must not create duplicate canonical selectors.
- The split must not produce rank-based group names.

If a split candidate fails validation, do not emit it. Record an explicit diagnostic such as `through_pin_unresolved`, `validation_returned_no_paths`, `did_not_capture_parent_worst_path`, `not_more_coherent_than_parent`, or `duplicate_selector`.

## Path Group Validation

Every accepted split candidate must also be compatible with generated Vivado path groups from Prompt 5.

The generated group path Tcl for a split should look like:

```tcl
group_path -name pg_13af0e919c \
    -from    [get_pins {isp_int/skidbuffer2_inst/skid_tvalid_reg/Q}] \
    -through [get_pins {isp_int/ccm_inst/pipe_3_tlast_i_1/I1}] \
    -to      [get_pins {isp_int/demosaic_inst/ram_reg_bram_1/ENBWREN}]
```

Preserve these group-path requirements:

- Group name is `generated_vivado_path_group_name`, equal to `candidate_group_id`.
- `-from` uses `selector.first_data_source_pin`.
- `-to` uses exact `selector.timing_endpoint_pins`.
- Ordered `-through` clauses use `selector.through_data_pins`.
- Use safe Tcl quoting helpers.
- Do not include timing values, rank, validation results, or diagnostics in generated Tcl.
- Avoid accidental accumulation of groups in the Vivado session. Use the existing Prompt 5 cleanup/reopen/reset approach.
- Validate with `get_path_groups` and `report_timing -group <pg> -max_paths 20 -nworst 20` using the existing Prompt 5 path.

AMD UG835 documents `group_path -from/-through/-to`, and that existing group names receive added paths if reused. The implementation must avoid accidental accumulation.

## Parent Replacement And Ranking

Branch splitting should produce the final candidate list for this iteration, not a separate sidecar list of child candidates.

Replacement policy:

- Start from exact source-to-endpoint candidates.
- Inspect only bounded candidates, preferably the top-K candidates plus a small configurable lookahead if needed to avoid losing important replacements.
- For each broad/mixed parent, generate split candidates.
- Validate split candidates with Vivado.
- If validated split children capture the important parent paths and are narrower or more coherent, replace the parent with the accepted children.
- If no child validates, keep the parent.
- If a child captures the current absolute worst setup path, that child should be the group marked `contains_current_absolute_worst_path: true`.
- Re-rank all final emitted groups by `worst_slack_ns`, then local TNS, then number of failing paths, then stable candidate ID.
- Recompute `current_rank` and `current_most_critical_group_id` after replacement.
- Preserve top-K output size unless fewer valid groups exist.

Do not emit both parent and child merely to show work if the child is meant to replace the parent. Emit both only when the policy explicitly decides the parent still represents a separate valid family and doing so does not duplicate the same paths confusingly. Record that reason in diagnostics.

If two split children overlap heavily, keep only the better validated child unless both represent distinct timing families. Use real evidence and deterministic tie-breakers.

## Timing And Enrichment For Split Groups

For every emitted split group:

- `selector.validation` and `timing` must come from the split selector's Vivado query, not copied from the parent.
- `timing.source` remains `"Vivado get_timing_paths"` once validation has run.
- `timing.path_count`, `worst_slack_ns`, `median_slack_ns`, `tns_ns`, `requirement_ns`, delay aggregates, delay percentages, logic levels, setup skew, and hold slack must reflect the split selector where available.
- `net_delay_percent` remains the field name; do not use `route_delay_percent`.
- RapidWright enrichment from Prompts 7 through 11 should run on the final emitted groups after replacement, so `geometry`, `route_branches`, `fanout`, `blockers`, and `congestion_and_pressure_overlap` correspond to the split groups rather than stale parent groups.
- If a downstream enrichment cannot resolve a split group object, preserve explicit diagnostics instead of silently copying parent evidence.

Do not treat a split as a root-cause label or action recommendation. It is only a better path-family selector.

## Files To Inspect

Read only the prompt-specific context needed for this work:

- `docs/feature_extraction_reimplementation/implementation_plan.md`: Prompt 12 and adjacent Prompt 11/13 boundaries.
- `docs/feature_extraction_reimplementation/context.md`: candidate selector definition, broad/mixed detection, split algorithm, through-anchor guidance, generated `group_path` examples, ranking, and do/do-not list.
- `docs/feature_extraction_reimplementation/prompts/prompt_03_add_candidate_selector_group_builder.md`: current exact source-to-endpoint builder and stable ID contract.
- `docs/feature_extraction_reimplementation/prompts/prompt_04_add_vivado_selector_validation.md`: selector validation query and timing aggregate contract.
- `docs/feature_extraction_reimplementation/prompts/prompt_05_add_vivado_group_path_validation.md`: generated `group_path` Tcl and path-group validation contract.
- `docs/feature_extraction_reimplementation/prompts/prompt_09_add_rapidwright_route_branches.md`: route branch fields and private route diagnostics that can suggest anchors.
- `docs/feature_extraction_reimplementation/prompts/prompt_10_add_fanout_and_blockers.md`: fanout fields that can suggest anchors.
- `docs/feature_extraction_reimplementation/prompts/prompt_11_add_congestion_and_route_pressure_separately.md`: congestion/pressure overlap fields that can suggest mixed physical regions.
- `src/fpl26_agent/features/candidate_groups.py`: primary owner for selector/group construction, replacement, ranking, and snapshot assembly.
- `src/fpl26_agent/features/vivado_timing.py`: selector validation and timing aggregate helpers.
- `src/fpl26_agent/features/vivado_path_groups.py`: generated group-path Tcl and validation helpers.
- `tcl/feature_extraction.tcl`: Tcl selector query helpers, especially ordered `-through` handling.
- `tools/feature_extraction/feature_extraction_benchmark.py`: benchmark artifact flow.
- `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupFeatureService.java`, if present: route/fanout/private diagnostics available to anchor selection.

Useful only if blocked:

- `src/fpl26_agent/features/contracts.py`
- `schemas/candidate_path_selector.schema.json`
- `schemas/candidate_path_group_snapshot.schema.json`
- `docs/api_refs/vivado/method_cards/timing_path_export.md`
- `docs/api_refs/vivado/physopt.md`
- `docs/api_refs/rapidwright/routing.md`

Keep changes narrowly scoped to Prompt 12. If you touch additional files, explain why in your final summary.

## API And Documentation Verification

Before implementation, verify exact behavior locally and, where useful, online. Do not rely on memory for Vivado Tcl or RapidWright APIs.

Use these local references:

- `docs/api_refs/vivado/method_cards/timing_path_export.md`: timing path object export, properties, and caveats.
- `docs/api_refs/vivado/timing_reports.md`: timing report/query behavior if needed.
- `docs/api_refs/vivado/physopt.md`: `phys_opt_design -path_groups` context and path-group relevance.
- `docs/api_refs/rapidwright/routing.md`: route branch/PIP evidence that may feed anchor choice.
- `docs/api_refs/rapidwright/method_cards/physical_cells_and_nets.md`: net/pin/cell object lookup if anchor diagnostics require it.

Useful official references:

- AMD UG835 `get_timing_paths`: `https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/get_timing_paths`
- AMD UG835 `group_path`: `https://docs.amd.com/r/2021.2-English/ug835-vivado-tcl-commands/group_path`
- AMD UG835 `get_path_groups`: `https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/get_path_groups`
- AMD UG835 `report_timing`: `https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/report_timing`
- RapidWright `Net` Javadoc, if route/fanout data is inspected directly: `https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/Net.html`
- RapidWright `PIP` Javadoc, if route branch private diagnostics are inspected directly: `https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/PIP.html`

Verify at least:

- `get_timing_paths` supports `-setup`, `-hold`, `-from`, `-to`, `-through`, `-max_paths`, and `-nworst`.
- Ordered `-through` clauses are valid and the order matters.
- `-through` can select pins, cells, or nets, but this prompt's schema uses exact pins in `through_data_pins`.
- `group_path` supports `-name`, `-from`, ordered `-through`, `-to`, and `-default`.
- If a `group_path -name` already exists, Vivado can add paths to it, so validation must avoid accidental accumulation.
- `report_timing -group <group>` can validate generated path groups.
- Exact pin selection should use safe Tcl quoting and `get_pins`.

## Implementation Guidance

### Architecture

Keep branch splitting in the candidate group construction path, not in RapidWright, not in the planner, and not in the physopt runner.

Recommended ownership:

- `src/fpl26_agent/features/candidate_groups.py`: broad/mixed detection, anchor candidate generation, parent replacement, ranking.
- `src/fpl26_agent/features/vivado_timing.py`: split selector validation by reusing Prompt 4 validation.
- `src/fpl26_agent/features/vivado_path_groups.py`: split path-group Tcl validation by reusing Prompt 5 validation.
- `tools/feature_extraction/feature_extraction_benchmark.py`: orchestration and artifacts.
- `schemas/...`: narrow schema updates only if current Prompt 1 schemas reject `through_branch_split` selectors or diagnostics.

Suggested public function shape:

```python
split_broad_candidate_groups(
    candidate_groups,
    *,
    vivado_session,
    rapidwright_enrichment,
    max_paths: int,
    nworst: int,
    top_k: int,
    config: BranchSplittingConfig,
) -> BranchSplittingResult
```

The exact signature may differ, but the data flow must be:

`exact candidate groups + selector validation + route/fanout/enrichment evidence` -> broad/mixed detection -> split selector proposals -> Vivado validation -> group-path validation -> parent replacement -> final ranked snapshot.

### Branch Splitting Result

Use a structured result internally and in the benchmark artifact. Include enough data to prove decisions without dumping full paths:

```json
{
  "schema_version": "branch_splitting_report_v1",
  "target_clock": "clk_fpl26contest",
  "config": {
    "enabled": true,
    "max_through_anchors": 1,
    "validation_max_paths": 30,
    "validation_nworst": 30
  },
  "parents_inspected": [
    {
      "candidate_group_id": "pg_parent",
      "broad_group_reasons": ["selector_validation_truncated_by_cap"],
      "anchor_candidates": [
        {
          "through_data_pins": ["u_top/u_mid/mux_i_12/I1"],
          "anchor_reasons": ["common_branch_point", "high_detour_branch"],
          "path_coverage": 4,
          "captures_parent_worst_path": true
        }
      ],
      "accepted_children": ["pg_child"],
      "rejected_children": [
        {
          "candidate_group_id": "pg_rejected",
          "reason": "validation_returned_no_paths"
        }
      ],
      "parent_retained": false
    }
  ]
}
```

Keep this report bounded to inspected parents and proposed anchors.

### Edge Cases

Handle these explicitly:

- Parent is exact source-to-endpoint and not broad: do not split.
- Parent already has `group_kind: "through_branch_split"`: do not recursively split in this prompt unless the implementation plan is explicitly updated. Record `already_split`.
- No anchor candidates resolve: keep parent and record `no_valid_anchor_candidates`.
- Anchor resolves in RapidWright but not Vivado: reject child with `through_pin_unresolved_in_vivado`.
- Split query returns zero paths: reject child.
- Split query hits cap: child may still be useful only if it is materially narrower or more coherent than the parent; otherwise reject or keep parent.
- Split child fails path-group validation: reject child.
- Split child duplicates parent selector or another child selector: reject duplicate deterministically.
- Split child does not preserve the current absolute worst path when replacing the current most critical parent: keep parent or choose a child that captures the worst path.
- Enrichment for a split child is partial: keep explicit diagnostics; do not copy stale parent geometry or route evidence as if it belonged to the child.

### Determinism And Performance

- Preserve stable canonical selector hashing.
- Sort candidate parents, anchor candidates, accepted children, and diagnostics deterministically.
- Do not let Python dict/set order or Java `HashMap`/`HashSet` order affect emitted output.
- Bound parent inspection, anchor proposals, and child validation.
- Cache validation and enrichment by canonical selector where possible.
- Do not generate full exact path chains.
- Do not let branch splitting change the target clock or use a second clock domain.

### Compatibility

- Preserve existing benchmark command-line interface from Prompt 1.
- Preserve existing artifacts from Prompts 2 through 11.
- Preserve exact source-to-endpoint behavior for groups that are not broad or mixed.
- Preserve `candidate_group_id`, `generated_vivado_path_group_name`, selector, timing, geometry, route branch, fanout, blocker, and congestion/pressure contracts.
- Preserve top-K `candidate_path_groups` and `current_most_critical_group_id`.
- Do not add action compatibility, allowed actions, root-cause fields, recommendations, action scores, or planner logic.

## Benchmark Artifacts

Update `tools/feature_extraction/feature_extraction_benchmark.py` so it writes:

- `branch_splitting_report.json`
- updated `selector_validation.json` containing validation for accepted split selectors
- updated `vivado_path_group_validation.json` containing path-group validation for accepted split selectors
- updated `rapidwright_enrichment.json` for final emitted groups after parent replacement
- updated `candidate_path_group_snapshot.json`
- updated `final_feature_extraction.json`

No LLM-facing artifact may include:

- full exact timing path chains
- full PIP dumps
- full route-node lists
- broad wildcard selectors
- root-cause labels
- recommended actions
- action scores
- legacy flat feature fields

## Testing And Benchmark Requirements

Do not run the full recipe portfolio benchmark. Do not run the full unit-test suite.

Use focused compile checks for touched Python and Java code. For example:

```powershell
python -m compileall -q src\fpl26_agent tools\feature_extraction
```

If Java worker code changes, run the narrow worker compile/build command established by earlier prompts or rely on the feature extraction benchmark's `--compile-worker auto` path.

Run the lightweight feature extraction benchmark on one small DCP:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --compile-worker auto --max-paths 200 --nworst 10 --top-k-candidate-groups 5 --selector-validation-max-paths 30 --selector-validation-nworst 30 --path-group-validation-max-paths 20 --path-group-validation-nworst 20
```

If time and tools permit, run the same benchmark on:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter amd_mini-isp_2025.1 --max-dcps 1 --compile-worker auto --max-paths 200 --nworst 10 --top-k-candidate-groups 5 --selector-validation-max-paths 30 --selector-validation-nworst 30 --path-group-validation-max-paths 20 --path-group-validation-nworst 20
```

If this prompt adds explicit benchmark flags such as `--enable-branch-splitting`, `--max-through-anchors`, or `--branch-split-parent-lookahead`, include them in the benchmark command and document them in the final summary.

Inspect the newest benchmark output directory. Passing behavior requires:

- `branch_splitting_report.json` exists.
- Parent inspection diagnostics explain which groups were split or not split.
- Any emitted `through_branch_split` group has `selector.group_kind == "through_branch_split"`.
- Any emitted split selector has one or two exact `through_data_pins`.
- Split `candidate_group_id` values are stable hashes of canonical selector JSON and do not depend on rank.
- Split `generated_vivado_path_group_name` equals `candidate_group_id`.
- Split `selector.generated_group_path_tcl` includes ordered `-through [get_pins {...}]` clauses matching `selector.through_data_pins`.
- Split `selector.validation` comes from real Vivado `get_timing_paths` and has `queried_path_count > 0`.
- `truncated_by_cap` equals `queried_path_count == max_paths_requested`.
- Split timing aggregates reflect the split selector, not copied parent values.
- The split group captures the original worst path when it replaces the current most critical parent.
- The final `candidate_path_groups` list is ordered by current criticality after replacement.
- `current_most_critical_group_id` references an emitted candidate group.
- Non-broad groups remain exact source-to-endpoint and are not needlessly split.
- No full exact path chains, broad wildcard selectors, root-cause labels, recommendations, action scores, or legacy flat fields appear in the LLM-facing snapshot.
- Existing geometry, route branch, fanout, blocker, and congestion/pressure fields remain valid for final emitted groups.

A regression is any missing branch-splitting artifact, duplicate or rank-based candidate IDs, split groups without Vivado validation, split groups that fail path-group validation, replacement that loses the current absolute worst path, stale parent enrichment copied to child groups, candidate order instability, non-finite JSON values, full path/PIP dumps in the snapshot, or benchmark failure that affects this prompt's required behavior.

## Handling Failing Checks

Do not delete failing checks or benchmark validations merely to make the run pass.

Preserve and fix a failing check when it still represents intended behavior, reveals a regression, exposes missing compatibility, or covers an edge case this prompt should handle.

Rewrite a check only when it asserts intentionally changed behavior, the new intended behavior is documented, the rewritten check gives equivalent or better coverage, and the reason is explained.

Remove a check only when it is obsolete, no longer corresponds to a valid requirement, replacement coverage exists where appropriate, and the final summary explains why removal was correct.

Benchmark failures must be investigated. Do not ignore or hand-wave failures in split detection, through-anchor resolution, Vivado selector validation, path-group validation, ranking, enrichment refresh, schema validation, or artifact writing.

## Completion Criteria

You may finish only after:

- Broad/mixed source-to-endpoint group detection is implemented.
- Through-anchor selection is implemented using exact, bounded anchors.
- `through_branch_split` selector generation is implemented.
- Split selector validation through Vivado is implemented or reused correctly.
- Split path-group validation through Vivado is implemented or reused correctly.
- Parent replacement and final ranking are implemented.
- Split groups are re-enriched or explicitly diagnosed without stale copied parent evidence.
- Changes are limited to the necessary files for Prompt 12.
- All relevant branch-splitting requirements from `context.md` are respected.
- Vivado `get_timing_paths`, ordered `-through`, `group_path`, and path-group validation behavior used by the implementation have been verified against local docs and, where useful, official docs.
- Any RapidWright route/fanout evidence used for anchor selection has been verified against local docs and, where useful, official docs.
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
