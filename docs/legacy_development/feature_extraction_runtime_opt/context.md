# Feature Extraction Runtime Optimization Context

This document defines the current runtime optimization target for feature
extraction and path-group creation. It is intentionally concrete: what Vivado
is still allowed to do, what RapidWright should own, what old feature evidence
should be deleted, and how the implementation should prove that path-group
creation still works before the planner or LLM sees candidate groups.

This document supersedes the older runtime-optimization notes under
`docs/legacy_development/feature_extraction_runtime_opt/`. That older work
correctly moved detailed branch extraction out of Vivado. The current problem
is the remaining feature-extraction overhead after that migration.

## Core Correction

Feature extraction emits a bounded set of generated path groups. That bound
belongs to the path-group creation policy/configuration, not to a second hard
cap inside emit-through resolution. Because the generated group set is
intentionally small, the final groups should be fully finalized before the
planner or LLM chooses which group to run physopt on.

Therefore, the target is not:

```text
validate only the selected PG_AUTO_* group after the planner chooses it
```

The target is:

```text
finalize every emitted PG_AUTO_* group during feature extraction by resolving
only its risky emit_through handle, before the final feature snapshot is exposed
to the planner.
```

The optimization is to stop using Vivado for intermediate candidate discovery,
static object probing, congestion reporting, utilization reporting, and blocker
evidence. Vivado may still exact-resolve the selected `emit_through` handle for
each emitted group, one candidate at a time while Python finalizes the group.

In other words:

```text
Allowed during feature extraction:
  Vivado timing truth
  Vivado exact resolution of one candidate emit_through handle at a time

Not allowed during feature extraction:
  Vivado branch extraction
  Vivado emit-through candidate search inside clustering
  Vivado congestion reports
  Vivado utilization reports
  Vivado blocker/property scans
  legacy critical-path compatibility exports
```

## Measured Motivation

The old legacy optimization already showed why detailed Vivado path extraction
was too slow on `boom_soc_2025.1`:

```text
open_checkpoint:                  97.079 s
get_timing_paths_only:             68.066 s
full detailed path record emit:   330.608 s
total split diagnostic:           500.025 s
```

A minimal diagnostic that kept Vivado only for timing-path selection, timing
properties, and ordered pins was much faster:

```text
open_checkpoint:                 100.021 s
get_timing_paths_only:            63.097 s
minimal path record emit:          7.203 s
total minimal diagnostic:        178.812 s
```

The current production path has already moved the old detailed branch work into
RapidWright, but the `boom_soc_2025.1` feature-only run from
`20260529T185408506523Z` still shows a high runtime:

```text
Vivado startup:                         3.253 s
Vivado open_checkpoint:                98.008 s
RapidWright reload_from:               43.753 s
export_failing_seed_pool:              77.198 s
extract_path_group_branches:            4.540 s
resolve_path_group_anchors:            21.420 s
create_path_group_clusters:           128.223 s
render_generated_path_group_tcl:        0.009 s
resolve_generated_path_group_tcl:     103.271 s
build_global_context:                   9.687 s
enrich_candidate_path_groups:         152.692 s
fast_gate:                              8.656 s
total case runtime:                   659.909 s
```

The remaining slow parts are no longer just old Vivado branch extraction:

- `resolve_generated_path_group_tcl` is too expensive for only 3 emitted groups.
- `create_path_group_clusters` is doing avoidable Python candidate expansion.
- `enrich_candidate_path_groups` mixes RapidWright enrichment, snapshot work,
  and Vivado blocker collection in one coarse timer.
- Global context still calls non-timing Vivado reports.

The same run created:

```text
raw anchors:                  382,405
raw emit-through candidates: 1,912,025
semantic candidate pairs:      11,270
selected groups:                    3
```

Counting routing-resource overlap should be cheap once the routed path evidence
exists. The current Python cost comes from eagerly materializing many anchor
objects and many `(anchor, emit-through)` combinations before it knows which
resources matter.

## Path-Group Semantics

The intended path-group definition is:

```text
a candidate path group is a bundle of failing critical seed paths that share a
routing resource or routed branch somewhere on the timing path
```

The physical overlap proof comes from RapidWright:

- routed branch segments,
- PIPs,
- nodes,
- branch signatures,
- net/source/sink relationships.

The final Vivado path group cannot directly use a PIP or node in `group_path`.
Vivado `group_path` uses logical objects such as pins, cells, and nets:

```tcl
group_path -name PG_AUTO_0 \
  -from    $from_pins \
  -through $through_pin_or_net_or_cell \
  -to      $to_pins
```

Therefore, there are two separate layers:

1. Physical overlap layer:
   RapidWright proves that seed paths share routed resources.
2. Vivado predicate layer:
   Python emits a small set of group specs using Vivado-derived `from_set` and
   `to_set` pins plus one exact-resolved `emit_through` object, or no
   `emit_through` for seed-boundary fallback groups.

The optimization must preserve both layers. It should not throw away PIP-level
or branch-level evidence. It should avoid expanding that evidence into hundreds
of thousands of Python candidate objects before ranking.

## Target Ownership

### Vivado Owns Timing Truth

Vivado remains the timing oracle. It owns:

- `open_checkpoint(...)`
- setup timing seed-path selection with `get_timing_paths`
- timing path ordering by slack
- timing-path scalar properties:
  - `SLACK`
  - `REQUIREMENT`
  - `DATAPATH_DELAY`
  - `DATAPATH_NET_DELAY`
  - `DATAPATH_LOGIC_DELAY`
  - `LOGIC_LEVELS`
  - `GROUP`
  - `STARTPOINT_PIN`
  - `ENDPOINT_PIN`
- ordered timing pins via `get_pins -of_objects $path`
- optional global timing summary:
  - clock period
  - setup WNS/TNS/failing endpoints
  - hold WHS/THS/failing endpoints

Do not try to make RapidWright find timing paths or reproduce Vivado timing.
RapidWright does not replace Vivado timing analysis.

### Vivado Only Resolves Emit-Through Handles

Feature extraction should not revalidate `from_set`, `to_set`, or `group_width`
in Vivado.

Reason:

- `from_set` and `to_set` are derived from Vivado timing seed path
  `STARTPOINT_PIN` and `ENDPOINT_PIN` fields.
- `group_width` is the deterministic Python invariant
  `len(from_set) * len(to_set)`, already checked while admitting covered seed
  paths.
- `emit_through` is the risky object because it can come from RapidWright
  branch/segment evidence or derived net/cell names, where Vivado and
  RapidWright naming can diverge.

The Vivado feature-time operation should therefore be only:

```text
exact-resolve one candidate emit_through handle
```

It should happen while Python is finalizing each emitted group, not as a broad
post-pass over every possible anchor or every possible through object.

Required behavior for clustered groups:

1. Python selects a ranked overlap anchor/resource for the current group.
2. Python keeps a small ordered list of possible `emit_through` handles for
   that selected anchor/resource.
3. Python asks Vivado to exact-resolve candidate 1 only.
4. If candidate 1 resolves to exactly one Vivado object, use it.
5. If candidate 1 fails, ask Vivado to exact-resolve candidate 2.
6. Continue sequentially until one candidate resolves.
7. If none resolve, try the next ranked anchor/resource for that seed path, or
   emit an exact seed-boundary fallback group with no `-through`.

Do not batch multiple emit-through candidates together for resolution. Do not
resolve all emitted groups together. Stop resolving as soon as the current
group has a usable `emit_through` candidate.

The final `group_path` Tcl can be rendered deterministically from Python once
the `emit_through` handle is known to be exact. Feature extraction should not
leave active path groups behind as persistent Vivado state. Actual `group_path`
creation remains action-time state mutation inside the physopt action.

### RapidWright Owns Physical Evidence

RapidWright owns:

- deriving ordered cells from ordered pins,
- adjacent inter-cell branch resolution,
- net/source/sink derivation,
- PIP and node branch evidence,
- route geometry,
- branch overlap evidence,
- fanout evidence,
- route pressure and congestion proxy evidence,
- static object existence when needed for RapidWright enrichment.

RapidWright should not collect "blocker" evidence. That bucket is being deleted.

### Python Owns Group Construction

Python owns:

- combining Vivado seed paths and RapidWright branch reports,
- computing resource-overlap indexes,
- selecting a bounded set of emitted path groups,
- enforcing `MAX_GROUP_WIDTH`,
- preparing structured group specs,
- sequentially exact-resolving only the chosen `emit_through` handle for each
  clustered group,
- writing compact artifacts and feature matrices.

## Target Feature-Extraction Flow

The target flow is:

```text
1. Vivado opens the DCP.

2. Vivado exports one timing-truth snapshot:
   - failing setup seed paths,
   - ordered timing pins,
   - slack/requirement/delay/logic-level fields,
   - optional global timing summary.

3. Python packages seed paths.

4. RapidWright resolves branch evidence from ordered pins:
   - ordered cells,
   - logical net/source/sink segments,
   - routed PIPs and nodes,
   - route geometry diagnostics.

5. Python builds compact overlap indexes:
   - resource key -> seed path bitmask,
   - resource key -> representative segments,
   - resource key -> possible Vivado through handles.

6. Python greedily emits the bounded final path-group set:
   - prioritize the worst uncovered seed path,
   - select resources with high overlap and high criticality,
   - admit paths under MAX_GROUP_WIDTH,
   - try ordered emit_through handles for the chosen anchor/resource one at a
     time.

7. Vivado exact-resolves only the current candidate emit_through handle:
   - one candidate per Vivado query,
   - no batched multi-candidate resolution,
   - on failure, Python tries the next emit_through candidate,
   - if no emit_through candidate resolves, Python tries the next ranked
     anchor/resource or emits an exact seed-boundary fallback,
   - no branch extraction,
   - no congestion,
   - no blockers,
   - no report_timing -group checks.

8. RapidWright enriches the finalized group specs:
   - geometry,
   - fanout,
   - route pressure,
   - cross-group overlap.

9. Python writes the final feature snapshot for the LLM/planner.
```

## Runtime Loop And Planner Boundary

The current runtime loop still measures the current best checkpoint before it
asks the planner for an action. In the default path:

```text
run_optimizer_loop(...)
  -> _measure(...)
  -> MeasurementProvider.get_current_measurement(...)
  -> FeatureProvider.get_full_production_result(...)
  -> extract_feature_evidence(...)
```

`measure_current_best(...)` is still present as the public/default measurement
function. The runtime loop special-cases the default path so it can keep the
`MeasurementProvider` and pass its `FeatureProvider` into the planning request.

This means the base feature extraction is not just path-group creation. The
current implementation builds the full production result before planning:

- timing seed pool,
- RapidWright branch extraction,
- path-group creation,
- generated group artifacts,
- Vivado group resolution in the current implementation,
- global context,
- RapidWright enrichment,
- cross-group context,
- derived evidence flags,
- final feature matrix/extraction payloads,
- contest metrics and critical-path objects derived from the feature result.

The current `MeasurementProvider.get_current_measurement(...)` also runs
`vivado_session.run_fast_gate()` after feature extraction because
`CurrentMeasurement` requires a `fast_gate` field and baseline/candidate result
schemas historically carried fast-gate evidence. That is a measurement-contract
legacy coupling, not a feature-extraction requirement.

Target behavior:

- Pre-planning feature extraction should not run `fast_gate`.
- The LLM/planner prompt does not need fast-gate evidence to choose among
  finalized path groups.
- `fast_gate` should run after a candidate action as part of promotion/signoff.
- A baseline-only harness may run `fast_gate` once if it needs to emit a
  baseline `CandidateResult`, but that should be separate from feature
  extraction and optional for feature-only benchmarks.

The planner-boundary gateway in
`src/fpl26_agent/planner_boundary/feature_gateway.py` does not own the base
extraction pipeline. It exposes compact request/response views over a
`FeatureProvider`:

- global features,
- path-group index,
- most-critical group,
- group features,
- overlap summary/pairs,
- runtime scope,
- route-pressure requests.

Most gateway calls are projections from `FeatureProvider.get_full_production_result()`
or from cached view builders. The important exception is route pressure:
`FeatureProvider.get_route_pressure_features(...)` can issue an additional
RapidWright route-pressure request for a full-design or group-region scope.

Therefore, this optimization should change the full production extraction result
that measurement computes before planning. The gateway should then project that
result into LLM-facing views. It should not be responsible for creating path
groups from scratch.

Planner-facing implication:

- Clustered path groups must have one exact-resolved `emit_through`, and
  fallback groups must be exact seed-boundary groups with no `-through`, before
  they appear in the feature snapshot/group index.
- The gateway can stay a projection layer.
- Optional expensive follow-up features should be explicit gateway/provider
  requests, not hidden Vivado calls inside the base extraction path.

## Vivado Calls In The Target

Feature extraction should have only these Vivado operations:

```text
open_checkpoint
fpl26_export_timing_truth_snapshot
fpl26_exact_resolve_emit_through_candidate
```

Optional, only if still needed for promotion-quality measurement context:

```text
report_timing_summary -return_string -no_detailed_paths
```

Feature extraction should not call:

```text
report_design_analysis -congestion
report_utilization
get_cells/get_nets static blocker scans
get_nets -segments branch extraction
search-wide or per-anchor emit-through resolution
report_timing -group checks
```

`fast_gate` remains a promotion/signoff gate outside the core feature
extraction evidence path. It should not be run merely to create LLM-facing
feature views.

## Emit-Through Resolution Replaces Old Tcl Resolution

The existing `path_group_tcl_resolution` path is conceptually close to the new
required exact-resolution check, but the current implementation is too
expensive and its artifact contract carries legacy clutter.

Current code to replace:

- `src/fpl26_agent/features/vivado_path_groups.py`
  - `cheap_resolve_generated_path_groups(...)`
  - `parse_generated_path_group_resolution_output(...)`
  - `GENERATED_PATH_GROUP_RESOLUTION_SCHEMA`
  - `GENERATED_PATH_GROUP_RESOLUTION_ARTIFACT`
- `tcl/feature_extraction.tcl`
  - `fpl26_resolve_generated_path_group_tcl`
  - generated path-group pin cache helpers

Replacement concept:

```text
path_group_emit_through_resolution_v1
```

The replacement should be written around a single `emit_through` candidate, not
generic generated Tcl text and not a batch of emitted groups. Inputs should be
structured:

```json
{
  "group_name": "PG_AUTO_0",
  "candidate_index": 0,
  "emit_through": {
    "object_kind": "pin",
    "object_name": ".../O"
  }
}
```

Outputs should be compact and should describe only that attempted candidate:

```json
{
  "schema_version": "path_group_emit_through_resolution_v1",
  "status": "ok",
  "group_name": "PG_AUTO_0",
  "candidate_index": 0,
  "through_count": 1,
  "resolved_object_name": ".../O"
}
```

Python should use this result to finalize the group:

- if `status == ok`, keep that `emit_through` and render deterministic
  `group_path` create/cleanup Tcl;
- if the candidate does not exact-resolve to one Vivado object, try the next
  ordered `emit_through` candidate for the same selected anchor/resource;
- if no candidate resolves, try the next ranked anchor/resource for the same
  worst uncovered seed path, or emit an exact seed-boundary fallback group with
  no `-through`.

The planner should only see finalized groups:

- clustered groups with an exact-resolved `emit_through`, or
- exact seed-boundary fallback groups with no `emit_through`.

Important implementation rule:

- Do not batch multiple candidates together.
- Do not resolve all emitted groups together.
- Do not revalidate `from_set`, `to_set`, or `group_width` in Vivado.
- Stop resolving as soon as the current group has one usable `emit_through`.
- Do not resolve every candidate anchor or every possible through object.
- Do not keep the old `path_group_tcl_resolution` schema name just for
  compatibility.

## Blockers Are Deleted

The current "blockers" feature is not timing truth and is not needed for the
planner. It counts static or constraint-like properties near candidate groups:

- `DONT_TOUCH`,
- `MARK_DEBUG`,
- `LOCK_PINS`,
- `IS_LOC_FIXED`,
- `IS_BEL_FIXED`,
- pblock overlap placeholders.

These are not hard blockers, and the evidence is not currently worth a Vivado
pass. Do not move this bucket to RapidWright. Delete it everywhere.

Remove:

- `src/fpl26_agent/features/vivado_blockers.py`
- `collect_candidate_group_blockers(...)`
- `apply_vivado_blockers_to_snapshot(...)`
- `attach_vivado_blockers_to_enrichment(...)`
- `_collect_and_apply_blockers(...)`
- `_apply_candidate_group_blocker_summary(...)`
- `fpl26_collect_candidate_group_blockers`
- Tcl helpers named `fpl26_feature_blocker_*`
- `vivado_blocker_report`
- candidate-group `blockers`
- global-context `optimization_blockers`
- tests and fixtures that require blocker fields

Do not add a replacement `optimization_constraints` field as part of this
runtime optimization. If constraint evidence becomes useful later, it should be
added as a separate feature with a separate decision-value justification.

## Vivado Congestion And Utilization Are Deleted

Vivado congestion and utilization are non-timing feature evidence. They are not
needed in the timing-truth path and they add extra report overhead.

Remove:

- `src/fpl26_agent/features/vivado_congestion.py`
- `collect_vivado_congestion(...)`
- `fpl26_collect_vivado_congestion_report`
- `vivado_congestion_summary`
- `vivado_congestion_summary` in schemas, fixtures, views, and enrichment
  payloads
- Vivado utilization collection from global context
- `fpl26_collect_global_context_utilization`

Use RapidWright route-pressure and congestion proxy evidence only. The current
feature wording already distinguishes RapidWright route pressure from Vivado
congestion, which is the right model for feature extraction.

If global utilization is not directly used by the planner, delete it. If it is
still needed later, compute an approximate resource summary in RapidWright as a
separate enrichment feature.

## Timing Truth Consolidation

Replace the current split timing calls with one feature-extraction timing proc:

```tcl
fpl26_export_timing_truth_snapshot \
  target_clock \
  seed_pool_size \
  seed_pool_nworst \
  max_ordered_pins \
  include_timing_summary
```

It should do only:

- `get_timing_paths -setup`,
- `get_pins -of_objects $path`,
- timing `get_property` calls,
- `get_clocks`,
- `get_property PERIOD`,
- optional `report_timing_summary -return_string -no_detailed_paths`.

Remove per-path `list_property $path`. Required properties should be read
directly with guarded `get_property` calls. A missing required property is an
error.

The timing-truth record should contain:

```text
path_rank
path_id
slack_ns
requirement_ns
datapath_delay_ns
net_delay_ns
logic_delay_ns
net_delay_percent
logic_delay_percent
logic_levels
original_vivado_clock_group
timing_startpoint_pin
timing_endpoint_pin
ordered_pins
```

Do not emit:

```text
ordered_cells from Vivado
ordered_nets from Vivado
net_source_pins from Vivado
net_sink_pins from Vivado
branch_extraction from Vivado
blockers
Vivado congestion
Vivado utilization
legacy critical path records
```

## Delete Legacy Critical-Path Compatibility

The seed pool is now the single timing-path source for feature extraction. The
old `vivado_critical_paths.json` compatibility path creates duplicated shape
and confusing contracts.

Remove:

- `VivadoCriticalPathRecord`
- `VivadoCriticalPathExport`
- `export_vivado_critical_paths(...)`
- `parse_vivado_critical_paths_output(...)` if no non-feature path still uses it
- `_critical_path_export_from_seed_pool(...)`
- `vivado_critical_paths.json`

If another runtime measurement path still needs a minimal critical-path object,
define a new small type from the timing-truth snapshot. Do not keep the old
detailed record as a feature-extraction compatibility layer.

## RapidWright Branch Resolution

Keep the current direction where branch extraction is RapidWright-owned.

RapidWright request input should be minimal Vivado timing truth:

```json
{
  "seed_paths": [
    {
      "path_id": "seed_path_0001",
      "path_rank": 1,
      "slack_ns": -19.162,
      "timing_startpoint_pin": ".../C",
      "timing_endpoint_pin": ".../D",
      "ordered_pins": [".../Q", ".../I1", ".../O", ".../D"]
    }
  ]
}
```

RapidWright derives:

- ordered cells,
- adjacent inter-cell segments,
- source/sink pins,
- logical/routed net names,
- PIPs,
- nodes,
- branch geometry,
- deterministic unresolved reasons.

Do not call Vivado if a branch cannot be resolved. Emit unresolved branch
evidence instead.

## Emit-Through Candidate Rule

Current clustering calls Vivado through
`resolve_emit_through_candidate_requests(...)` while it is still searching
candidate anchors. Delete that path.

New rule:

- A candidate through object is feature-time eligible only if it comes from a
  RapidWright-resolved branch segment or a Vivado seed timing pin.
- If RapidWright cannot prove the object exists in the DCP, drop that candidate.
- Do not ask Vivado to resolve intermediate emit-through candidates.
- Only after Python has selected a specific anchor/resource for an emitted
  group may it ask Vivado to exact-resolve that group's ordered
  `emit_through` candidates, one candidate at a time.

Remove:

- `resolve_emit_through_candidate_requests(...)`
- `fpl26_resolve_path_group_emit_through_objects`
- bulk emit-through resolution Tcl helpers

`_emit_through_candidates_for_segment(...)` should emit only branch-backed
candidate handles that are useful for final `group_path` predicates. Those
handles should remain ordered so Python can try the most useful candidate first
and stop once Vivado exact-resolves one.

## Reduce Anchor Explosion Without Weakening Overlap

Do not skip resolving routed paths. The optimization is not to process fewer
paths.

Do not throw away PIP-level or branch-level overlap evidence. Path groups are
defined by routing-resource overlap, so routed resources must remain the
primary proof.

The current issue is eager materialization:

```text
for every resolved segment:
  create one anchor for every PIP
  create one anchor for every node
  create one branch-signature anchor
  create one net-segment anchor
  attach multiple emit-through candidates to every anchor
```

This creates a large Python object graph before ranking. Replace it with compact
indexes:

```text
resource_key -> seed_path_bitmask
resource_key -> representative segments
resource_key -> source/sink/net metadata
path_id -> resource_keys_on_path
through_object -> seed_path_bitmask
```

Resource keys may include:

```text
pip:<pip_name>
node:<node_name>
branch_signature:<hash>
net_segment:<net>:<source>:<sink>
```

Ranking should query the index for resources on the current worst uncovered
path, not scan or materialize all global candidates.

Candidate score should include:

- admitted proven overlap count,
- sum of admitted criticality,
- plausible same-through count, if retained,
- width under `MAX_GROUP_WIDTH`,
- whether the resource lies on the current worst uncovered seed path,
- branch/PIP kind preference,
- distance from the path middle,
- deterministic tie-breakers.

Only after selecting the top resource candidates should Python materialize the
small detailed group evidence objects.

The current greedy semantics should remain:

```text
1. choose the worst uncovered seed path,
2. rank overlap resources on that seed path,
3. emit one group,
4. mark admitted paths as covered,
5. repeat until the configured upstream emission bound or no uncovered paths
   remain.
```

This preserves the current guarantee that `PG_AUTO_0` can cover the absolute
worst seed path while avoiding millions of intermediate objects.

## Code Rewrite Targets

### `src/fpl26_agent/features/extraction.py`

Rewrite `extract_feature_evidence(...)` to use these stages:

```text
export_timing_truth_snapshot
extract_path_group_branches
build_resource_overlap_index
create_path_group_clusters
resolve_selected_emit_through_candidates
render_final_path_group_specs
build_global_context_from_timing_truth
enrich_candidate_path_groups_with_rapidwright
build_cross_group_context
add_derived_evidence_flags
validate_evidence_bundle
write_artifacts
```

Remove stages:

```text
resolve_path_group_anchors as eager full-object materialization
resolve_generated_path_group_tcl old implementation
collect_vivado_congestion
collect_candidate_group_blockers
```

The final result type should not contain:

```text
path_group_tcl_resolution
vivado_blocker_report
vivado_critical_paths
```

It should contain:

```text
timing_truth_snapshot
path_group_emit_through_resolution
path_group_generated_specs
rapidwright_enrichment
candidate_path_group_snapshot
global_context
final_feature_matrix
```

### `src/fpl26_agent/features/vivado_timing.py`

Keep only the timing-truth export and parser.

Remove old critical-path compatibility records unless a non-feature caller still
needs a separate minimal timing view.

### `tcl/feature_extraction.tcl`

Keep:

- status-line helpers,
- timing-truth export,
- single-candidate emit-through exact resolution if it lives in this file.

Remove:

- old branch extraction,
- emit-through candidate resolution,
- generated path-group cheap resolution,
- congestion report,
- utilization report,
- blocker collection.

It may be cleaner to move emit-through exact resolution into:

```text
tcl/path_group_emit_through_resolution.tcl
```

and keep `feature_extraction.tcl` timing-focused.

### `src/fpl26_agent/features/vivado_path_groups.py`

Keep deterministic rendering of group specs and `group_path` commands.

Replace old `cheap_resolve_generated_path_groups(...)` with a clearer API:

```python
resolve_emit_through_candidate(vivado_session, group_name, candidate_index, candidate)
```

or move that API to a new module:

```text
src/fpl26_agent/features/path_group_emit_through_resolution.py
```

### `src/fpl26_agent/features/path_groups/anchor_resolution.py`

Remove the Vivado session dependency from clustering.

`build_lazy_path_groups_with_anchor_resolution(...)` should become a pure
Python/RapidWright-evidence operation. It should not accept `vivado_session`.

Replace eager anchor candidates with compact resource-overlap indexes.

### `src/fpl26_agent/features/path_groups/anchor_candidates.py`

Either delete this module or narrow it to selected-group evidence materializers.

It should not create hundreds of thousands of full `BranchAnchorCandidate`
objects up front.

### `java/rw_worker/src/main/java/com/fpl26/rw`

Keep and refine:

- `SeedPathBranchResolver`
- `PathGroupBranchExtractionService`
- route branch geometry services
- route pressure services
- fanout services

Do not add blocker/constraint extraction as part of this optimization.

### `src/fpl26_agent/recipes/physopt_portfolio.py`

The planner should receive only finalized groups.

Remove:

- `_generated_tcl_resolution(...)`
- `_validate_generated_tcl_resolution(...)`
- `PATH_GROUP_TCL_RESOLUTION_FAILED`
- `path_group_tcl_resolution_statuses`

Replace with:

- `group_path_command`
- `cleanup_group_path_command`
- selected generated group IDs in provenance

Physopt should not inspect emit-through resolution diagnostics. If a selected
group lacks a finalized command or structured spec, treat the snapshot as
malformed. It should not perform first-time group resolution after the planner
chooses a group.

### `src/fpl26_agent/sessions/vivado_session.py`

Continue creating actual active `group_path` state as part of a physopt action.

Do not accept arbitrary planner-supplied Tcl. Use finalized command text from
feature extraction or render commands from finalized structured specs.

## Artifact Contract

Remove artifacts:

```text
vivado_critical_paths.json
path_group_tcl_resolution.json
vivado_blocker_report.json or embedded vivado_blocker_report
vivado_congestion_summary raw report artifacts
```

Add or keep artifacts:

```text
timing_truth_snapshot.json
path_group_seed_pool_export.json, if retained as compatibility for timing truth
path_group_branch_extraction.json
path_group_overlap_index_diagnostics.json
path_group_generated_specs.json
path_group_emit_through_resolution.json
candidate_path_group_snapshot.json
rapidwright_enrichment.json
final_feature_matrix.json
final_feature_extraction.json
```

`path_group_emit_through_resolution.json` replaces the old
`path_group_tcl_resolution.json` contract. It should be compact and should
record only the sequential candidates actually attempted while finalizing
emitted groups. This artifact is diagnostic/proof evidence; it is not a
physopt action-time contract.

Candidate groups exposed to the planner should include:

```text
candidate_group_id
generated_vivado_path_group_name
group_kind
from_set
to_set
emit_through
group_width
max_group_width
covered_seed_path_ids
match_anchor / selected resource evidence
group_path_command
cleanup_group_path_command
rapidwright geometry/fanout/route-pressure evidence
cross-group evidence
derived evidence flags
```

Candidate groups should not include:

```text
blockers
generated_tcl_resolution
vivado_congestion overlap evidence
legacy critical path records
large raw generated Tcl text unless diagnostics policy explicitly asks for it
```

## Implementation Chunks

Each chunk must end with artifact proof. Passing tests alone are not enough.
Chunks 1 through 9 should iterate against unit tests and small real designs so
the rewrite can move quickly. Large-design proof is a separate hardening chunk;
do not make every earlier chunk depend on `boom_soc_2025.1`.

Real Vivado/RapidWright benchmark runs must be requested outside restrictive
sandboxes.

### Chunk 1: Baseline And Call-Site Inventory

Goal: lock down what is being removed and where it is called.

Implement:

- Inventory all uses of:
  - `path_group_tcl_resolution`
  - `cheap_resolve_generated_path_groups`
  - `resolve_emit_through_candidate_requests`
  - `vivado_blocker_report`
  - `vivado_congestion_summary`
  - `VivadoCriticalPathRecord`
  - `vivado_critical_paths.json`
- Record current benchmark timings for a small design.
- Record current emitted group count, coverage, emit-through attempt outcomes,
  fallback count, and final feature matrix shape.

Prove:

- The current production path is understood.
- The blocker fields are not required by planner selection.
- The LLM/planner-visible group list is small and bounded by the upstream
  path-group emission policy.

### Chunk 2: Delete Blockers Completely

Goal: remove useless blocker evidence before deeper rewrites.

Implement:

- Delete `vivado_blockers.py`.
- Delete blocker Tcl procs.
- Remove blocker imports and calls from `extraction.py`.
- Remove `vivado_blocker_report` from feature result/bundle/provider types.
- Remove `blockers` from candidate snapshots, views, schemas, fixtures, and
  final feature matrix projections.
- Remove global `optimization_blockers`.

Prove:

- Unit tests pass after schema/fixture updates.
- `rg "blockers|vivado_blocker|optimization_blockers"` shows only historical
  docs or deliberate migration notes.
- Feature extraction no longer calls `collect_candidate_group_blockers`.

### Chunk 3: Delete Vivado Congestion And Utilization

Goal: remove non-timing Vivado reports from feature extraction.

Implement:

- Delete `vivado_congestion.py`.
- Delete `fpl26_collect_vivado_congestion_report`.
- Remove `vivado_congestion_summary` from global context and enrichment
  payloads.
- Remove Vivado utilization collection from global context.
- Keep RapidWright route-pressure/congestion proxy evidence.

Prove:

- Global context schema and fixtures validate without Vivado congestion.
- RapidWright enrichment no longer requires `vivado_congestion_summary`.
- Feature-extraction timeline contains no Vivado congestion/utilization report.

### Chunk 4: Consolidate Timing Truth

Goal: reduce Vivado timing extraction to one timing-truth snapshot.

Implement:

- Add `fpl26_export_timing_truth_snapshot`.
- Remove per-path `list_property $path`.
- Merge seed path export and optional timing summary into one Tcl invocation.
- Update `vivado_timing.py` parser/model names.
- Remove old `VivadoCriticalPathRecord` compatibility if no longer needed.

Prove:

- Same seed path count and ordering.
- Same rank/slack/startpoint/endpoint/ordered pins as current seed pool.
- Timing summary, if retained, matches old global context timing.
- No detailed branch fields appear in the timing-truth artifact.

### Chunk 5: Remove Vivado From Intermediate Clustering

Goal: make path-group creation pure Python over RapidWright evidence.

Implement:

- Remove `vivado_session` from clustering APIs.
- Delete `resolve_emit_through_candidate_requests`.
- Delete `fpl26_resolve_path_group_emit_through_objects`.
- Emit through candidates only from RapidWright-backed segments or seed timing
  pins.
- Keep unresolved branch reasons in RapidWright evidence.

Prove:

- Clustering produces emitted groups without any Vivado Tcl call.
- Emitted groups still cover the worst seed path.
- Coverage differences from the previous run are explained by ownership changes,
  not silent fallback.

### Chunk 6: Replace Anchor Materialization With Overlap Indexing

Goal: keep routed-resource semantics while reducing Python object explosion.

Implement:

- Build compact `resource_key -> path bitmask` indexes.
- Query resources on the current worst uncovered seed path.
- Score indexed resources before materializing detailed group evidence.
- Materialize final group evidence only for selected groups.
- Keep diagnostics for:
  - total resources indexed,
  - resources considered per group,
  - selected resource keys,
  - admitted/rejected path counts,
  - width rejections.

Prove:

- Runtime for `create_path_group_clusters` drops substantially.
- `PG_AUTO_0` still contains the absolute worst seed path.
- Groups are still based on shared routed resources.
- Final coverage is comparable or intentionally different.

### Chunk 7: Replace Old Tcl Resolution With Sequential Emit-Through Resolution

Goal: finalize emitted groups before the planner sees them, without keeping the
old expensive resolution implementation.

Implement:

- Add `path_group_emit_through_resolution_v1`.
- For each selected clustered group, keep a small ordered list of
  `emit_through` candidates for the selected anchor/resource.
- Ask Vivado to exact-resolve only the first candidate.
- If it does not resolve to exactly one object, ask Vivado to resolve the next
  candidate.
- Stop once one candidate resolves.
- If no candidate resolves, try the next ranked anchor/resource for that seed
  path, or emit an exact seed-boundary fallback with no `-through`.
- Do not revalidate `from_set`, `to_set`, or `group_width` in Vivado.
- Do not batch multiple emit-through candidates or multiple groups into one
  Vivado resolution request.
- Return compact per-attempt status and final group command text.
- Remove `path_group_tcl_resolution` schema/artifact.
- Update candidate snapshot to include the exact-resolved `emit_through` handle
  for clustered groups and final command text. Keep per-attempt resolution
  outcomes in the diagnostic artifact, not as a physopt contract.

Prove:

- The planner sees only finalized clustered groups with an exact-resolved
  `emit_through`, or exact seed-boundary fallback groups.
- No feature-time Vivado query revalidates `from_set`, `to_set`, or
  `group_width`.
- The number of Vivado resolution queries is bounded by the actually attempted
  ordered candidates for emitted groups.
- The sequential resolution runtime is small relative to the current 103 s old
  resolution path.

### Chunk 8: Simplify Physopt Generated-Group Consumption

Goal: make physopt consume finalized generated path groups without preserving the
old Tcl-resolution contract.

Implement:

- Remove old generated Tcl resolution checks from `physopt_portfolio.py`.
- Remove `_generated_tcl_resolution`, `_validate_generated_tcl_resolution`, and
  `PATH_GROUP_TCL_RESOLUTION_FAILED`.
- Stop reading `generated_tcl_resolution`.
- Stop writing `path_group_tcl_resolution_statuses`.
- Consume only finalized group specs or finalized `group_path_command` /
  `cleanup_group_path_command`.
- Keep actual `group_path` creation and cleanup inside the physopt action.

Prove:

- Selecting a planner-visible generated group produces the expected `group_path`
  commands.
- Missing/unknown selected group IDs still fail.
- Promotion certificates still record selected generated group IDs and actual
  group-path commands used.

### Chunk 9: Delete Legacy Contracts And Stress Verify

Goal: remove old code and prove the new path holds.

Implement:

- Delete compatibility wrappers that only preserve old path-group stage names.
- Delete tests that only preserve old generated Tcl resolution contracts.
- Delete old artifacts from docs and schema references.
- Update benchmark artifact expectations.

Prove:

- `rg` shows no production calls to:
  - `cheap_resolve_generated_path_groups`
  - `resolve_emit_through_candidate_requests`
  - `collect_candidate_group_blockers`
  - `collect_vivado_congestion`
  - `export_vivado_critical_paths`
- Unit tests pass.
- Java worker compiles.
- Real feature-only benchmark succeeds on:
  - a small design.
- Timeline shows feature extraction uses only:
  - timing-truth Vivado export,
  - sequential emit-through exact-resolution calls for selected emitted groups.

### Chunk 10: Large-Design Correctness And Runtime Hardening

Goal: prove the rewritten feature-extraction path works on a large contest-like
design and fix scale bugs before calling the rewrite complete.

Implement:

- Run the real feature-only benchmark on `boom_soc_2025.1` or the largest
  available design.
- Inspect the timeline, schemas, candidate path-group snapshot, final feature
  matrix, and planner-facing views.
- Fix correctness, scaling, naming, artifact, or timeout bugs found by the large
  run.
- Rerun the same large design after each fix until the feature snapshot and path
  groups are valid.
- Record the final runtime and compare it with the current 659 s reference case.
- Do not reintroduce legacy Vivado fallbacks, blocker collection, congestion
  reports, or bulk Tcl-resolution artifacts to make the large design pass.

Prove:

- The large-design feature-only benchmark completes.
- All emitted path groups are planner-visible finalized groups:
  - clustered groups have exact-resolved `emit_through` handles,
  - fallback groups are exact seed-boundary groups with no `-through`.
- `PG_AUTO_0` still covers the absolute worst failing seed path when failing
  seeds exist.
- Feature artifacts validate against current schemas.
- The timeline contains only timing-truth Vivado export and sequential
  emit-through exact-resolution calls during feature extraction.
- Runtime is clearly lower than the current large-design reference, or any
  remaining bottleneck is identified with enough detail to become the next
  optimization task.

## Tests To Rewrite

Delete or rewrite tests that preserve removed contracts:

```text
tests/unit/test_vivado_path_group_resolution.py
tests/unit/test_tcl_contracts.py sections for old Tcl resolution/blockers
tests/unit/test_feature_core_types.py path_group_tcl_resolution/vivado_blocker_report
tests/unit/test_feature_provider.py fake tcl-resolution/blocker fixtures
tests/unit/test_physopt_portfolio.py path_group_tcl_resolution_failed
tests/unit/test_equivalence.py path_group_tcl_resolution_status fields
tests/evidence_fixtures.py blockers and vivado_congestion_summary
tests using VivadoCriticalPathRecord as feature-extraction evidence
old baseline-harness integration coverage, now replaced by a runtime-loop
measure-only test
```

Add tests for:

- feature extraction does not call search-wide or per-anchor emit-through Vivado
  resolution,
- emitted groups try `emit_through` candidates sequentially, one Vivado query
  at a time,
- failed `emit_through` candidate resolution falls through to the next ordered
  candidate,
- unresolved selected anchors fall back to the next ranked anchor/resource or
  exact seed-boundary fallback,
- feature extraction does not call Vivado blockers,
- feature extraction does not call Vivado congestion/utilization,
- no feature-time Vivado query revalidates `from_set`, `to_set`, or
  `group_width`,
- clustered groups exposed to the planner have exact-resolved `emit_through`
  handles,
- physopt consumes finalized group commands/specs without reading emit-through
  resolution diagnostics,
- overlap-index clustering preserves routed-resource grouping semantics,
- benchmark timeline has only timing-truth export and sequential emit-through
  exact-resolution calls as feature-extraction Vivado calls.

## Controller Cleanup

`src/fpl26_agent/controller.py` has been removed. The live loop is
`src/fpl26_agent/runtime/loop.py`, reached from `main.py` through
`run_optimizer_loop(...)`.

The remaining live session builders now live in
`src/fpl26_agent/sessions/factories.py`:

- `SessionFactory`,
- `build_vivado_session(...)`,
- `build_rw_worker_client(...)`.

The old baseline harness and `BaselineRunResult` contract were deleted instead
of preserved as compatibility clutter. Coverage moved to
`tests/integration/test_runtime_loop_measure_only.py`, which asserts the
current runtime behavior: initialize the official output, create/load
`working_best_0.dcp`, measure once, and stop with `MEASURE_ONLY`.

## Acceptance Criteria

The optimization is complete when:

- Vivado timing truth is still exact.
- Every clustered group exposed to the planner has one exact-resolved
  `emit_through`, and fallback groups need no `emit_through`.
- No intermediate anchor or search-wide emit-through candidate set calls
  Vivado.
- Feature extraction does not revalidate `from_set`, `to_set`, or `group_width`
  in Vivado.
- No blocker evidence exists in production schemas or artifacts.
- No Vivado congestion/utilization reports run during feature extraction.
- No legacy `vivado_critical_paths.json` compatibility artifact is emitted.
- Path groups remain based on shared routed resources.
- `PG_AUTO_0` contains the absolute worst seed path when failing seeds exist.
- `create_path_group_clusters` no longer materializes hundreds of thousands of
  full anchor objects.
- `resolve_generated_path_group_tcl` is gone, replaced by compact sequential
  emit-through exact resolution.
- `boom_soc_2025.1` feature-only runtime shows a clear reduction from the
  current 659 s case.

## Caveats

- RapidWright route names and Vivado object names may not always be identical.
  Sequential emit-through exact resolution is the place where Vivado name
  compatibility is checked.
- Some routed segments may have no PIPs or unresolved site pins. These should
  produce deterministic unresolved RapidWright evidence, not fallback Tcl.
- Same-cell timing arcs should remain skipped for routed branch extraction.
- `group_path` accepts logical pins/nets/cells, not PIPs/nodes. PIPs and nodes
  prove overlap; they are not the final Vivado predicate handles.
- Actual active path-group creation should remain action-time mutation, even
  though clustered groups have exact-resolved `emit_through` handles before
  planning.
- If a future planner truly needs static constraint evidence, add it as a new
  feature with measured decision value. Do not keep the current blocker bucket.

## Completion Rule

Do not move from one chunk to the next on tests alone. Each chunk must prove
with artifacts and timelines that:

- path groups are still created from routed-resource overlap,
- clustered groups have exact-resolved `emit_through` handles before the
  planner sees them,
- removed Vivado calls do not reappear through compatibility wrappers,
- runtime improves for the measured slow designs.
