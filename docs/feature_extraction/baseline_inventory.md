# Feature Extraction Baseline Inventory

This is the Chunk 1 baseline for the feature-extraction runtime optimization
work. It records the current production behavior before later chunks remove
old Vivado/Tcl feature-time contracts.

Generated from local code inspection and a real small-design benchmark run on
2026-06-01.

## Production Flow

Current production measurement still builds the full feature result before the
planner receives a feature snapshot:

```text
run_optimizer_loop(...)
  -> _measure(...)
  -> MeasurementProvider.get_current_measurement(...)
  -> FeatureProvider.get_full_production_result(...)
  -> extract_feature_evidence(...)
```

`src/fpl26_agent/runtime/measurement_provider.py` calls
`FeatureProvider.get_full_production_result()` and then runs
`vivado_session.run_fast_gate()` to fill the legacy measurement contract. The
planner-facing features come from `FeatureProvider` projections over the
already-built extraction result; `src/fpl26_agent/planner_boundary/feature_gateway.py`
does not create path groups itself.

The current `src/fpl26_agent/features/extraction.py` pipeline is:

1. `export_failing_seed_pool`: Python calls Vivado/Tcl through
   `export_failing_seed_pool(...)`. Tcl uses `get_timing_paths -setup -group
   <target_clock>`, emits timing scalar properties, `STARTPOINT_PIN`,
   `ENDPOINT_PIN`, and ordered pins from `get_pins -of_objects $path`.
2. `_critical_path_export_from_seed_pool`: Python creates the legacy
   `VivadoCriticalPathExport` shape from the seed pool. This avoids a second
   timing-path query in the current production path but still writes the legacy
   `vivado_critical_paths.json` artifact.
3. `extract_path_group_branches`: Python sends seed paths and checkpoint
   identity to the RapidWright worker. RapidWright resolves adjacent inter-cell
   branch segments, PIPs/nodes, route geometry, and unresolved branch reasons.
4. `resolve_path_group_anchors`: Python materializes
   `BranchAnchorCandidate` objects from RapidWright branch reports. This is
   still eager full-object materialization.
5. `create_path_group_clusters`: Python calls
   `build_lazy_path_groups_with_anchor_resolution(...)`. Despite the lazy name,
   this still accepts the prebuilt anchor list and may call Vivado during
   clustering through `resolve_emit_through_candidate_requests(...)` when a
   candidate batch needs exact get_pins/get_nets/get_cells resolution.
6. `render_generated_path_group_tcl`: Python renders deterministic
   `group_path` Tcl from selected generated group specs.
7. `resolve_generated_path_group_tcl`: Python calls
   `cheap_resolve_generated_path_groups(...)`; Tcl resolves `from_set`,
   `to_set`, and `emit_through` for every emitted group and reports
   `path_group_tcl_resolution`.
8. `validate_seed_clustering_checkpoint`: Python checks that seed ordering,
   generated group count, `PG_AUTO_0` coverage, width cap, generated Tcl, and
   Tcl resolution are consistent.
9. `build_global_context`: Python calls Vivado/Tcl for timing summary and
   utilization, then separately calls Vivado congestion collection. The
   resulting global context carries `vivado_congestion_summary` and an
   `optimization_blockers` placeholder.
10. `enrich_candidate_path_groups`: RapidWright enriches selected groups using
    the candidate mapping payload and receives `vivado_congestion_summary`.
    Python then calls Vivado blocker collection, attaches blocker evidence to
    the RapidWright enrichment report and candidate snapshot, and summarizes it
    into global `optimization_blockers`.
11. `build_cross_group_context`, `add_derived_evidence_flags`,
    `validate_evidence_bundle`: Python validates and augments the final
    evidence model.
12. `build_artifact_payloads`: Python writes the final artifact payload map.
    The benchmark harness then serializes those payloads under the scenario
    `artifacts/` directory.

Data ownership today is mixed:

- Vivado/Tcl owns timing truth, seed path ordered pins, legacy final group
  resolution, global timing summary, utilization, congestion text reporting,
  and blocker/static-property scans.
- RapidWright owns branch extraction and group enrichment, but enrichment still
  consumes Vivado congestion and later receives Vivado blocker evidence.
- Python owns anchor construction, greedy group selection, Tcl rendering,
  artifact/schema assembly, planner-facing view projection, and benchmark
  serialization.

## Call-Site Inventory

| Contract/name | Category | File/function or proc | Current role | Later disposition |
|---|---|---|---|---|
| `path_group_tcl_resolution` | production feature-extraction flow | `src/fpl26_agent/features/extraction.py:674`, `:1020` | Field on `FeatureEvidenceExtractionResult`; stores `GeneratedPathGroupResolutionExport`. | Remove and replace with compact sequential emit-through diagnostic artifact. |
| `path_group_tcl_resolution` | artifact/schema contract | `src/fpl26_agent/features/contracts.py:21`, `:63` | Names `path_group_tcl_resolution.json` and maps it in `FEATURE_EXTRACTION_ARTIFACTS_BY_CONTRACT`. | Remove artifact contract in Chunk 7/9. |
| `path_group_tcl_resolution` | artifact/schema contract | `src/fpl26_agent/features/extraction.py:1467` | Included in schema-contract summary emitted with feature artifacts. | Remove with old resolution artifact. |
| `path_group_tcl_resolution` | compatibility wrapper | `src/fpl26_agent/features/core/bundle.py:19`, `:44` | Preserved in `DesignEvidenceBundle`. | Remove when feature result no longer carries old resolution. |
| `path_group_tcl_resolution` | planner/action/provenance | `src/fpl26_agent/features/core/provider.py:323`, `:328` | Runtime scope view depends on generated Tcl and generated Tcl resolution. | Replace runtime-scope dependency with finalized group specs/commands. |
| `path_group_tcl_resolution` | planner/action/provenance | `src/fpl26_agent/recipes/physopt_portfolio.py:156`, `:247`, `:282`, `:761`, `:768` | Physopt selected-group validation requires `generated_tcl_resolution`; provenance records `path_group_tcl_resolution_statuses`. | Remove old checks/status fields; consume finalized specs/commands. |
| `path_group_tcl_resolution` | schema/artifact contract | `schemas/recipe_provenance.schema.json:242` | Allows `path_group_tcl_resolution_statuses` in physopt provenance. | Remove with physopt generated-group simplification. |
| `path_group_tcl_resolution` | unit/golden/integration test | `tests/unit/test_feature_core_types.py`, `test_feature_provider.py`, `test_physopt_portfolio.py`, `test_equivalence.py`, `test_path_group_stage_wrappers.py` | Tests fixture fields, wrappers, and physopt failure behavior around old resolution. | Rewrite/delete when old contract is removed. |
| `cheap_resolve_generated_path_groups` | production feature-extraction flow | `src/fpl26_agent/features/extraction.py:56`, `:786` | Called once after rendering generated Tcl. | Remove in Chunk 7. |
| `cheap_resolve_generated_path_groups` | production helper | `src/fpl26_agent/features/vivado_path_groups.py:306` | Sources Tcl and calls `fpl26_resolve_generated_path_group_tcl` over all emitted groups. | Replace with single-candidate emit-through exact resolution API. |
| `cheap_resolve_generated_path_groups` | compatibility wrapper | `src/fpl26_agent/features/path_groups/generated_tcl.py:36`, `service.py:7`, `__init__.py:9` | Re-export/wrapper around `vivado_path_groups`. | Delete wrapper clutter when old contract is removed. |
| `cheap_resolve_generated_path_groups` | unit/golden/integration test | `tests/unit/test_path_group_stage_wrappers.py` | Asserts wrapper identity and source shape. | Delete/rewrite as obsolete wrapper coverage. |
| `resolve_emit_through_candidate_requests` | production feature-extraction flow | `src/fpl26_agent/features/path_groups/anchor_resolution.py:518`, `:803` | Called from `build_lazy_path_groups_with_anchor_resolution(...)` to resolve batched candidate handles while clustering. | Remove from clustering in Chunk 5. |
| `resolve_emit_through_candidate_requests` | compatibility wrapper | `src/fpl26_agent/features/path_group_anchor_resolution.py:32`, `:61` | Compatibility re-export of path-group anchor-resolution API. | Delete when wrapper clutter is removed. |
| `resolve_emit_through_candidate_requests` | Tcl/Vivado proc | `tcl/feature_extraction.tcl:744` via Python call at `anchor_resolution.py:815` | Uses `get_pins`, `get_nets`, or `get_cells` to exact-resolve many candidate handles in one request. | Delete in Chunk 5; later exact-resolution is one candidate at a time. |
| `vivado_blocker_report` | production feature-extraction flow | `src/fpl26_agent/features/extraction.py:679`, `:932`, `:940`, `:945`, `:949`, `:1025` | Carries candidate-group blocker report, applies it to snapshot/enrichment, summarizes global blockers. | Delete completely in Chunk 2. |
| `vivado_blocker_report` | production helper | `src/fpl26_agent/features/vivado_blockers.py:26`, `:129`, `:153` | Collects/validates blocker evidence and embeds it in enrichment. | Delete file in Chunk 2. |
| `vivado_blocker_report` | schema/artifact contract | `src/fpl26_agent/features/core/bundle.py:24`, `:53` | Preserved in `DesignEvidenceBundle`. | Remove from bundle/provider types. |
| `vivado_blocker_report` | fixture/test | `tests/unit/test_feature_core_types.py`, `test_feature_provider.py` | Fixture/result-field coverage. | Remove/rewrite when blockers are deleted. |
| `vivado_congestion_summary` | production feature-extraction flow | `src/fpl26_agent/features/extraction.py:820`, `:848`, `:1068` | Collected from Vivado and passed into RapidWright enrichment and artifact validation. | Delete Vivado congestion path in Chunk 3. |
| `vivado_congestion_summary` | production helper | `src/fpl26_agent/features/vivado_congestion.py:33` | Calls `report_design_analysis -congestion -return_string` and parses supported report shapes. | Delete in Chunk 3. |
| `vivado_congestion_summary` | global context/view | `src/fpl26_agent/features/global_context.py:64`; `features/views/global_view.py:77` | Required global context field and projected into LLM global view. | Remove from schemas/views or replace with RapidWright pressure evidence. |
| `vivado_congestion_summary` | RapidWright enrichment contract | `src/fpl26_agent/features/enrichment/rapidwright_mapping.py:199`, `:311`, `:686`; `src/fpl26_agent/sessions/rw_worker_client.py:400`, `:446` | Validated and passed into worker enrichment; overlap strings reference Vivado congestion areas. | Remove from enrichment payload/worker request. |
| `vivado_congestion_summary` | schema/fixture/test | `schemas/global_context.schema.json:13`, `:72`; `tests/evidence_fixtures.py`, several unit tests | Required or fixture-populated global/enrichment evidence. | Remove/replace in Chunk 3. |
| `VivadoCriticalPathRecord` | production timing compatibility | `src/fpl26_agent/features/vivado_timing.py:43`, `:153`, `:699`, `:760` | Legacy critical-path record class/parser/export compatibility. | Remove in Chunk 4 if no non-feature caller still requires it. |
| `VivadoCriticalPathRecord` | production feature-extraction flow | `src/fpl26_agent/features/extraction.py:_critical_path_export_from_seed_pool` | Production derives a `VivadoCriticalPathExport` from seed pool for global context and legacy artifact output. | Replace with timing-truth snapshot shape. |
| `VivadoCriticalPathRecord` | unit/golden/integration test | `tests/unit/test_measurement.py`, `test_measurement_provider.py`, `test_main.py` | Test fixtures construct legacy timing records. | Rewrite to timing-truth/current measurement contract. |
| `vivado_critical_paths.json` | artifact/schema contract | `src/fpl26_agent/features/contracts.py:12`, `:37`, `:57` | Required feature artifact filename/contract. | Remove if no non-feature caller needs duplicate compatibility artifact. |
| `vivado_critical_paths.json` | benchmark/artifact output | `tools/benchmark/runtime_bridge.py:1152` serializes all feature artifacts | Written to benchmark `artifacts/` from production result. | Remove after contract deletion. |
| `vivado_critical_paths.json` | unit/golden/integration test | `tests/unit/test_measurement.py`, `test_main.py` | Fixture artifact key. | Rewrite when timing truth replaces legacy export. |

## Vivado/Tcl Baseline

| Tcl/Vivado path | Current caller | Query/operation | Call frequency today | Scaling behavior |
|---|---|---|---|---|
| `fpl26_export_path_group_seed_pool` in `tcl/feature_extraction.tcl` | `export_failing_seed_pool(...)` during `export_failing_seed_pool` | `get_timing_paths -group <clock> -setup -max_paths <seed_pool_size> -nworst <seed_pool_nworst>`, timing `get_property`, ordered pins from `get_pins -of_objects $path`. | Once per feature extraction. | Scales with requested seed paths and ordered pin limit. Strictly timing truth. |
| `fpl26_resolve_path_group_emit_through_objects` | `resolve_emit_through_candidate_requests(...)` during `create_path_group_clusters` | For each request, chooses `get_pins`, `get_nets`, or `get_cells`, exact-resolves object name, caches unique lookups in Tcl. | Multiple batches while clustering. Small run: 25 requested/unique lookups in the final diagnostic. | Scales with clustering candidate pairs actually sent for Vivado resolution; current code batches up to 16 unique candidates, not just final groups. |
| `fpl26_resolve_generated_path_group_tcl` | `cheap_resolve_generated_path_groups(...)` during `resolve_generated_path_group_tcl` | Resolves every emitted group's `from_set`, `to_set`, and `emit_through`, checks width and duplicate predicates. | Once per feature extraction. | Scales with emitted group count, from/to set sizes, through object resolution, and duplicate predicate checks. The group count is bounded upstream, but the large reference run spent 103.271 s here. |
| `fpl26_collect_global_context_timing` | `collect_baseline_timing(...)` during `build_global_context` | Uses Vivado timing summary properties/reporting for setup/hold summary and clock period. | Once per feature extraction. | Scales as a global timing summary. Timing-truth-adjacent and may remain if exact summary is needed. |
| `fpl26_collect_global_context_utilization` | `collect_physical_pressure(...)` during `build_global_context` | `report_utilization -return_string`, parses LUT/FF/BRAM/DSP/URAM percentages. | Once per feature extraction. | Global report. Non-timing and targeted for deletion. |
| `fpl26_collect_vivado_congestion_report` | `collect_vivado_congestion(...)` after `build_global_context` | `report_design_analysis -congestion -return_string`, parses congestion areas if supported. | Once per feature extraction. | Global report. Non-timing and targeted for deletion. |
| `fpl26_collect_candidate_group_blockers` | `collect_candidate_group_blockers(...)` during `enrich_candidate_path_groups` | For each emitted candidate group, resolves ordered cells/nets with `get_cells`/`get_nets`, then queries properties including `DONT_TOUCH`, `MARK_DEBUG`, `LOCK_PINS`, `IS_LOC_FIXED`, and `IS_BEL_FIXED`; pblock overlap is reported as not collected. | Once per feature extraction when groups exist. | Scales with emitted group count and unique ordered cells/nets per group. Non-timing and targeted for deletion. |
| `fpl26_export_vivado_critical_paths` | `export_vivado_critical_paths(...)` in `vivado_timing.py` | Legacy `get_timing_paths` path export with minimal timing path records. | Present but not called by current `extract_feature_evidence`; production derives the critical export from seed pool. | If called, scales with requested critical paths and ordered pins. Compatibility path targeted for removal. |
| `vivado_session.run_fast_gate()` | `MeasurementProvider.get_current_measurement(...)` after feature extraction | Route/hold/pulse-width fast gate, not part of feature extraction itself. | Once in current measure-only benchmark. | Signoff/measurement coupling. Later target is to decouple pre-planning feature extraction from fast gate. |

Confirmed small-run operation durations from
`tools/benchmark/outputs/20260601T122415607976Z/vexriscv_re-place_2025.1/feature_extraction/logs/feature_operation_timing.json`:

| Operation | Duration (s) |
|---|---:|
| `export_failing_seed_pool` | 3.802986 |
| `extract_path_group_branches` | 0.509639 |
| `resolve_path_group_anchors` | 2.851092 |
| `create_path_group_clusters` | 7.067408 |
| `render_generated_path_group_tcl` | 0.007646 |
| `resolve_generated_path_group_tcl` | 0.627264 |
| `validate_seed_clustering_checkpoint` | 0.078952 |
| `build_global_context` | 0.191940 |
| `enrich_candidate_path_groups` | 2.863452 |
| `build_cross_group_context` | 0.130577 |
| `add_derived_evidence_flags` | 0.127707 |
| `validate_evidence_bundle` | 0.071542 |
| `build_artifact_payloads` | 0.739237 |
| benchmark `write_feature_artifacts` | 0.504017 |

The small run does not prove the large-design cost of any Tcl query. The large
reference run remains the evidence that `resolve_generated_path_group_tcl` can
be expensive even when only a few groups are emitted.

## Planner/LLM Dependency Check

Blocker fields are visible but not required for selecting path groups.

- `FeatureGateway.list_path_groups()` returns `FeatureProvider.get_group_index()`.
  The index projection in `features/views/path_group_index_view.py` includes
  group IDs, group kind, rank, width, anchor kind, through kind, fallback flags,
  and path-group creation metadata. It does not include blocker fields.
- `FeatureGateway.get_most_critical_group_features()` eventually calls
  `build_group_feature_view(...)`. The group detail view includes a projected
  `blockers` object, but `_project_blockers(...)` treats missing blocker
  counts as zero-like projected evidence rather than as a group-selection key.
- `FeatureGateway._known_group_ids()` validates only the group IDs present in
  the path-group index.
- `features/views/global_view.py` projects global `optimization_blockers`, but
  the path-group list and group ID validation do not depend on those values.

Conclusion: blocker evidence can influence a human/LLM if shown in detailed
features, but current planner-boundary selection does not require blockers to
name, list, or select generated groups. No hard dependency was found in
`feature_gateway.py`, `path_group_index_view.py`, or `runtime_scope_view.py`.

## Group Bound Check

Current upstream group emission policy is small and bounded:

- `src/fpl26_agent/features/path_groups/models.py:41` sets `N_GROUPS = 5`.
- `src/fpl26_agent/features/path_groups/models.py:111` sets
  `MAX_GROUP_WIDTH = 512`.
- `extract_feature_evidence(...)` passes `requested_groups=N_GROUPS` and
  `max_group_width=MAX_GROUP_WIDTH` into
  `build_lazy_path_groups_with_anchor_resolution(...)`.
- `PathGroupPredicate.__post_init__` computes
  `group_width = len(from_set) * len(to_set)` and rejects groups above
  `MAX_GROUP_WIDTH`.
- Generated group IDs use the `PG_AUTO_` policy; the current benchmark exposed
  `PG_AUTO_0` through `PG_AUTO_4`.
- `build_path_group_index_view(...)` projects whatever bounded generated groups
  the upstream snapshot contains. It does not add a second hard cap.

This report documents the current upstream policy. Later code should not add a
new hard cap inside validation/resolution; it should validate/finalize whatever
the upstream path-group emission policy emits.

## Small Benchmark Baseline

Dry-run shape check:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --runtime loop --planner null --filter vexriscv_re-place_2025.1 --scenarios feature_extraction --max-dcps 1 --max-iterations 0 --dry-run
```

Dry-run result: succeeded, wrote
`tools/benchmark/outputs/20260601T122359669268Z/`.

Real small-design command, run outside the sandbox:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --filter vexriscv_re-place_2025.1 --scenarios feature_extraction --max-dcps 1 --max-iterations 0 --compile-worker auto
```

Benchmark result:

- Run ID: `20260601T122415607976Z`
- Benchmark ID: `vexriscv_re-place_2025.1`
- Scenario ID: `feature_extraction`
- Status: `succeeded`
- Stop reason: `measure_only`
- Total scenario elapsed: 66.80574870004784 s
- Vivado opens: 1
- RapidWright reloads: 1
- Candidate actions: 0
- Promotions: 0

Outer timeline:

- Vivado startup: 10.175 s
- RapidWright startup: 0.132 s
- `vivado.open_checkpoint`: 33.423 s
- `rapidwright.reload_from`: 1.656 s
- `vivado.fast_gate`: 0.076 s
- `feature_extraction.artifact_writing`: 0.504 s

Feature-extraction baseline:

- Failing seed count: 500
- Requested/generated group count: 5/5
- Candidate snapshot group count: 5
- Current most critical group ID: `PG_AUTO_0`
- `PG_AUTO_0` contains absolute worst seed path: true
- Generated group kinds: all 5 are `critical_path_branch_cluster`
- Exact seed-boundary fallback groups: 0
- Object fallback groups: 0
- Covered seed paths: 427/500
- Max observed group width: 442
- All generated groups passed current cheap Tcl resolution.

Per emitted group:

| Group | Kind | Covered seeds | Width | Contains worst path | No-through fallback | Tcl resolution | Through count |
|---|---|---:|---:|---|---|---|---:|
| `PG_AUTO_0` | `critical_path_branch_cluster` | 215 | 442 | true | false | ok | 1 |
| `PG_AUTO_1` | `critical_path_branch_cluster` | 72 | 40 | false | false | ok | 1 |
| `PG_AUTO_2` | `critical_path_branch_cluster` | 115 | 176 | false | false | ok | 1 |
| `PG_AUTO_3` | `critical_path_branch_cluster` | 22 | 16 | false | false | ok | 1 |
| `PG_AUTO_4` | `critical_path_branch_cluster` | 3 | 3 | false | false | ok | 1 |

Emit-through / anchor resolution baseline:

- Raw/materialized anchors: 3,318
- Usable anchors: 3,318
- Candidate emit-through references: 3,318
- Unique Vivado emit-through lookups recorded in current lazy diagnostic: 25
- Resolved unique emit-through lookups: 25
- Unresolved/ambiguous unique emit-through lookups: 0/0
- Candidate pairs before semantic dedup: 3,365
- Candidate pairs after semantic dedup: 3,365
- Candidate pairs scored: 3,279
- Resolution failed pairs: 0

Branch and mapping caveats observed in the benchmark:

- RapidWright branch extraction requested 3,371 segments and resolved 3,068.
- 303 branch segments were unresolved with reason `source_pin_unresolved`.
- RapidWright mapping summary reported 130 unresolved pins across selected
  groups, with zero unresolved cells and zero unresolved nets.
- These are not fixed in Chunk 1 because this prompt is a baseline/inventory
  seam, but they are important baseline facts for later correctness checks.

Final feature matrix shape:

- Top-level keys: `candidate_path_group_snapshot`, `global_context`
- `candidate_path_group_snapshot.candidate_path_groups`: 5 groups
- `global_context` projected keys include `analysis_scope`,
  `baseline_timing`, `critical_sample_distribution`,
  `optimization_blockers`, `physical_pressure`, and
  `vivado_congestion_summary`

Artifact paths inspected:

- `tools/benchmark/outputs/20260601T122415607976Z/vexriscv_re-place_2025.1/feature_extraction/summary.json`
- `tools/benchmark/outputs/20260601T122415607976Z/vexriscv_re-place_2025.1/feature_extraction/logs/timeline.md`
- `tools/benchmark/outputs/20260601T122415607976Z/vexriscv_re-place_2025.1/feature_extraction/logs/feature_operation_timing.json`
- `tools/benchmark/outputs/20260601T122415607976Z/vexriscv_re-place_2025.1/feature_extraction/artifacts/path_group_seed_pool_export.json`
- `tools/benchmark/outputs/20260601T122415607976Z/vexriscv_re-place_2025.1/feature_extraction/artifacts/path_group_branch_extraction.json`
- `tools/benchmark/outputs/20260601T122415607976Z/vexriscv_re-place_2025.1/feature_extraction/artifacts/path_group_anchor_resolution.json`
- `tools/benchmark/outputs/20260601T122415607976Z/vexriscv_re-place_2025.1/feature_extraction/artifacts/path_group_object_fallback_clusters.json`
- `tools/benchmark/outputs/20260601T122415607976Z/vexriscv_re-place_2025.1/feature_extraction/artifacts/path_group_seed_clustering_checkpoint.json`
- `tools/benchmark/outputs/20260601T122415607976Z/vexriscv_re-place_2025.1/feature_extraction/artifacts/path_group_tcl_resolution.json`
- `tools/benchmark/outputs/20260601T122415607976Z/vexriscv_re-place_2025.1/feature_extraction/artifacts/candidate_path_group_snapshot.json`
- `tools/benchmark/outputs/20260601T122415607976Z/vexriscv_re-place_2025.1/feature_extraction/artifacts/global_context.json`
- `tools/benchmark/outputs/20260601T122415607976Z/vexriscv_re-place_2025.1/feature_extraction/artifacts/rapidwright_mapping_report.json`
- `tools/benchmark/outputs/20260601T122415607976Z/vexriscv_re-place_2025.1/feature_extraction/artifacts/rapidwright_enrichment.json`
- `tools/benchmark/outputs/20260601T122415607976Z/vexriscv_re-place_2025.1/feature_extraction/artifacts/final_feature_matrix.json`
- `tools/benchmark/outputs/20260601T122415607976Z/vexriscv_re-place_2025.1/feature_extraction/artifacts/final_feature_extraction.json`
- `tools/benchmark/outputs/20260601T122415607976Z/vexriscv_re-place_2025.1/feature_extraction/artifacts/vivado_critical_paths.json`

## Regression Risks For Later Prompts

Later chunks must preserve these facts while removing expensive Vivado work:

- Path groups are based on shared routed-resource evidence, not arbitrary
  logical grouping.
- `PG_AUTO_0` should contain the absolute worst failing seed path when failing
  seed paths exist.
- `from_set` and `to_set` are derived from Vivado timing seed
  `STARTPOINT_PIN` and `ENDPOINT_PIN`.
- `group_width` is exactly `len(from_set) * len(to_set)` and must stay within
  `MAX_GROUP_WIDTH`.
- Final planner-facing groups are generated before planner action selection.
- The planner-visible group list is bounded by upstream emission policy, not a
  second validation-stage hard cap.
- Clustered groups need a final Vivado-resolvable `emit_through` handle before
  the planner sees them; fallback groups must be exact seed-boundary groups
  with no `-through`.
- Removing blocker fields must not remove the ability to list/select path
  groups.
- Removing Vivado congestion/utilization must not remove RapidWright route
  pressure/fanout/geometry evidence.
- Removing `vivado_critical_paths.json` must leave measurement and global
  timing/critical-sample evidence with a single timing-truth source.
