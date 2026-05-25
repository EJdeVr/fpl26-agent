Prompt 0

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

## Production Feature Extraction Contracts

Implement Prompt 0 from `docs/feature_extraction_reimplementation/implementation_plan.md`: create the production feature-extraction contracts and schema files. This prompt owns naming, schema versions, stable selector identity, artifact filename constants, and deterministic JSON helpers. It does not create the feature extraction benchmark; Prompt 1 owns the benchmark shell.

Keep this prompt narrow. Do not implement Vivado timing export, candidate grouping, selector validation, `group_path` validation, RapidWright enrichment, global context extraction, runtime integration, legacy cleanup, or physopt integration.

## What This Prompt Is For

The current feature extractor is a legacy flat feature vector. The new architecture is evidence-first and must expose these production concepts:

- `global_context`
- `candidate_path_group_snapshot`
- `candidate_path_selector`
- `previous_attempt_record`

This prompt freezes those contract names before any extraction code is added. Later prompts will populate the fields with real Vivado and RapidWright evidence.

Preserve these rules from `context.md`:

- Vivado is timing truth. RapidWright provides physical, topology, and route-pressure evidence only.
- The LLM receives evidence, not root-cause labels, action scores, or recommended actions.
- Candidate path group IDs are stable and rank-independent.
- Use `net_delay_percent`, not `route_delay_percent`.
- Keep Vivado congestion separate from RapidWright route-pressure.
- Do not use `anchor_candidate_group`, `related_candidate_groups`, `congestion_available`, `root_cause`, or `recommended_action` in the new contracts.
- Do not send full netlists, full PIP dumps, all constraints, all paths, or all high-fanout nets.

## Contract Detail To Preserve

`global_context` is small, source-backed, and non-prescriptive. It is shaped around:

- `schema_version: "llm_physopt_global_context_v2"`
- `analysis_scope`
- `baseline_timing`
- `critical_sample_distribution`
- `physical_pressure`
- `vivado_congestion_summary`
- `rapidwright_routing_pressure_summary`
- `global_fanout_context`
- `optimization_blockers`
- `previous_attempts`

The expected `global_context` subfields are:

- `analysis_scope`: `implementation_state`, `target_clock`, `single_clock_domain_only`, `checkpoint_id`
- `baseline_timing`: `source`, `setup.wns_ns`, `setup.tns_ns`, `setup.num_failing_endpoints`, `hold.whs_ns`, `hold.ths_ns`, `hold.num_failing_endpoints`, `clock_period_ns`
- `critical_sample_distribution`: `source`, `sample_definition`, `setup_slack_ns.min/p10/median/p90`, `logic_levels.min/median/max`, `net_delay_percent.median/p90`, `logic_delay_percent.median/p90`, `clock_skew_ns.min/median/max`
- `physical_pressure`: `source`, `utilization.lut_percent/ff_percent/bram_percent/dsp_percent/uram_percent`, `placement.target_clock_logic_bbox_tiles`, `placement.num_loc_fixed_cells_in_target_clock`, `placement.num_bel_fixed_cells_in_target_clock`
- `vivado_congestion_summary`: `source`, `collected`, and either `reason` when unavailable or `stage`, `definition`, `num_reported_congestion_areas`, `max_congestion_level`, `areas`
- `rapidwright_routing_pressure_summary`: `source`, `computed`, `definition`, `window_size_tiles`, `top_pressure_regions`
- `global_fanout_context`: `source`, `num_nets_fanout_gt_100`, `num_nets_fanout_gt_500`, `top_high_fanout_nets`
- `optimization_blockers`: `source`, `dont_touch_objects_in_target_clock`, `mark_debug_objects_in_target_clock`, `lock_pins_luts_in_target_clock`, `loc_fixed_cells_in_target_clock`, `bel_fixed_cells_in_target_clock`, `num_pblocks_touching_target_clock_logic`

`candidate_path_group_snapshot` is emitted every decision cycle and must be shaped around:

- `schema_version: "llm_physopt_candidate_path_group_snapshot_v2"`
- `iteration`
- `target_clock`
- `current_most_critical_group_id`
- `candidate_path_groups`
- `cross_group_context`

All emitted groups are first-class candidate groups ordered from most to least critical. The only special field is `current_most_critical_group_id`, which identifies the group containing the current absolute worst setup path.

Each candidate group must preserve these production field names:

- `candidate_group_id`
- `generated_vivado_path_group_name`
- `original_vivado_clock_group`
- `current_rank`
- `contains_current_absolute_worst_path`
- `selector`
- `timing`
- `geometry`
- `route_branches`
- `fanout`
- `congestion_and_pressure_overlap`
- `blockers`
- `derived_evidence_flags`

The selector contract must include:

- `selector_schema_version: "candidate_path_selector_v1"`
- `target_clock`
- `group_kind`
- `selector_policy`
- `timing_startpoint_pin`
- `first_data_source_pin`
- `through_data_pins`
- `timing_endpoint_pins`
- `canonical_selector_json_sha256_prefix`
- later-populated `generated_group_path_tcl`
- later-populated `validation`

Keep `timing_startpoint_pin` distinct from `first_data_source_pin`. The timing startpoint is the Vivado timing identity; the first data source is the physical/data branch launch pin used for route geometry, often a register Q pin.

The canonical selector hash input is exactly the canonical selector identity, not changing evidence:

```json
{
  "selector_schema_version": "candidate_path_selector_v1",
  "target_clock": "clk_fpl26contest",
  "group_kind": "exact_source_to_endpoint",
  "timing_startpoint_pin": "u_top/u0/src_reg/C",
  "first_data_source_pin": "u_top/u0/src_reg/Q",
  "through_data_pins": [],
  "timing_endpoint_pins": ["u_top/u1/dst_reg/D"],
  "selector_policy": "setup_same_clock_exact_pins"
}
```

Use deterministic IDs:

```text
candidate_group_id = "pg_" + sha256(canonical_selector_json)[0:10]
generated_vivado_path_group_name = candidate_group_id
```

Do not hash rank, slack, generated Tcl, validation data, benchmark metadata, or any later evidence field. `current_rank` may change between iterations; `candidate_group_id` must not.

The timing contract must use the field names from `context.md`, including:

- `source`
- `path_count`
- `worst_slack_ns`
- `median_slack_ns`
- `tns_ns`
- `requirement_ns`
- `datapath_delay_ns.median/max`
- `net_delay_ns.median/max`
- `logic_delay_ns.median/max`
- `net_delay_percent.median/max`
- `logic_delay_percent.median/max`
- `logic_levels.median/max`
- `setup_clock_skew_ns.median/max_abs`
- `hold_slack_ns_for_selector`

The future physical evidence fields must be allowed without inventing values now:

- `geometry`: named coordinate populations such as `launch_data_pin_xy`, `capture_data_pin_centroid_xy`, `endpoint_midpoint_xy`, `interior_logic_centroid_xy`, `route_centroid_xy`, `cell_bbox_tiles`, `route_bbox_tiles`, `logic_placement_balance`, `route_detour_shape`, `clock_region_span`, `clb_site_headroom_in_expanded_bbox`, `hard_block_endpoint_mix`, `hard_block_route_crossing_score`
- `route_branches`: `source`, `net`, `source_pin`, `sink_pin`, `fanout`, `appears_in_path_count`, `routed_length_tiles`, `direct_distance_tiles`, `detour_ratio`, `route_tile_count`, `route_pip_count`, `alternate_routing_richness`, `clock_like`
- `fanout`: `source`, `hot_net_count`, `max_fanout`, `sink_cluster_score_max`, `top_hot_nets`
- `congestion_and_pressure_overlap`: separate `vivado` and `rapidwright_pressure` sections
- `blockers`: `source`, `dont_touch_cells`, `mark_debug_nets`, `lock_pins_luts`, `loc_fixed_cells`, `bel_fixed_cells`, `pblocks_overlapped`
- `derived_evidence_flags`: transparent boolean hints only, never root-cause or action recommendations

`previous_attempt_record` must preserve stable candidate IDs:

- `iteration`
- `target_candidate_group_ids`
- `action`
- `accepted`
- `global_wns_before_ns`
- `global_wns_after_ns`
- `global_tns_before_ns`
- `global_tns_after_ns`
- `per_group_result[].candidate_group_id`
- `per_group_result[].worst_slack_before_ns`
- `per_group_result[].worst_slack_after_ns`

Artifact filename constants to freeze here:

- `schema_contracts.json`
- `vivado_critical_paths.json`
- `candidate_path_group_snapshot.json`
- `selector_validation.json`
- `vivado_path_group_validation.json`
- `global_context.json`
- `rapidwright_mapping_report.json`
- `rapidwright_enrichment.json`
- `final_feature_extraction.json`

Do not require later-prompt fields to contain extracted values in this prompt. Schemas should define names and allow explicit unavailable or not-implemented status objects until the owning prompt implements real extraction.

## Required Reading

Read only the relevant parts:

- `AGENTS.md`: project objective, schema/config discipline, and Vivado/RapidWright authority split.
- `docs/feature_extraction_reimplementation/implementation_plan.md`: Prompt 0 and Prompt 1 only, to understand the contract/benchmark split.
- `docs/feature_extraction_reimplementation/context.md`: top-level data model, selector identity/hash rule, field vocabulary, and do/do-not list.
- `src/fpl26_agent/features/__init__.py`: current package shape.
- `src/fpl26_agent/utils/json_io.py`: existing deterministic JSON helper style.
- `schemas/feature_snapshot.schema.json`: old schema name only, so you avoid accidentally modifying or reusing it as the new contract.

Keep changes narrowly scoped to the contract module and schema files unless a tiny package/export edit is required.

## Documentation And API Access

This prompt defines local JSON contracts and does not need Vivado or RapidWright API calls. External browsing is normally unnecessary.

If you use JSON Schema features you are unsure about, verify them against authoritative JSON Schema documentation. If you unexpectedly touch any Vivado, RapidWright, DCP, or command-line behavior, verify that behavior through local `docs/api_refs/` first and official vendor/upstream docs when useful. Do not rely on memory for external API behavior.

## Implementation Guidance

Create or edit:

- `src/fpl26_agent/features/contracts.py`
- `schemas/candidate_path_selector.schema.json`
- `schemas/candidate_path_group_snapshot.schema.json`
- `schemas/global_context.schema.json`
- `schemas/previous_attempt_record.schema.json`
- `src/fpl26_agent/features/__init__.py` only if needed to expose the new contracts

Do not edit benchmark code in this prompt. Prompt 1 owns `tools/feature_extraction/feature_extraction_benchmark.py`.

Contract module requirements:

- Define schema version constants:
  - `GLOBAL_CONTEXT_SCHEMA_VERSION = "llm_physopt_global_context_v2"`
  - `CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION = "llm_physopt_candidate_path_group_snapshot_v2"`
  - `CANDIDATE_PATH_SELECTOR_SCHEMA_VERSION = "candidate_path_selector_v1"`
  - `PREVIOUS_ATTEMPT_RECORD_SCHEMA_VERSION = "previous_attempt_record_v1"`
- Define artifact filename constants for the artifact names listed above.
- Provide deterministic JSON serialization for canonical selector JSON: sorted keys, compact separators, UTF-8, finite values only.
- Provide a `CandidatePathSelector` value object or equivalent typed helper with the canonical fields listed above.
- Provide `canonical_selector_json(...)`, `canonical_selector_sha256_prefix(...)`, `candidate_group_id_for_selector(...)`, and `generated_vivado_path_group_name_for_selector(...)` or equivalent names consistent with the repo style.
- Use a single documented hash prefix length, preferably 10 hex characters unless existing local code has already chosen 12.
- Reject or fail clearly on non-string pins, duplicate endpoint pins, non-list `through_data_pins`, non-list `timing_endpoint_pins`, missing target clock, missing selector policy, or malformed selector schema version.
- Keep generated Tcl, validation, timing, rank, and benchmark metadata outside the canonical hash.

Schema requirements:

- Add the four new schema files.
- Require the intended top-level names and schema version fields.
- Keep the schemas strict enough to catch misspelled primary fields.
- Keep later evidence sections extensible enough that later prompts can add detailed fields without rewriting the base contract.
- Do not remove or modify the old `schemas/feature_snapshot.schema.json` in this prompt.
- Do not name schemas, artifacts, or implementation-status fields with implementation-slice words such as `phase`, `stage`, or `slice`; preserve the domain field `vivado_congestion_summary.stage` only because `context.md` explicitly uses it for congestion-report provenance.

## Focused Verification

Do not run the full benchmark portfolio. Do not run the full unit-test suite. Do not inspect broad test suites. Do not run pytest for this prompt.

Run focused checks:

```powershell
python -m compileall -q src\fpl26_agent
```

Add or run a narrow contract self-check if useful. It may use a tiny hand-built selector object solely to prove deterministic serialization, stable hash ID generation, and schema validation. It must not pretend to be extracted Vivado or RapidWright evidence.

Passing behavior requires:

- the four schema files exist
- the contract module imports cleanly
- schema version constants match the required strings
- artifact filename constants match the required filenames
- canonical selector serialization is deterministic
- the same selector produces the same `pg_...` ID across repeated calls
- changing rank, slack, validation, or generated Tcl does not change the ID
- changing canonical selector identity does change the ID
- `generated_vivado_path_group_name` equals `candidate_group_id`
- schemas reject obvious misspellings of top-level contract fields
- no benchmark code was added here
- no old flat feature fields are promoted into the new contract

A regression includes rank-based group IDs, broad clock-group-only identity, old flat feature fields as primary fields, fake evidence values, or schema names that conflict with the old `feature_snapshot.schema.json`.

## Handling Failing Checks

Do not delete failing checks merely to make the run pass. Preserve and fix checks that still express intended behavior.

A check may be rewritten only when it asserts behavior that intentionally changed, the new intended behavior is documented, the rewritten check provides equivalent or better coverage, and the reason is explained.

A check may be removed only when it is obsolete, no longer corresponds to a valid requirement, replacement coverage exists where appropriate, and the final summary explains why removal was correct.

## Completion Criteria

You may finish only after:

- production contracts and schemas are implemented
- changes are limited to the necessary files
- all relevant `context.md` contract requirements above are respected
- any external API behavior unexpectedly used has been verified
- focused compile/schema checks pass
- no fake extraction evidence is introduced
- no known prompt-related regression remains unexplained
- no stale TODOs remain in implemented code paths
- final response summarizes what changed, how it was verified, what docs or sources were used, and what remains intentionally deferred to Prompt 1 and later prompts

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
