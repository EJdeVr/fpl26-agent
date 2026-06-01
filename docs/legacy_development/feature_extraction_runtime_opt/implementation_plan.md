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
