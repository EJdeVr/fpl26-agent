# Group Feature View Cleanup Context

This document defines the current implementation target for the planner-facing
group feature view exposed through:

```python
FeatureGateway.get_group_features(group_id)
FeatureGateway.get_most_critical_group_features()
```

It replaces the old infrastructure-shaped group feature payload with a compact,
authoritative LLM-facing payload. The new view must describe:

```text
what path group this is,
what worst path inside it must improve,
what group-level timing/geometry/routing evidence explains it,
and what hold risk applies to the exact requested group.
```

The view must not expose schema metadata, implementation diagnostics, stale
Vivado congestion wording, path-group construction internals, or fields whose
meaning is only useful to a developer reading the feature-extraction pipeline.

## Target Schema

The final payload shape is exactly:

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

All fields above are required for a successful response. If a field cannot be
computed for a real design, the implementation should fail the relevant
feature-view request or benchmark validation with a clear error. Do not make
the target view vague by silently omitting `setup_clock_skew_ns`,
`hold_slack_min_ns`, `worst_path_geometry`, or `worst_path_routing`.

`route_pip_count.total` and `route_tile_count.total` are totals over emitted
route-branch evidence. They may double-count resources shared by multiple
emitted branch observations. If an exact unique footprint is later needed, add a
separate explicitly named field; do not change the meaning of `total`.

## Current Old Shape

The current group feature view is built in
`src/fpl26_agent/features/views/group_view.py` and exposed through
`FeatureProvider.get_group_features(...)` and
`FeatureGateway.get_group_features(...)`.

The old shape is:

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

The old shape mirrors internal pipeline buckets. It asks the LLM to ignore
diagnostic counters, stale naming, path-group construction flags, per-branch raw
lists, and schema metadata. The new shape should instead pre-aggregate the
facts that matter for action selection.

## Fields To Remove From The Planner View

Remove these from `get_group_features(...)` and
`get_most_critical_group_features(...)`:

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

Route pressure remains available through the explicit route-pressure planner
request. Do not duplicate route-pressure previews inside the normal group view.
The old name `congestion_and_pressure_overlap` is also misleading because
Vivado congestion collection has been removed from the current feature path.

## Ownership Summary

### Vivado Owns Timing Truth And Hold Risk

Vivado remains the only source for signoff timing quantities:

- setup path slack,
- requirement,
- datapath/net/logic delay,
- logic levels,
- setup clock skew,
- hold slack.

The existing timing-truth export already queries the top-N failing setup paths:

```tcl
get_timing_paths -setup \
  -group $target_clock \
  -max_paths $seed_pool_size \
  -nworst $seed_pool_nworst \
  -unique_pins \
  -sort_by slack \
  -slack_lesser_than 0.0 \
  -no_report_unconstrained
```

`setup_clock_skew_ns` must be added to this existing timing-truth path export.
It should be batched with the setup path properties already read from each
timing path object. This should be cheap compared with the timing-path query
itself because the setup path objects are already available.

`hold_slack_min_ns` cannot be recovered from RapidWright and should not be
guessed from setup timing. It requires Vivado hold timing analysis over the
finalized generated group predicate:

```tcl
get_timing_paths -hold \
  -from <final_from_set> \
  -to <final_to_set> \
  -through <final_emit_through_if_clustered> \
  -max_paths 1 \
  -nworst 1 \
  -sort_by slack \
  -no_report_unconstrained
```

For exact seed-boundary fallback groups, omit `-through`.

Do not use `-group PG_AUTO_*` for this query. Generated groups are not active
Vivado path-group state during feature extraction. The query must use the
finalized predicate fields already stored on the candidate group.

### RapidWright Owns Physical Geometry And Routing Evidence

RapidWright owns physical evidence from the routed DCP:

- pin and cell coordinates,
- centroids,
- bounding boxes,
- placement balance,
- hard-block endpoint mix,
- routed PIPs and tiles,
- routed branch length,
- detour ratio,
- fanout.

The Java worker path is:

```text
CandidateGroupFeatureService
  -> CandidateGroupEnrichmentEngine
  -> CandidateGroupMapper.mapGroups(...)
  -> PlacementGeometryService.compute(...)
  -> RouteBranchFeatureService.compute(...)
  -> FanoutFeatureService.compute(...)
  -> CongestionOverlapService.compute(...)
  -> CandidateGroupJsonWriter
```

Group-level geometry and routing are already first-class in Java. Worst-path
geometry and worst-path routing are not. They must be added as authoritative
per-seed enrichment and must not be faked by copying group aggregate geometry or
deduplicated group branch summaries.

`CongestionOverlapService` currently has stale naming and a weak
worst-path-like route-PIP set derived from emitted route branches with the
lowest representative path rank. Do not use that as `worst_path_routing`; it is
not exact enough for the planner contract.

### Python Owns View Projection And Caching Glue

Python owns:

- selecting the worst covered seed path from `covered_seed_paths`,
- calculating group timing summaries from `covered_seed_paths`,
- projecting Java enrichment fields into the final LLM-facing shape,
- calling the bounded Vivado hold-risk helper when required,
- maintaining the hold-risk cache,
- validating that no requested group feature view is returned without all
  required fields.

## Hold Slack Cache Contract

`hold_slack_min_ns` is required in both:

```text
worst_path.hold_slack_min_ns
group_timing.hold_slack_min_ns
```

The LLM usually receives `PG_AUTO_0` plus overlap data. Other group feature
views are only requested if the LLM asks for them. Therefore:

1. The current most-critical group must have hold slack computed during feature
   extraction or measurement before `get_most_critical_group_features()` can
   return.
2. Other groups may compute hold slack lazily on the first
   `get_group_features(group_id)` call.
3. Once computed, the result must be cached and reused. Repeated requests for
   the same group on the same unchanged current-best checkpoint must not rerun
   Vivado hold timing.
4. If the controller rejects an action, the current-best checkpoint and feature
   snapshot remain logically the same. The cache must remain valid so the next
   planner interaction does not recompute hold slack for the same group.
5. If a candidate is promoted, the cache must be invalidated because the
   current-best checkpoint and timing truth have changed.

The cache key should include enough information to prevent stale reuse:

```text
current_best_checkpoint_identity
target_clock
candidate_group_id
finalized_group_predicate_digest
timing_truth_snapshot/query identity
```

The finalized predicate digest should include:

```text
from_set
to_set
emit_through object kind/name, or no through for fallback groups
group_width
generated_vivado_path_group_name
```

The cache value should include:

```json
{
  "hold_slack_min_ns": 0.08,
  "queried_at_iteration": 0,
  "query_mode": "finalized_generated_group_predicate",
  "candidate_group_id": "PG_AUTO_0",
  "predicate_digest": "..."
}
```

The planner-facing group view should expose only the scalar
`hold_slack_min_ns`, not the cache metadata. Cache metadata belongs in
diagnostic artifacts or provider internals.

## Field Implementation Map

### `candidate_group_id`

Status: already fully calculated.

Source:

- Python candidate group,
- Java `GroupInput.candidateGroupId`.

Implementation:

- Project directly in `group_view.py`.
- No new Vivado or Java logic.

### `worst_path.seed_path_id`

Status: already fully calculated.

Source:

- Prefer the group-selected `seed_path_id` if present.
- Otherwise use the covered seed path with the lowest `path_rank`.

Implementation:

- Select from `covered_seed_paths` in `group_view.py`.
- Do not infer from `criticality_rank`.

### `worst_path` setup timing fields

Fields:

```text
slack_ns
requirement_ns
datapath_delay_ns
net_delay_ns
logic_delay_ns
net_delay_percent
logic_delay_percent
logic_levels
```

Status: already fully calculated.

Source:

- Existing Vivado timing-truth seed pool,
- copied into each group's `covered_seed_paths`.

Implementation:

- Select the worst covered seed path and copy these fields.
- Do not use group aggregate timing for worst-path fields.

### `worst_path.setup_clock_skew_ns`

Status: new Vivado timing-truth field.

Source:

- Existing top-N setup timing path object during
  `fpl26_export_timing_truth_snapshot`.

Implementation:

- Add the field to `tcl/feature_extraction.tcl` timing path emission.
- Extend `TimingTruthSeedPathRecord` and `VivadoPathGroupSeedRecord` in
  `src/fpl26_agent/features/vivado_timing.py`.
- Parse and validate it as required.
- Copy it through seed-pool export and `covered_seed_paths`.
- Use the worst covered seed path value for `worst_path.setup_clock_skew_ns`.

Runtime expectation:

- Minimal overhead because the setup timing path objects are already queried.

### `worst_path.hold_slack_min_ns`

Status: new Vivado hold-risk field.

Source:

- Bounded Vivado hold query over the finalized generated group predicate.

Implementation:

- Add a Python/Tcl helper that accepts structured finalized group predicates.
- Query `get_timing_paths -hold` with `-from`, `-to`, and optional `-through`.
- Return the minimum hold slack for that predicate.
- Use the same scalar for `worst_path.hold_slack_min_ns` and
  `group_timing.hold_slack_min_ns` unless a later implementation adds a more
  specific per-worst-path hold query.

Important:

- Do not create active `group_path` state.
- Do not query `-group PG_AUTO_*`.
- Do not accept arbitrary planner Tcl.
- Do not silently omit the field.
- Cache the value by finalized predicate.

### `worst_path_geometry`

Fields:

```text
launch_data_pin_xy
capture_data_pin_centroid_xy
interior_logic_centroid_xy
endpoint_midpoint_xy
source_to_capture_centroid_distance_tiles
capture_data_pin_spread_tiles
logic_placement_balance
```

Status: new Java RapidWright per-seed enrichment.

Existing Java support:

- `PlacementGeometryService.compute(...)` already computes the same concepts
  for the whole group.
- It uses group-level `firstDataSourcePin`, timing endpoint pins, capture data
  pins, resolved cells, and resolved pins.

Required Java change:

- Add a `SeedPathInput` model parsed from `coveredSeedPathsJson` with:

```text
path_id
path_rank
ordered_pins
timing_startpoint_pin
timing_endpoint_pin
```

- Add a method such as:

```java
GeometryResult computeForSeedPath(
    Design design,
    DcpAnalysisCache cache,
    GroupMapping group,
    SeedPathInput seedPath,
    EnrichmentOptions options
)
```

- Reuse existing `PlacementGeometryService` helpers:

```text
computeLogicBalance(...)
maxManhattanDistance(...)
manhattanDistance(...)
endpoint classification helpers
```

- Derive worst-path cells from `seedPath.orderedPins`.
- Resolve cells through `DcpAnalysisCache`.
- Exclude launch/capture endpoint cells from interior logic using the same
  semantics as the group-level method.

Important:

- Do not copy `group_geometry` into `worst_path_geometry`.
- Do not use `CongestionOverlapService` as a shortcut.

### `worst_path_routing`

Fields:

```text
route_pip_count
route_tile_count
routed_length_tiles
detour_ratio
max_branch_fanout
```

Status: new Java RapidWright per-seed route summary.

Existing Java support:

- `RouteBranchFeatureService.compute(...)` computes group-level emitted branch
  evidence.
- Each route branch observation includes:

```text
netName
sourcePinName
sinkPinName
pathRank
netIndex
```

- Group branches are merged by `(net, source, sink)`, with:

```text
appearsInPathCount
representativePathRank
representativeNetIndex
```

- `BranchGeometryService.compute(...)` already resolves one routed branch and
  computes:

```text
route PIP keys
route tile keys
routed length
direct distance
detour ratio
net PIP count
source/sink pin resolution modes
```

Required Java change:

- Add a method near `RouteBranchFeatureService`, for example:

```java
WorstPathRouteResult computeWorstPathRoute(
    Design design,
    DcpAnalysisCache cache,
    GroupMapping group,
    SeedPathInput seedPath,
    EnrichmentOptions options
)
```

- Filter `group.input.routeBranchObservations` to:

```text
observation.pathRank == seedPath.pathRank
```

- Refactor the private route-branch evidence helper so both group branch
  computation and worst-path route computation can reuse it.

Semantics:

- `route_pip_count`: unique PIPs across resolved worst-path branch walks.
- `route_tile_count`: unique tiles across resolved worst-path branch walks.
- `routed_length_tiles`: sum of per-branch routed lengths for the worst path.
- `detour_ratio`: maximum per-branch detour ratio for the worst path.
- `max_branch_fanout`: maximum fanout among worst-path branches.

### `group`

Fields:

```text
covered_seed_count
from_count
to_count
group_width
```

Status: already fully calculated.

Source:

- final generated candidate group,
- `from_set`,
- `to_set`,
- `group_width`.

Implementation:

- Compute `from_count = len(from_set)`.
- Compute `to_count = len(to_set)`.
- Project `group_width`.
- Do not expose `max_group_width`, fallback flags, group kind, or anchor kind.

### `group_timing`

Fields:

```text
path_count
failing_path_count
worst_slack_ns
median_slack_ns
tns_ns
net_delay_percent
logic_delay_percent
logic_levels
setup_clock_skew_ns
hold_slack_min_ns
```

Status:

- Existing Python computes most group timing fields.
- Existing aggregate semantics are too muddy for delay percentages and logic
  levels because some fields are currently max values.
- `setup_clock_skew_ns` needs the timing-truth extension.
- `hold_slack_min_ns` needs the hold-risk helper and cache.

Implementation:

- Compute from `covered_seed_paths` in `group_view.py` or a small helper owned
  by the feature-view layer.
- `path_count`: count of covered seed paths available in the group payload.
- `failing_path_count`: count of covered paths with negative slack.
- `worst_slack_ns`: minimum slack.
- `median_slack_ns`: median slack.
- `tns_ns`: sum of negative slack values only.
- `net_delay_percent`: median of covered path `net_delay_percent`.
- `logic_delay_percent`: median of covered path `logic_delay_percent`.
- `logic_levels`: median of covered path `logic_levels`, rounded/serialized
  consistently as a JSON number.
- `setup_clock_skew_ns`: median of covered path setup skew values.
- `hold_slack_min_ns`: cached Vivado hold result for the finalized group
  predicate.

### `group_geometry`

Fields:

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

Status: already computed by Java.

Source:

- `PlacementGeometryService.compute(...)`,
- emitted by `CandidateGroupJsonWriter`.

Implementation:

- Project these fields from the existing Java enrichment payload.
- Rename/normalize bbox keys to exactly:

```text
min_x
min_y
max_x
max_y
```

- Do not expose `clock_region_span`.
- Do not expose CLB headroom fields in the default group view.

### `group_routing`

Fields:

```text
branch_count
route_pip_count.total/median/max
route_tile_count.total/median/max
fanout.median/max
detour_ratio.median/max
routed_length_tiles.median/max
```

Status: computable today from Java output.

Source:

- `route_branches[]` emitted by `RouteBranchFeatureService`.

Implementation:

- `branch_count`: count of emitted route branches.
- `route_pip_count.total`: sum of `route_branches[].route_pip_count`.
- `route_pip_count.median`: median of `route_branches[].route_pip_count`.
- `route_pip_count.max`: max of `route_branches[].route_pip_count`.
- `route_tile_count.total`: sum of `route_branches[].route_tile_count`.
- `route_tile_count.median`: median of `route_branches[].route_tile_count`.
- `route_tile_count.max`: max of `route_branches[].route_tile_count`.
- `fanout.median/max`: median and max of `route_branches[].fanout`.
- `detour_ratio.median/max`: median and max of
  `route_branches[].detour_ratio`.
- `routed_length_tiles.median/max`: median and max of
  `route_branches[].routed_length_tiles`.

Do not expose the raw `route_branches[]` list in the planner view.

## Implementation Chunks

Each chunk should finish with focused tests and, when Vivado/RapidWright are
involved, a benchmark or artifact proof. Real Vivado/RapidWright benchmark runs
must be requested outside restrictive sandboxes.

No chunk is allowed to leave the code in a partial state that prevents the
standard feature-only benchmark scenario from running through
`tools/benchmark/run_recipe_portfolio_benchmark.py`. If a chunk needs temporary
internal staging, keep that staging behind private helpers or tests and finish
the chunk by restoring a coherent production feature-extraction path. Every
chunk below requires a real feature-only benchmark after the code changes. If
Vivado, RapidWright, Java, or benchmark DCPs are unavailable, record the exact
environment blocker; do not treat a dry run as real benchmark proof.

### Chunk 1: Add Setup Skew To Timing Truth

Goal: make setup skew a required timing-truth field for every exported setup
seed path.

Implement:

- Extend `tcl/feature_extraction.tcl` timing path emission with
  `setup_clock_skew_ns`.
- Extend `TimingTruthSeedPathRecord`.
- Extend `VivadoPathGroupSeedRecord`.
- Extend parser validation in `vivado_timing.py`.
- Copy the value through `to_seed_pool_export()`.
- Update schemas and fixtures that model timing seed paths.
- Update global context so it no longer reports setup skew as unavailable when
  the field exists.

Prove:

- Existing timing-truth tests pass.
- Timing-truth artifacts contain `setup_clock_skew_ns` for every seed path.
- The export still uses the same top-N setup query.
- Runtime impact is negligible on a small design.
- A real feature-only benchmark completes through the benchmark tool on a small
  design, and the resulting timing-truth artifact contains setup skew for all
  exported seed paths.

### Chunk 2: Add Group Hold-Risk Helper And Cache

Goal: make `hold_slack_min_ns` required without recomputing it for the same
unchanged group after rejected candidates.

Implement:

- Add a structured Vivado helper for hold slack over a finalized generated
  group predicate.
- The helper must accept only structured `from_set`, `to_set`, and optional
  finalized `emit_through`.
- It must not accept arbitrary Tcl.
- It must not create active `group_path` state.
- It must not query `-group PG_AUTO_*`.
- Add a provider-level or measurement-level hold cache keyed by checkpoint
  identity, target clock, candidate group id, timing-truth identity, and
  finalized predicate digest.
- Compute hold for the current most-critical group before
  `get_most_critical_group_features()` returns.
- Lazily compute and cache hold for any other group the first time
  `get_group_features(group_id)` is called.
- Invalidate the cache when a candidate is promoted and the current-best
  checkpoint changes.
- Preserve the cache when a candidate is rejected and the current-best
  checkpoint remains logically unchanged.

Prove:

- `get_most_critical_group_features()` always returns
  `hold_slack_min_ns`.
- `get_group_features(non_critical_group)` computes hold only once for that
  group and reuses the cached value on repeat calls.
- A rejected candidate does not cause recomputation for the same group.
- A promoted candidate invalidates the cache.
- Missing or malformed hold query results fail clearly.
- A real feature-only benchmark completes through the benchmark tool on a small
  design, and repeated group-feature requests for the same unchanged group reuse
  cached hold slack instead of rerunning Vivado hold timing.

### Chunk 3: Add Worst-Path RapidWright Enrichment

Goal: make `worst_path_geometry` and `worst_path_routing` authoritative rather
than copied from group aggregates.

Implement:

- Add `SeedPathInput` in Java and parse it from `coveredSeedPathsJson`.
- Add or expose the group's selected seed path id in Java input, or select the
  covered seed with the lowest `path_rank`.
- Add `PlacementGeometryService.computeForSeedPath(...)`.
- Add `RouteBranchFeatureService.computeWorstPathRoute(...)`.
- Refactor route branch evidence calculation so worst-path routing reuses
  `BranchGeometryService.compute(...)`.
- Emit `worst_path_geometry` and `worst_path_routing` from
  `CandidateGroupJsonWriter`.
- Validate/copy these fields through Python RapidWright mapping and extraction.
- Do not use `CongestionOverlapService` as a source for worst-path routing.

Prove:

- Worst-path geometry differs from group geometry when the worst seed path is
  not representative of the full group.
- Worst-path routing is computed from branch observations filtered to the
  worst seed path rank.
- No extra Vivado queries are introduced for worst-path physical fields.
- Java worker tests or targeted integration fixtures cover the new Java output.
- A real feature-only benchmark completes through the benchmark tool on a small
  design, and its RapidWright enrichment contains authoritative
  `worst_path_geometry` and `worst_path_routing` for emitted generated groups.

### Chunk 4: Rewrite The Group Feature Projection

Goal: replace the old infrastructure-shaped group view with the exact target
schema.

Implement:

- Rewrite `build_group_feature_view(...)` in `group_view.py` to emit the exact
  top-level target shape.
- Make `build_most_critical_path_group_view(...)` and provider/gateway callers
  return the same shape for the current most-critical group.
- Compute `worst_path` from the selected covered seed path.
- Compute `group_timing` directly from `covered_seed_paths`.
- Project `group_geometry` from Java enrichment.
- Summarize `group_routing` from Java `route_branches[]`.
- Remove route pressure from group features.
- Remove schema metadata and old diagnostic fields from the planner view.
- Ensure every required target field is present before returning.

Prove:

- Unit tests assert the exact target field set and ordering-sensitive examples.
- Old fields do not appear in `get_group_features(...)`.
- `get_most_critical_group_features()` returns the same shape or `None` when
  no groups exist.
- Planning view tests and dispatcher tests pass.
- A real feature-only benchmark completes through the benchmark tool on a small
  design, and planner-facing group feature responses match the exact target
  schema.

### Chunk 5: Runtime And Benchmark Proof

Goal: prove the new group feature contract works in the real planner boundary
without hidden recomputation or legacy fields.

Implement:

- Update schemas, fixtures, and final feature matrix projections as needed.
- Update planner-boundary tests for the exact new payload.
- Add cache-behavior tests around rejection/promotion if the cache is owned by
  runtime or measurement state.
- Update benchmark summary inspection if it assumes old group-view fields.

Prove:

- Focused unit/golden tests pass.
- Java worker compiles.
- Small feature-only benchmark succeeds.
- Large-design feature-only benchmark still succeeds after the group-view
  changes.
- Benchmark artifacts contain the new group view shape.
- Repeated group-feature requests do not recompute cached hold slack.
- Rejection preserves cache entries for unchanged current-best groups.
- Promotion invalidates cache entries.

## Tests To Update

Start with these tests and direct callers:

```text
tests/unit/test_feature_views.py
tests/unit/test_feature_provider.py
tests/unit/test_feature_snapshot_pipeline.py
tests/unit/test_planner_boundary_feature_gateway.py
tests/unit/test_planner_boundary_dispatcher.py
tests/unit/test_runtime_loop_provider_migration.py
tests/evidence_fixtures.py
tests/golden/test_feature_snapshot_schema.py
```

Add or update tests for:

- timing truth requires `setup_clock_skew_ns`,
- hold slack query uses finalized predicates and not `-group PG_AUTO_*`,
- hold slack cache hit/miss/invalidation behavior,
- worst-path geometry/routing are not copied from group aggregates,
- group routing summaries compute totals, medians, and maxima correctly,
- removed old fields are absent from planner-facing group views,
- final payload exactly matches the target schema.

## Acceptance Criteria

This work is complete when:

- `get_group_features(group_id)` returns exactly the target schema for a
  generated group.
- `get_most_critical_group_features()` returns the same schema for the current
  most-critical group, or `None` when no group exists.
- The view contains no schema metadata, old path-group construction flags,
  route-pressure preview, raw route branch lists, or stale congestion wording.
- `setup_clock_skew_ns` is populated from the existing top-N Vivado setup
  timing-truth export.
- `hold_slack_min_ns` is populated for every returned group feature view.
- Hold slack is cached and is not recomputed for the same unchanged group after
  a rejected candidate.
- Hold slack cache entries are invalidated after promotion.
- `worst_path_geometry` and `worst_path_routing` are produced by real
  per-seed RapidWright enrichment, not copied from group aggregates.
- Group routing summaries are computed from Java route branch evidence.
- Group timing summaries are computed from covered seed paths with clear
  semantics.
- Targeted tests pass.
- Java worker compiles.
- Real benchmark artifacts prove the new view works on at least one small
  design and the large contest-like design used for feature-extraction
  hardening.

## Caveats

- `hold_slack_min_ns` is a Vivado timing result. RapidWright must not estimate
  it.
- `setup_clock_skew_ns` is also Vivado timing truth. RapidWright must not
  reconstruct it from placement/routing data.
- Generated groups are planner-visible specs, not active Vivado path groups.
  Active `group_path` creation remains physopt action-time mutation.
- Per-worst-path physical fields require Java work. Copying group aggregate
  geometry/routing into worst-path fields is worse than not having the fields
  because it gives the LLM false precision.
- Route-pressure context belongs in the explicit route-pressure request, not in
  the default group feature view.
