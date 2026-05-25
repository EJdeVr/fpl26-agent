Prompt 14

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

## Add Derived Evidence Flags

Implement Prompt 14 from `docs/feature_extraction_reimplementation/implementation_plan.md`: add `features/evidence_flags.py` and populate each emitted candidate path group's `derived_evidence_flags`.

This prompt depends on Prompts 0 through 13. If the production contracts, feature extraction benchmark, Vivado critical-path export, candidate group builder, Vivado selector validation, Vivado path-group validation, minimal global context, RapidWright mapping, placement geometry, route branches, fanout/blockers, congestion/route-pressure overlap, branch splitting, or cross-group context are missing, stop and report the prerequisite gap. Do not create a parallel extractor, benchmark-only flagger, or new schema family.

Do not run the full recipe portfolio benchmark. Do not run the full unit-test suite. Do not inspect broad test suites. Use focused compile checks and the feature extraction benchmark artifact as proof.

## What This Prompt Is For

Earlier prompts produce evidence-first snapshots: Vivado owns timing truth; RapidWright owns physical/routing evidence; candidate groups are deterministic, stable, top-K, and first-class; cross-group context compares only the current most critical group to the other emitted groups.

This prompt adds optional, transparent boolean evidence hints inside each candidate group:

```json
"derived_evidence_flags": {
  "route_dominated_by_delay_split": true,
  "detour_supported_by_branch_geometry": true,
  "congestion_overlap_present": true,
  "high_fanout_branch_present": true,
  "logic_depth_extreme_relative_to_sample": false,
  "hold_margin_available_for_selector": true
}
```

These flags are conveniences for reading the raw fields. They are not diagnoses, root causes, scores, recommendations, or planner decisions. Removing `derived_evidence_flags` must leave the snapshot usable because every flag must be traceable to explicit raw fields already present in `candidate_path_groups`, `global_context`, and private diagnostics.

After this prompt:

- Every emitted candidate group has a `derived_evidence_flags` object.
- Each flag is boolean.
- Each flag is computed from explicit raw fields, not from hidden heuristics or old flat feature scores.
- A private diagnostic artifact records the exact evidence paths, thresholds, and rule outcome for every computed flag.
- Missing source fields are explicit in diagnostics and do not become misleading `false` values without explanation.
- No flag directly names a `phys_opt_design` action, action score, root cause, or recommendation.
- The feature extraction benchmark writes updated `candidate_path_group_snapshot.json` and `final_feature_extraction.json`.

Do not implement LLM decision output, runtime measurement replacement, legacy feature removal, physopt execution, previous-attempt history, or multi-action planning in this prompt.

Do not introduce runtime code or artifact names that contain implementation-sequence wording such as `phase`. Name production code by concepts such as evidence flags, flag diagnostics, field paths, thresholds, and traceability.

## Relevant Context

Preserve these architecture constraints from `context.md`:

- One target device and one target clock domain are assumed.
- Vivado owns timing truth and Vivado path-group semantics.
- Vivado identifies what is timing-important.
- RapidWright explains what Vivado-identified timing-critical candidate groups physically look like.
- RapidWright must not decide criticality and must not replace Vivado timing.
- The LLM receives evidence, not deterministic root-cause labels or heuristic scores.
- Candidate path groups are emitted in current criticality order, with stable IDs derived from canonical selectors rather than rank.
- The top-level snapshot uses `candidate_path_groups`, not `anchor_candidate_group` or `related_candidate_groups`.
- Cross-group context remains reference-to-other only from `current_most_critical_group_id`.
- Use `net_delay_percent`, not `route_delay_percent`.
- Do not use vague `congestion_available` or low/medium/high labels invented by this code.
- Do not mix Vivado congestion with RapidWright route-pressure proxy.
- Do not emit root-cause labels, action scores, or recommended actions as primary fields.
- Do not send full netlists, full PIP dumps, all constraints, all paths, or all high-fanout nets.
- Use `derived_evidence_flags` only as transparent evidence hints.

The per-candidate group shape includes:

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

This prompt fills only `candidate_path_groups[].derived_evidence_flags`. Do not move evidence fields out of their existing locations. Do not replace raw fields with flags.

## Required Flag Contract

The required LLM-facing flag object is:

```json
"derived_evidence_flags": {
  "route_dominated_by_delay_split": true,
  "detour_supported_by_branch_geometry": true,
  "congestion_overlap_present": true,
  "high_fanout_branch_present": true,
  "logic_depth_extreme_relative_to_sample": false,
  "hold_margin_available_for_selector": true
}
```

The fields mean:

- `route_dominated_by_delay_split`: timing evidence shows the selector's data path delay is dominated by Vivado net/interconnect delay relative to its own data path and, where available, the global critical sample.
- `detour_supported_by_branch_geometry`: RapidWright route-branch evidence shows at least one emitted branch has meaningful detour geometry.
- `congestion_overlap_present`: the candidate group has actual overlap with Vivado congestion areas and/or RapidWright route-pressure regions.
- `high_fanout_branch_present`: fanout/load evidence shows the group includes at least one high-fanout branch or hot net.
- `logic_depth_extreme_relative_to_sample`: Vivado logic-level evidence shows this group is unusually logic-deep relative to the bounded critical sample.
- `hold_margin_available_for_selector`: Vivado hold evidence for the same selector was collected and shows non-negative or configured-positive hold slack margin.

These names are deliberately evidence-oriented. Do not add names like:

```json
"root_cause": "routing"
```

or:

```json
"recommended_action": "routing_opt"
```

or:

```json
"routing_score": 0.87
```

Do not add action-specific flags such as `should_run_routing_opt`, `recommend_fanout_opt`, `critical_cell_opt_candidate`, or `safe_to_optimize`. Those belong to later planner/decision seams, not this evidence seam.

## Traceability Requirement

Every flag must have a private diagnostic record. The diagnostic should be bounded and deterministic, for example:

```json
{
  "schema_version": "derived_evidence_flags_diagnostics_v1",
  "candidate_groups": [
    {
      "candidate_group_id": "pg_13af0e919c",
      "flags": {
        "route_dominated_by_delay_split": {
          "value": true,
          "status": "computed",
          "rule": "timing.net_delay_percent.max >= threshold and datapath_delay_ns.max is available",
          "evidence_paths": [
            "candidate_path_groups[0].timing.net_delay_percent.max",
            "candidate_path_groups[0].timing.datapath_delay_ns.max",
            "global_context.critical_sample_distribution.net_delay_percent.p90"
          ],
          "thresholds": {
            "net_delay_percent_min": 80.0,
            "relative_to_sample": ">= p90 when available"
          }
        },
        "hold_margin_available_for_selector": {
          "value": true,
          "status": "computed",
          "rule": "timing.hold_slack_ns_for_selector.collected is true and min >= configured margin",
          "evidence_paths": [
            "candidate_path_groups[0].timing.hold_slack_ns_for_selector.collected",
            "candidate_path_groups[0].timing.hold_slack_ns_for_selector.min"
          ],
          "thresholds": {
            "hold_slack_min_ns": 0.0
          }
        }
      }
    }
  ]
}
```

The LLM-facing snapshot gets only booleans. The private diagnostic gets the rule text, evidence paths, thresholds, missing-source status, and computed value.

Rules:

- If a flag can be computed, `status` should be `computed`.
- If source fields are missing, malformed, or explicitly not collected, `status` should be `not_computed` or `source_unavailable` in diagnostics.
- If the LLM-facing schema requires a boolean for every flag, use `false` for not-computed flags but make the diagnostic explicit that `false` means "not asserted because source was unavailable", not necessarily "evidence disproves it".
- If the schema allows omitting optional flags, omission is acceptable only when diagnostics explain the missing source and downstream code tolerates the omission.
- Do not silently convert missing data to `false`.
- Do not use old flat fields such as `congestion_score`, `route_fragility_score`, `pathology_guess`, or `pathology_confidence` to compute any new flag.

## Source Fields To Preserve

The flag rules must trace to the detailed fields from earlier prompts.

### Timing Fields

Vivado source:

```json
"timing": {
  "source": "Vivado get_timing_paths",
  "path_count": 4,
  "worst_slack_ns": -1.686,
  "median_slack_ns": -1.677,
  "tns_ns": -6.706,
  "requirement_ns": 1.57,
  "datapath_delay_ns": {
    "median": 2.88,
    "max": 2.889
  },
  "net_delay_ns": {
    "median": 2.517,
    "max": 2.529
  },
  "logic_delay_ns": {
    "median": 0.363,
    "max": 0.367
  },
  "net_delay_percent": {
    "median": 87.4,
    "max": 87.6
  },
  "logic_delay_percent": {
    "median": 12.6,
    "max": 12.7
  },
  "logic_levels": {
    "median": 5,
    "max": 5
  },
  "setup_clock_skew_ns": {
    "median": -0.02,
    "max_abs": 0.04
  },
  "hold_slack_ns_for_selector": {
    "source": "Vivado hold query with same selector",
    "collected": true,
    "min": 0.023
  }
}
```

Definitions to preserve:

- `net_delay_percent = net_delay_ns / datapath_delay_ns * 100`.
- `logic_delay_percent = logic_delay_ns / datapath_delay_ns * 100`.
- `logic_levels` is Vivado logic-level count.
- `hold_slack_ns_for_selector` comes from a separate Vivado hold query for the same selector, if collected.

### Global Critical Sample Fields

Vivado source:

```json
"critical_sample_distribution": {
  "source": "Vivado top setup paths",
  "sample_definition": "top 200 setup paths in clk_fpl26contest",
  "setup_slack_ns": {
    "min": -1.686,
    "p10": -1.51,
    "median": -0.84,
    "p90": -0.12
  },
  "logic_levels": {
    "min": 2,
    "median": 5,
    "max": 9
  },
  "net_delay_percent": {
    "median": 84.9,
    "p90": 91.2
  },
  "logic_delay_percent": {
    "median": 15.1,
    "p90": 38.5
  },
  "clock_skew_ns": {
    "min": -0.08,
    "median": -0.02,
    "max": 0.04
  }
}
```

Use this sample only as evidence context. It is not an action policy. Preserve `net_delay_percent`; do not introduce `route_delay_percent`.

### Route Branch Fields

RapidWright source:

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

Definitions to preserve:

- `detour_ratio = routed_length_tiles / max(1, direct_distance_tiles)`, clamped to at least `1.0`.
- `route_tile_count` is the number of unique route tiles used by the branch.
- `route_pip_count` is the number of PIPs used.
- `appears_in_path_count` counts how many captured timing paths use this branch.
- Route branch evidence is geometric/topological evidence, not a timing root cause.

### Fanout Fields

RapidWright source:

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

Definitions to preserve:

- `hot_net_count` counts candidate-group nets considered hot according to the configured high-fanout threshold.
- `max_fanout` is maximum fanout among candidate-group nets considered by this group.
- `sink_cluster_score_max` is finite and bounded to `[0.0, 1.0]`.
- `top_hot_nets` is bounded and deterministic.
- `top_hot_nets[].critical_group_coverage` counts captured/validated candidate-group timing paths or branches using this net.

### Congestion And Pressure Overlap Fields

Vivado congestion and RapidWright route pressure are separate:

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

Definitions to preserve:

- Vivado congestion comes from `report_design_analysis -congestion`.
- RapidWright pressure is a post-route routed-resource usage proxy, not Vivado congestion.
- Do not mix these into one score.
- Do not use `congestion_available`.
- Do not invent low/medium/high labels.

## Flag Rules

Implement the rules as transparent, configurable thresholds. If the project already has feature extraction configuration for these thresholds, use it. If not, add a small prompt-specific configuration surface or constants in the evidence flag module with diagnostics that record the chosen values. Do not bury magic numbers in branches without exposing them in diagnostics.

Use conservative initial defaults if configuration does not exist, and make the defaults easy to change later. These flags are hints; false negatives are better than overconfident flags.

### `route_dominated_by_delay_split`

Set true only when Vivado timing evidence supports route/net dominance.

Recommended raw evidence:

- `candidate_group.timing.net_delay_percent.max`
- `candidate_group.timing.net_delay_percent.median`
- `candidate_group.timing.logic_delay_percent.median`
- `candidate_group.timing.datapath_delay_ns.max`
- `global_context.critical_sample_distribution.net_delay_percent.p90` or `.median`

Suggested rule shape:

```text
true when:
  timing.net_delay_percent.max >= configured_net_delay_percent_min
  and datapath_delay_ns.max is finite and positive
  and, when global sample p90 exists, timing.net_delay_percent.max >= critical_sample_distribution.net_delay_percent.p90 or within a configured tolerance
```

Do not call this "routing root cause". The flag means only that the Vivado timing delay split is route/net dominated.

### `detour_supported_by_branch_geometry`

Set true only when RapidWright route-branch evidence supports detour.

Recommended raw evidence:

- `route_branches[].detour_ratio`
- `route_branches[].routed_length_tiles`
- `route_branches[].direct_distance_tiles`
- `route_branches[].route_pip_count`
- `route_branches[].appears_in_path_count`

Suggested rule shape:

```text
true when any emitted route branch has:
  detour_ratio >= configured_detour_ratio_min
  and route_pip_count >= configured_route_pip_count_min
  and appears_in_path_count > 0
```

The diagnostic must identify the branch index or branch key that triggered the flag. Do not dump full route/PIP lists.

### `congestion_overlap_present`

Set true only when candidate-group overlap with Vivado congestion or RapidWright route-pressure regions is real.

Recommended raw evidence:

- `congestion_and_pressure_overlap.vivado.collected`
- `congestion_and_pressure_overlap.vivado.areas[].area_id`
- `congestion_and_pressure_overlap.vivado.areas[].fraction_route_pips_inside`
- `congestion_and_pressure_overlap.vivado.areas[].num_path_route_pips_inside`
- `congestion_and_pressure_overlap.rapidwright_pressure.computed`
- `congestion_and_pressure_overlap.rapidwright_pressure.regions[].region_id`
- `congestion_and_pressure_overlap.rapidwright_pressure.regions[].path_group_pips_inside_region`
- `congestion_and_pressure_overlap.rapidwright_pressure.regions[].fraction_worst_path_pips_inside`

Suggested rule shape:

```text
true when either:
  Vivado congestion was collected and any area has positive route/cell overlap
or:
  RapidWright pressure was computed and any region has positive route-PIP overlap
```

The diagnostic must preserve which source triggered the flag: Vivado congestion, RapidWright pressure, or both. Do not merge these sources into one congestion score.

### `high_fanout_branch_present`

Set true only when fanout/load evidence supports a high-fanout branch/net in the candidate group.

Recommended raw evidence:

- `fanout.hot_net_count`
- `fanout.max_fanout`
- `fanout.top_hot_nets[].fanout`
- `fanout.top_hot_nets[].critical_group_coverage`
- `fanout.top_hot_nets[].load_bbox_area_tiles2`
- `route_branches[].fanout`
- `route_branches[].appears_in_path_count`

Suggested rule shape:

```text
true when either:
  fanout.hot_net_count > 0 and any top_hot_nets entry has critical_group_coverage > 0
or:
  any route branch has fanout >= configured_high_fanout_min and appears_in_path_count > 0
```

Record the configured high-fanout threshold in diagnostics. Do not emit all high-fanout nets.

### `logic_depth_extreme_relative_to_sample`

Set true only when Vivado logic-level evidence shows the group is unusually logic-deep relative to the bounded critical sample.

Recommended raw evidence:

- `candidate_group.timing.logic_levels.max`
- `candidate_group.timing.logic_levels.median`
- `global_context.critical_sample_distribution.logic_levels.median`
- `global_context.critical_sample_distribution.logic_levels.max`
- `global_context.critical_sample_distribution.logic_levels.p90` if earlier prompts added it

Suggested rule shape:

```text
true when:
  candidate timing.logic_levels.max is finite
  and candidate logic depth exceeds a configured relative threshold versus the critical sample
```

Examples of acceptable transparent threshold policies:

- `timing.logic_levels.max >= critical_sample_distribution.logic_levels.max` when the sample max is available and meaningful.
- `timing.logic_levels.max >= critical_sample_distribution.logic_levels.median + configured_logic_level_delta`.
- `timing.logic_levels.max >= critical_sample_distribution.logic_levels.p90` if p90 is available.

Choose one policy, record it in diagnostics, and keep it deterministic. Do not use `logic_delay_percent` alone for this flag; this flag is specifically about logic depth. A separate future flag could cover logic-delay dominance, but do not add new flags in this prompt unless the implementation plan is updated.

### `hold_margin_available_for_selector`

Set true only when Vivado hold evidence for the same selector was collected and shows usable hold margin.

Recommended raw evidence:

- `candidate_group.timing.hold_slack_ns_for_selector.source`
- `candidate_group.timing.hold_slack_ns_for_selector.collected`
- `candidate_group.timing.hold_slack_ns_for_selector.min`
- `global_context.baseline_timing.hold.whs_ns`
- `global_context.baseline_timing.hold.ths_ns`
- `global_context.baseline_timing.hold.num_failing_endpoints`

Suggested rule shape:

```text
true when:
  timing.hold_slack_ns_for_selector.collected is true
  and timing.hold_slack_ns_for_selector.min >= configured_hold_slack_min_ns
```

Use `0.0 ns` as the minimum only if no more conservative configured margin exists. Record the threshold. If hold slack was not collected for the selector, do not infer this flag from global hold status alone; global hold can be a supporting diagnostic but the flag name says "for selector".

## Required Reading

Read these files before implementation:

- `agents.md`: project authority split, contest-clock focus, schema discipline, and narrow-change expectations.
- `docs/feature_extraction_reimplementation/implementation_plan.md`: Prompt 14 boundary.
- `docs/feature_extraction_reimplementation/context.md`: derived evidence flag contract, raw field definitions, do/do-not list, and acceptance criteria.
- `docs/feature_extraction_reimplementation/prompts/prompt_06_add_minimal_global_context.md`: `baseline_timing` and `critical_sample_distribution`.
- `docs/feature_extraction_reimplementation/prompts/prompt_09_add_rapidwright_route_branches.md`: route branch fields and detour calculations.
- `docs/feature_extraction_reimplementation/prompts/prompt_10_add_fanout_and_blockers.md`: fanout/hot-net fields and high-fanout threshold handling.
- `docs/feature_extraction_reimplementation/prompts/prompt_11_add_congestion_and_route_pressure_separately.md`: congestion/pressure overlap separation.
- `docs/feature_extraction_reimplementation/prompts/prompt_13_add_cross_group_context.md`: final snapshot after cross-group context.

Inspect only the source files that exist and are directly relevant in the current checkout:

- `src/fpl26_agent/features/evidence_flags.py`: create this if it does not exist.
- `src/fpl26_agent/features/candidate_groups.py` or the snapshot assembly owner from earlier prompts: integration point for per-group flags.
- `src/fpl26_agent/features/global_context.py` if flag rules consume typed global context helpers.
- `tools/feature_extraction/feature_extraction_benchmark.py`: benchmark artifact writing and verification.
- Existing schema files such as `schemas/candidate_path_group_snapshot.schema.json`, only if schema updates are needed for `derived_evidence_flags`.

Useful local API references if you need to confirm source-field semantics:

- `docs/api_refs/vivado/timing_reports.md`: Vivado timing path properties, `LOGIC_LEVELS`, and timing reports.
- `docs/api_refs/vivado/hold_and_pulse_width.md`: hold summary and min-delay caveats.
- `docs/api_refs/vivado/contest_clock_timing.md`: contest-clock timing scope.
- `docs/api_refs/vivado/congestion_and_qor.md`: Vivado congestion is source evidence, not root cause.
- `docs/api_refs/rapidwright/routing.md`: route traversal and detour evidence.
- `docs/api_refs/rapidwright/design_netlist.md`: fanout/connectivity evidence.
- `docs/api_refs/rapidwright/timing_model.md`: RapidWright timing is not Vivado signoff and not hold analysis.

Do not require broad test-suite inspection. Keep changes narrowly scoped to Prompt 14 and justify any additional file changes in the final summary.

## API And Documentation Verification

This prompt should mostly consume existing JSON fields. It should not need new Vivado or RapidWright queries. If you add any new tool/API call, verify exact behavior against local docs and authoritative sources before implementation.

When useful, consult official docs or upstream references such as:

- AMD UG835 `get_timing_paths`: `https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/get_timing_paths`
- AMD UG835 `report_timing_summary`: `https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/report_timing_summary`
- AMD UG835 `report_design_analysis`: `https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/report_design_analysis`
- RapidWright documentation index: `https://www.rapidwright.io/docs/index.html`
- RapidWright routing-related Javadocs if any new route/fanout API is used.

Verify these facts before relying on them:

- Vivado is the source for setup/hold timing, delay split, and logic levels.
- `hold_slack_ns_for_selector` must come from selector-specific hold evidence, not from RapidWright.
- RapidWright route branch and fanout fields are physical/topological evidence only.
- RapidWright route pressure is not Vivado congestion.

## Implementation Guidance

Prefer a focused production module:

```text
src/fpl26_agent/features/evidence_flags.py
```

The exact file names may differ depending on earlier prompt implementations. Use the existing owner modules if they already exist, but keep derived flag logic separate from Vivado export, candidate grouping, RapidWright enrichment, congestion parsing, cross-group context, and planner/action code.

Suggested public entry point:

```python
def add_derived_evidence_flags(
    *,
    snapshot: Mapping[str, Any],
    global_context: Mapping[str, Any] | None,
    config: EvidenceFlagConfig | Mapping[str, Any] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    ...
```

Adapt the signature to the project types from earlier prompts. The intended flow is:

```text
global_context + candidate_path_group_snapshot
-> per-candidate evidence flag evaluation
-> updated candidate_path_group_snapshot
-> private derived_evidence_flags_diagnostics.json
```

Do not make this module launch Vivado, launch RapidWright, reload DCPs, create path groups, run physopt, or consult the action registry. It should compute flags from already produced evidence.

### Recommended Internal Helpers

Keep helpers small, typed where the project has typed contracts, and deterministic:

- `evaluate_route_dominated_by_delay_split(group, global_context, config)`.
- `evaluate_detour_supported_by_branch_geometry(group, config)`.
- `evaluate_congestion_overlap_present(group)`.
- `evaluate_high_fanout_branch_present(group, config)`.
- `evaluate_logic_depth_extreme_relative_to_sample(group, global_context, config)`.
- `evaluate_hold_margin_available_for_selector(group, global_context, config)`.
- `build_flag_diagnostic(...)`.
- `validate_derived_evidence_flags(group, diagnostics)`.

Each evaluator should return both the boolean value and a diagnostic object. Avoid a single opaque scoring function.

### Configuration

Thresholds belong in config or an explicit evidence-flag defaults object, not hidden branches. At minimum, make these values visible in diagnostics:

- `net_delay_percent_min`.
- `net_delay_percent_relative_tolerance` or the chosen relative-to-sample policy.
- `detour_ratio_min`.
- `route_pip_count_min`.
- `high_fanout_min`.
- `logic_level_delta` or the chosen logic-depth relative policy.
- `hold_slack_min_ns`.

If existing config already has equivalent names, use those. Do not fork a second threshold system if one already exists.

### Error Handling

Treat these as prompt-related failures:

- `candidate_path_groups` is missing or not a list.
- A candidate group has no `candidate_group_id`.
- Required flags are missing when schema requires them.
- Any flag value is not a boolean.
- Numeric source fields used in a computed flag are non-finite.
- Diagnostics are missing for computed flags.
- A diagnostic claims `computed` but has no evidence paths.
- A flag uses old flat fields such as `congestion_score`, `route_fragility_score`, or `pathology_guess`.
- A flag name or diagnostic rule directly recommends an action.

Handle missing evidence explicitly:

- If `route_branches` is empty or unavailable, `detour_supported_by_branch_geometry` should not be asserted. Record the reason.
- If congestion/pressure overlap is not collected or not computed, `congestion_overlap_present` should not be asserted from missing data. Record source-specific status.
- If fanout was not computed, `high_fanout_branch_present` should not be asserted. Record the missing source.
- If global sample statistics are absent, `logic_depth_extreme_relative_to_sample` should not be asserted unless a clearly documented fallback policy exists. Record the fallback or missing source.
- If selector hold slack is not collected, `hold_margin_available_for_selector` should not be asserted even if global hold is clean.

### Determinism And Performance

- Do not change candidate group order.
- Do not change candidate group IDs, selector hashes, generated Vivado path group names, or timing data.
- Sort diagnostic lists deterministically.
- Use stable field paths in diagnostics.
- Do not scan full designs, full netlists, or all paths.
- Keep diagnostics bounded to emitted candidate groups and the six flags.
- JSON must be finite and deterministic.

## Snapshot And Artifact Updates

Update the feature extraction benchmark flow so it writes:

- updated `candidate_path_group_snapshot.json` with `derived_evidence_flags` on each candidate group,
- updated `final_feature_extraction.json` containing the same snapshot,
- private `derived_evidence_flags_diagnostics.json` or an equivalent bounded diagnostics section in an existing private artifact.

No LLM-facing artifact may include:

- `root_cause`
- `recommended_action`
- `routing_score`
- `action_score`
- `congestion_score`
- `route_fragility_score`
- `pathology_guess`
- `pathology_confidence`
- `should_run_*`
- `recommended_*`
- full PIP dumps
- full route tile dumps
- all design nets
- all high-fanout nets

If schema validation exists from Prompt 0, update only the narrow `derived_evidence_flags` portion needed for this prompt. Do not revive or adapt the old flat `feature_snapshot.schema.json` as the new LLM-facing contract.

## Testing And Benchmark Requirements

Do not run the full recipe portfolio benchmark. Do not run the full unit-test suite.

Run focused syntax/compile checks for touched Python modules:

```powershell
python -m compileall -q src\fpl26_agent tools\feature_extraction
```

Then run the feature extraction benchmark on one small DCP:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --compile-worker auto --max-paths 200 --nworst 10 --top-k-candidate-groups 5 --selector-validation-max-paths 30 --selector-validation-nworst 30 --path-group-validation-max-paths 20 --path-group-validation-nworst 20
```

If that passes and runtime is reasonable, run the same benchmark on:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter amd_mini-isp_2025.1 --max-dcps 1 --compile-worker auto --max-paths 200 --nworst 10 --top-k-candidate-groups 5 --selector-validation-max-paths 30 --selector-validation-nworst 30 --path-group-validation-max-paths 20 --path-group-validation-nworst 20
```

If this prompt adds an explicit flag such as `--emit-derived-evidence-diagnostics`, include it in the benchmark command and document it in the final summary.

Inspect the newest benchmark output directory. Passing behavior requires:

- `candidate_path_group_snapshot.json` exists.
- Every emitted candidate group has `derived_evidence_flags`.
- Each `derived_evidence_flags` object contains the required six flag names unless the schema explicitly allows optional omission.
- Every emitted flag value is boolean.
- `derived_evidence_flags_diagnostics.json` or equivalent private diagnostics exist.
- Every computed flag has diagnostics with `candidate_group_id`, `value`, `status`, `rule`, `evidence_paths`, and thresholds used by the rule.
- `route_dominated_by_delay_split` is based on `timing.net_delay_percent`, not `route_delay_percent`.
- `detour_supported_by_branch_geometry` is based on route branch geometry such as `detour_ratio`, `route_pip_count`, and `appears_in_path_count`.
- `congestion_overlap_present` is based on real Vivado congestion overlap and/or RapidWright pressure overlap, with source-specific diagnostics.
- `high_fanout_branch_present` is based on `fanout` or branch fanout fields and the configured high-fanout threshold.
- `logic_depth_extreme_relative_to_sample` is based on `timing.logic_levels` and the global critical sample distribution or an explicitly documented fallback.
- `hold_margin_available_for_selector` is based on selector-specific hold slack collection, not global hold alone.
- Missing source data is represented in diagnostics and does not silently become fake absence.
- Removing `derived_evidence_flags` from a copy of the snapshot would still leave raw fields sufficient for an LLM or later planner to reason from evidence.
- Existing `cross_group_context`, candidate group order, candidate group IDs, selector hashes, generated Vivado path group names, and timing fields remain unchanged.
- No root-cause label, action recommendation, action score, old flat pathology field, full PIP dump, full route-tile dump, full netlist, or all-high-fanout-net list appears in the LLM-facing artifacts.

A regression is any missing flag object, non-boolean flag value, unexplained missing diagnostics, hidden threshold, use of legacy flat feature scores, use of `route_delay_percent`, action recommendation, root-cause label, candidate ID/order instability, non-finite JSON value, or benchmark failure that affects this prompt's required behavior.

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

Benchmark failures must be investigated. Do not ignore or hand-wave failures in flag computation, trace diagnostics, schema validation, or artifact writing.

## Completion Criteria

You may finish only after:

- `derived_evidence_flags` computation is implemented end to end.
- Each emitted candidate group receives the required evidence flags.
- Each flag is traceable to explicit raw fields and private diagnostics.
- No flag is a root-cause label, action score, action recommendation, or planner decision.
- Missing source data is handled explicitly.
- Thresholds and rule policies are configurable or visibly recorded in diagnostics.
- Changes are limited to the necessary files for Prompt 14.
- Any external API or tool behavior used by the implementation has been verified against local docs and, where useful, official docs.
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
