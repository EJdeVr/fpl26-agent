# Final path group creation strategy

This document specifies only how automatic Vivado path groups are created.

The extractor should create approximately five path groups representing the most
critical local timing neighborhoods in an already routed design.

Each generated group should be:

- seeded by an actual Vivado setup timing path
- centered on internal object(s) from that seed path
- bounded by legal launch and capture timing boundaries
- larger than one exact timing path when the design provides real neighboring
  evidence
- small enough to avoid becoming a broad source/destination product

The extractor should not mutate timing constraints during discovery. In
particular, it should not use temporary `set_false_path` constraints to hide
previously discovered groups.

## Final abstraction

Each path group has this shape:

```text
PG_AUTO_i =
    bounded launch frontier
  + small central seed-path signature set
  + bounded capture frontier
```

In Tcl form:

```tcl
group_path -name PG_AUTO_i \
  -from    $launch_frontier_i \
  -through $central_signature_i \
  -to      $capture_frontier_i
```

If the central signature set contains more than one object, emit repeated
`group_path` commands with the same group name:

```tcl
foreach sig $central_signature_set_i {
  group_path -name PG_AUTO_i \
    -from    $launch_frontier_i \
    -through $sig \
    -to      $capture_frontier_i
}
```

Multiple `-through` objects are OR-like:

```text
paths through sig0 OR sig1 OR sig2
```

They are not an ordered AND-chain. For that reason, the signature set is tightly
capped.

Normal generated groups have:

```text
-from
-through
-to
```

There is one rare exception. If no meaningful `-through` object can be resolved
from the seed path, emit an exact seed-boundary group:

```text
-from
-to
```

and mark:

```text
no_through_fallback = true
group_kind = exact_seed_boundary
central_signature_count = 0
```

No side is ever omitted. If no non-seed boundaries are admitted, the group simply
remains:

```text
seed_sp + central signature set + seed_ep
```

## Core parameters

The core algorithm has two real budgets:

```text
SEARCH_WORK_BUDGET
  Maximum RapidWright graph objects visited per discovery direction.
  Reverse discovery gets one budget.
  Forward discovery gets one budget.

MAX_GROUP_WIDTH
  Maximum final predicate width:
  |launch_frontier| * |capture_frontier| <= MAX_GROUP_WIDTH
```

Recommended starting values:

```text
N_GROUPS = 5
SEARCH_WORK_BUDGET = 2000 graph objects per direction
MAX_GROUP_WIDTH = 256 or 512
```

Seed path discovery uses one fixed critical seed pool:

```text
SEED_POOL_SIZE = 100
SEED_POOL_NWORST = 3
```

The seed pool is used to find up to `N_GROUPS` uncovered seed paths without
mutating Vivado constraints. If fewer than `N_GROUPS` groups cover the full seed
pool, stop early and keep those groups.

Do not add separate core knobs for:

```text
launch frontier count
capture frontier count
physical radius
hierarchy escape
traversal depth
large central window size
```

If a future implementation needs one of those, it should be added only after a
measured failure mode.

## Definitions

### Seed path

A seed path is the most critical setup path from the fixed Vivado seed pool that
is not already covered by an earlier generated path-group predicate.

For a timing path `p`:

```tcl
set seed_sp    [get_property STARTPOINT_PIN $p]
set seed_ep    [get_property ENDPOINT_PIN   $p]
set seed_slack [get_property SLACK          $p]

set seed_pins  [get_pins  -quiet -of_objects $p]
set seed_nets  [get_nets  -quiet -of_objects $p]
set seed_cells [get_cells -quiet -of_objects $p]
```

`seed_sp` is the legal launch boundary of the seed path.

`seed_ep` is the legal capture boundary of the seed path.

The seed path is not itself the final abstraction. It is the critical example
from which the local group is derived.

### Legal boundary sets

Vivado should export legal timing boundary names once for the target timing
context:

```text
LEGAL_STARTPOINT_NAMES
LEGAL_ENDPOINT_NAMES
```

This is a cheap object inventory, not per-candidate timing validation. Do not run
`get_timing_paths` or `report_timing` for each candidate boundary.

For a single target clock, the initial implementation can use a simple inventory
such as:

```tcl
set legal_startpoint_pins [get_pins -quiet \
  -of_objects [all_registers -clock $target_clock] \
  -filter {DIRECTION == OUT}]

set legal_endpoint_pins [get_pins -quiet \
  -of_objects [all_registers -clock $target_clock] \
  -filter {DIRECTION == IN}]
```

The exact Tcl may differ for a target clock pair or path group. The important
rule is:

```text
RapidWright discovers structural boundaries.
Vivado boundary-name sets decide timing-context legality.
```

### Central signature set

The central signature set is one or three internal data objects from the seed
path. It must be homogeneous:

```text
all nets
or
all pins
```

Do not mix nets and pins in one central signature set. This keeps generated Tcl
simple and deterministic.

Default:

```text
central_signature_set = { middle internal data net_or_pin }
```

Controlled widening:

```text
if group_width == 1 after discovery/admission:
    retry once with up to 3 adjacent internal seed-path data objects
```

The widened set uses the same object kind as the default signature. If the
default signature is a net, the widened set uses adjacent internal data nets. If
the default signature is a pin, the widened set uses adjacent internal data pins.

The widened set is:

```text
previous internal data object
middle internal data object
next internal data object
```

The maximum central signature count is 3. Do not widen to large cell windows.

If the retry still produces `group_width == 1`, accept the group as an isolated
seed-path group.

#### Data object filter

A seed-path data net or pin is an object from `seed_nets` or `seed_pins` after
removing:

```text
seed_sp
seed_ep
clock pins and clock nets
reset pins and reset nets
clock-enable pins and clock-enable nets
global-control-looking objects
known control pin roles such as C, CLK, R, RST, RESET, CE, CLR, PRE, SET
```

This filter should be conservative. It is better to choose a slightly
endpoint-adjacent data object than to invent a broad control-like signature.

#### Deterministic signature selection

Build the ordered list of internal seed-path data nets.

Remove:

```text
seed startpoint object
seed endpoint object
clock/reset/CE/global-control-looking objects
```

Choose the middle remaining net by seed-path order. If the count is even, choose
the earlier of the two middle nets.

If no valid internal data net exists, repeat the same rule for internal
seed-path data pins.

If no valid internal central signature exists, use the first resolvable
seed-path data net. If none exists, use the first resolvable seed-path data pin,
even if it is endpoint-adjacent.

If that also fails, emit an exact seed-boundary group:

```tcl
group_path -name PG_AUTO_i \
  -from $seed_sp \
  -to   $seed_ep
```

and mark `no_through_fallback = true`.

#### Traversal direction from a central signature

For a central net:

```text
reverse discovery starts from the net driver/source side
forward discovery starts from the net sink/load side
```

For a central output pin:

```text
reverse discovery starts upstream through the owning cell inputs
forward discovery starts through the driven net/load side
```

For a central input pin:

```text
reverse discovery starts through the driving net/source side
forward discovery starts downstream through the owning cell output side
```

For a central signature set, run discovery from each signature and union the
discovered candidates before admission.

The three-signature retry is a fresh discovery attempt. It receives a fresh
reverse `SEARCH_WORK_BUDGET` and a fresh forward `SEARCH_WORK_BUDGET`.

### Launch frontier

The launch frontier is:

```text
launch_frontier = { seed_sp } + admitted non-seed launch candidates
```

Launch candidates are structural launch boundaries found by reverse
RapidWright traversal from the central signature set.

A non-seed launch candidate may be admitted only if:

- it is a structural launch boundary
- its object name is in `LEGAL_STARTPOINT_NAMES`
- it resolves in Vivado
- it has a bounded connectivity witness to at least one central signature
- admitting it keeps `|launch_frontier| * |capture_frontier| <= MAX_GROUP_WIDTH`

### Capture frontier

The capture frontier is:

```text
capture_frontier = { seed_ep } + admitted non-seed capture candidates
```

Capture candidates are structural capture boundaries found by forward
RapidWright traversal from the central signature set.

A non-seed capture candidate may be admitted only if:

- it is a structural capture boundary
- its object name is in `LEGAL_ENDPOINT_NAMES`
- it resolves in Vivado
- it has a bounded connectivity witness from at least one central signature
- admitting it keeps `|launch_frontier| * |capture_frontier| <= MAX_GROUP_WIDTH`

## Software masking

Vivado does not provide a clean exclude-path-group query for
`get_timing_paths`, and a temporary `set_false_path` is not a reliable scoped
undo mechanism for discovery.

Therefore discovery uses software masking:

```text
Keep generated PG predicates in memory.
Query one fixed seed pool of worst timing paths.
Walk that seed pool in slack order.
Skip paths already covered by earlier predicates.
Use each first uncovered path as the next seed until N_GROUPS is reached.
```

Do not create active `group_path` objects during discovery. Write the Tcl
commands only after the path-group predicates are finalized.

### Covered-path test

A candidate timing path is covered by an earlier `PG_AUTO_j` if:

```text
STARTPOINT_PIN is in PG_AUTO_j.launch_frontier
ENDPOINT_PIN is in PG_AUTO_j.capture_frontier
path contains any object in PG_AUTO_j.central_signature_set
```

For a `no_through_fallback` group, the central signature set is empty. In that
case, a candidate timing path is covered if:

```text
STARTPOINT_PIN is in PG_AUTO_j.launch_frontier
ENDPOINT_PIN is in PG_AUTO_j.capture_frontier
```

For the central signature check:

```text
net signature:
  path_nets contains the net

pin signature:
  path_pins contains the pin

cell signature, if ever used:
  path_cells contains the cell
```

Short-circuit the check:

```text
check startpoint membership first
check endpoint membership second
extract/check path objects only if both sides match a previous group
```

## Discovery algorithm

Input:

```text
target timing context
desired group count N, normally 5
legal boundary name sets
```

Output:

```text
groups_auto.xdc
group_features.json or group_features.csv
```

Build the fixed seed pool once. Then walk it in slack order while creating
groups.

For each generated group:

1. Find the next uncovered seed path from that seed pool.
2. Choose the default one-object central signature set.
3. Discover launch/capture candidates from that signature set.
4. Admit candidates under `MAX_GROUP_WIDTH`.
5. If `group_width == 1`, retry once with a three-object adjacent signature set.
6. If the retry still gives `group_width == 1`, keep the isolated group.
7. Store the finalized predicate in memory for software masking.

### Step 0: build the fixed seed pool

Run one Vivado timing query:

```tcl
set seed_pool [get_timing_paths \
  -setup \
  -max_paths $SEED_POOL_SIZE \
  -nworst $SEED_POOL_NWORST \
  -unique_pins \
  -sort_by slack \
  -no_report_unconstrained]
```

If a target Vivado timing group is known, include:

```tcl
-group $target_group
```

AMD UG835 semantics used here:

```text
-max_paths with -sort_by slack limits the total returned path count.
-nworst limits the number of paths returned to each endpoint.
-unique_pins returns at most one path per unique pin set.
```

With the recommended defaults:

```text
SEED_POOL_SIZE = 100
SEED_POOL_NWORST = 3
```

the query returns up to 100 setup seed candidates, sorted by slack, with up to 3
paths per endpoint and unique-pin de-duplication.

### Step 1: find the next uncovered seed path

Walk the fixed seed pool in slack order. The first path not covered by any
previous `PG_AUTO_j` becomes the next seed.

After each group is created, continue walking the same seed pool from the
beginning or from a stored cursor. Skip paths covered by already-created groups.
The first uncovered path becomes the next seed.

Stop when either:

```text
N_GROUPS groups have been created
or
all paths in the seed pool are covered
```

If all seed-pool paths are covered before `N_GROUPS`, this is not a failure. It
means the configured critical seed-pool horizon is already represented by fewer
groups. Record:

```text
requested_groups
generated_groups
seed_pool_size
seed_pool_nworst
seed_pool_covered_by_generated_groups = true
```

This does not prove that no uncovered paths exist beyond the seed pool. It only
means remaining uncovered paths, if any, are outside the configured seed-pool
horizon.

### Step 2: choose central signature set

Choose the default one-object central signature set from the seed path:

```text
{ middle internal data net_or_pin }
```

If no valid internal central signature exists, use the first resolvable
seed-path data net or data pin, even if it is endpoint-adjacent.

If that also fails, create an exact seed-boundary group with:

```text
central_signature_set = {}
no_through_fallback = true
group_kind = exact_seed_boundary
```

For `no_through_fallback` groups, skip Steps 3 through 6 and emit only
`-from seed_sp -to seed_ep`.

### Step 3: discover candidates

Initialize:

```text
launch_candidates = { seed_sp }
capture_candidates = { seed_ep }
```

Reverse discovery:

```text
walk backward through combinational connectivity from each central signature
when a structural launch boundary is reached:
    record it as a launch candidate
    do not traverse past it
stop when traversal is complete or SEARCH_WORK_BUDGET is exhausted
```

Forward discovery:

```text
walk forward through combinational connectivity from each central signature
when a structural capture boundary is reached:
    record it as a capture candidate
    do not traverse past it
stop when traversal is complete or SEARCH_WORK_BUDGET is exhausted
```

Never return an arbitrary internal cutoff node as a frontier candidate.

### Step 4: validate candidates

Keep a non-seed launch candidate only if:

```text
structural launch boundary
name in LEGAL_STARTPOINT_NAMES
Vivado object resolves
connectivity witness to at least one central signature
```

Keep a non-seed capture candidate only if:

```text
structural capture boundary
name in LEGAL_ENDPOINT_NAMES
Vivado object resolves
connectivity witness from at least one central signature
```

### Step 5: admit candidates

Initialize final frontiers:

```text
L = { seed_sp }
C = { seed_ep }
```

Build one merged list of proven non-seed launch and capture candidates.

Order the merged list by:

1. fewer graph hops to/from the central signature set
2. side, with launch before capture as the fixed tie-break
3. stable object-name order

One graph hop is one traversed edge in the RapidWright connectivity graph used
by the implementation. The same graph representation must be used for reverse
and forward discovery so this ordering remains deterministic.

Process the list once.

Adding one launch candidate costs:

```text
|C|
```

Adding one capture candidate costs:

```text
|L|
```

Admit a candidate only if the resulting width satisfies:

```text
|L| * |C| <= MAX_GROUP_WIDTH
```

If a candidate does not fit, skip it and continue to the next candidate.

Final frontiers:

```text
launch_frontier = L
capture_frontier = C
group_width = |L| * |C|
```

### Step 6: retry if the center was too private

If `group_width > 1`, keep the group.

If `group_width == 1`, retry Steps 3 through 5 once with the three-object
adjacent central signature set:

```text
previous internal data object
middle internal data object
next internal data object
```

If the widened retry still gives `group_width == 1`, keep the group as an
isolated seed-path group.

The retry is a new discovery attempt. It receives a fresh reverse
`SEARCH_WORK_BUDGET` and a fresh forward `SEARCH_WORK_BUDGET`.

## Generated Tcl

For each finalized group, write Tcl like:

```tcl
set PG_AUTO_0_FROM [get_pins -quiet {
  <launch frontier pins>
}]

set PG_AUTO_0_TO [get_pins -quiet {
  <capture frontier pins>
}]

set PG_AUTO_0_THROUGH [get_nets -quiet {
  <central net signature 0>
}]

group_path -name PG_AUTO_0 \
  -from    $PG_AUTO_0_FROM \
  -through $PG_AUTO_0_THROUGH \
  -to      $PG_AUTO_0_TO
```

For multiple central signatures:

```tcl
foreach sig $PG_AUTO_0_THROUGH {
  group_path -name PG_AUTO_0 \
    -from    $PG_AUTO_0_FROM \
    -through $sig \
    -to      $PG_AUTO_0_TO
}
```

Use `get_pins` instead of `get_nets` when the central signature set contains
pins.

For a `no_through_fallback` group:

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

Do not emit a normal group unless `FROM`, `TO`, and every `THROUGH` object
resolve non-empty. Do not emit a `no_through_fallback` group unless `FROM` and
`TO` resolve non-empty.

## Metadata

For each group, save:

```text
group name
seed slack
seed startpoint
seed endpoint
central signature type
central signature object names
central signature count
group kind
no_through_fallback flag
whether the three-signature retry was used
launch frontier count
capture frontier count
group width
configured MAX_GROUP_WIDTH
configured SEARCH_WORK_BUDGET
seed pool size
seed pool nworst
seed pool covered by generated groups flag
reverse search budget exhausted flag
forward search budget exhausted flag
selected launch/capture object names
raw Vivado timing properties for the seed path
```

Do not store inferred cause labels as part of path group creation.

## Sanity checks

Before writing a group:

```text
launch frontier is non-empty
capture frontier is non-empty
central signature set is non-empty unless no_through_fallback is true
all non-seed launch objects are in LEGAL_STARTPOINT_NAMES
all non-seed capture objects are in LEGAL_ENDPOINT_NAMES
all emitted Tcl objects resolve
|launch_frontier| * |capture_frontier| <= MAX_GROUP_WIDTH
the group is not an exact duplicate of a previous group
```

A group is an exact duplicate if it has the same:

```text
seed startpoint
seed endpoint
central signature set
launch frontier
capture frontier
```

Overlap is allowed. Same-region groups are allowed. Only exact duplicates are
rejected.
