Prompt 5

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Prove the new feature-extraction group feature contract works through the real planner boundary, final feature artifacts, cache lifecycle, and benchmark harness.

This is Chunk 5 of the feature-extraction group-features work. Earlier chunks should already have implemented:

- `setup_clock_skew_ns` in the existing top-N Vivado setup timing-truth export,
- required cached `hold_slack_min_ns` for generated groups,
- authoritative RapidWright `worst_path_geometry` and `worst_path_routing`,
- the rewritten compact group feature projection.

This prompt is the integration and proof closure. It may fix schema, fixture, artifact, matrix, planner-boundary, benchmark-summary, and cache-lifecycle gaps found while proving the contract. It must not become another broad rewrite chunk.

## Target Planner-Facing Payload

`FeatureGateway.get_group_features(group_id)` must return exactly this shape for an emitted generated group:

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

`FeatureGateway.get_most_critical_group_features()` must return the same shape for the current most-critical group, or `None` when there are no emitted generated groups.

All fields above are required for a successful group-feature response. If a real design cannot provide one of these fields, fail the feature-view request or benchmark validation with a clear error. Do not silently omit `setup_clock_skew_ns`, `hold_slack_min_ns`, `worst_path_geometry`, or `worst_path_routing`.

`route_pip_count.total` and `route_tile_count.total` mean totals over emitted route-branch evidence. They may double-count resources shared by multiple emitted branch observations. Do not reinterpret these fields as unique resource counts.

## Context To Preserve

The old group feature view was infrastructure-shaped and must not reappear in planner-facing responses or the final LLM matrix. Remove or update tests, schemas, fixtures, summaries, and matrix projections that still expect these old fields:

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

Route-pressure context belongs only behind the explicit route-pressure request. Do not put `congestion_and_pressure_overlap`, `rapidwright_pressure`, or a route-pressure preview in the default group feature view.

The final feature matrix is the LLM payload. If it includes candidate path group features, it must expose the same compact group shape and no old diagnostic or infrastructure fields. Internal evidence artifacts may still retain raw data needed for validation and debugging, but planner-facing views and final matrix projections must be clean.

The `feature_extraction` benchmark scenario must use the production loop and planner-boundary feature requests:

```text
get_global_features
list_path_groups
get_most_critical_group
get_overlap_summary
```

If the benchmark currently records only request success and group ids, add a compact proof artifact or trace validation that proves the returned `get_most_critical_group` payload has the exact new top-level shape and no old fields. Avoid huge raw log dumps.

## Hold Slack Cache Contract

`hold_slack_min_ns` is required in both:

```text
worst_path.hold_slack_min_ns
group_timing.hold_slack_min_ns
```

The expected behavior is:

1. The current most-critical group has hold slack computed before `get_most_critical_group_features()` returns.
2. Other generated groups may compute hold slack lazily on first `get_group_features(group_id)`.
3. Once computed, repeated requests for the same group on the same unchanged current-best checkpoint must not rerun Vivado hold timing.
4. Rejected candidates preserve the current-best checkpoint and feature snapshot, so the cache remains valid.
5. Promoted candidates invalidate the cache because the current-best checkpoint and timing truth changed.

The cache key should include:

```text
current_best_checkpoint_identity
target_clock
candidate_group_id
finalized_group_predicate_digest
timing_truth_snapshot/query identity
```

The finalized predicate digest should cover:

```text
from_set
to_set
emit_through object kind/name, or no through for fallback groups
group_width
generated_vivado_path_group_name
```

The planner-facing group view must expose only the scalar `hold_slack_min_ns`, not cache metadata.

## Scope

This prompt is responsible for:

- updating schemas and fixtures that still encode old group-view assumptions,
- updating final feature matrix projections so planner-facing group entries use the exact target shape,
- updating planner-boundary, dispatcher, provider, and final-matrix tests for the new payload,
- adding or completing cache-behavior tests around rejection and promotion if cache ownership crosses runtime or measurement state,
- updating benchmark summary, trace, or artifact inspection when it assumes old group-view fields or fails to prove the new group payload,
- running focused tests and real feature-only benchmarks,
- inspecting outputs and artifacts rather than trusting command success alone.

This prompt is intentionally out of scope for:

- designing new fields for the group feature view,
- reworking path-group creation, overlap indexing, emit-through resolution, DCP loading, checkpoint lifecycle, planner policy, or physopt actions,
- adding new Vivado timing queries beyond fixing direct regressions in the already implemented setup-skew or hold-risk contract,
- adding new RapidWright feature families beyond fixing direct regressions in the already implemented worst-path enrichment contract,
- weakening schemas, tests, or benchmark validations to make old output pass,
- reintroducing legacy Vivado fallbacks, blockers, congestion reports, utilization reports, old critical-path exports, raw route branch lists, or stale congestion wording.

If you discover that an earlier chunk is missing or incomplete, fix only the smallest integration defect needed for this proof, or record a precise blocker if the missing work is too large for this prompt. Do not silently accept partial output.

## Files To Inspect

Start with:

- `docs/feature_extraction/implementation_plan.md`
  - Read Chunk 5, "Runtime And Benchmark Proof."
- `docs/feature_extraction/context.md`
  - Read the target schema, old-field removal list, hold slack cache contract, implementation chunks, tests to update, acceptance criteria, and caveats.
- `src/fpl26_agent/features/views/group_view.py`
  - Confirm the group feature projection emits the exact target shape and fails clearly on missing required fields.
- `src/fpl26_agent/features/llm_matrix.py`
  - Confirm final matrix candidate group entries use the compact group shape and do not rewrap old schema metadata.
- `src/fpl26_agent/features/core/provider.py`
  - Check group-feature and most-critical group-feature caching, view-stage keys, and hold-cache integration.
- `src/fpl26_agent/planner_boundary/feature_gateway.py`
  - Confirm gateway responses expose the provider payload without Tcl fields and handle `None` for no most-critical group.
- `tools/benchmark/benchmark_manifest.example.yaml`
  - Confirm the `feature_extraction` scenario uses the production loop and planner-boundary requests listed above.
- `tools/benchmark/boundary_controller.py`, `tools/benchmark/artifacts.py`, `tools/benchmark/summary.py`, `tools/benchmark/tool_tracing.py`
  - Inspect only as needed to preserve benchmark control flow and add compact proof of the group payload shape.
- `schemas/*.schema.json`
  - Update only schemas that validate current production artifacts or fixtures affected by the new required fields.
- `tests/evidence_fixtures.py`
  - Update fixtures so group feature, final matrix, schema, and provider tests exercise the target shape.

Likely tests to update or add:

```text
tests/unit/test_feature_views.py
tests/unit/test_feature_provider.py
tests/unit/test_feature_snapshot_pipeline.py
tests/unit/test_planner_boundary_feature_gateway.py
tests/unit/test_planner_boundary_dispatcher.py
tests/unit/test_runtime_loop_provider_migration.py
tests/unit/test_runtime_loop_cache_reuse.py
tests/golden/test_feature_snapshot_schema.py
tests/unit/test_benchmark_summary.py
tests/unit/test_benchmark_tool_tracing.py
```

Do not inspect broad historical docs unless a current failure points there. Do not edit `docs/legacy*` for this task.

## Implementation Guidance

Keep code changes small and modular. Prefer tightening the existing owning module over adding parallel compatibility paths.

For schemas and fixtures:

- Keep current production artifact validation strong.
- Add required fields where the internal evidence artifact now owns them.
- Do not add schema clutter for removed planner-facing fields.
- If an old fixture still contains old raw evidence because it models internal artifacts, that can remain only if planner-facing projections prune it.

For the final feature matrix:

- Ensure matrix group entries match the compact target group shape if they represent group features.
- Ensure the matrix has no old group-view wrapper like `schema_version`, `iteration`, `criticality_rank`, nested `path_group`, raw `route_branches`, `route_branches_partial`, `fanout.max_fanout`, or `congestion_and_pressure_overlap`.
- Preserve the existing compact overlap summary shape:

```json
{
  "reference_group_id": "PG_AUTO_0",
  "relationships": [
    {
      "candidate_group_id": "PG_AUTO_2",
      "shared_pip_count": 532,
      "reference_pip_fraction": 0.7,
      "candidate_pip_fraction": 0.727,
      "shared_tile_count": 274
    }
  ]
}
```

For benchmark proof:

- Keep the `feature_extraction` scenario production-like.
- Do not make benchmark code become production control flow.
- Add compact validation/proof data only where it helps inspect the new contract.
- A good proof artifact records the request kind, group id, top-level keys, required-field presence, old-field absence, and cache hit/miss evidence for repeated group requests. It should not dump giant raw feature snapshots into markdown.

For cache behavior:

- Verify repeated `get_group_features(group_id)` for an unchanged group does not rerun the hold query.
- Verify rejected candidates preserve the cache for unchanged current-best groups.
- Verify promotion invalidates the cache.
- If cache metadata appears in diagnostics, keep it out of the planner-facing group feature payload.

## External References

Internet usage is allowed. Use online documentation, upstream source references, API docs, vendor documentation, examples, or issue trackers whenever useful.

If you depend on exact Vivado Tcl behavior, RapidWright worker behavior, JSON Schema behavior, Java/Gradle compile behavior, or benchmark command behavior, verify the exact API or command behavior from local API references, official documentation, upstream source, or authoritative external sources before implementation. Do not rely on memory for external tool behavior.

## Testing And Benchmark Requirements

Run focused tests for changed code. Useful starting commands:

```powershell
python -m compileall -q src\fpl26_agent tools\benchmark
python -m pytest tests\unit\test_feature_views.py tests\unit\test_feature_provider.py tests\unit\test_feature_snapshot_pipeline.py tests\unit\test_planner_boundary_feature_gateway.py tests\unit\test_planner_boundary_dispatcher.py tests\unit\test_runtime_loop_provider_migration.py tests\unit\test_runtime_loop_cache_reuse.py tests\golden\test_feature_snapshot_schema.py -q
```

If you change benchmark summary, tracing, or artifact retention, also run the relevant benchmark unit tests, for example:

```powershell
python -m pytest tests\unit\test_benchmark_summary.py tests\unit\test_benchmark_tool_tracing.py tests\unit\test_benchmark_artifacts.py tests\unit\test_benchmark_manifest.py -q
```

Run a real small feature-only benchmark outside the sandbox:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --filter vexriscv_re-place_2025.1 --scenarios feature_extraction --max-dcps 1 --max-iterations 0 --compile-worker auto
```

If `vexriscv_re-place_2025.1` is unavailable, use:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --filter amd_mini-isp_2025.1 --scenarios feature_extraction --max-dcps 1 --max-iterations 0 --compile-worker auto
```

Then run the large-design feature-only benchmark outside the sandbox:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --filter boom_soc_2025.1 --scenarios feature_extraction --max-dcps 1 --max-iterations 0 --compile-worker auto
```

If `boom_soc_2025.1` is unavailable, use the largest available design and record the design id, why it was chosen, and the exact command. If Vivado, RapidWright, Java, or benchmark DCPs are unavailable, record the exact environment blocker. Do not claim real-tool proof from dry runs or skipped tests.

Inspect at least:

- `feature_extraction/logs/timeline.md`,
- `feature_extraction/logs/timeline.json`,
- planner-boundary trace or proof artifact,
- candidate path-group snapshot,
- `final_feature_matrix.json`,
- final feature extraction artifact,
- benchmark summary and scenario summary.

The benchmark proof must show:

- `get_most_critical_group` returns the exact compact target shape or `None` only when no groups exist,
- `hold_slack_min_ns` is present in both `worst_path` and `group_timing` for every returned group feature view,
- old group-view fields are absent from planner-facing responses and final matrix group entries,
- route pressure is absent from group features,
- benchmark artifacts contain enough compact evidence to inspect the new shape,
- repeated group-feature requests do not recompute cached hold slack,
- rejection preserves cache entries for unchanged current-best groups,
- promotion invalidates cache entries,
- Java worker compilation succeeds through `--compile-worker auto` or an equivalent focused compile path.

## Handling Failures

Do not delete failing tests, checks, schemas, or benchmark validations merely to make the run pass.

Rewrite a check only when:

- it asserts intentionally removed old group-view behavior,
- the new intended behavior is documented in this prompt or `context.md`,
- the rewritten check gives equivalent or better coverage.

Remove a check only when:

- it is obsolete,
- it no longer represents a valid requirement,
- replacement coverage exists where appropriate,
- the final summary explains why removal was correct.

Benchmark failures must be investigated. Do not hand-wave failures that affect the required payload shape, cache behavior, final matrix, schema validation, Java compile, or real-tool feature extraction.

## Completion Criteria

You may finish only after:

- schemas, fixtures, final matrix projections, planner-boundary tests, and benchmark proof points are updated as needed,
- changes are limited to files required for this prompt,
- `get_group_features(group_id)` and `get_most_critical_group_features()` expose exactly the target group shape at the planner boundary,
- planner-facing responses and final matrix entries contain no removed group-view fields,
- `hold_slack_min_ns` is populated for every returned group feature view,
- repeated group-feature requests reuse cached hold slack for unchanged groups,
- rejected candidates preserve the relevant cache entries,
- promoted candidates invalidate the relevant cache entries,
- focused unit/golden tests pass,
- Java worker compilation is proven,
- a real small feature-only benchmark passes,
- a real large-design feature-only benchmark passes or an exact external environment blocker is recorded,
- benchmark outputs/logs/artifacts have been inspected for correctness,
- no known prompt-related regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
- the final response summarizes what changed, how it was verified, what sources/docs were used, the benchmark runs inspected, and any intentionally deferred work.
