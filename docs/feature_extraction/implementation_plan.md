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