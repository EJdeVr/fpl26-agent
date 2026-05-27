# Path Group Creation Implementation Plan

This plan replaces the old exact startpoint-to-endpoint candidate group builder
with the hourglass path-group creation strategy specified in `context.md`.

The goal is not to rewrite feature extraction broadly. The goal is to change how
candidate path groups are created, then keep the existing downstream feature
snapshot, RapidWright enrichment, cross-group context, blocker collection, and
controller flow working against the new group definition.

Exact algorithm details live in `context.md`. This file lists the implementation
seams and the order in which to land and test them.

## Current Code To Replace

The old model assumes a candidate group is an exact timing startpoint-to-endpoint
selector:

- `src/fpl26_agent/features/candidate_groups.py`
  builds `exact_startpoint_to_endpoint` groups.
- `src/fpl26_agent/features/vivado_path_groups.py`
  emits `group_path -from ... -to ...` without a `-through` anchor.
- `tcl/feature_extraction.tcl`
  exports timing paths with the old query shape and validates generated groups by
  temporarily creating exact path groups.
- `src/fpl26_agent/features/vivado_timing.py`
  owns the old critical-path export and selector-validation calls.
- `src/fpl26_agent/features/rapidwright_mapping.py`
  matches representative paths using exact selector semantics.
- `src/fpl26_agent/features/cross_group.py`
  assumes a group has one selector data source.
- `java/rw_worker/.../CandidateGroupFeatureService.java`
  rejects any group kind except `exact_startpoint_to_endpoint`.
- runtime/controller path-group selection currently relies on
  `generated_group_path_tcl` and the old path-group validation result.

These are the intended touch points. Avoid unrelated feature extraction changes.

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

This seam changes no code.

## Seam 1: New Path Group Data Model

Add a new path-group creation module, for example:

```text
src/fpl26_agent/features/path_group_creation.py
```

Introduce pure Python data structures for the new predicate:

- path group name
- seed path identity and timing metadata
- launch frontier
- capture frontier
- central signature type
- central signature names
- central signature count
- `no_through_fallback`
- `group_kind`
- `group_width`
- seed-pool metadata
- search budget metadata
- generated Tcl metadata

This seam should not call Vivado or RapidWright.

Unit tests should cover:

- software covered-path checks
- no-through fallback coverage checks
- deterministic central-signature list handling
- deterministic duplicate identity
- merged launch/capture candidate admission under `MAX_GROUP_WIDTH`
- generated group IDs and names are stable

## Seam 2: Seed Pool And Legal Boundary Export

Replace the old timing export used for group creation with the fixed seed-pool
query described in `context.md`.

The Tcl layer should export:

- seed pool timing paths
- ordered seed path pins, nets, and cells
- seed startpoint and endpoint
- seed timing properties
- `LEGAL_STARTPOINT_NAMES`
- `LEGAL_ENDPOINT_NAMES`

The seed pool query must use:

```text
get_timing_paths -setup
  -max_paths SEED_POOL_SIZE
  -nworst SEED_POOL_NWORST
  -unique_pins
  -sort_by slack
  -no_report_unconstrained
```

Include `-group $target_group` when a target Vivado timing group is known.

Do not introduce per-candidate timing validation. Legal boundary export is a
cheap object inventory, not `get_timing_paths` or `report_timing` per candidate.

Tests:

- parser test for the new Tcl records
- unit test that the exported seed pool preserves slack order
- benchmark smoke that only exports the seed pool and legal boundary sets

## Seam 3: Software Masking Over The Fixed Seed Pool

Implement seed selection from the fixed pool:

1. Walk seed-pool paths in slack order.
2. Skip paths covered by previously finalized predicates.
3. Use the first uncovered path as the next seed.
4. Stop when `N_GROUPS` is reached or the seed pool is fully covered.

Coverage must match `context.md`:

- normal group: startpoint in launch frontier, endpoint in capture frontier,
  path contains any central signature
- no-through fallback group: startpoint in launch frontier and endpoint in
  capture frontier

Short-circuit the coverage check by testing startpoint and endpoint before
checking path pins/nets/cells.

Tests:

- covered and uncovered paths in the same critical region
- multiple hourglass groups in the same region
- seed-pool fully covered before five groups
- no-through fallback coverage

## Seam 4: Central Signature Selection

Implement the deterministic central signature selector from `context.md`.

Required behavior:

- prefer the middle internal seed-path data net
- otherwise use the middle internal seed-path data pin
- keep the central signature set homogeneous: all nets or all pins
- filter out seed boundaries and clock/reset/CE/global-control-like objects
- if no valid internal signature exists, use the first resolvable seed-path data
  net or pin, even if endpoint-adjacent
- if that also fails, create the exact seed-boundary no-through fallback group

Implement the controlled widening rule:

- default signature count is one
- if group width is still one after discovery/admission, retry once with up to
  three adjacent signatures of the same object kind
- the retry receives fresh reverse and forward search budgets
- if the retry still has width one, accept it as isolated

Tests:

- odd and even length ordered data net lists
- net-preferred behavior
- pin fallback behavior
- conservative control-object filtering
- three-signature widening set construction
- no-through fallback metadata

## Seam 5: Seed-Only Real Benchmark

Before RapidWright frontier discovery exists, wire the new builder in seed-only
mode:

```text
launch_frontier = {seed_sp}
capture_frontier = {seed_ep}
central_signature_set = selected seed signature set
```

Emit normal `-from/-through/-to` groups when a signature exists, and emit the
rare `-from/-to` no-through fallback only when required.

Run the feature extraction benchmark here. This should catch:

- Vivado object-name escaping bugs
- generated Tcl shape bugs
- object resolution bugs
- artifact schema drift
- software masking mistakes
- downstream assumptions that still require exact selectors

This is the first end-to-end checkpoint.

## Seam 6: Generated Tcl And Cheap Resolution

Replace the old exact group Tcl renderer with the new renderer.

Normal groups emit:

- `get_pins` for launch frontier
- `get_pins` for capture frontier
- `get_nets` or `get_pins` for homogeneous central signature sets
- one `group_path` call per central signature, all with the same group name

No-through fallback groups emit only:

- `get_pins` for seed startpoint
- `get_pins` for seed endpoint
- `group_path -from ... -to ...`

Production validation should be cheap:

- resolve FROM non-empty
- resolve TO non-empty
- resolve every THROUGH object for normal groups
- enforce `group_width <= MAX_GROUP_WIDTH`
- reject exact duplicates

Do not use temporary `set_false_path`.

Do not create active `group_path` objects during discovery.

Do not use per-group `report_timing -group` as a required production step.

Tests:

- Tcl generation for one net signature
- Tcl generation for three net signatures
- Tcl generation for pin signatures
- no-through fallback Tcl
- empty object resolution failure
- duplicate predicate rejection

## Seam 7: RapidWright Frontier Discovery RPC

Add a focused RapidWright worker request for frontier discovery. Keep it separate
from existing feature enrichment.

Request payload:

- seed startpoint
- seed endpoint
- central signature set
- central signature type
- legal startpoint names
- legal endpoint names
- search work budget

Response payload:

- launch candidates with object name, graph hops, and witness signature
- capture candidates with object name, graph hops, and witness signature
- reverse budget exhausted flag
- forward budget exhausted flag
- diagnostics for unresolved or skipped structural boundaries

Traversal behavior must follow `context.md`:

- central net reverse starts from driver/source side
- central net forward starts from sink/load side
- central output pin reverse starts through owning cell inputs
- central output pin forward starts through driven net/load side
- central input pin reverse starts through driving net/source side
- central input pin forward starts through owning cell output side
- stop traversal at structural timing boundaries
- never return arbitrary internal cutoff nodes

Tests:

- Java/unit-level payload parsing and validation
- Python client request/response validation
- small synthetic graph behavior if practical
- real benchmark after the RPC is wired, even before widening is tuned

## Seam 8: Candidate Validation And Frontier Admission

Connect RapidWright discovery to Python admission.

For every non-seed launch candidate require:

- structural launch boundary
- name in `LEGAL_STARTPOINT_NAMES`
- Vivado object resolves
- bounded witness to at least one central signature

For every non-seed capture candidate require:

- structural capture boundary
- name in `LEGAL_ENDPOINT_NAMES`
- Vivado object resolves
- bounded witness from at least one central signature

Then build one merged candidate list and admit under `MAX_GROUP_WIDTH` exactly as
specified in `context.md`.

Tests:

- launch/capture side interleaving is deterministic
- rejected candidate does not reject the whole group
- width cap is enforced
- candidates are ordered by hops, side, then stable name
- seed boundaries are always retained

## Seam 9: Predicate-Based Representative Paths

Update downstream feature extraction to understand the new predicate.

In Python RapidWright mapping:

- match representative paths by launch frontier, capture frontier, and any
  central signature
- for no-through fallback groups, match by launch/capture only
- include launch, capture, and central signature objects in the required mapping
  payload
- preserve existing route, geometry, fanout, blocker, and pressure evidence
  outputs as much as possible

In cross-group context:

- stop assuming a group has exactly one `first_data_source_pin`
- use launch frontier, capture frontier, central signatures, route nets, and
  enrichment evidence for overlap

In Java enrichment:

- stop rejecting non-exact group kinds
- consume the new group predicate fields needed for geometry and enrichment
- keep enrichment output shape stable where possible

Tests:

- representative path matching for normal groups
- representative path matching for no-through fallback groups
- RapidWright mapping payload includes all required frontier/signature objects
- cross-group overlap still works for overlapping same-region groups
- Java worker accepts the new group kind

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
export seed pool and legal boundary sets
build hourglass path-group predicates
cheap-resolve generated Tcl objects
write generated group Tcl and metadata
continue RapidWright enrichment, blockers, cross-group context, evidence flags,
and final matrix generation
```

Artifacts should include the new path-group metadata:

- generated groups
- generated Tcl
- seed pool settings
- seed-pool coverage status
- search budget settings and exhaustion flags
- central signature metadata
- no-through fallback metadata
- frontier counts and group width

Keep artifact names stable where that reduces downstream churn, but update schema
versions when the contract changes.

Tests:

- feature snapshot schema tests
- final feature matrix projection tests
- benchmark one-DCP smoke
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

Update any action/recipe validation that currently assumes generated Tcl must be
a single-line exact `-from/-to` command.

Tests:

- selected candidate group resolves to new group Tcl
- multiple `group_path` calls with the same name are accepted for multi-signature
  groups
- no-through fallback selection works
- existing runtime loop fake tests pass with the new artifact shape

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

- full unit suite
- feature extraction benchmark on one small DCP
- feature extraction benchmark on `boom_soc_2025.1`
- broader public benchmark pass if runtime allows
- controller/runtime smoke

## Benchmark Schedule

Benchmark early and repeatedly:

1. Baseline before edits.
2. After seed-pool export.
3. After seed-only `-from/-through/-to` groups.
4. After Tcl rendering and cheap resolution.
5. After RapidWright frontier discovery.
6. After predicate-based representative path matching.
7. After main controller integration.
8. After cleanup.

Use one small DCP first. Move to `boom_soc_2025.1` after the small case is
stable. Run the broader public benchmark set only after the new path-group
contract is stable.

## Completion Criteria

The implementation is complete when:

- path-group creation follows the algorithm in `context.md`
- discovery does not mutate Vivado timing constraints
- seed selection uses software masking over a fixed seed pool
- normal groups emit bounded `-from/-through/-to` predicates
- no-through fallback groups are rare, explicit, and marked in metadata
- launch/capture frontiers are admitted under `MAX_GROUP_WIDTH`
- RapidWright frontier discovery respects `SEARCH_WORK_BUDGET`
- generated groups can be selected by the main controller loop
- removed old exact selector code is not part of the production path
- feature extraction benchmarks pass with the new group creation flow
