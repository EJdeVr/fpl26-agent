# Final path group creation strategy

This document specifies only how automatic Vivado path groups are created for
feature extraction and later `phys_opt_design -path_groups` actions.

The final strategy is critical-path clustering:

```text
top failing Vivado timing paths
-> recover per-net physical branch evidence with RapidWright
-> choose the worst uncovered seed path
-> find the best shared bottleneck on that seed path
-> emit a Vivado path group covering only failing seed paths through that bottleneck
-> fall back to an exact seed path when no shared bottleneck is proven or plausible
-> repeat
```

The algorithm must not discover broad timing neighborhoods. It must not add
nearby paths merely because they share physical area, congestion, route pressure,
or approximate structural context. Structure is used only to answer this
question:

```text
Which failing Vivado seed paths share the same bottleneck?
```

The extractor should normally create up to five path groups. `PG_AUTO_0` must
contain the current absolute worst failing setup path when any failing paths are
available.

## Core principles

Path groups are built only from actual failing Vivado seed paths:

```text
No broad frontier discovery.
No launch/capture expansion beyond failing seed-path boundaries.
No arbitrary structural neighborhood.
No per-candidate timing validation.
No temporary timing-constraint mutation during discovery.
```

The seed pool is the entire universe for path-group construction. A generated
group may cover one seed path or multiple seed paths, but every covered path must
come from the failing seed pool.

RapidWright physical evidence may explain why paths are grouped, but Vivado
timing paths define which paths currently matter. The controller promotes only
improvements to the absolute contest-clock Fmax, so the first action group should
remain anchored to the absolute worst path.

## Final abstraction

There are two group kinds.

### Clustered bottleneck group

A clustered group represents two or more failing seed paths that share a
bottleneck anchor.

Internal representation:

```text
PG_AUTO_i =
    seed path P
  + match_anchor physical branch evidence
  + emit_through Vivado object
  + covered failing seed paths
  + startpoints of covered seed paths
  + endpoints of covered seed paths
```

Tcl form:

```tcl
group_path -name PG_AUTO_i \
  -from    $from_set_i \
  -through $emit_through_i \
  -to      $to_set_i
```

`match_anchor` is the physical resource used to prove or explain the cluster. It
may be a PIP, node, or branch resource recovered from RapidWright.

`emit_through` is the legal Vivado object used in Tcl. It must be tied to the
chosen physical anchor and is normally a precise pin, a net, or a cell.

Branch resources are matching evidence. They are not assumed to be directly
legal `group_path -through` objects.

### Exact seed-boundary fallback

If no meaningful shared bottleneck is available for a seed path, emit a
single-path group:

```tcl
group_path -name PG_AUTO_i \
  -from $seed_startpoint \
  -to   $seed_endpoint
```

Mark:

```text
group_kind = exact_seed_boundary
no_through_fallback = true
covered_seed_count = 1
emit_through = null
match_anchor = null
```

This fallback is valid and expected. If the absolute worst path has no shared
branch/resource overlap with any other failing seed path, optimizing it by
itself is usually the cleanest group.

## Core parameters

Recommended starting values:

```text
N_GROUPS = 5
SEED_POOL_SIZE = 100
SEED_POOL_NWORST = 100
MAX_GROUP_WIDTH = 512
```

`SEED_POOL_NWORST` should equal `SEED_POOL_SIZE` so Vivado does not diversify
away from the absolute worst paths by limiting paths per endpoint too tightly.

The main width budget is:

```text
group_width = |from_set| * |to_set|
group_width <= MAX_GROUP_WIDTH
```

Do not add separate core knobs for:

```text
launch frontier count
capture frontier count
physical radius
hierarchy escape
generic traversal depth
large central window size
```

This strategy replaces frontier discovery with direct seed-path clustering.
Route-branch extraction may use implementation budgets, but those budgets should
bound branch recovery work, not define wider path-group membership.

## Seed pool

Export the absolute worst failing setup paths for the target timing context:

```tcl
set seed_pool [get_timing_paths \
  -setup \
  -group $target_group \
  -max_paths $SEED_POOL_SIZE \
  -nworst $SEED_POOL_NWORST \
  -unique_pins \
  -sort_by slack \
  -slack_lesser_than 0.0 \
  -no_report_unconstrained]
```

If the exact Vivado version or command wrapper makes `-slack_lesser_than 0.0`
awkward, export the same sorted pool without that option and filter paths with
`slack < 0.0` in Python.

If no target Vivado timing group is known, omit `-group`. In the contest flow,
the target is normally the contest clock/path group such as:

```text
clk_fpl26contest
```

AMD UG835 semantics to preserve:

```text
-max_paths with -sort_by slack limits the total returned path count.
-nworst limits the number of paths returned to each endpoint.
-unique_pins returns at most one path per unique pin set.
```

With:

```text
SEED_POOL_SIZE = 100
SEED_POOL_NWORST = 100
```

the query asks for up to 100 failing setup paths sorted by slack, with no
intentional endpoint-diversity cap below the total seed-pool size.

## Seed path evidence

For every seed path, export or preserve at least:

```text
path_id
path rank
slack
requirement
datapath delay
net delay
logic delay
logic levels
STARTPOINT_PIN
ENDPOINT_PIN
ordered pins
ordered cells
ordered nets
per-net source pin
per-net sink pin
first data source pin
capture data pin
```

The current `VivadoCriticalPathRecord` shape already carries much of this
evidence. The key addition for branch clustering is that each timing net segment
must identify:

```text
net N
timing source pin S
timing sink pin T
```

For a segment such as:

```text
cell_a/Q -> net_x -> cell_b/D
```

the branch extractor needs:

```text
net name: net_x
source pin: cell_a/Q
sink pin: cell_b/D
```

The path-level startpoint and endpoint define where the whole timing path begins
and ends. The per-net source/sink pairs define which physical branch of each
timing net the path uses.

## RapidWright branch extraction

RapidWright stores the implemented design and routed net resources. It does not
store Vivado timing paths as first-class objects.

For each routed net, use this mental model:

```text
one source
  -> routed tree/trie of wires/PIPs/nodes
      -> many sink leaves
```

For a one-source/one-sink net, the route tree is effectively the route path. For
a high-fanout net, the full net route is a shared tree. A timing path uses only
the branch from the net source to the timing sink.

Therefore, for each timing net segment:

```text
Vivado gives: net N, timing source pin S, timing sink pin T
RapidWright gives: routed resources for net N
Branch extraction derives: physical branch from S to T
```

### Preferred primitive

The preferred RapidWright primitive is:

```java
DesignTools.getConnectionPIPs(SitePinInst sinkPin)
```

RapidWright documents this helper as finding the essential PIPs connecting a
sink pin to its source. It is close to the branch signature needed for a timing
path segment.

Do not call it naively for repeated sinks on the same net if that becomes a hot
loop. The source shape scans the net PIPs to build a reverse end-node map, then
walks from the sink node back toward the source node:

```text
for each PIP in net.getPIPs():
    reverse_map[pip.end_node] = pip

current = sink_connected_node
while current != source_connected_node:
    pip = reverse_map[current]
    branch.add(pip)
    current = pip.start_node
```

Approximate cost without caching:

```text
O(number of PIPs in net) + O(length of sink branch)
```

This is not a whole-device graph search and it avoids source-side expansion
through every high-fanout branch. High fanout still matters because large nets
have many PIPs, so repeated branch extraction for the same net should be cached.

### Required cache

Use a per-net cache:

```text
net_name -> source connected node
net_name -> reverse endNode -> PIP map
net_name -> optional route-tree diagnostics
```

Then each sink branch query can be:

```text
sink node -> parent PIP -> parent node -> ... -> source node
```

Cache branch results by:

```text
(net_name, source_pin_name, sink_pin_name)
```

or by the most precise resolved RapidWright identities available.

Cache lifetime is one path-group discovery pass, not one emitted path group.
Build the cache once for the fixed failing seed pool and reuse it while creating
all groups from that pool. Discard it before any optimization step that can
mutate placement or routing, before loading a different DCP, or before reusing a
different RapidWright `Design` instance.

### Fallback branch recovery

If `DesignTools.getConnectionPIPs` is unavailable or insufficient for a case,
use documented routed-net data:

```text
NetTools.getNodeTrees(net)
or
net.getPIPs() with a manual reverse adjacency map
```

Manual route recovery must remain scoped to one routed net. It must not search
the whole design graph.

### Branch status

For each timing net segment, record:

```text
branch_status = resolved | unresolved
```

If unresolved, record a specific reason:

```text
sink_pin_unresolved
source_pin_unresolved
net_unresolved
no_pips
source_unresolved
sink_unresolved
disconnected
site_internal_only
budget_limited
unsupported_route_shape
```

Resolved branch resources should be serialized deterministically, for example:

```text
PIP names
node names, if useful
net name
source pin
sink pin
segment index on the Vivado timing path
```

## Branch anchors

A branch anchor is a physical resource on the current seed path that can be used
to test overlap with other failing seed paths.

Possible anchor identities:

```text
PIP
node
ordered sequence of PIPs
net segment branch signature
```

Each anchor must be tied to an emitted Vivado object:

```text
match_anchor = physical PIP/node/branch resource
emit_through = legal Vivado net/pin/cell associated with the anchor
```

Prefer `emit_through` objects in this order:

```text
precise timing pin, if available and meaningful
net
cell
```

If no legal `emit_through` can be resolved for the chosen branch anchor, do not
emit a clustered group from that anchor. Use another anchor or exact
seed-boundary fallback.

## Branch relation between a path and an anchor

Given:

```text
seed path P
branch anchor A on P
emit_through(A)
other failing seed path Q
```

Classify `Q` relative to `A`:

```text
contains_anchor
  Q has resolved branch evidence and its branch resources contain A.

same_through_unknown_branch
  Q contains emit_through(A) in its Vivado timing objects, but branch evidence
  for the relevant segment is missing, incomplete, or unresolved.

same_through_definite_different_branch
  Q contains emit_through(A), has resolved comparable branch evidence, and that
  branch does not contain A.

missing_through_object
  Q does not contain emit_through(A) in its ordered nets, pins, or cells.
```

This is the concrete meaning of:

```text
admit exact Vivado-through matches unless evidence proves they do not share it
```

Only failing seed paths are considered. A path is never admitted because it is
physically nearby.

Pseudo-code:

```python
def admit_path(Q, emit_through, branch_anchor):
    if emit_through not in Q.ordered_nets_pins_or_cells:
        return False, "missing_through_object"

    relation = branch_relation(Q, branch_anchor)

    if relation == "contains_anchor":
        return True, "proven_branch_overlap"

    if relation == "same_through_unknown_branch":
        return True, "plausible_same_through_unknown_branch"

    if relation == "same_through_definite_different_branch":
        return False, "same_through_definite_different_branch"

    return False, "unsupported_relation"
```

## Group creation loop

Initialize:

```python
uncovered = failing_seed_paths_sorted_by_rank
groups = []
```

Repeat:

```python
while len(groups) < N_GROUPS and uncovered:
    P = worst ranked path in uncovered
    group = build_group_for_seed(P, uncovered)
    groups.append(group)
    uncovered -= group.covered_seed_paths
```

Stop when:

```text
N_GROUPS groups have been created
or
no failing uncovered seed paths remain
```

If fewer than `N_GROUPS` groups are generated, this is not a failure. It means
the configured failing seed-pool horizon was represented by fewer groups.

Record:

```text
requested_groups
generated_groups
seed_pool_size
seed_pool_nworst
failing_seed_count
seed_pool_covered_by_generated_groups
```

This does not prove no failing paths exist outside the seed pool. It only
describes the configured seed horizon.

## Build one group for seed path P

First use branch evidence from `P`.

If `P` has no usable resolved branch anchors, skip branch clustering and use the
low-ambiguity Vivado-object fallback described below. If that also fails, emit
exact seed-boundary fallback.

For every usable branch anchor `A` on `P`:

```python
proven = []
plausible = []
definite_different = []

for Q in uncovered:
    relation = classify(Q, A)
    if Q is P:
        continue
    if relation == "contains_anchor":
        proven.append(Q)
    elif relation == "same_through_unknown_branch":
        plausible.append(Q)
    elif relation == "same_through_definite_different_branch":
        definite_different.append(Q)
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

Use proven overlap to choose the bottleneck. Plausible same-through paths may be
admitted after the anchor is chosen, but they should not make a weak anchor beat
a stronger proven branch overlap. Plausible count is considered only after
proven-count and proven-slack ties.

If no branch anchor has any proven or plausible companion path, emit an exact
seed-boundary group for `P`.

## Admission order

For a chosen branch anchor:

```text
1. Always include P.
2. Add proven same-branch paths by seed rank.
3. Add plausible same-through unknown-branch paths by seed rank.
```

Do not admit paths with:

```text
missing_through_object
same_through_definite_different_branch
unsupported_relation
```

Each admitted path must record an admission reason:

```text
seed_anchor
proven_branch_overlap
plausible_same_through_unknown_branch
```

Each rejected candidate path may record a rejection reason for diagnostics:

```text
missing_through_object
same_through_definite_different_branch
width_limit
unsupported_relation
```

## Width cap

For any clustered group:

```text
from_set = unique STARTPOINT_PIN values of admitted paths
to_set = unique ENDPOINT_PIN values of admitted paths
group_width = len(from_set) * len(to_set)
```

If adding a path would make:

```text
group_width > MAX_GROUP_WIDTH
```

skip that path and continue to the next path in the same admission tier.

The group must always retain `P`.

Deterministic shrinking order:

```text
keep P
add proven same-branch paths by rank while width fits
then add plausible same-through unknown-branch paths by rank while width fits
```

If no companion path fits, emit exact seed-boundary fallback for `P`.

## Low-ambiguity Vivado-object fallback

This fallback is used only when branch evidence cannot produce a usable branch
anchor for `P`, for example:

```text
P has no resolved branch anchors
all candidate anchors fail legal emit_through resolution
branch extraction is unsupported for the relevant path objects
```

It must not be used merely because complete branch evidence found no overlap.
When complete branch evidence on `P` finds no shared bottleneck, use exact
seed-boundary fallback.

Fallback anchors are exact Vivado timing objects from `P`:

```text
ordered nets
ordered pins
ordered cells
```

Coverage:

```python
covered(anchor) = [
    Q for Q in uncovered
    if anchor in Q.ordered_nets_pins_or_cells
]
```

Use only anchors covering at least two failing seed paths including `P`.

Reject anchors that are obviously broad control-like objects:

```text
clock nets/pins
reset nets/pins
clock-enable nets/pins
global-control-looking objects
global or very-high-fanout objects if fanout evidence is available
```

Pick deterministically:

```text
largest covered path count
tie: largest sum(-slack) over covered paths
tie: closest anchor position to the middle of P by timing-path object order
tie: stable object name
```

If no low-ambiguity anchor covers at least two failing seed paths, emit exact
seed-boundary fallback.

## Generated Tcl

For a clustered group, resolve object sets first:

```tcl
set PG_AUTO_0_FROM [get_pins -quiet {
  <covered seed startpoint pins>
}]

set PG_AUTO_0_TO [get_pins -quiet {
  <covered seed endpoint pins>
}]

set PG_AUTO_0_THROUGH [get_nets -quiet {
  <emit_through net>
}]
```

Then emit:

```tcl
group_path -name PG_AUTO_0 \
  -from    $PG_AUTO_0_FROM \
  -through $PG_AUTO_0_THROUGH \
  -to      $PG_AUTO_0_TO
```

Use the resolver matching the `emit_through` object kind:

```text
net  -> get_nets
pin  -> get_pins
cell -> get_cells
```

For an exact seed-boundary fallback:

```tcl
set PG_AUTO_0_FROM [get_pins -quiet {
  <seed startpoint pin>
}]

set PG_AUTO_0_TO [get_pins -quiet {
  <seed endpoint pin>
}]

group_path -name PG_AUTO_0 \
  -from $PG_AUTO_0_FROM \
  -to   $PG_AUTO_0_TO
```

Do not emit a clustered group unless:

```text
FROM resolves non-empty
TO resolves non-empty
THROUGH resolves non-empty
group_width <= MAX_GROUP_WIDTH
```

Do not emit a fallback group unless:

```text
FROM resolves non-empty
TO resolves non-empty
```

## Metadata

For each group, save:

```text
group name
group kind
seed path id
seed rank
seed slack
seed startpoint
seed endpoint
covered seed path ids
covered seed count
from_set
to_set
group_width
configured MAX_GROUP_WIDTH
seed pool size
seed pool nworst
seed pool failing path count
no_through_fallback flag
match_anchor kind
match_anchor physical resource names
emit_through object kind
emit_through object name
emit_through resolver kind
branch extraction source
branch resolution status counts
unknown branch count
definite different branch count
admission reason per covered path
rejection reason samples, capped
```

For every covered path entry, record:

```text
path id
rank
slack
startpoint
endpoint
admission_reason
branch_overlap_status
emit_through_present
```

Do not store inferred cause labels as part of path group creation. The group
metadata should describe evidence and decisions, not claim root cause.

## Sanity checks

Before finalizing a group:

```text
covered seed paths are all from the failing seed pool
seed path P is included
from_set is non-empty
to_set is non-empty
group_width == len(from_set) * len(to_set)
group_width <= MAX_GROUP_WIDTH
clustered groups have non-empty emit_through
fallback groups have no_through_fallback = true
fallback groups cover exactly one seed path
all emitted Tcl objects resolve non-empty
the group is not an exact duplicate of a previous group
```

A group is an exact duplicate if it has the same:

```text
group_kind
seed startpoint
seed endpoint
covered seed path ids
from_set
to_set
emit_through object kind
emit_through object name
no_through_fallback flag
```

Overlap is allowed. Same-region groups are allowed. Only exact duplicates are
rejected.

## Behavior intentionally out of scope

This strategy intentionally does not do these things:

```text
discover launch/capture frontiers from a central object
admit non-seed boundaries
group non-failing paths
use nearby physical resources as path-group membership evidence
use temporary set_false_path during discovery
create active group_path objects during discovery
run report_timing per candidate boundary
infer semantic root-cause labels
```

Additional physical or LLM context may still be generated elsewhere in feature
extraction, but it must not expand the membership of generated path groups
beyond the failing seed-path clustering rules in this document.
