# Feature Extraction Runtime Optimization Context

This document defines the planned feature-extraction change for path-group seed
creation. It is intentionally concrete: what is changing, why it is changing,
where the new logic should live, what old logic must be removed, and how each
implementation chunk must prove equivalence before the next chunk starts.

The core problem is the current Vivado detailed timing-path extraction. On
`boom_soc_2025.1`, a split diagnostic showed:

```text
open_checkpoint:                  97.079 s
get_timing_paths_only:             68.066 s
full detailed path record emit:   330.608 s
total split diagnostic:           500.025 s
```

A second diagnostic that kept Vivado only for timing-path selection, required
timing properties, and ordered pins showed:

```text
open_checkpoint:                 100.021 s
get_timing_paths_only:            63.097 s
minimal path record emit:          7.203 s
total minimal diagnostic:        178.812 s
```

The minimal diagnostic still emitted 500 path records and 28,158 ordered pins.
The measured detail-phase speedup was about 45.9x. This proves that the
runtime problem is not Vivado timing-path ordering or ordered-pin extraction.
The expensive part is the old detailed Vivado work around `get_cells`,
`get_nets`, `get_nets -segments`, branch-pair scanning, repeated property
queries, and optional timing context.

## Target Ownership

The clean target is not to replace Vivado timing with RapidWright. Vivado
remains the timing oracle. RapidWright becomes the owner of physical branch
resolution.

Target flow:

```text
Vivado:
  get_timing_paths
  get path timing properties
  get ordered_pins only

Python:
  package seed paths

RapidWright Java:
  derive ordered_cells
  derive net/source/sink branch records
  resolve PIPs/nodes
  return branch extraction report

Python:
  build anchors and path groups using the same overlap logic
```

## What Must Stay In Vivado

Vivado must still own:

- `get_timing_paths`: exact failing setup path selection, slack ordering, and
  endpoint selection.
- Required timing-path properties:
  - `SLACK`
  - `REQUIREMENT`
  - `DATAPATH_DELAY`
  - `DATAPATH_NET_DELAY`
  - `DATAPATH_LOGIC_DELAY`
  - `LOGIC_LEVELS`
  - `GROUP`
  - `STARTPOINT_PIN`
  - `ENDPOINT_PIN`
- `get_pins -of_objects $path`: ordered logical datapath pins.

Reason: Vivado timing-path objects carry timing truth and path order.
RapidWright does not replace Vivado timing analysis or exact Vivado
timing-path ordering. AMD documents `get_timing_paths` as returning timing path
objects, and timing-path objects can be queried for ordered path pins/cells/nets
with Tcl object commands.

Do not try to make RapidWright find the critical timing paths.

## What Moves To RapidWright

The current expensive Tcl branch extraction loop in `tcl/feature_extraction.tcl`
should move to Java/RapidWright.

Today, for every timing path, Vivado does:

```text
get_pins -of_objects $path
get_cells -of_objects $path
for adjacent pin pairs:
  get_property DIRECTION
  get_nets -of_objects $pin
  sometimes get_nets -segments -of_objects $pin
  get_property NAME repeatedly
```

This should be replaced by:

```text
Vivado exports:
  path_rank
  slack/timing metrics
  startpoint/endpoints
  ordered_pins

RapidWright derives:
  ordered_cells
  ordered_nets
  net_source_pins
  net_sink_pins
  first_data_source_pin
  capture_data_pin
  branch_extraction_* diagnostics
  RapidWright PIP/node branch details
```

RapidWright can do this because the Java worker already uses the relevant DCP
APIs:

- Map Vivado logical pin name `cell/pin` to `Cell` with `design.getCell(...)`.
- Map logical pin to physical/site pin with `Cell.getSitePinFromLogicalPin(...)`,
  `getPhysicalPinMapping(...)`, `getSiteWireNameFromLogicalPin(...)`, and
  `getAllCorrespondingSitePinNames(...)`.
- Get the physical net from `SitePinInst.getNet()`.
- Use `Net.getPins()`, `Net.getSource()`, `Net.getSinkPins()`, and
  `Net.getPIPs()` for routed resources.
- Walk route PIPs/nodes with the existing `PathGroupBranchExtractionService` /
  `RoutedNetGraph` style.

This preserves the current overlap algorithm because every seed path still
receives branch extraction. The change is only who resolves branch records.

## Current Algorithm Constraint

Do not skip seed paths.

The current grouping code is overlap-based. It compares uncovered seed paths by
physical branch anchors and emit-through object membership. Therefore:

- Every selected failing seed path remains in the seed pool.
- Every seed path with branch records must participate in RapidWright branch
  extraction.
- The optimization is not to process fewer seed paths.
- The optimization is to process the same seed paths without asking Vivado to
  resolve branch nets/source/sink pins.

The previous idea of "lazy hydrating only representative paths" is not valid for
the current grouping algorithm. Group membership depends on branch overlap and
emit-through membership before representative paths are selected.

## Concrete Runtime Targets

### Target 1: Minimal Vivado Seed Export

Replace production seed-pool detailed records with minimal records:

```text
path_rank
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

Remove these from Vivado seed records:

```text
ordered_cells from get_cells
ordered_nets
net_source_pins
net_sink_pins
first_data_source_pin
capture_data_pin
branch_extraction
evidence_limits.branch_records
optional clock context unless still proven necessary
```

### Target 2: Remove Repeated Tcl Property Scans

Current Tcl calls `list_property $path` in required-property validation and again
inside optional property lookup. For 500 paths this creates thousands of
property-list scans.

Replacement target:

- Validate required properties by direct `catch {get_property PROP $path}`.
- Optional properties, if any remain, should also use direct `catch get_property`.
- Fetch any optional value once per path.

This is low risk, but it is secondary to moving branch resolution.

### Target 3: Derive Ordered Cells

Stop calling `get_cells -of_objects $path` in Vivado production seed export.

Derive `ordered_cells` from `ordered_pins` by taking the prefix before the last
slash and preserving first occurrence order. This must be parity-checked against
old Vivado `get_cells -of_objects $path` on `amd_mini-isp_2025.1` before it is
trusted in production.

### Target 4: Move Adjacent-Pair Branch Resolution To RapidWright

The old Tcl branch resolution should be replaced by a Java worker request like:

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

Java then:

- iterates adjacent pin pairs,
- skips same-cell logical arcs,
- maps both logical pins to `SitePinInst`,
- determines source/sink by physical pin direction and net source/sink relation,
- resolves the shared/routed net from `SitePinInst.getNet()` and `Net.getPins()`,
- walks branch PIPs/nodes using existing route-walk logic,
- emits `rapidwright_path_group_branch_extraction_v1` compatible branch evidence.

## Where The New Logic Should Live

Use the existing boundaries, but change ownership cleanly.

### `tcl/feature_extraction.tcl`

Keep:

- `get_timing_paths`
- timing property extraction
- `get_pins -of_objects $path`
- status-line encoding helpers still needed by minimal export

Remove after production switch:

- Vivado branch-pair scanning
- `get_nets` / `get_nets -segments` branch resolution
- Vivado branch extraction diagnostics
- Vivado branch-record evidence limits
- stale optional clock-context fields if they no longer have production use

### `src/fpl26_agent/features/vivado_timing.py`

Update:

- `VivadoCriticalPathRecord`
- seed-pool parser
- seed-pool validation
- `to_dict()` output

The record should represent minimal Vivado seed path facts, not physical branch
facts. Do not keep old fields for "legacy fallback" or diagnostics.

### `src/fpl26_agent/features/path_group_branch_extraction.py`

Change request payload construction:

- from precomputed `ordered_nets`, `net_source_pins`, `net_sink_pins`
- to `ordered_pins`

The Python boundary should ask the Java worker to derive branch segments from
ordered Vivado timing pins.

### `java/rw_worker/src/main/java/com/fpl26/rw/SeedPathBranchResolver.java`

Add this new class.

It should own:

- adjacent pin-pair scanning,
- same-cell skip,
- logical Vivado pin parsing,
- logical pin to RapidWright `SitePinInst` mapping,
- source/sink orientation,
- net/source/sink branch record derivation,
- deterministic unresolved/ambiguous reason generation.

### `java/rw_worker/src/main/java/com/fpl26/rw/PathGroupBranchExtractionService.java`

Keep this class as the RPC owner for `extract_path_group_seed_branches`.

It should:

- parse the request,
- call `SeedPathBranchResolver`,
- reuse existing route-walk code,
- emit the branch extraction JSON response.

It should not grow into a mixed parser/resolver/route-walk dumping ground.

### Optional Shared Java Helper

Add a small helper such as `RapidWrightPinResolver.java` only if it clearly
reduces duplicated pin mapping across:

- `CandidateGroupMapper`
- `RouteBranchFeatureService`
- `PathGroupBranchExtractionService`
- new `SeedPathBranchResolver`

Do not add a broad cache or abstraction unless the implementation proves it is
needed.

## Reusable Code

Reuse:

- `PathGroupBranchExtractionService` route walking, cache metrics, response JSON
  pattern, and unresolved segment reporting.
- Java pin mapping patterns from:
  - `CandidateGroupMapper`
  - `RouteBranchFeatureService`
  - `PathGroupBranchExtractionService`
- `RoutedNetGraph` and `BranchWalk` style logic already present in Java.
- Python `build_branch_anchor_candidates(...)`.
- Python `build_lazy_path_groups_with_anchor_resolution(...)`.

Create:

- `SeedPathBranchResolver.java`
- new request parsing for ordered-pin seed paths
- focused parity diagnostics under `tools/feature_extraction/tmp`
- focused tests for minimal seed export parsing and RapidWright branch resolver
  output shape

## Stale Code To Remove

Remove completely after the new production path is proven:

```text
fpl26_feature_branch_extraction_for_path
fpl26_feature_branch_records_for_path
fpl26_feature_branch_net_for_pair
fpl26_feature_net_name_candidates_for_pin
fpl26_feature_common_net_names
fpl26_feature_reset_net_name_cache
```

Also remove:

- Vivado branch extraction fields from seed-path records.
- Vivado branch-record evidence limits.
- Python compatibility handling for old Vivado branch fields.
- Tests that exist only to protect old Vivado branch extraction behavior.
- Any benchmark checks that require the old fields in
  `path_group_seed_pool_export.json`.

Do not leave a legacy detailed Vivado extraction fallback. If the new
RapidWright branch resolver cannot resolve a branch, it should emit deterministic
unresolved branch evidence. It must not silently call old Tcl.

## Benchmark Impact

`tools/benchmark` should already mirror production when it runs through the
runtime loop and `FeatureProvider`. It should not get its own branch extraction
path and should not call tmp scripts.

Expected benchmark updates:

- Stop expecting old branch fields in `path_group_seed_pool_export.json`.
- Move branch-evidence checks to `path_group_branch_extraction.json` and final
  candidate-group evidence.
- Keep checks for:
  - path group count,
  - covered/uncovered seed IDs,
  - generated Tcl resolution status,
  - unresolved RapidWright branch counts,
  - final feature matrix/extraction presence,
  - no Java exceptions,
  - no stale fallback.

Fields likely removed from seed-pool artifacts:

```text
ordered_cells
ordered_nets
net_source_pins
net_sink_pins
first_data_source_pin
capture_data_pin
branch_extraction
evidence_limits.branch_records
startpoint_clock
endpoint_clock
setup_clock_skew_ns
clock_uncertainty_ns
clock_pessimism_ns
```

Some of these may reappear in final candidate evidence or RapidWright branch
reports if they remain useful. They should not remain in the Vivado seed-pool
artifact just to preserve old shape.

## Caveats

- RapidWright `Net.getName()` may not always equal the Vivado hierarchical
  segment name previously selected by `get_nets -segments`.
- Logical-to-site-pin mapping can be ambiguous for LUTs, macros, alternate pin
  mappings, constants, and site-wire cases.
- Adjacent timing pins inside the same cell are logical arcs and should remain
  skipped.
- Some branches may have no routed PIPs or unresolved site pins. These must
  produce deterministic unresolved reasons, not fallback Tcl.
- Derived ordered cells must be parity-checked against old Vivado
  `get_cells -of_objects $path` on `amd_mini-isp_2025.1`.
- Vivado remains the timing/signoff oracle. RapidWright is a DCP physical-design
  analysis helper here.

## Implementation Chunks

Each chunk must end with artifact-based proof. Passing tests are not enough.
Intermediate benchmarks and parity diagnostics should use
`amd_mini-isp_2025.1`. Final verification must include `boom_soc_2025.1`.

Real Vivado/RapidWright benchmark runs must be requested outside restrictive
sandboxes.

### Chunk 1: Baseline And Parity Fixtures

Goal: capture current behavior before changing algorithms.

Implement:

- Add or keep diagnostic scripts only under `tools/feature_extraction/tmp`.
- Run a baseline `tools/benchmark` feature-only benchmark on
  `amd_mini-isp_2025.1`.
- Save debug artifacts, especially:
  - `path_group_seed_pool_export.json`
  - `path_group_branch_extraction.json`
  - generated path-group Tcl/resolution artifacts
  - `final_feature_matrix.json`
  - `final_feature_extraction.json`
- Add a tmp comparison script that can compare old Vivado detailed seed export
  against future outputs.

Prove before moving on:

- `tools/benchmark` feature-only succeeds on `amd_mini-isp_2025.1`.
- Baseline has non-empty seed paths, branch extraction, path groups, and final
  feature artifacts.
- Record exact:
  - path group count,
  - covered seed path IDs,
  - uncovered seed path IDs,
  - generated Vivado path group names,
  - unresolved branch counts,
  - candidate group IDs.
- No generated benchmark artifacts are committed.

### Chunk 2: Minimal Vivado Seed Export

Goal: prove the minimal Vivado record is equivalent for timing identity and
ordered-pin facts before touching production.

Implement:

- Create a tmp script that exports:
  - timing scalars,
  - timing start/end pins,
  - `ordered_pins`.
- In the script or comparison helper, derive `ordered_cells` from `ordered_pins`.
- Compare against old full Vivado detailed export on `amd_mini-isp_2025.1`.
- Do not switch production yet, except for small pure helpers if needed.

Prove before moving on:

- Same `queried_path_count`.
- Same `path_rank`, `slack_ns`, `timing_startpoint_pin`, and
  `timing_endpoint_pin` per path.
- Derived `ordered_cells` approximately equals old `get_cells -of_objects $path`
  output.
- Any mismatch is classified as:
  - same-cell duplicate behavior,
  - hierarchy naming difference,
  - or real semantic difference.
- Runtime is lower than old full detail extraction.
- If ordered-cell parity is poor, stop and do not move cell derivation into
  production.

### Chunk 3: RapidWright Branch Resolver Prototype

Goal: prove RapidWright can recreate the old Vivado branch triples from
`ordered_pins`.

Implement:

- Add Java service/prototype class, likely `SeedPathBranchResolver.java`.
- Add a tmp RPC or diagnostic path that takes minimal seed records and emits:
  - `ordered_nets`,
  - `net_source_pins`,
  - `net_sink_pins`,
  - unresolved reasons,
  - `first_data_source_pin`,
  - `capture_data_pin`.
- Reuse existing Java pin mapping and route-walk code.
- Keep production path unchanged.

Prove before moving on:

- On `amd_mini-isp_2025.1`, compare old Vivado branch triples to
  RapidWright-derived triples.
- Per path, prove:
  - same or explainable net count,
  - same source/sink pin names where resolvable,
  - deterministic unresolved reasons,
  - low unresolved rate.
- RapidWright branch resolver emits enough branch records for every seed path
  that contributes to path-group creation.
- No stale fallback to Vivado branch extraction exists in the prototype.
- If RapidWright net names differ, prove generated Tcl can still resolve
  downstream objects or define the exact normalization required before moving
  on.

### Chunk 4: Production Path Switch

Goal: make production use minimal Vivado plus RapidWright branch derivation.

Implement:

- Update `tcl/feature_extraction.tcl` production seed export to emit minimal
  path records only.
- Update `src/fpl26_agent/features/vivado_timing.py` models and parsers.
- Update `src/fpl26_agent/features/path_group_branch_extraction.py` request
  payload to send `ordered_pins`.
- Update `PathGroupBranchExtractionService` to call `SeedPathBranchResolver`
  before route walking.
- Update downstream Python to read branch fields from the RapidWright output,
  not Vivado seed records.
- Remove production references to old Vivado `ordered_nets`,
  `net_source_pins`, and `net_sink_pins` fields.

Prove before moving on:

- Focused Python unit tests pass for:
  - Vivado timing parser,
  - branch extraction validators,
  - path group creation,
  - RapidWright mapping,
  - benchmark runtime bridge.
- Java worker compiles.
- `tools/benchmark` feature-only on `amd_mini-isp_2025.1` succeeds through the
  production runtime path.
- Compare against Chunk 1 baseline:
  - same candidate group count,
  - same generated Vivado path group names,
  - same or explained covered seed path IDs,
  - generated Tcl resolves,
  - final feature artifacts validate.
- No benchmark code calls tmp scripts.

### Chunk 5: Delete Old Logic And Stress Verify

Goal: remove stale Vivado branch extraction completely and prove the new
production path holds.

Implement:

- Delete old Tcl procedures for:
  - Vivado branch-pair scanning,
  - `get_nets` / `get_nets -segments` branch resolution,
  - Vivado branch extraction diagnostics,
  - branch-record evidence limits from Vivado seed export.
- Delete Python compatibility fields/tests that expected old Vivado branch
  records.
- Update `tools/benchmark` only where it expected old debug fields.
- Keep tmp scripts if useful, but ensure production never calls old logic.

Prove before done:

- `rg` shows no production path calls old detailed Vivado branch extraction.
- Unit tests pass.
- Java worker compiles.
- `tools/benchmark` feature-only succeeds on:
  - `amd_mini-isp_2025.1`
  - `boom_soc_2025.1`
- `boom_soc_2025.1` no longer times out at seed-pool creation.
- Benchmark debug artifacts show:
  - seed pool has minimal Vivado fields,
  - branch extraction has RapidWright-derived branch evidence,
  - unresolved branch counts are explicit,
  - path groups are created,
  - `final_feature_matrix.json` and `final_feature_extraction.json` are
    non-empty.
- Any output differences from baseline are documented as expected ownership or
  name-source changes, not silent behavior drift.

## Completion Rule

Do not move from one chunk to the next on "tests passed" alone. Each chunk must
prove with real artifacts that path-group creation still has meaningful branch
overlap evidence and that generated Tcl still resolves through the production
path.
