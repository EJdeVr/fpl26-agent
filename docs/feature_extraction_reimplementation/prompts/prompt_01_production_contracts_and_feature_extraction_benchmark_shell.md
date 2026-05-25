Prompt 1

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

## Production Contracts and Feature Extraction Benchmark Shell

Implement Prompt 1 from `docs/feature_extraction_reimplementation/implementation_plan.md`: create the production feature-extraction contracts and the real `tools/feature_extraction/feature_extraction_benchmark.py` shell. Keep this seam narrow. Do not implement Vivado timing export, candidate grouping, selector validation, group_path validation, RapidWright enrichment, global context extraction, or physopt integration.

## What This Seam Is For

The current feature extractor is a legacy flat feature vector. The new architecture is evidence-first:

- `global_context`
- `candidate_path_group_snapshot`
- `candidate_path_selector`
- `previous_attempt_record`

This seam freezes those production contract names and creates a benchmark that launches real Vivado and RapidWright sessions using repo methods. Later seams will fill the benchmark artifacts with real extraction outputs.

Relevant context rules from `context.md`:

- Vivado is the timing authority; RapidWright is physical/routing evidence only.
- The LLM receives evidence, not root-cause labels, action scores, or recommended actions.
- Candidate path group IDs must be stable and rank-independent.
- Use `net_delay_percent`, not `route_delay_percent`.
- Keep Vivado congestion and RapidWright route-pressure separate in later prompts.
- Do not use `anchor_candidate_group`, `related_candidate_groups`, `congestion_available`, `root_cause`, or `recommended_action` in the new contracts.
- Prompt 1 should create contracts and the benchmark shell only; later prompt outputs remain explicit non-synthetic placeholders.

Required artifact names from the plan:

- `schema_contracts.json`
- `vivado_critical_paths.json`
- `candidate_path_group_snapshot.json`
- `selector_validation.json`
- `vivado_path_group_validation.json`
- `global_context.json`
- `rapidwright_mapping_report.json`
- `rapidwright_enrichment.json`
- `final_feature_extraction.json`

For this seam, only `schema_contracts.json` and `final_feature_extraction.json` contain real new data. The other artifact files must exist but must clearly say the producer is not implemented yet and must not contain synthetic timing paths, fake candidate groups, fake RapidWright data, or mock feature values.

## Contract Detail To Preserve

Because this seam owns the production contracts, preserve the field vocabulary from `context.md` even where later prompts will fill the values. Do not collapse these schemas into a generic blob.

`global_context` must be shaped around:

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
- `vivado_congestion_summary`: `source`, `collected`, and either `reason` or `stage`, `definition`, `num_reported_congestion_areas`, `max_congestion_level`, `areas`
- `rapidwright_routing_pressure_summary`: `source`, `computed`, `definition`, `window_size_tiles`, `top_pressure_regions`
- `global_fanout_context`: `source`, `num_nets_fanout_gt_100`, `num_nets_fanout_gt_500`, `top_high_fanout_nets`
- `optimization_blockers`: `source`, `dont_touch_objects_in_target_clock`, `mark_debug_objects_in_target_clock`, `lock_pins_luts_in_target_clock`, `loc_fixed_cells_in_target_clock`, `bel_fixed_cells_in_target_clock`, `num_pblocks_touching_target_clock_logic`

`candidate_path_group_snapshot` must be shaped around:

- `schema_version: "llm_physopt_candidate_path_group_snapshot_v2"`
- `iteration`
- `target_clock`
- `current_most_critical_group_id`
- `candidate_path_groups`
- `cross_group_context`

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

Do not require later-prompt fields to be populated by Prompt 1. The schema and contracts should define their names and allow explicit unavailable statuses until the owning prompt implements real extraction.

## Required Reading

Read only the relevant parts:

- `AGENTS.md`: project objective, persistent sessions, checkpoint ownership, working rules.
- `docs/feature_extraction_reimplementation/context.md`: authority split, top-level data model, selector identity/hash rule, do/do-not list.
- `docs/feature_extraction_reimplementation/implementation_plan.md`: item 1 only.
- `src/fpl26_agent/sessions/vivado_session.py`: `VivadoSession.start`, `open_checkpoint`, `run_tcl`, `tcl_word`.
- `src/fpl26_agent/sessions/rw_worker_client.py`: `RwWorkerClient.start`, `reload_from`, `command`.
- `src/fpl26_agent/validation/checkpoint_manager.py`: `initialize_official`, `reload_engines`, `fingerprint_checkpoint`.
- `tools/benchmark/runner.py`: `prepare_worker_classpath` only.
- `tools/benchmark/discovery.py`: DCP discovery/filtering only.
- `src/fpl26_agent/utils/json_io.py`: `write_json_atomic`.

Useful only if you are blocked:

- `src/fpl26_agent/config.py` for config field names.

Do not inspect the existing test suites for this prompt. Do not run pytest for this prompt. Limit code/doc edits to the files named in the implementation section unless a blocker forces a small supporting edit.

## API Checks

Before coding, verify the small set of external behaviors this seam actually uses. Use local docs first, and use the internet when useful to confirm tool behavior. Do not rely on memory for Vivado/RapidWright command or checkpoint behavior.

Suggested targets:

- Local: `docs/api_refs/vivado/session_and_checkpointing.md` for `open_checkpoint`, `close_design`, persistent Tcl caveats.
- Local: `docs/api_refs/rapidwright/checkpoint_io.md` for `Design.readCheckpoint` and EDIF sidecar caveats.
- Official AMD `open_checkpoint` docs if local docs are insufficient.
- Official RapidWright Design Checkpoints docs if local docs are insufficient.

## Implementation

Create or edit:

- `src/fpl26_agent/features/contracts.py`
- `schemas/candidate_path_selector.schema.json`
- `schemas/candidate_path_group_snapshot.schema.json`
- `schemas/global_context.schema.json`
- `schemas/previous_attempt_record.schema.json`
- `tools/feature_extraction/feature_extraction_benchmark.py`
- `tools/feature_extraction/README.md` only if a short usage note is helpful
- `docs/benchmarking.md`, `docs/testing.md`, or `docs/artifacts.md` only if they need a concise mention of the new benchmark/artifacts

Contract module requirements:

- Define schema constants:
  - `llm_physopt_global_context_v2`
  - `llm_physopt_candidate_path_group_snapshot_v2`
  - `candidate_path_selector_v1`
  - `previous_attempt_record_v1`
- Define the exact artifact filename constants listed above.
- Provide deterministic JSON serialization: sorted keys, compact separators, finite values only.
- Provide a `CandidatePathSelector` value object with canonical fields:
  - `selector_schema_version`
  - `target_clock`
  - `group_kind`
  - `timing_startpoint_pin`
  - `first_data_source_pin`
  - `through_data_pins`
  - `timing_endpoint_pins`
  - `selector_policy`
- Implement stable IDs:
  - `candidate_group_id = "pg_" + sha256(canonical_selector_json)[0:10]`
  - `generated_vivado_path_group_name = candidate_group_id`
- Hash only canonical selector fields. Do not hash rank, slack, generated Tcl, validation data, or benchmark metadata.

Schema requirements:

- Add the four new schema files.
- Keep them strict enough to require the intended top-level names, but not so narrow that later seams cannot add detail.
- Do not remove or modify the old `schemas/feature_snapshot.schema.json` in this prompt.

Benchmark requirements:

- Add a direct Windows-friendly script entry point: `python tools\feature_extraction\feature_extraction_benchmark.py ...`.
- No dry-run mode. This benchmark is for real Vivado/RapidWright smoke proof.
- Support at least:
  - `--dcp`
  - `--benchmarks-root`
  - `--filter`
  - `--max-dcps`
  - `--config`
  - `--output-dir`
  - `--work-dir`
  - `--compile-worker auto|always|never`
  - `--vivado-command-timeout-sec`
- Discover or accept DCPs.
- Compile the Java worker when requested using the same approach as `tools/benchmark/runner.py`.
- Create a case-local `official_output.dcp` via `CheckpointManager.initialize_official()`.
- Start Vivado and RapidWright.
- Open/reload the official checkpoint into both tools and verify identity consistency.
- Write all required artifact files.
- Exit nonzero on failed tool startup, checkpoint open, RapidWright reload, or identity mismatch.
- Keep JSON sorted and finite.

No production code, schema, or artifact name should use implementation-slice words such as `phase`, `stage`, or `slice`.

## Validation

Do not run full unit tests. Do not run the recipe portfolio benchmark.

Run:

```powershell
python -m compileall -q src\fpl26_agent tools\feature_extraction
```

Then run the feature extraction benchmark on one or both small DCPs when tools and DCPs are available:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --compile-worker auto
python tools\feature_extraction\feature_extraction_benchmark.py --filter amd_mini-isp_2025.1 --max-dcps 1 --compile-worker auto
```

If the default benchmark root is wrong, add `--benchmarks-root <path>`.

Passing behavior:

- Vivado starts.
- RapidWright starts.
- `official_output.dcp` is created from the input DCP.
- Vivado opens that checkpoint.
- RapidWright reloads that checkpoint.
- Checkpoint identity agrees.
- All required artifact files exist.
- `schema_contracts.json` contains real contract information.
- `final_feature_extraction.json` contains real run/session/checkpoint evidence.
- Not-yet-implemented artifacts explicitly say they are unavailable and contain no synthetic data.

## Failure Rules

Do not hide failures by adding fake data or broad skips. If the benchmark cannot run because Vivado, Java/RapidWright, or DCPs are unavailable, report that as an environment blocker. If implementation fails because a repo API differs from the prompt, inspect the narrow owning file and adapt cleanly.

Do not delete or weaken checks just to pass. Rewrite a check only when it asserts behavior that intentionally changed, the new behavior is documented, and equivalent or better coverage remains. Remove a check only when it is obsolete and the final summary explains why replacement coverage is sufficient or unnecessary.

## Completion Criteria

You are done only when:

- contracts and schemas are implemented,
- the real benchmark shell is implemented,
- changes are limited to the files needed for this prompt or extra edits are justified,
- compile check passes,
- the feature extraction benchmark has been run or a real environment blocker is documented,
- artifacts are inspected,
- relevant context from `context.md` has been respected,
- any external API/tool behavior used is verified,
- no synthetic feature outputs are present,
- no prompt-related regression remains unexplained,
- no stale TODOs are left in implemented paths,
- final summary explains changed files, API docs checked, benchmark result, intentionally deferred behavior, and any blocker.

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
