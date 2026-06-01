Prompt 4

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Rewrite the planner-facing group feature projection so:

```python
FeatureGateway.get_group_features(group_id)
FeatureGateway.get_most_critical_group_features()
```

return the exact compact target schema for generated path groups.

This is Chunk 4 of the feature-extraction group-features work. By this point earlier chunks should already have established:

- `setup_clock_skew_ns` in the Vivado timing-truth seed paths,
- required `hold_slack_min_ns` and hold-risk cache behavior,
- authoritative RapidWright `worst_path_geometry` and `worst_path_routing` copied into candidate group payloads.

This prompt is the projection rewrite only. It must not add Vivado timing queries, change Java RapidWright enrichment, change path-group creation, or change DCP/checkpoint lifecycle.

## Target Payload

`get_group_features(group_id)` must return exactly this top-level shape for the requested emitted group:

```json
{
  "candidate_group_id": "PG_AUTO_0",

  "worst_path": {
    "seed_path_id": "seed_path_0001",
    "slack_ns": -0.123,
    "requirement_ns": 2.5,
    "datapath_delay_ns": 2.61,
    "net_delay_ns": 1.72,
    "logic_delay_ns": 0.89,
    "net_delay_percent": 65.9,
    "logic_delay_percent": 34.1,
    "logic_levels": 7,
    "setup_clock_skew_ns": -0.04,
    "hold_slack_min_ns": 0.08
  },

  "worst_path_geometry": {
    "launch_data_pin_xy": [120, 48],
    "capture_data_pin_centroid_xy": [171, 64],
    "interior_logic_centroid_xy": [145, 55],
    "endpoint_midpoint_xy": [150, 56],
    "source_to_capture_centroid_distance_tiles": 54.2,
    "capture_data_pin_spread_tiles": 11.7,
    "logic_placement_balance": {
      "along_launch_to_capture_fraction": 0.63,
      "perpendicular_offset_tiles": 5.1,
      "source_side_cell_fraction": 0.28,
      "sink_side_cell_fraction": 0.72
    }
  },

  "worst_path_routing": {
    "route_pip_count": 420,
    "route_tile_count": 160,
    "routed_length_tiles": 95,
    "detour_ratio": 1.8,
    "max_branch_fanout": 48
  },

  "group": {
    "covered_seed_count": 215,
    "from_count": 4,
    "to_count": 5,
    "group_width": 20
  },

  "group_timing": {
    "path_count": 230,
    "failing_path_count": 215,
    "worst_slack_ns": -0.123,
    "median_slack_ns": -0.06,
    "tns_ns": -12.4,
    "net_delay_percent": 61.0,
    "logic_delay_percent": 39.0,
    "logic_levels": 6,
    "setup_clock_skew_ns": -0.03,
    "hold_slack_min_ns": 0.08
  },

  "group_geometry": {
    "launch_data_pin_xy": [118, 49],
    "capture_data_pin_centroid_xy": [170, 63],
    "interior_logic_centroid_xy": [144, 55],
    "endpoint_midpoint_xy": [149, 56],
    "source_to_capture_centroid_distance_tiles": 53.8,
    "capture_data_pin_spread_tiles": 14.2,
    "capture_endpoint_pin_count": 17,
    "cell_bbox_tiles": {
      "min_x": 112,
      "min_y": 44,
      "max_x": 176,
      "max_y": 69
    },
    "logic_placement_balance": {
      "along_launch_to_capture_fraction": 0.61,
      "perpendicular_offset_tiles": 4.8,
      "source_side_cell_fraction": 0.31,
      "sink_side_cell_fraction": 0.69
    },
    "hard_block_endpoint_mix": {
      "bram": 0.0,
      "dsp": 0.0,
      "uram": 0.0,
      "clb": 1.0
    }
  },

  "group_routing": {
    "branch_count": 6,
    "route_pip_count": {
      "total": 420,
      "median": 64,
      "max": 180
    },
    "route_tile_count": {
      "total": 160,
      "median": 24,
      "max": 72
    },
    "fanout": {
      "median": 12,
      "max": 48
    },
    "detour_ratio": {
      "median": 1.15,
      "max": 1.8
    },
    "routed_length_tiles": {
      "median": 38,
      "max": 95
    }
  }
}
```

All fields above are required for a successful group-feature response. If a field cannot be computed for a real generated group, fail the feature-view request or benchmark validation with a clear error. Do not silently omit fields, return `null`, or substitute default zeros that mask missing upstream behavior.

`get_most_critical_group_features()` must return the same shape for the current most-critical generated group, or `None` when the feature snapshot has no emitted groups/no failing seed paths.

## Context To Preserve

The old group feature view is built in `src/fpl26_agent/features/views/group_view.py` and exposed through `FeatureProvider.get_group_features(...)` and `FeatureGateway.get_group_features(...)`.

The old shape is infrastructure-shaped:

```json
{
  "schema_version": "group_feature_view_v1",
  "iteration": 0,
  "group": {
    "candidate_group_id": "...",
    "criticality_rank": 1,
    "path_group": {
      "group_kind": "...",
      "seed_rank": 1,
      "seed_slack": -0.123,
      "covered_seed_count": 215,
      "group_width": 20,
      "max_group_width": 512,
      "match_anchor_kind": "pip",
      "emit_through_object_kind": "pin",
      "exact_seed_boundary_fallback": false,
      "no_through_fallback": false,
      "object_fallback_evidence": false,
      "branch_status_counts": {},
      "branch_resolution_status_counts": {},
      "admission_reason_counts": {}
    },
    "timing": {},
    "route_branches": [],
    "route_branches_partial": {},
    "geometry": {},
    "fanout": {},
    "congestion_and_pressure_overlap": {}
  }
}
```

The old shape mirrors internal pipeline buckets. It asks the LLM to ignore diagnostic counters, stale naming, path-group construction flags, per-branch raw lists, and schema metadata. The new shape should pre-aggregate the facts that matter for action selection:

```text
what path group this is,
what worst path inside it must improve,
what group-level timing/geometry/routing evidence explains it,
and what hold risk applies to the exact requested group.
```

Remove these fields from `get_group_features(...)` and `get_most_critical_group_features(...)` responses:

```text
schema_version
iteration
criticality_rank
path_group.group_kind
path_group.seed_rank
path_group.seed_slack
path_group.max_group_width
path_group.match_anchor_kind
path_group.emit_through_object_kind
path_group.exact_seed_boundary_fallback
path_group.no_through_fallback
path_group.object_fallback_evidence
path_group.branch_status_counts
path_group.branch_resolution_status_counts
path_group.admission_reason_counts
route_branches[]
route_branches_partial
geometry.clock_region_span
geometry.clb_site_headroom_in_expanded_bbox
geometry.clb_site_headroom_details
fanout.max_fanout as a separate top-level bucket
congestion_and_pressure_overlap
```

Route pressure remains available through the explicit route-pressure planner request. Do not duplicate route-pressure previews inside the normal group view. The old name `congestion_and_pressure_overlap` is misleading because Vivado congestion collection has been removed from the current feature path.

Provider/cache constants such as `GROUP_FEATURE_VIEW_SCHEMA_VERSION` may still exist as internal cache invalidation fingerprints. They must not appear in the returned group-feature payload.

## Scope

This prompt is responsible for:

- rewriting `build_group_feature_view(...)` in `src/fpl26_agent/features/views/group_view.py`,
- keeping or replacing `project_group_feature_entry(...)` with helpers that produce only the target shape,
- making `get_most_critical_group_features()` return the same target payload as `get_group_features(current_id)`,
- computing `worst_path` from the selected covered seed path,
- computing `group_timing` directly from `covered_seed_paths`,
- projecting `worst_path_geometry` and `worst_path_routing` from the upstream RapidWright enrichment fields,
- projecting `group_geometry` from the existing Java group geometry block,
- summarizing `group_routing` from Java `route_branches[]`,
- removing route pressure, schema metadata, old diagnostic fields, fallback flags, and raw route branch lists from the planner-facing view,
- updating prompt-specific tests/fixtures and planner-boundary expectations,
- proving the output with a small real feature-only benchmark.

This prompt is intentionally out of scope for:

- changing Vivado timing-truth export,
- adding or changing `setup_clock_skew_ns`,
- adding or changing the Vivado hold-risk helper or cache semantics,
- changing Java RapidWright enrichment,
- adding `worst_path_geometry` or `worst_path_routing` generation,
- changing overlap views,
- changing route-pressure feature requests,
- changing runtime actions, physopt recipes, DCP loading, checkpoint lifecycle, path-group clustering/finalization, emit-through exact resolution, planner policy, or promotion behavior,
- changing final feature matrix/golden schemas beyond what is directly necessary for this view response. Broader matrix/schema proof belongs to Chunk 5.

If a required upstream field is missing because an earlier chunk was not completed, fail clearly and fix only a narrow copy-through/projection issue if it belongs to this prompt. Do not fake missing upstream behavior.

## Files To Inspect

Start with these files only, then inspect direct callers/tests as failures require:

- `docs/feature_extraction/implementation_plan.md`
  - Read Chunk 4, "Rewrite The Group Feature Projection."
- `docs/feature_extraction/context.md`
  - Read the target schema, current old shape, fields to remove, `candidate_group_id`, `worst_path`, `group`, `group_timing`, `group_geometry`, `group_routing`, Chunk 4, acceptance criteria, and caveats.
- `src/fpl26_agent/features/views/group_view.py`
  - Primary implementation target. Replace old projection helpers with target-schema helpers.
- `src/fpl26_agent/features/views/common.py`
  - Use existing projection/validation helpers where they fit; add small local helpers only when clearer.
- `src/fpl26_agent/features/core/provider.py`
  - Confirm `get_group_features(...)` and `get_most_critical_group_features()` return the rewritten view and cache it with the right internal stage/schema key.
- `src/fpl26_agent/features/views/path_group_index_view.py`
  - Reference for current most-critical group id selection; avoid changing the index view unless a direct test requires it.
- `src/fpl26_agent/planner_boundary/feature_gateway.py`
  - Confirm gateway still routes `GetMostCriticalGroupFeatures` and `GetPathGroupFeatures` without adding shape-specific logic.
- `tests/evidence_fixtures.py`
  - Update candidate group fixtures so every required target field can be produced.
- `tests/unit/test_feature_views.py`
  - Main target-schema and removed-field coverage.
- `tests/unit/test_feature_provider.py`
  - Provider equality/cache expectations.
- `tests/unit/test_planner_boundary_feature_gateway.py`
  - Gateway fixture payload expectations and Tcl-field leakage checks.
- `tests/unit/test_planner_boundary_dispatcher.py`
  - Update only if dispatch tests assert old group-feature shape.
- `tests/unit/test_feature_snapshot_pipeline.py`
  - Update only if current projection tests assert old group view fields.
- `tools/benchmark/benchmark_manifest.example.yaml`
  - Confirm `feature_extraction` still requests planner-boundary group features through `get_most_critical_group`.

Do not inspect broad historical docs or unrelated test suites unless a targeted failure points there.

## Required Projection Behavior

### `candidate_group_id`

Project directly from the candidate group:

```text
candidate_group_id
```

Do not include `criticality_rank` in this view. Ranking remains available through `list_path_groups`.

### `worst_path`

Select the worst covered seed path from `covered_seed_paths`:

1. Prefer the group-selected `seed_path_id` if it matches a covered seed path.
2. Otherwise select the covered seed path with the lowest positive `path_rank`.
3. If neither can be selected, fail clearly.

Copy these fields from that single selected path:

```text
seed_path_id
slack_ns
requirement_ns
datapath_delay_ns
net_delay_ns
logic_delay_ns
net_delay_percent
logic_delay_percent
logic_levels
setup_clock_skew_ns
```

Do not use group aggregate timing for worst-path fields.

Set:

```text
worst_path.hold_slack_min_ns
```

from the required group hold-risk scalar already ensured by earlier work. Use the same scalar as `group_timing.hold_slack_min_ns` unless a later implementation adds a more specific per-worst-path hold query. Do not run Vivado from `group_view.py`.

### `worst_path_geometry`

Project exactly these fields from the upstream `worst_path_geometry` block:

```text
launch_data_pin_xy
capture_data_pin_centroid_xy
interior_logic_centroid_xy
endpoint_midpoint_xy
source_to_capture_centroid_distance_tiles
capture_data_pin_spread_tiles
logic_placement_balance.along_launch_to_capture_fraction
logic_placement_balance.perpendicular_offset_tiles
logic_placement_balance.source_side_cell_fraction
logic_placement_balance.sink_side_cell_fraction
```

Do not copy `group_geometry` into this block. Do not include `source`, `seed_path_id`, `path_rank`, diagnostics, or unavailable-reason metadata in the planner-facing view.

### `worst_path_routing`

Project exactly these fields from the upstream `worst_path_routing` block:

```text
route_pip_count
route_tile_count
routed_length_tiles
detour_ratio
max_branch_fanout
```

Do not summarize group route branches as worst-path routing. Do not use `congestion_and_pressure_overlap` or `worst_path_route_pip_set_source`.

### `group`

Project:

```text
covered_seed_count
from_count
to_count
group_width
```

Compute:

```python
from_count = len(from_set)
to_count = len(to_set)
```

Use `covered_seed_count` from the group payload if present and consistent, otherwise compute it from `covered_seed_paths` / `covered_seed_path_ids`. Fail on inconsistent non-empty values.

Do not expose `max_group_width`, `group_kind`, fallback flags, anchor kind, or emit-through object kind.

### `group_timing`

Compute directly from `covered_seed_paths`.

Required semantics:

- `path_count`: count of covered seed paths available in the group payload.
- `failing_path_count`: count of covered paths with negative `slack_ns`.
- `worst_slack_ns`: minimum `slack_ns`.
- `median_slack_ns`: median `slack_ns`.
- `tns_ns`: sum of negative slack values only.
- `net_delay_percent`: median of covered path `net_delay_percent`.
- `logic_delay_percent`: median of covered path `logic_delay_percent`.
- `logic_levels`: median of covered path `logic_levels`, serialized consistently as a JSON number.
- `setup_clock_skew_ns`: median of covered path `setup_clock_skew_ns`.
- `hold_slack_min_ns`: cached Vivado hold result for the finalized group predicate, already present on the group/timing payload because of earlier work.

Do not reuse old ambiguous aggregate fields where `net_delay_percent`, `logic_delay_percent`, or `logic_levels` may mean max. Compute the scalar values directly from covered seed paths in the view layer or a small helper owned by the feature-view layer.

### `group_geometry`

Project these fields from the group-level Java geometry block:

```text
launch_data_pin_xy
capture_data_pin_centroid_xy
interior_logic_centroid_xy
endpoint_midpoint_xy
source_to_capture_centroid_distance_tiles
capture_data_pin_spread_tiles
capture_endpoint_pin_count
cell_bbox_tiles
logic_placement_balance
hard_block_endpoint_mix
```

Normalize `cell_bbox_tiles` keys to exactly:

```text
min_x
min_y
max_x
max_y
```

The current Java/writer may emit `xmin`, `ymin`, `xmax`, `ymax`. Accept those as input if needed, but the view output must use `min_x`, `min_y`, `max_x`, `max_y`.

Do not expose:

```text
clock_region_span
clb_site_headroom_in_expanded_bbox
clb_site_headroom_details
source
diagnostics
unavailable_reason fields
```

### `group_routing`

Summarize from Java `route_branches[]`.

Required fields:

```json
{
  "branch_count": 6,
  "route_pip_count": {"total": 420, "median": 64, "max": 180},
  "route_tile_count": {"total": 160, "median": 24, "max": 72},
  "fanout": {"median": 12, "max": 48},
  "detour_ratio": {"median": 1.15, "max": 1.8},
  "routed_length_tiles": {"median": 38, "max": 95}
}
```

Use these exact calculations:

- `branch_count`: `len(route_branches)`.
- `route_pip_count.total`: sum of `route_branches[].route_pip_count`.
- `route_pip_count.median`: median of `route_branches[].route_pip_count`.
- `route_pip_count.max`: max of `route_branches[].route_pip_count`.
- `route_tile_count.total`: sum of `route_branches[].route_tile_count`.
- `route_tile_count.median`: median of `route_branches[].route_tile_count`.
- `route_tile_count.max`: max of `route_branches[].route_tile_count`.
- `fanout.median`: median of `route_branches[].fanout`.
- `fanout.max`: max of `route_branches[].fanout`.
- `detour_ratio.median`: median of `route_branches[].detour_ratio`.
- `detour_ratio.max`: max of `route_branches[].detour_ratio`.
- `routed_length_tiles.median`: median of `route_branches[].routed_length_tiles`.
- `routed_length_tiles.max`: max of `route_branches[].routed_length_tiles`.

`route_pip_count.total` and `route_tile_count.total` are totals over emitted route-branch evidence. They may double-count resources shared by multiple emitted branch observations. Do not rename them or change their meaning in this prompt.

If `route_branches[]` is empty for an emitted group, decide deliberately. The target view still requires all fields, so either return zeros with a clear test proving this is the intended representation for groups with no resolved branches, or fail if empty branches represent an upstream enrichment error. Do not accidentally hide a broken enrichment path.

## Provider And Gateway Behavior

`FeatureProvider.get_group_features(group_id)` should keep returning the rewritten `build_group_feature_view(...)` result.

`FeatureProvider.get_most_critical_group_features()` should continue to identify the current most-critical group and then return the same shape as `get_group_features(current_group_id)`, or `None` when no group exists.

Do not add shape-specific logic to `FeatureGateway`. Gateway should keep routing:

```python
GetMostCriticalGroupFeatures -> provider.get_most_critical_group_features()
GetPathGroupFeatures(group_id) -> provider.get_group_features(group_id)
```

It is fine for provider cache keys to use internal schema-version constants. The returned payload must not include `schema_version`.

## Tests

Run focused tests first:

```powershell
python -m compileall -q src\fpl26_agent tools\benchmark
python -m pytest tests\unit\test_feature_views.py tests\unit\test_feature_provider.py tests\unit\test_planner_boundary_feature_gateway.py -q
```

Add or update tests that prove:

- `build_group_feature_view(...)` returns exactly the target top-level keys in the intended order.
- `build_group_feature_view(...)` rejects empty or unknown group ids.
- `get_most_critical_group_features()` returns the same target shape as `get_group_features("PG_AUTO_0")`.
- `get_most_critical_group_features()` returns `None` for a no-failing-seed/no-group snapshot.
- `worst_path` is selected by group `seed_path_id` when present.
- `worst_path` falls back to the lowest `path_rank` when the group-selected id is absent.
- `worst_path` fields come from the selected covered seed path, not group aggregate timing.
- `group_timing` medians/totals are computed from `covered_seed_paths` with the semantics above.
- `group_geometry.cell_bbox_tiles` outputs `min_x`, `min_y`, `max_x`, `max_y`.
- `group_routing` computes totals, medians, and maxima from `route_branches[]`.
- The planner-facing view does not include any removed old fields.
- Route pressure is not present in group feature responses.
- Gateway responses for most-critical and explicit group feature requests contain the new shape and still block Tcl command fields from non-runtime responses.

Likely additional tests after edits:

```powershell
python -m pytest tests\unit\test_planner_boundary_dispatcher.py tests\unit\test_feature_snapshot_pipeline.py -q
```

Do not delete failing tests merely to make the suite pass. Rewrite a test only when it asserts intentionally changed behavior and replacement coverage proves the new required view contract.

## Benchmark Verification

Run a real feature-only benchmark on a small design after implementation. Use one of:

- `vexriscv_re-place_2025.1`
- `amd_mini-isp_2025.1`

Preferred command:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --filter vexriscv_re-place_2025.1 --scenarios feature_extraction --max-dcps 1 --max-iterations 0 --compile-worker auto
```

Request this command outside the sandbox because it starts Vivado and Java/RapidWright.

The `feature_extraction` scenario should exercise the production planner-boundary path and include at least:

```text
get_global_features
list_path_groups
get_most_critical_group
get_overlap_summary
```

If benchmark output does not expose enough of the most-critical group response to prove this prompt, add a narrow trace/artifact/summary field or benchmark request. Editing `tools/benchmark` is allowed for verification as long as it does not weaken checks or break other benchmark functionality.

Inspect:

- `feature_extraction/logs/timeline.md`,
- `feature_extraction/logs/timeline.json`,
- planner-boundary request trace or benchmark summary,
- candidate path-group snapshot,
- final feature extraction artifact,
- final feature matrix or response artifact if present.

The benchmark proves success when:

- feature-only scenario completes,
- planner-facing most-critical group response matches the exact target schema,
- no old group-view fields appear in the planner-facing group response,
- route pressure does not appear in group feature responses,
- `worst_path_geometry` and `worst_path_routing` are populated from upstream RapidWright enrichment,
- `setup_clock_skew_ns` and `hold_slack_min_ns` are present in the returned group features,
- group routing summaries are finite JSON and not degenerate unless the artifact evidence justifies the values,
- no new Vivado calls are introduced by the view rewrite,
- Java worker compilation still succeeds through `--compile-worker auto`.

A regression includes:

- returning `schema_version` or `iteration` in group feature payloads,
- keeping `path_group`, `route_branches`, `route_branches_partial`, `fanout`, or `congestion_and_pressure_overlap` in the planner-facing group view,
- copying group geometry into `worst_path_geometry`,
- computing worst-path timing from group aggregate timing,
- omitting required fields,
- silently defaulting missing required evidence to zero,
- moving route pressure into group features,
- changing DCP loading, checkpoint lifecycle, path-group creation, Java enrichment, or hold-query behavior.

Benchmark failures must be investigated. Do not hand-wave failures that affect this prompt's required behavior.

## External Verification

Internet usage is allowed. Use online documentation, upstream source references, API docs, tool manuals, issue trackers, examples, or other authoritative external sources whenever useful.

This prompt should not need new external tool APIs. If you depend on exact benchmark behavior, JSON serialization behavior, or schema-validation behavior, verify it from local code, local docs, official docs, or authoritative sources before implementation.

## Completion Criteria

You may finish only after:

- `build_group_feature_view(...)` returns exactly the target payload shape,
- `get_group_features(group_id)` returns that same target shape,
- `get_most_critical_group_features()` returns that shape for the current most-critical group or `None` for no emitted groups,
- every required target field is present before returning,
- old group-view metadata, diagnostics, route-pressure previews, path-group construction internals, raw branch lists, fallback flags, and stale congestion wording are absent,
- `worst_path` is selected from `covered_seed_paths` and not from group aggregate timing,
- `group_timing` is computed directly from `covered_seed_paths`,
- `group_geometry` is projected from Java geometry evidence with normalized bbox keys,
- `group_routing` is summarized from Java `route_branches[]`,
- no new Vivado queries, Java enrichment changes, DCP lifecycle changes, or path-group creation changes are introduced,
- changes are limited to files needed for this prompt,
- focused tests pass,
- the lightweight real feature-only benchmark has run outside the sandbox, or an exact environment blocker is reported,
- benchmark outputs/logs/artifacts have been inspected for this prompt's invariants,
- no prompt-related regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
- the final response summarizes what changed, how it was verified, what docs/sources were used, and what remains intentionally deferred.

## General Implementation Guidance

Keep code changes as small as possible while preserving clean, modular structure. Avoid broad refactors, enormous log dumps, compatibility clutter, unused fallback fields, or convoluted control paths.

Do not bypass established repository contracts. This prompt should stay limited to group feature projection and direct caller/test updates. It must not touch DCP loading or unrelated path-group creation behavior.

Editing `tools/benchmark` is allowed if needed to expose enough artifact/log information to verify the new group feature response shape, as long as it does not break other benchmark functionality or hide failures.

Never finish when tests or benchmark artifacts do not prove this prompt's behavior is working correctly.

## Implementation guidance
Important implementation guidance:
MOST IMPORTANT: First of all keep code SIMPLE and MODULAR. Avoid enormous log dumps or convoluted code when easier/shorter code suffices

This prompt was generated with the assistance of an LLM. Treat it as authoritative guidance for the current implementation task, but do not treat every statement as absolute truth without applying engineering judgment. Your own engineering judgment is leading over the literal wording of this prompt when there is a clear conflict, ambiguity, or evidence from the codebase that the prompt is incomplete or slightly incorrect.

However, this does not give permission to invent broad reimplementations, expand the scope beyond the current seam without justification, or ignore established repository rules. Do not deviate from the rules, constraints, or workflows defined in AGENTS.md. Use judgment to implement the intended seam correctly, not to redesign unrelated systems.

Before doing any implementation work, check whether previous agents documented any deviations here:

docs/feature_extraction/implementation_deviations.md

If this file exists, read it and account for any relevant prior deviations before continuing. If it does not exist, create it only if you need to document a deviation yourself.

If you deviate from this prompt in any way, even for a justified reason, briefly document the deviation in:

docs/feature_extraction//implementation_deviations.md

The deviation note should be short but specific. It should explain what was changed or not followed, why the deviation was necessary, and what evidence supports the decision. Do this before continuing with implementation work that depends on the deviation, so future agents can understand the altered path.

Implement everything explicitly requested in this prompt. Do not treat any requested item as optional or defer it unless the prompt itself explicitly says otherwise.

In addition, if you identify missing behavior that is necessary for the feature extraction reimplementation to be correct, complete, or compatible with future seams, use your engineering judgment to decide whether to implement it now. If that behavior is not already implemented and is not specifically assigned to a later implementation stage, implement it as part of the current work rather than leaving a gap for future agents.

Do not leave required or necessary behavior unimplemented based on assumptions. If something appears necessary for the current seam, or necessary to prevent the current seam from becoming incomplete or inconsistent with later seams, and there is no explicit evidence that it belongs to a specific later stage, implement it now.

For additional context, consult the implementation overview for each seam here:

docs/feature_extraction/implementation_plan.md

If more context is needed, review the surrounding prompts here:

docs/feature_extraction/prompts

Use the current prompt, the implementation plan, the implementation deviations file, and the neighboring prompts together to determine the correct scope. However, do not use ambiguity as a reason to skip required work. Resolve reasonable ambiguities using the existing architecture, tests, benchmarks, implementation intent, and your engineering judgment.

You may edit the feature extraction benchmark in any way you reasonably determine is necessary to support the current implementation. This includes adding extra log data, generating additional artifacts, fixing benchmark bugs, improving diagnostic output, or making the benchmark compatible with the new implementation changes. Benchmark edits should support verification and debugging; they should not hide failures, weaken correctness checks, or make incomplete implementations appear valid.

You may not stop until you are confident that everything that should be implemented up to this point is fully implemented. Do not allow uncertain, partial, placeholder, or "maybe later" implementations to propagate forward unless there is explicit evidence that the work is intentionally assigned to a specific later seam.

Feature extraction benchmark logs, artifacts, and test results must provide strong evidence that the current implementation is correct, complete, and functioning as intended. The implementation must not be considered complete if benchmark outputs contain suspicious or clearly invalid behavior, including but not limited to:

- Values that always appear to be zero without a valid explanation.
- Metrics, fields, or extraction paths that are only partially implemented.
- Edge cases or unresolved cases being collected into buckets and then ignored.
- Placeholder logic that makes benchmarks appear to pass without proving correctness.
- Silent failures, swallowed exceptions, or default values masking missing functionality.
- Artifacts that do not clearly demonstrate that the implementation works end-to-end.

Do not treat "we collected the unresolved cases" as completion. Any unresolved cases must either be properly handled, explicitly justified as out of scope with evidence from the implementation plan, neighboring prompts, or documented deviations, or converted into actionable failures/tests so they cannot be silently ignored.
Example: If you have buckets containing things like; sink_pin_unresolved, source_pin_unresolved and net_unresolved then non zero counts should be a RED flag, especially when these counts are high. Treat this as a potential issue, find the root cause and argue if any improvements can be made.

Before ending the task, verify the implementation against the relevant tests, benchmarks, logs, and artifacts. Inspect outputs critically rather than assuming success from passing commands alone. Passing tests are not sufficient if the produced feature extraction outputs are obviously incomplete, degenerate, or inconsistent with the intended behavior.

Only finish once you are fully confident that the implementation for this seam is complete, correct, consistent with AGENTS.md, and supported by concrete evidence from the codebase, tests, benchmarks, logs, and generated artifacts.
