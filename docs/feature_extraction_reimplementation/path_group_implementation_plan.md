# Path Group Creation Implementation Plan

This plan replaces the old exact startpoint-to-endpoint candidate group builder
with the critical-path clustering strategy specified in `context.md`.

The goal is not to rewrite feature extraction broadly. The goal is to change how
candidate path groups are created while keeping the existing downstream feature
snapshot, RapidWright enrichment, cross-group context, blocker collection, final
matrix generation, and controller flow working against the new group definition.

Exact algorithm details live in:

```text
docs/feature_extraction_reimplementation/context.md
```

This file lists the implementation seams and the order in which to land and test
them.

## Current Code To Replace

The old model assumes a candidate group is an exact timing
startpoint-to-endpoint selector:

- `src/fpl26_agent/features/candidate_groups.py`
  builds `exact_startpoint_to_endpoint` groups.
- `src/fpl26_agent/features/vivado_path_groups.py`
  emits `group_path -from ... -to ...` without a shared bottleneck `-through`
  object.
- `tcl/feature_extraction.tcl`
  exports timing paths with the old query shape and validates generated groups by
  temporarily creating exact path groups.
- `src/fpl26_agent/features/vivado_timing.py`
  owns timing-path export and parser contracts.
- `src/fpl26_agent/features/rapidwright_mapping.py`
  matches representative paths using exact selector semantics.
- `src/fpl26_agent/features/cross_group.py`
  assumes a group has one selector data source.
- `java/rw_worker/.../CandidateGroupFeatureService.java`
  rejects any group kind except `exact_startpoint_to_endpoint`.
- Runtime/controller path-group selection currently relies on
  `generated_group_path_tcl` and the old exact path-group validation result.

The new production path should create groups only from failing Vivado seed paths.
It should use RapidWright physical branch evidence to identify shared
bottlenecks among those failing paths. It must not add paths outside the failing
seed pool.

Avoid unrelated feature extraction changes.

## Seam 0: Baseline Benchmark Before Edits

Run the existing feature extraction benchmark before changing implementation
code.

Use one small public DCP first, then keep the output directory as the baseline
for runtime, artifact shape, and current failure modes.

Record at least:

- benchmark command
- selected DCP
- output directory
- timeline summary
- current `candidate_path_group_snapshot.json`
- current `vivado_critical_paths.json`
- current `rapidwright_enrichment.json`
- current `final_feature_matrix.json`

This seam changes no production code.

## Seam 1: Critical-Path Group Data Model

Add or revise the path-group creation module, for example:

```text
src/fpl26_agent/features/path_group_creation.py
```

Introduce pure Python data structures for the new predicate and clustering
contract:

- generated group ID/name
- group kind:
  - `critical_path_branch_cluster`
  - `exact_seed_boundary`
- seed path identity, rank, slack, startpoint, endpoint
- covered seed path IDs
- covered seed path count
- `from_set` from covered seed-path startpoints
- `to_set` from covered seed-path endpoints
- `group_width = len(from_set) * len(to_set)`
- `MAX_GROUP_WIDTH`
- `match_anchor` physical branch evidence
- `emit_through` Vivado object kind/name/resolver
- `no_through_fallback`
- admission reason per covered path
- rejection reason samples
- seed-pool metadata
- generated Tcl metadata

This seam should not call Vivado or RapidWright.

Unit tests should cover:

- exact seed-boundary fallback invariants
- clustered group invariants
- deterministic duplicate identity
- deterministic group IDs/names
- `group_width` calculation and width-cap admission ordering
- admission reason ordering:
  - seed path
  - proven branch overlaps by rank
  - plausible same-through unknowns by rank
- rejected paths do not reject the whole group
- no non-seed paths can be represented as covered group members

## Seam 2: Failing Seed Pool And Timing-Segment Export

Replace the old timing export used for group creation with the failing seed-pool
query from `context.md`.

The Tcl layer should export:

- failing setup seed paths
- path rank and slack
- timing startpoint and endpoint
- ordered seed path pins, nets, and cells
- per-net source pin and sink pin for each timing net segment
- existing timing properties needed by downstream evidence
- branch extraction metadata placeholders if RapidWright branch extraction is not
  wired yet

The seed-pool query must use:

```text
get_timing_paths -setup
  -group $target_group when available
  -max_paths SEED_POOL_SIZE
  -nworst SEED_POOL_NWORST
  -unique_pins
  -sort_by slack
  -slack_lesser_than 0.0
  -no_report_unconstrained
```

Recommended initial values:

```text
SEED_POOL_SIZE = 500
SEED_POOL_NWORST = 500
```

If local Vivado behavior makes `-slack_lesser_than 0.0` awkward, export sorted
setup paths and filter to `slack < 0.0` in Python. Do not silently include
positive-slack paths as group seeds.

The previous legal-boundary inventory is no longer the core algorithm. Seed path
startpoints/endpoints come directly from Vivado timing paths and are therefore
the only allowed group boundaries. Existing legal-boundary export may remain as
diagnostic evidence if it is already implemented, but group membership must not
depend on non-seed boundary admission.

Tests:

- parser test for the new seed-pool records
- parser rejects missing/malformed per-net segment evidence when required
- unit test that the exported seed pool preserves slack order
- unit test that non-failing paths are filtered out
- Tcl contract test for `-unique_pins`, `-sort_by slack`,
  `-no_report_unconstrained`, and failing-path filtering
- benchmark smoke that exports the seed pool without creating new groups

## Seam 3: RapidWright Branch Extraction RPC

Add a focused RapidWright worker request for timing-path branch extraction. Keep
it separate from existing enrichment until the contract is stable.

Request payload:

- checkpoint identity/path
- seed path IDs
- ordered timing net segments:
  - net name
  - timing source pin
  - timing sink pin
  - segment index
- per-net work limits, if needed

Preferred worker behavior:

1. Resolve the Vivado net name to a RapidWright `Net`.
2. Resolve the timing sink pin to a RapidWright `SitePinInst`.
3. Recover the branch using `DesignTools.getConnectionPIPs(sinkSitePinInst)` or
   equivalent cached per-net reverse-node logic.
4. Cache per-net route maps:

```text
net_name -> source connected node
net_name -> reverse endNode -> PIP map
```

5. Cache branch results by:

```text
(net_name, source_pin_name, sink_pin_name)
```

Fallbacks may use:

```text
NetTools.getNodeTrees(net)
net.getPIPs() with a manual reverse adjacency map
```

but route recovery must remain scoped to one routed net. It must not walk the
whole device graph.

Response payload:

- branch status per timing segment:
  - `resolved`
  - `unresolved`
- unresolved reason:
  - `sink_pin_unresolved`
  - `source_pin_unresolved`
  - `net_unresolved`
  - `no_pips`
  - `source_unresolved`
  - `sink_unresolved`
  - `disconnected`
  - `site_internal_only`
  - `budget_limited`
  - `unsupported_route_shape`
- deterministic branch resource names:
  - PIPs
  - nodes, if useful
  - net name
  - source pin
  - sink pin
  - segment index
- worker cache metrics:
  - route-map cache hits/misses
  - branch cache hits/misses
  - PIP counts inspected
  - max branch length

Tests:

- Java/unit-level request/response parsing
- branch extraction for a small routed DCP timing segment
- cache behavior for repeated sinks on the same net
- unresolved status for missing net/pin
- budget-limited status if a cap is hit
- Python client request/response validation
- benchmark smoke that writes branch extraction diagnostics

## Seam 4: Branch Anchor And Emit-Through Resolution

Implement the bridge between physical match anchors and legal Vivado Tcl
objects.

For every resolved branch segment, create possible match anchors:

- PIP anchor
- node anchor, if useful
- branch signature anchor
- net-segment anchor

Each anchor must be tied to an `emit_through` object:

```text
match_anchor = physical branch resource
emit_through = legal Vivado net/pin/cell associated with that branch
```

Prefer `emit_through` objects in this order:

```text
precise timing pin, if available and meaningful
net
cell
```

The chosen `emit_through` object must be cheap-resolved in Vivado before the
group is emitted:

```text
net  -> get_nets
pin  -> get_pins
cell -> get_cells
```

If no legal `emit_through` object can be resolved for an anchor, that anchor
cannot create a clustered group.

Tests:

- PIP/node branch anchor maps to expected net/pin/cell object
- unresolved Tcl object rejects the anchor
- object resolver uses the correct Vivado getter for the object kind
- stable ordering of candidate anchors by seed path segment order and name
- no fallback to broad unrelated objects

## Seam 5: Branch-Based Clustering Algorithm

Implement the pure clustering algorithm from `context.md`.

Input:

```text
failing seed paths sorted by rank
branch evidence per seed path
candidate branch anchors with emit_through objects
N_GROUPS
MAX_GROUP_WIDTH
```

Loop:

```python
uncovered = failing_seed_paths_sorted_by_rank
groups = []

while len(groups) < N_GROUPS and uncovered:
    P = worst ranked path in uncovered
    group = build_group_for_seed(P, uncovered)
    groups.append(group)
    uncovered -= group.covered_seed_paths
```

For each seed path `P`, classify every other uncovered path against each anchor:

```text
contains_anchor
same_through_unknown_branch
same_through_definite_different_branch
missing_through_object
unsupported_relation
```

Pick the anchor deterministically:

```text
largest proven count
tie: largest sum(-slack) over proven paths
tie: largest plausible count
tie: largest sum(-slack) over plausible paths
tie: closest anchor position to the middle of P by timing-path segment order
tie: stable anchor name
```

Admit paths in this order:

```text
1. P itself
2. proven same-branch paths by seed rank
3. plausible same-through unknown-branch paths by seed rank
```

Width handling:

```text
from_set = unique STARTPOINT_PIN values of admitted paths
to_set = unique ENDPOINT_PIN values of admitted paths
group_width = len(from_set) * len(to_set)
```

Skip any companion path that would make `group_width > MAX_GROUP_WIDTH`. If no
companion path fits, emit an exact seed-boundary fallback for `P`.

Tests:

- `PG_AUTO_0` contains the absolute worst failing seed path
- proven overlaps beat plausible-only anchors
- plausible same-through paths are admitted only when branch evidence is unknown
- same-through definite different branch paths are rejected
- missing-through paths are rejected
- width cap is enforced deterministically
- covered paths are removed before the next group
- exact seed-boundary fallback is produced for isolated paths

## Seam 6: Low-Ambiguity Vivado-Object Fallback

Implement the fallback used only when branch evidence cannot produce a usable
branch anchor for the seed path.

Fallback anchors are exact Vivado timing objects from `P`:

```text
ordered nets
ordered pins
ordered cells
```

Do not use this fallback merely because complete branch evidence found no
overlap. In that case, emit an exact seed-boundary group.

Fallback coverage:

```python
covered(anchor) = [
    Q for Q in uncovered
    if anchor in Q.ordered_nets_pins_or_cells
]
```

Use only anchors covering at least two failing seed paths including `P`.

Reject broad control-like objects:

- clock nets/pins
- reset nets/pins
- clock-enable nets/pins
- global-control-looking objects
- global or very-high-fanout objects if fanout evidence is available

Pick deterministically:

```text
largest covered path count
tie: largest sum(-slack) over covered paths
tie: closest anchor position to the middle of P by timing-path object order
tie: stable object name
```

Tests:

- fallback is used when seed branch evidence is unavailable
- fallback is not used when complete branch evidence proves isolation
- control-like anchors are rejected
- deterministic object anchor selection
- exact seed-boundary fallback when no object anchor covers at least two paths

## Seam 7: Generated Tcl And Cheap Resolution

Replace the old exact group Tcl renderer with the new renderer.

Clustered groups emit:

- `get_pins` for covered seed startpoints
- `get_pins` for covered seed endpoints
- `get_nets`, `get_pins`, or `get_cells` for `emit_through`
- one `group_path -from/-through/-to` call per group

Exact seed-boundary fallback groups emit:

- `get_pins` for seed startpoint
- `get_pins` for seed endpoint
- `group_path -from ... -to ...`

Production validation should be cheap:

- resolve FROM non-empty
- resolve TO non-empty
- resolve THROUGH non-empty for clustered groups
- enforce `group_width <= MAX_GROUP_WIDTH`
- reject exact duplicates

Do not use temporary `set_false_path`.

Do not create active `group_path` objects during discovery.

Do not use per-group `report_timing -group` as a required production step.

Tests:

- Tcl generation for a net `emit_through`
- Tcl generation for a pin `emit_through`
- Tcl generation for a cell `emit_through`
- exact seed-boundary fallback Tcl
- empty object resolution failure
- duplicate predicate rejection
- generated Tcl contains only seed-path startpoints/endpoints

## Seam 8: Seed-Path Clustering Benchmark Checkpoint

Wire the new builder in a focused benchmark mode before replacing the full
production extractor.

The benchmark should prove:

- failing seed pool export works on a real DCP
- branch extraction produces resolved or well-diagnosed segment status
- group `PG_AUTO_0` contains the absolute worst failing path
- clustered groups cover only failing seed paths
- exact fallback groups are explicit and marked
- generated Tcl resolves non-empty
- old production exact-selector artifacts are not broken unless this seam is the
  chosen integration point

This is the first end-to-end checkpoint for the new algorithm.

Use small DCPs first:

```text
vexriscv_re-place_2025.1
amd_mini-isp_2025.1
```

Then run `boom_soc_2025.1` after the small case is stable.

## Seam 9: Predicate-Based Representative Paths And Enrichment

Update downstream feature extraction to understand the new group predicate.

In Python RapidWright mapping:

- representative paths are the covered failing seed paths recorded on the group
- include `from_set`, `to_set`, `emit_through`, `match_anchor`, and covered path
  metadata in the mapping payload
- preserve existing route, geometry, fanout, blocker, and pressure evidence
  outputs as much as possible

In cross-group context:

- stop assuming a group has exactly one `first_data_source_pin`
- use covered seed paths, emitted through object, branch resources, route nets,
  and enrichment evidence for overlap

In Java enrichment:

- stop rejecting non-exact group kinds
- consume the new group predicate fields needed for geometry and enrichment
- keep enrichment output shape stable where possible

Tests:

- representative path matching for clustered groups
- representative path matching for exact seed-boundary fallback groups
- RapidWright mapping payload includes all required group objects
- cross-group overlap works for overlapping branch clusters
- Java worker accepts the new group kinds

## Seam 10: Feature Snapshot And Artifact Integration

Integrate the new path-group builder into `extract_feature_evidence`.

Replace the old production sequence:

```text
export critical paths
build exact candidate groups
validate exact selectors
validate generated exact path groups
```

with:

```text
export failing seed pool and timing segments
recover RapidWright branch evidence
build critical-path branch clusters
cheap-resolve generated Tcl objects
write generated group Tcl and metadata
continue RapidWright enrichment, blockers, cross-group context, evidence flags,
and final matrix generation
```

Artifacts should include the new path-group metadata:

- generated groups
- generated Tcl
- seed pool settings
- failing seed count
- seed-pool coverage status
- covered seed paths per group
- admission reasons
- rejection reason samples
- branch extraction status counts
- match-anchor metadata
- emit-through metadata
- no-through fallback metadata
- group width and `MAX_GROUP_WIDTH`

Keep artifact names stable where that reduces downstream churn, but update schema
versions when the contract changes.

Tests:

- feature snapshot schema tests
- final feature matrix projection tests
- one-DCP benchmark smoke
- runtime measurement smoke if available

## Seam 11: Main Controller Loop Integration

Make the runtime/controller path use the new generated path groups.

Required behavior:

- the controller receives candidate group IDs as before
- selected candidate IDs resolve to generated Vivado path-group Tcl for the new
  predicate shape
- scoped optimization can source or emit the generated `group_path` commands
  without relying on old exact selector validation
- no temporary discovery constraints are present in the runtime session
- no DCP reopen is introduced solely for path-group creation
- exact seed-boundary fallback groups remain selectable

Update any action/recipe validation that currently assumes generated Tcl must be
a single-line exact `-from/-to` command.

Tests:

- selected clustered group resolves to new `-from/-through/-to` Tcl
- selected fallback group resolves to `-from/-to` Tcl
- existing runtime loop fake tests pass with the new artifact shape
- controller promotion/rejection behavior remains based on absolute contest Fmax

## Seam 12: Cleanup Old Extraction Code And Config

After the new path-group flow passes benchmark smoke and controller integration,
remove unused old path-group extraction code.

Clean up:

- old exact selector builder code that is no longer called
- old selector validation production path
- old generated exact path-group validation production path
- old Tcl procs used only by exact selector validation
- config fields used only by selector validation
- config fields used only by old path-group report validation
- benchmark CLI flags that only configure removed selector/path-group validation
- schemas and tests that require `exact_startpoint_to_endpoint` as the only
  group kind
- Java checks that reject non-exact group kinds
- documentation claiming there is no `-through` path-group construction

Keep compatibility only where it is still actively used by runtime/controller
inputs. Do not keep legacy fallback branches just to support removed extraction
artifacts.

Tests:

- focused unit tests for the touched modules
- full unit suite
- feature extraction benchmark on one small DCP
- feature extraction benchmark on `boom_soc_2025.1`
- broader public benchmark pass if runtime allows
- controller/runtime smoke

## Benchmark Schedule

Benchmark early and repeatedly:

1. Baseline before edits.
2. After failing seed-pool export.
3. After RapidWright branch extraction.
4. After pure branch-clustering groups and Tcl resolution.
5. After predicate-based representative path matching.
6. After full feature snapshot integration.
7. After main controller integration.
8. After cleanup.

Use one small DCP first. Move to `boom_soc_2025.1` after the small case is
stable. Run the broader public benchmark set only after the new path-group
contract is stable.

## Completion Criteria

The implementation is complete when:

- path-group creation follows the algorithm in `context.md`
- discovery does not mutate Vivado timing constraints
- seed selection uses the failing seed pool sorted by slack
- generated groups cover only failing Vivado seed paths
- `PG_AUTO_0` contains the current absolute worst failing path
- branch evidence is recovered or explicitly diagnosed per timing segment
- clustered groups emit bounded `-from/-through/-to` predicates
- exact seed-boundary fallback groups are explicit and marked
- group width is capped by `MAX_GROUP_WIDTH`
- generated groups can be selected by the main controller loop
- removed old exact selector code is not part of the production path
- feature extraction benchmarks pass with the new group creation flow
