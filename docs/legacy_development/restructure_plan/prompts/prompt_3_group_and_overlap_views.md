Prompt 3

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Add separately callable per-group and overlap feature views while preserving the existing final feature matrix compatibility path.

This prompt corresponds to Phase 3 in:

```text
docs/restructure_plan/implementation_plan.md
```

Phase 3 is a projection-boundary cleanup only. It should move per-group and cross-group projection logic out of `features/llm_matrix.py` into explicit view modules, add compact overlap summary and pair-overlap views, and keep `llm_matrix.py` delegating through compatibility wrappers.

Do not change feature extraction stage behavior, RapidWright enrichment, cross-group evidence construction, derived evidence flag computation, artifact writing, runtime loop behavior, measurement behavior, path-group clustering, generated Tcl behavior, or action behavior.

## Required Reading

Read these files before changing code:

- `AGENTS.md`
  - Repository operating rules, runtime invariants, planner boundaries, benchmark expectations, docs policy, and real-tool benchmark requirements.
- `docs/restructure_plan/implementation_plan.md`
  - Use Phase 3 as this prompt's implementation boundary and acceptance criteria.
- `docs/restructure_plan/context.md`
  - Overall restructure context. For this prompt, focus on design principles, feature-view requestability, production feature summaries, target module shape for `features/views`, benchmark compatibility, Phase 3 acceptance criteria, and non-goals.
- `docs/restructure_plan/current_state_inventory.md`
  - Phase 0 baseline and caller inventory. If this file is missing, the prompt sequence is out of order; stop and report that Phase 0 has not been completed.
- Existing Phase 1 and Phase 2 code:
  - `src/fpl26_agent/features/core/`
  - `src/fpl26_agent/features/views/global_view.py`
  - `src/fpl26_agent/features/views/path_group_index_view.py`
  - If these are missing, the prompt sequence is out of order; stop and report which prior phase is missing.

Inspect these current implementation files only as needed:

- `src/fpl26_agent/features/llm_matrix.py`
  - Current candidate path-group snapshot projection, per-group projection helpers, route branch pruning, overlap projection, final matrix compatibility functions, and `LlmFeatureMatrixError`.
- `src/fpl26_agent/features/views/`
  - View package created by Phase 2. Reuse its common helpers and error conventions where practical.
- `src/fpl26_agent/features/cross_group.py`
  - Existing cross-group evidence construction and validation. Use its output shape as input evidence; do not change the construction algorithm.
- `src/fpl26_agent/features/evidence_flags.py`
  - Existing derived evidence flag computation and diagnostics. Use existing boolean flags if projecting them; do not change flag semantics or thresholds.
- `src/fpl26_agent/features/extraction.py`
  - Current `EvidenceFeatureSnapshot`, `final_feature_matrix_from_snapshot(...)`, and artifact assembly. Do not move extraction orchestration in this prompt.
- `src/fpl26_agent/features/contracts.py`
  - Existing schema and artifact constants. Do not rename artifact contracts in this prompt.
- `src/fpl26_agent/features/__init__.py`
  - Public compatibility exports for `llm_matrix` helpers.
- `tests/evidence_fixtures.py`
  - Current fixture shapes for `candidate_group()`, `candidate_path_group_snapshot()`, `global_context()`, and `EvidenceFeatureSnapshot`.
- `tests/unit/test_feature_snapshot_pipeline.py`
  - Existing final feature matrix, pruning, cross-group, schema, determinism, and wrapper compatibility tests.
- `tests/unit/test_feature_modules.py`
  - Current cross-group and derived evidence flag behavior tests.
- `tests/golden/test_feature_snapshot_schema.py`
  - Evidence schema coverage.
- `tests/golden/test_feature_snapshot_determinism.py`
  - Snapshot determinism coverage.

Do not inspect broad historical docs or legacy implementation notes unless a focused failure requires it. Do not edit `docs/legacy*`, `docs/api_refs`, `docs/sources`, `tools/phase6`, or `tools/phase7`.

## Context

The restructure plan is a boundary cleanup, not an algorithm rewrite. Preserve:

- current path-group creation semantics,
- current Vivado and RapidWright evidence semantics,
- current physopt recipe behavior,
- current `ActionRegistry` and promotion-gate authority,
- current checkpoint/lifecycle ownership model,
- current contest-clock Fmax calculation,
- current benchmark ability to exercise production behavior.

The current planner-facing feature matrix is projected from a full feature snapshot that also carries verbose diagnostic/debug fields. The desired model is:

- core computations return typed evidence objects,
- production feature views project only the fields needed by the caller,
- debug artifacts serialize additional internal detail only when requested.

The final system should support independently requesting:

- global design features,
- generated path-group index,
- most-critical group features,
- features for one specific path group,
- overlap statistics between two path groups,
- compact overlap summary across groups,
- runtime path-group scope for selected groups.

Phases 1 and 2 should already have introduced core types and the first view modules. This prompt adds:

- one path-group feature view,
- compact overlap summary view,
- pair-overlap view,
- `llm_matrix.py` delegation to the new group/overlap projection code.

The target module shape includes:

```text
src/fpl26_agent/features/views/
  global_view.py       # already created by Phase 2
  group_view.py        # this prompt
  overlap_view.py      # this prompt
  runtime_scope_view.py# later prompt
  planning_view.py     # later prompt unless a tiny wrapper is already present
```

The runtime/controller owns execution. Feature views are projection services used by future providers and boundaries; they do not own execution:

```text
RuntimeLoop
  -> MeasurementProvider / FeatureProvider
  -> PlannerBoundary / ActionGateway
  -> ActionRegistry
  -> Recipes
  -> Vivado / RapidWright sessions
```

External planner request path in the later architecture:

```text
PlannerBoundary
  -> FeatureProvider
  -> ActionGateway
       -> ActionRegistry
       -> RuntimeLoop execution path
```

Actual LLM JSON schemas, LLM client integration, prompt policy, `FeatureProvider`, planner boundary modules, cache behavior, diagnostics policy, runtime migration, and artifact writer movement are outside this prompt.

## Required Behavior

### New view modules

Add the Phase 3 view modules:

- `src/fpl26_agent/features/views/group_view.py`
- `src/fpl26_agent/features/views/overlap_view.py`

Reuse Phase 2 common helpers if they exist. A small extension to `features/views/common.py` is allowed if it avoids duplication and keeps validation/copy behavior consistent.

Do not create provider, cache, planner-boundary, runtime-scope, artifact writer, path-group stage wrapper, or diagnostics policy modules in this prompt.

### Per-group feature view

Add a per-group feature view builder in `features/views/group_view.py`.

Required public behavior:

```python
build_group_feature_view(
    snapshot_or_candidate_path_group_snapshot: Mapping[str, Any] | Any,
    group_id: str,
) -> dict[str, Any]
```

Local naming may differ if it is cleaner, but the view must be separately callable without importing `features/llm_matrix.py`.

Required input behavior:

- Accept a full `EvidenceFeatureSnapshot`-like object with `to_dict()`.
- Accept a full snapshot mapping containing `candidate_path_group_snapshot`.
- Accept a raw candidate path-group snapshot mapping.
- Select exactly the group with `candidate_group_id == group_id`.
- Raise a clear view/projection error when `group_id` is empty, invalid, or not present.
- Do not run Vivado, RapidWright, feature extraction, enrichment, cross-group construction, or derived flag computation.

The per-group view should reuse and preserve the compact projection currently produced by `llm_matrix.py` for one candidate group:

- top-level group fields:
  - `candidate_group_id`,
  - `criticality_rank` derived from `current_rank` with deterministic fallback to list order.
- `path_group` predicate summary fields:
  - `group_kind`,
  - `seed_rank`,
  - `seed_slack`,
  - `covered_seed_count`,
  - `group_width`,
  - `max_group_width`,
  - `match_anchor_kind`,
  - `emit_through_object_kind`,
  - `exact_seed_boundary_fallback`,
  - `no_through_fallback` when present and boolean,
  - `object_fallback_evidence` when present and boolean,
  - `branch_status_counts`,
  - `branch_resolution_status_counts`,
  - `admission_reason_counts`.
- `timing` fields currently projected:
  - `path_count`,
  - `failing_path_count`,
  - `worst_slack_ns`,
  - `median_slack_ns`,
  - `tns_ns`,
  - `requirement_ns`,
  - `datapath_delay_ns`,
  - `net_delay_ns`,
  - `logic_delay_ns`,
  - `net_delay_percent`,
  - `logic_delay_percent`,
  - `logic_levels`,
  - `setup_clock_skew_ns`,
  - `selector_timing_sample_partial` only when existing selector validation says `truncated_by_cap is True`,
  - `hold_slack_ns_for_selector` following current projection behavior.
- `route_branches` compact fields per emitted branch:
  - `branch_index`,
  - `appears_in_path_count`,
  - `fanout`,
  - `detour_ratio`,
  - `direct_distance_tiles`,
  - `routed_length_tiles`,
  - `route_pip_count`,
  - `net_pip_count`,
  - `route_tile_count`.
- `route_branches_partial` summary when the existing route-branch summary indicates partial or limited evidence.
- `geometry` compact fields currently projected:
  - `launch_data_pin_xy`,
  - `capture_data_pin_centroid_xy`,
  - `interior_logic_centroid_xy`,
  - `endpoint_midpoint_xy`,
  - `source_to_capture_centroid_distance_tiles`,
  - `capture_data_pin_spread_tiles`,
  - `capture_endpoint_pin_count`,
  - `cell_bbox_tiles`,
  - `clock_region_span`,
  - `clb_site_headroom_in_expanded_bbox`,
  - nested `clb_site_headroom_details` with `available_clb_like_sites`, `occupied_clb_like_sites`, `expanded_bbox_tiles`,
  - nested `logic_placement_balance` with `along_launch_to_capture_fraction`, `perpendicular_offset_tiles`, `sink_side_cell_fraction`, `source_side_cell_fraction`,
  - nested `hard_block_endpoint_mix` with `bram`, `dsp`, `uram`, `clb`.
- `fanout` compact summary:
  - `max_fanout`, defaulting to `0` when absent as current projection does.
- `congestion_and_pressure_overlap` compact projection:
  - Vivado overlap area count and compact area fields,
  - RapidWright pressure nonzero region count, top overlap regions, overlap distribution, and summarized tail.
- `blockers` compact fields:
  - `bel_fixed_cells`,
  - `dont_touch_cells`,
  - `loc_fixed_cells`,
  - `lock_pins_luts`,
  - `mark_debug_nets`,
  - `pblocks_overlapped` not-collected reason or `pblocks_overlapped_count`,
  - nested `logic_pin_context` with `lut_cells`, `lut_input_size_histogram`.

The separate group view may include an explicitly compact `derived_evidence_flags` object if the source group already has it and tests cover it. If included, project only the existing boolean flag values. Do not compute, infer, rename, or threshold derived flags in this prompt. Keep the final matrix compatibility output unchanged if current tests require `derived_evidence_flags` to remain pruned there.

Do not expose raw/debug fields in the per-group view:

- raw generated Tcl or `generated_group_path_tcl`,
- arbitrary Vivado path-group Tcl,
- `selector`,
- raw `current_rank`,
- `contains_current_absolute_worst_path` unless it already belongs to a compact index view,
- full `covered_seed_paths`,
- `timing_startpoint_pin`,
- `first_data_source_pin`,
- `timing_endpoint_pins`,
- `through_data_pins`,
- `ordered_pins`,
- `ordered_cells`,
- `ordered_nets`,
- `route_branch_observations`,
- raw `net`, `source_pin`, `sink_pin`,
- raw `derived_evidence_flags` diagnostics,
- `relationship_reasons`,
- raw shared object lists,
- raw Java reports,
- full worker payloads,
- any new logs, timers, or timelines.

### Overlap summary view

Add a compact overlap summary builder in `features/views/overlap_view.py`.

Required public behavior:

```python
build_overlap_summary_view(
    snapshot_or_candidate_path_group_snapshot: Mapping[str, Any] | Any,
) -> dict[str, Any]
```

Required behavior:

- Consume the existing `candidate_path_group_snapshot.cross_group_context` evidence.
- Do not call `build_cross_group_context(...)`, RapidWright, Vivado, or extraction.
- Preserve the current compact final-matrix relationship projection from `llm_matrix.py`:
  - project relationships from the current criticality-rank-1/reference group to the other emitted groups,
  - sort by criticality rank and group ID,
  - use counts rather than raw shared object lists.
- Include compact route overlap fields:
  - `shared_route_pip_count`,
  - `shared_route_tile_count`,
  - `reference_fraction_route_pips_shared`,
  - `other_fraction_route_pips_shared`.
- Include compact shared-evidence counts:
  - `shared_seed_path_count`,
  - `shared_seed_startpoint_count`,
  - `shared_seed_endpoint_count`,
  - `shared_emit_through_object_count`,
  - `shared_match_anchor_resource_count`,
  - `shared_vivado_congestion_area_count`,
  - `shared_rapidwright_pressure_region_count`,
  - `shared_net_count`.
- Include a local schema/version string for the separate overlap summary view. This is a view schema, not a production artifact contract.
- Handle zero-group or no-relationship snapshots as a valid empty summary.

The compatibility projection inside the final feature matrix should continue to return:

```python
{
    "relationships_from_criticality_rank_1": [...]
}
```

unless there is an intentional, documented output change with equivalent or better coverage. Prefer no output change.

### Pair-overlap view

Add a compact pair-overlap builder in `features/views/overlap_view.py`.

Required public behavior:

```python
build_pair_overlap_view(
    snapshot_or_candidate_path_group_snapshot: Mapping[str, Any] | Any,
    left_group_id: str,
    right_group_id: str,
) -> dict[str, Any]
```

Required behavior:

- Use only existing `cross_group_context.relationships` evidence.
- Do not compute new pair evidence. The current cross-group evidence only measures relationships between the current most critical/reference group and each other emitted candidate group.
- Return a clear compact payload when the requested pair is represented by existing evidence.
- If the requested pair is not represented by existing evidence, raise a clear view/projection error such as "pair overlap is not available in current evidence" rather than silently computing, inventing, or returning zeros.
- Include the same compact overlap/count fields used by the overlap summary view.
- Include enough direction metadata to avoid ambiguity, such as:
  - requested `left_group_id`,
  - requested `right_group_id`,
  - evidence `reference_group_id`,
  - evidence `other_candidate_group_id`,
  - relationship direction/status.
- Reject empty, duplicate, or unknown group IDs with clear errors.
- Do not expose raw shared object lists or relationship diagnostics.

### `llm_matrix.py` compatibility wrapper

Keep `src/fpl26_agent/features/llm_matrix.py` as the public compatibility module for old callers.

Required behavior:

- Preserve these public names:
  - `LLM_GLOBAL_CONTEXT_SCHEMA_VERSION`,
  - `LLM_CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION`,
  - `LlmFeatureMatrixError`,
  - `build_llm_feature_matrix(...)`,
  - `build_llm_global_context(...)`,
  - `build_llm_candidate_path_group_snapshot(...)`.
- Keep `build_llm_feature_matrix(...)` returning exactly:

  ```python
  {
      "global_context": build_llm_global_context(snapshot),
      "candidate_path_group_snapshot": build_llm_candidate_path_group_snapshot(snapshot),
  }
  ```

- Make the candidate group projection delegate to `features/views/group_view.py`.
- Make the cross-group/overlap projection delegate to `features/views/overlap_view.py`.
- Preserve the final matrix output byte-for-byte where practical.
- Keep old error compatibility for callers expecting `LlmFeatureMatrixError`.

Existing `final_feature_matrix_from_snapshot(...)` in `features/extraction.py` should continue to work through the compatibility functions. Do not move artifact assembly or extraction orchestration.

### Cross-group and derived-evidence semantics

Do not change:

- `build_cross_group_context(...)`,
- `CrossGroupContextConfig`,
- relationship construction,
- relationship validation,
- relationship reason ordering,
- shared-net capping,
- cross-group diagnostics,
- `add_derived_evidence_flags(...)`,
- `EvidenceFlagConfig`,
- derived flag names,
- derived flag thresholds,
- derived flag diagnostics.

This prompt can add view/projection functions that consume existing cross-group and derived-flag data. It must not change the data producers.

## Likely Files To Change

Expected changes should be limited to:

- `src/fpl26_agent/features/views/__init__.py`
- `src/fpl26_agent/features/views/group_view.py`
- `src/fpl26_agent/features/views/overlap_view.py`
- `src/fpl26_agent/features/views/common.py` if Phase 2 created one and it needs small helper additions
- `src/fpl26_agent/features/llm_matrix.py`
- `src/fpl26_agent/features/__init__.py` only if adding public exports is useful without creating import cycles
- `tests/unit/test_feature_views.py` or a new focused `tests/unit/test_feature_group_overlap_views.py`
- Focused additions to `tests/unit/test_feature_snapshot_pipeline.py` only if needed for compatibility coverage

Do not edit DCP loading, checkpoint lifecycle, `runtime/loop.py`, `runtime/measurement.py`, `actions/`, `recipes/`, `sessions/`, Java worker code, benchmark control flow, or production docs unless a focused Phase 3 test proves a tiny compatibility adjustment is required.

Any additional file change must be justified in the final response and must remain strictly tied to Phase 3.

## Testing Requirements

Add focused tests for the new group and overlap views.

Minimum test coverage:

- `build_group_feature_view(...)` can be imported and called without importing `fpl26_agent.features.llm_matrix`.
- `build_group_feature_view(...)` returns the same compact group projection currently embedded inside `build_llm_candidate_path_group_snapshot(...)`.
- `build_group_feature_view(...)` rejects missing/unknown group IDs.
- The per-group view does not expose raw Tcl, full covered seed paths, ordered pins/cells/nets, raw route branch names, selectors, raw relationship lists, raw diagnostics, or Java/RW raw reports.
- If `derived_evidence_flags` are included in the separate group view, only existing boolean flags are projected and final matrix compatibility remains unchanged.
- `build_overlap_summary_view(...)` can be imported and called without importing `llm_matrix.py`.
- `build_overlap_summary_view(...)` returns the same compact `relationships_from_criticality_rank_1` data currently embedded in the final matrix compatibility path.
- `build_overlap_summary_view(...)` handles empty/no-relationship snapshots.
- `build_pair_overlap_view(...)` returns the compact relationship for a represented pair.
- `build_pair_overlap_view(...)` rejects unavailable pairs, duplicate group IDs, and unknown group IDs.
- `llm_matrix.py` delegates group and overlap projection to the new view modules.
- `build_llm_feature_matrix(...)` and `final_feature_matrix_from_snapshot(...)` remain compatible with existing expected output.

Run focused view tests:

```powershell
python -m pytest tests\unit\test_feature_views.py -q
```

If the project uses a separate new test file, run it directly as well:

```powershell
python -m pytest tests\unit\test_feature_group_overlap_views.py -q
```

Run compatibility tests proving final matrix behavior did not drift:

```powershell
python -m pytest `
  tests\unit\test_feature_snapshot_pipeline.py `
  tests\golden\test_feature_snapshot_schema.py `
  tests\golden\test_feature_snapshot_determinism.py `
  -q
```

Run cross-group and derived evidence tests because this prompt touches their projection boundary:

```powershell
python -m pytest tests\unit\test_feature_modules.py -q
```

Run narrow runtime/measurement compatibility tests because final matrix artifacts remain part of measurement output:

```powershell
python -m pytest `
  tests\unit\test_measurement.py `
  tests\unit\test_runtime_loop_fake.py `
  -q
```

Run compile checks for the touched package:

```powershell
python -m compileall -q src\fpl26_agent\features
```

Do not run the full suite unless a focused failure indicates broader fallout.

## Lightweight Benchmark Requirement

Because this prompt must not change production feature extraction behavior, run a small general benchmark feature-only smoke after tests pass.

Dry-run first:

```powershell
$stamp = Get-Date -Format "yyyyMMddTHHmmss"
python tools\benchmark\run_recipe_portfolio_benchmark.py `
  --dry-run `
  --filter amd_mini-isp_2025.1 `
  --max-dcps 1 `
  --compile-worker never `
  --scenarios feature_extraction `
  --runtime loop `
  --planner null `
  --output-dir "tools\benchmark\outputs\restructure_phase3_dry_run_$stamp" `
  --work-dir "tools\benchmark\_work\restructure_phase3_dry_run_$stamp"
```

Then run the real feature-only benchmark:

```powershell
$stamp = Get-Date -Format "yyyyMMddTHHmmss"
python tools\benchmark\run_recipe_portfolio_benchmark.py `
  --filter amd_mini-isp_2025.1 `
  --max-dcps 1 `
  --compile-worker auto `
  --scenarios feature_extraction `
  --runtime loop `
  --planner null `
  --output-dir "tools\benchmark\outputs\restructure_phase3_feature_only_$stamp" `
  --work-dir "tools\benchmark\_work\restructure_phase3_feature_only_$stamp"
```

Use `vexriscv_re-place_2025.1` if `amd_mini-isp_2025.1` is unavailable.

Real Vivado/RapidWright benchmark runs must be requested outside the sandbox. If real tools or DCPs are unavailable, document the environment blocker. Do not claim real-tool proof from dry runs.

Inspect and summarize:

- benchmark exit status,
- aggregate `control_loop_benchmark.json`,
- Markdown summary,
- scenario `summary.json`,
- scenario timeline,
- event counts,
- final metrics,
- `stop_reason == measure_only`,
- zero candidates,
- no physopt attempt,
- normal feature measurement artifacts still present,
- `final_feature_matrix.json` still contains only `global_context` and `candidate_path_group_snapshot`,
- candidate group projection remains compact,
- cross-group context projection remains compact and deterministic,
- no raw Tcl/debug fields appear in default planner-facing feature artifacts.

Regression indicators:

- final feature matrix schema/version changes unexpectedly,
- final matrix keys or pruning behavior drift,
- group/overlap views require importing `llm_matrix.py`,
- pair-overlap view computes new evidence instead of using existing evidence,
- cross-group context values or derived evidence flag values change,
- feature-only benchmark no longer reaches `measure_only`,
- candidates are produced during `feature_extraction`,
- artifacts are renamed or missing,
- feature extraction stages run differently,
- runtime loop promotion/rejection behavior changes,
- raw Tcl/debug payloads appear in default planning-facing views.

## Failure Handling

Do not delete, skip, or weaken failing tests or benchmark validations merely to make Phase 3 pass.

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

Benchmark failures must be investigated. Do not ignore failures that affect imports, feature views, final matrix construction, schema/determinism, cross-group values, derived evidence flag values, measurement artifacts, runtime measure-only behavior, benchmark scenario parsing, or existing production control flow.

## Out Of Scope

Do not implement later phases:

- no artifact writer movement,
- no path-group stage wrappers,
- no path-group creation split,
- no anchor resolution split,
- no RapidWright enrichment split,
- no runtime-scope view,
- no `FeatureProvider`,
- no provider integration into `extract_feature_evidence(...)`,
- no `MeasurementProvider`,
- no cache storage,
- no planner boundary modules,
- no action gateway,
- no diagnostics policy,
- no runtime loop migration,
- no Java split,
- no compatibility-wrapper removal,
- no LLM JSON schemas,
- no LLM client integration.

Do not touch DCP loading, checkpoint ownership, promotion gate semantics, path-group clustering, generated Tcl semantics, Vivado Tcl behavior, RapidWright evidence semantics, action schemas, recipes, sessions, or benchmark control flow.

Code changes should stay as small as possible while keeping the new view modules clean and modular. Do not add logs, timers, raw dumps, or debug artifacts. Do not bypass established contracts in the repo. This prompt must stay limited to projections over existing path-group, cross-group, and derived-flag evidence.

Editing the feature extraction benchmark is allowed only to test this behavior or collect focused verification output, and only if it does not break other benchmark functionality. Do not add new production requirements to the legacy feature extraction benchmark.

## Internet And Documentation

Internet use is allowed whenever useful, but this prompt should be implementable from local code and docs. If you rely on external API behavior for JSON/schema handling, serialization, command-line behavior, or Python standard library behavior, verify it against authoritative documentation and mention the source in the final response.

Prefer local current docs first:

- `docs/planning.md`
- `docs/architecture.md`
- `docs/benchmarking.md`
- `docs/artifacts.md`
- `docs/testing.md`

Do not rely on memory for external APIs or tool behavior.

## Completion Criteria

You may finish only when:

- `features/views/group_view.py` and `features/views/overlap_view.py` exist and expose the Phase 3 view builders without circular imports,
- per-group, overlap summary, and pair-overlap views are separately callable without importing `llm_matrix.py`,
- view builders reuse existing evidence and do not trigger new extraction, Vivado, RapidWright, cross-group construction, or derived-flag computation,
- `llm_matrix.py` remains a compatibility wrapper and delegates group/overlap projection to the new view modules,
- `build_llm_feature_matrix(...)` and `final_feature_matrix_from_snapshot(...)` remain compatible,
- cross-group and derived-evidence tests pass with unchanged values,
- final matrix/schema/determinism tests pass or any intentional output difference is documented and covered,
- no feature extraction stage behavior has changed,
- changes are limited to necessary Phase 3 files or clearly justified,
- focused tests pass,
- dry-run benchmark passes,
- real feature-only benchmark passes on a small DCP, or real tool/DCP blockers are investigated and documented,
- benchmark outputs/logs/artifacts have been inspected for correctness,
- no known prompt-related regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
- final response summarizes what changed, how it was verified, what sources/docs were used, and what remains intentionally deferred to later phases.

## Implementation guidance
Important implementation guidance:
MOST IMPORTANT: First of all keep code SIMPLE and MODULAR. Avoid enormous log dumps or convoluted code when easier/shorter code suffices

This prompt was generated with the assistance of an LLM. Treat it as authoritative guidance for the current implementation task, but do not treat every statement as absolute truth without applying engineering judgment. Your own engineering judgment is leading over the literal wording of this prompt when there is a clear conflict, ambiguity, or evidence from the codebase that the prompt is incomplete or slightly incorrect.

However, this does not give permission to invent broad reimplementations, expand the scope beyond the current seam without justification, or ignore established repository rules. Do not deviate from the rules, constraints, or workflows defined in AGENTS.md. Use judgment to implement the intended seam correctly, not to redesign unrelated systems.

Before doing any implementation work, check whether previous agents documented any deviations here:

docs/restructure_plan/implementation_deviations.md

If this file exists, read it and account for any relevant prior deviations before continuing. If it does not exist, create it only if you need to document a deviation yourself.

If you deviate from this prompt in any way, even for a justified reason, briefly document the deviation in:

docs/restructure_plan/implementation_deviations.md

The deviation note should be short but specific. It should explain what was changed or not followed, why the deviation was necessary, and what evidence supports the decision. Do this before continuing with implementation work that depends on the deviation, so future agents can understand the altered path.

Implement everything explicitly requested in this prompt. Do not treat any requested item as optional or defer it unless the prompt itself explicitly says otherwise.

In addition, if you identify missing behavior that is necessary for the feature extraction reimplementation to be correct, complete, or compatible with future seams, use your engineering judgment to decide whether to implement it now. If that behavior is not already implemented and is not specifically assigned to a later implementation stage, implement it as part of the current work rather than leaving a gap for future agents.

Do not leave required or necessary behavior unimplemented based on assumptions. If something appears necessary for the current seam, or necessary to prevent the current seam from becoming incomplete or inconsistent with later seams, and there is no explicit evidence that it belongs to a specific later stage, implement it now.

For additional context, consult the implementation overview for each seam here:

docs/restructure_plan/implementation_plan.md

If more context is needed, review the surrounding prompts here:

docs/restructure_plan/prompts

Use the current prompt, the implementation plan, the implementation deviations file, and the neighboring prompts together to determine the correct scope. However, do not use ambiguity as a reason to skip required work. Resolve reasonable ambiguities using the existing architecture, tests, benchmarks, implementation intent, and your engineering judgment.

You may edit the benchmark tool in any way you reasonably determine is necessary to support the current implementation. This includes adding extra log data, generating additional artifacts, fixing benchmark bugs, improving diagnostic output, or making the benchmark compatible with the new implementation changes. Benchmark edits should support verification and debugging; they should not hide failures, weaken correctness checks, or make incomplete implementations appear valid.

You may not stop until you are confident that everything that should be implemented up to this point is fully implemented. Do not allow uncertain, partial, placeholder, or “maybe later” implementations to propagate forward unless there is explicit evidence that the work is intentionally assigned to a specific later seam.

benchmark tool logs, artifacts, and test results must provide strong evidence that the current implementation is correct, complete, and functioning as intended. The implementation must not be considered complete if benchmark outputs contain suspicious or clearly invalid behavior, including but not limited to:

- Values that always appear to be zero without a valid explanation.
- Metrics, fields, or extraction paths that are only partially implemented.
- Edge cases or unresolved cases being collected into buckets and then ignored.
- Placeholder logic that makes benchmarks appear to pass without proving correctness.
- Silent failures, swallowed exceptions, or default values masking missing functionality.
- Artifacts that do not clearly demonstrate that the implementation works end-to-end.

Before ending the task, verify the implementation against the relevant tests, benchmarks, logs, and artifacts. Inspect outputs critically rather than assuming success from passing commands alone. Passing tests are not sufficient if the produced feature extraction outputs are obviously incomplete, degenerate, or inconsistent with the intended behavior.

Only finish once you are fully confident that the implementation for this seam is complete, correct, consistent with AGENTS.md, and supported by concrete evidence from the codebase, tests, benchmarks, logs, and generated artifacts.