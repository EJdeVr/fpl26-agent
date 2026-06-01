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