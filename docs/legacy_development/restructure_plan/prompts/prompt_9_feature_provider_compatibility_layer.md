Prompt 9

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Add the Phase 9 `FeatureProvider` compatibility layer for production feature extraction.

This prompt corresponds to Phase 9 in:

```text
docs/restructure_plan/implementation_plan.md
```

Phase 9 introduces the public provider API that callers can ask by intent, while still delegating to the existing production extraction pipeline, wrappers, and view modules. This is a boundary cleanup and compatibility layer, not a feature-extraction algorithm rewrite.

The provider must expose global features, path-group index, most-critical group features, one-group features, overlap views, runtime scope, seed pool/path-group evidence access, and a compact planning-context helper where the prior view modules make that practical.

Do not implement the real in-memory stage cache, `MeasurementProvider`, planner-boundary request/response modules, action gateway, runtime-loop migration, rejected-candidate cache reuse, diagnostics policy, Java worker splits, LLM JSON schemas, or an LLM client in this prompt.

## Required Reading

Read these files before changing code:

- `AGENTS.md`
  - Repository operating rules, runtime invariants, planner/action boundaries, benchmark expectations, docs policy, artifact retention rules, and real-tool benchmark requirements.
- `docs/restructure_plan/implementation_plan.md`
  - Use Phase 9 as this prompt's implementation boundary and acceptance criteria.
- `docs/restructure_plan/context.md`
  - Overall restructure context. For this prompt, focus on the target production stack, target module shape, `FeatureProvider` API, lazy stage graph intent, lifecycle-aware design-state constraints, previous-attempt overlay constraints, runtime integration direction, artifact/diagnostics discipline, planner-boundary non-goals, Phase 9 acceptance criteria, and non-goals.
- `docs/restructure_plan/current_state_inventory.md`
  - Phase 0 baseline and caller inventory. If this file is missing, the prompt sequence is out of order; stop and report that Phase 0 has not been completed.
- Existing Phase 1 through Phase 8 code:
  - `src/fpl26_agent/features/core/`
  - `src/fpl26_agent/features/views/`
  - `src/fpl26_agent/features/path_groups/`
  - `src/fpl26_agent/features/artifacts/`
  - `src/fpl26_agent/features/enrichment/`
  - If prior phase modules are missing, stop and report which prior phase appears missing. Do not compensate by rebuilding all earlier phases inside this prompt.

Inspect these current implementation files only as needed:

- `src/fpl26_agent/features/extraction.py`
  - Existing `extract_feature_evidence(...)` signature, `FeatureEvidenceExtractionConfig`, `EvidenceFeatureSnapshot`, `FeatureEvidenceExtractionResult`, `final_feature_matrix_from_snapshot(...)`, production call order, artifact keys, and result fields.
- `src/fpl26_agent/features/core/bundle.py`
  - Typed evidence containers added in Phase 1. Use existing bundle types if they exist; do not invent a second evidence model.
- `src/fpl26_agent/features/core/design_state.py`
  - Lifecycle-derived design-state type and fingerprint helpers from Phase 1. Use them only where the provider can do so without taking over lifecycle authority.
- `src/fpl26_agent/features/core/pipeline.py`
  - If prior phases factored the extraction pipeline here, use it as the provider's production pipeline entry point. If not, the provider may call the existing `extract_feature_evidence(...)` entry point.
- `src/fpl26_agent/features/views/global_view.py`
  - Global feature view builder.
- `src/fpl26_agent/features/views/path_group_index_view.py`
  - Path-group index view and most-critical group view builders.
- `src/fpl26_agent/features/views/group_view.py`
  - Per-group feature view builder.
- `src/fpl26_agent/features/views/overlap_view.py`
  - Pair-overlap and overlap-summary view builders.
- `src/fpl26_agent/features/views/runtime_scope_view.py`
  - Runtime scope view if an earlier phase already added it. If this file does not exist, this prompt may create the minimal runtime-scope view needed by the provider.
- `src/fpl26_agent/features/views/planning_view.py`
  - Planning-context view helpers if an earlier phase already added them. If this file does not exist, this prompt may add a small provider-side request/response helper, but not a planner-boundary package.
- `src/fpl26_agent/features/path_groups/generated_tcl.py`
  - Generated Tcl rendering/resolution wrapper and existing return objects.
- `src/fpl26_agent/features/path_groups/service.py`
  - Existing path-group orchestration facade, if useful for provider delegation.
- `src/fpl26_agent/features/llm_matrix.py`
  - Compatibility wrapper for final matrix projection. Do not break it.
- `src/fpl26_agent/runtime/measurement.py`
  - Current direct caller of `extract_feature_evidence(...)`. Read to understand compatibility requirements only. Do not migrate it to `FeatureProvider`; Phase 11 owns measurement-provider work.
- `src/fpl26_agent/planning/base.py` and `src/fpl26_agent/planning/scripted.py`
  - Current `PlanningRequest.feature_snapshot` compatibility shape and scripted planner use of `candidate_path_group_snapshot.current_most_critical_group_id`. Do not migrate planning code in this prompt.
- Relevant tests:
  - Existing feature view tests from Phases 2 and 3.
  - Existing path-group wrapper tests from Phases 5 through 8.
  - `tests/unit/test_feature_snapshot_pipeline.py`
  - `tests/unit/test_measurement.py`
  - `tests/unit/test_runtime_loop_fake.py`
  - `tests/golden/test_feature_snapshot_schema.py`
  - `tests/golden/test_feature_snapshot_determinism.py`
- Benchmark entry points:
  - `tools/benchmark/run_recipe_portfolio_benchmark.py`
  - `tools/benchmark/manifest.py`
  - `tools/benchmark/runtime_bridge.py`
  - `tools/feature_extraction/feature_extraction_benchmark.py`

Use `rg` to find any additional direct imports of:

```text
extract_feature_evidence
FeatureEvidenceExtractionResult
EvidenceFeatureSnapshot
final_feature_matrix_from_snapshot
build_global_feature_view
build_path_group_index_view
build_most_critical_path_group_view
build_group_feature_view
build_overlap_summary_view
build_pair_overlap_view
runtime_scope
```

Keep the context set focused. Do not inspect or edit broad unrelated runtime, action, recipe, checkpoint, Java, or DCP-loading code unless a narrow import compatibility issue requires it.

## Relevant Context From The Restructure Plan

The restructure is a boundary cleanup, not an algorithm rewrite. Preserve:

- current path-group creation semantics,
- current Vivado and RapidWright evidence semantics,
- current physopt recipe behavior,
- current action registry and promotion-gate authority,
- current checkpoint/lifecycle ownership model,
- current contest-clock Fmax calculation,
- current benchmark ability to exercise production behavior.

The runtime/controller owns execution. Feature and planner-boundary modules are services it uses; they are not above the runtime loop in the execution authority hierarchy.

Runtime execution path:

```text
RuntimeLoop
  -> MeasurementProvider / FeatureProvider
  -> PlannerBoundary / ActionGateway
  -> ActionRegistry
  -> Recipes
  -> Vivado / RapidWright sessions
```

External planner request path:

```text
PlannerBoundary
  -> FeatureProvider
  -> ActionGateway
       -> ActionRegistry
       -> RuntimeLoop execution path
```

The planner boundary is not an LLM integration phase. It is a Python request boundary that scripted planners, benchmarks, and a later LLM adapter can all use. Actual LLM JSON schemas, LLM client integration, and prompt policy are outside this restructure plan.

The target module shape includes:

```text
src/fpl26_agent/features/core/
  provider.py          # FeatureProvider: lazy cached public API
  pipeline.py          # stage orchestration, no artifact-writing policy
  bundle.py            # typed DesignEvidenceBundle and stage outputs
  cache.py             # later prompt
  design_state.py      # lifecycle-derived FeatureDesignState
  validation.py        # bundle and stage invariants

src/fpl26_agent/features/views/
  global_view.py       # compact global feature view
  group_view.py        # one path-group feature view
  overlap_view.py      # pair and summary overlap views
  runtime_scope_view.py# runtime path-group Tcl/scope view
  planning_view.py     # combines requested planner-facing views only
```

The central feature interface should be a lazy provider. Callers ask for information by intent. They should not know whether the result was computed or reused.

Suggested provider API from `context.md`:

```python
class FeatureProvider:
    def get_seed_pool(self) -> SeedPoolEvidence: ...
    def get_path_groups(self) -> PathGroupSet: ...
    def get_global_features(self) -> GlobalFeatureView: ...
    def get_group_index(self) -> PathGroupIndexView: ...
    def get_group_features(self, group_id: str) -> GroupFeatureView: ...
    def get_most_critical_group_features(self) -> GroupFeatureView | None: ...
    def get_overlap_features(
        self,
        left_group_id: str,
        right_group_id: str,
    ) -> OverlapFeatureView: ...
    def get_overlap_summary(self) -> OverlapSummaryView: ...
    def get_runtime_scope(self, group_ids: Sequence[str]) -> RuntimeScopeView: ...
    def get_planning_context(
        self,
        request: FeatureViewRequest,
    ) -> FeatureViewResponse: ...
```

The long-term lazy stage graph is:

```text
seed_pool
  -> branch_extraction
  -> anchor_resolution
  -> path_groups
  -> generated_tcl
  -> tcl_resolution

seed_pool
  -> base_global_features

path_groups + generated_tcl + seed_pool
  -> group_mapping
  -> group_features[group_id]

global_features + group_features[group_id]
  -> congestion/pressure overlap[group_id]

group_features[left] + group_features[right]
  -> cross_group_overlap[left,right]

path_groups + generated_tcl + tcl_resolution
  -> runtime_scope[group_ids]
```

Phase 9 does not need to implement true per-stage laziness. It may compute the existing full production evidence result on first use and memoize that result inside the provider instance. That gives callers the provider boundary now without changing extraction semantics. The real stage cache and cross-request cache keys are Phase 10.

Lifecycle remains the design-state authority. `CheckpointLifecycle` tracks generation ID, durable best checkpoint, Vivado clean-best/candidate/unknown state, RapidWright clean-best/candidate/unknown state, current candidate handle, and checkpoint identity. Do not invent a parallel design-state authority. If `FeatureDesignState` from Phase 1 is useful, construct it only from lifecycle/tool state or explicit checkpoint identity already available to the extraction call. Do not bypass lifecycle readiness checks or add cache behavior that can serve stale RapidWright-dependent evidence.

Previous attempts are planner overlay data, not design-feature identity. Current extraction may still accept `previous_attempts` to preserve the legacy `global_context.previous_attempts` shape. This prompt must not build a cache key from previous attempts or implement rejected-candidate reuse; Phases 10, 11, and 15 own those changes.

Generated Tcl may be needed internally by runtime scope execution. It should live in the runtime-scope view/cache, not in the default planning feature view. Default global, group, index, and overlap views must stay compact and must not expose raw Tcl or bulky debug fields.

Production code should compute and return only the information needed by its caller. Do not add logs, timers, Java dumps, raw Tcl dumps, raw worker payloads, full critical path dumps, or debug artifacts merely because the provider boundary makes them easy to expose. Run-level diagnostics policy belongs to later phases.

Phase 9 requirements are:

- Add `features/core/provider.py`.
- Initially delegate to the existing pipeline and wrappers.
- Expose methods for global features, path groups, most-critical group, per-group features, overlap, and runtime scope.
- Keep `extract_feature_evidence(...)` as the legacy wrapper.

Phase 9 acceptance criteria are:

- `FeatureProvider` can serve all documented feature/view methods.
- `extract_feature_evidence(...)` delegates through the provider or shares the same pipeline without output drift.
- Existing feature extraction and runtime tests pass.
- Provider callers do not need to know whether evidence was computed or reused.

## Required Behavior

### Add `FeatureProvider`

Create:

```text
src/fpl26_agent/features/core/provider.py
```

Add exports in `src/fpl26_agent/features/core/__init__.py` only if that package already exposes Phase 1 core types. Avoid creating import cycles.

The provider should be a small compatibility facade over the production extraction pipeline. Use a class named `FeatureProvider`. A dataclass is fine if it keeps the implementation simple.

The constructor should accept the same production inputs needed to call feature extraction today:

```python
benchmark_id: str
iteration: int
target_clock: str
checkpoint_identity: CheckpointIdentity
vivado_session: Any
rw_worker: Any
config: FeatureEvidenceExtractionConfig | None = None
previous_attempts: Sequence[Mapping[str, Any]] = ()
vivado_congestion_report_path: str | Path | None = None
timeline: Any | None = None
```

If prior phases introduced a cleaner pipeline configuration object, use it, but keep construction compatible with the arguments above. Do not require callers to have a `RuntimeContext`, `CheckpointLifecycle`, `MeasurementProvider`, or planner-boundary request object in Phase 9.

The provider may memoize the full production result within the provider instance:

- The first method that needs production evidence computes it.
- Later methods on the same provider reuse it.
- Do not add a cross-provider or stage-level cache. That belongs to Phase 10.
- Do not make `previous_attempts` part of a persistent design cache. In Phase 9 it is simply input passed through to the existing extraction compatibility path.

Provide clear error types or reuse existing projection errors for invalid requests. Unknown group IDs, stale `current_most_critical_group_id`, unavailable overlap pairs, and malformed extraction results must fail clearly. Do not silently select the first group.

### Delegate To Existing Production Extraction

Use the existing production pipeline exactly once per uncached provider result. There are two acceptable structures:

1. `FeatureProvider` calls the existing `extract_feature_evidence(...)` function and `extract_feature_evidence(...)` remains the stable public compatibility entry point.
2. `extract_feature_evidence(...)` and `FeatureProvider` both share a newly factored private pipeline helper, such as `_extract_feature_evidence_impl(...)`, so `extract_feature_evidence(...)` becomes a thin wrapper without recursion.

Choose the smallest safe structure for the codebase after reading the current implementation. If you make `extract_feature_evidence(...)` instantiate `FeatureProvider`, avoid recursion by factoring the actual extraction work into a private helper first.

`extract_feature_evidence(...)` must keep its public signature and return `FeatureEvidenceExtractionResult` with the same shape. Existing tests and benchmark code that call `extract_feature_evidence(...)` must continue to work.

The current result fields that downstream code relies on include:

```text
feature_snapshot
artifacts
vivado_critical_path_export
path_group_seed_pool_export
path_group_branch_extraction_report
path_group_anchor_resolution
path_group_clustering
generated_path_group_tcl
generated_path_group_resolution
rapidwright_mapping_report
rapidwright_enrichment_report
cross_group_context_diagnostics
derived_evidence_flags_diagnostics
operations
```

Do not rename these fields or change artifact names.

### Provider Methods

Implement provider methods for the documented feature/view API. Use existing Phase 2 and Phase 3 view builders wherever possible.

Required methods:

```python
def get_full_production_result(self) -> FeatureEvidenceExtractionResult: ...
def get_feature_snapshot(self) -> EvidenceFeatureSnapshot: ...
def get_seed_pool(self) -> Any: ...
def get_path_groups(self) -> Any: ...
def get_global_features(self) -> Mapping[str, Any]: ...
def get_group_index(self) -> Mapping[str, Any]: ...
def get_group_features(self, group_id: str) -> Mapping[str, Any]: ...
def get_most_critical_group_features(self) -> Mapping[str, Any] | None: ...
def get_overlap_features(self, left_group_id: str, right_group_id: str) -> Mapping[str, Any]: ...
def get_overlap_summary(self) -> Mapping[str, Any]: ...
def get_runtime_scope(self, group_ids: Sequence[str]) -> Mapping[str, Any]: ...
```

Also implement these if the prior core/view modules make them natural:

```python
def get_full_production_bundle(self) -> Any: ...
def get_artifacts(self) -> Mapping[str, Any]: ...
def get_planning_context(self, request: FeatureViewRequest) -> FeatureViewResponse: ...
```

For `get_full_production_bundle(...)`, prefer returning an existing Phase 1 `DesignEvidenceBundle` if the extraction pipeline already produces one. If the current pipeline still returns only `FeatureEvidenceExtractionResult`, return or expose the existing result instead and leave a clear test-proven compatibility path. Do not build a broad new bundle model in Phase 9.

Expected data flow:

```text
FeatureProvider request
  -> memoized full production extraction result, if already computed
  -> otherwise existing production extraction pipeline
  -> EvidenceFeatureSnapshot / typed stage outputs / artifacts
  -> compact view builder for the requested method
```

Method guidance:

- `get_seed_pool()` returns the existing seed-pool evidence object from the extraction result, normally `path_group_seed_pool_export`.
- `get_path_groups()` returns the existing path-group evidence from the extraction result, normally `path_group_clustering` or the stable path-group set object introduced by prior phases. Do not convert it into a lossy ad hoc dict if a typed object already exists.
- `get_global_features()` delegates to `features.views.global_view.build_global_feature_view(...)`.
- `get_group_index()` delegates to `features.views.path_group_index_view.build_path_group_index_view(...)`.
- `get_group_features(group_id)` delegates to `features.views.group_view.build_group_feature_view(...)`.
- `get_most_critical_group_features()` should use the current-most-critical group ID from the candidate path-group snapshot or the most-critical view helper, then return the per-group feature view for that group. If there are no failing seed paths, no current group, and no emitted groups, return `None`.
- `get_overlap_features(left_group_id, right_group_id)` delegates to the pair-overlap view builder.
- `get_overlap_summary()` delegates to the overlap-summary view builder.
- `get_runtime_scope(group_ids)` delegates to `features.views.runtime_scope_view` if it exists. If not, add a minimal runtime-scope view builder in that module. The runtime-scope view is allowed to expose generated create/cleanup Tcl and resolved Vivado path-group names for explicitly requested groups, because that data is needed for runtime execution. Do not expose generated Tcl in default global/group/index/overlap/planning views.

Runtime scope behavior:

- Validate requested `group_ids` against the provider's group index.
- Preserve input order.
- Do not silently expand an empty list into all groups.
- Include only the selected groups' runtime execution scope.
- Include compact status for generated Tcl resolution, unresolved groups, and cleanup commands when that evidence already exists.
- Do not run new Vivado Tcl or RapidWright work from the runtime-scope view. Use the already produced generated Tcl/resolution evidence.

Planning context behavior:

- If `FeatureViewRequest` and `FeatureViewResponse` already exist from prior phases, wire `get_planning_context(...)` to them.
- If they do not exist, this prompt may add small provider-side dataclasses in `features/views/planning_view.py` with fields such as:

  ```python
  include_global: bool = False
  include_group_index: bool = False
  include_most_critical_group: bool = False
  group_ids: tuple[str, ...] = ()
  overlap_pairs: tuple[tuple[str, str], ...] = ()
  include_overlap_summary: bool = False
  runtime_scope_group_ids: tuple[str, ...] = ()
  ```

- This is not the planner boundary package. Do not create `src/fpl26_agent/planner_boundary/` in this prompt.
- The response should be a compact view payload assembled from provider methods, plus any lightweight evidence references already available. Do not include full internal extraction artifacts by default.

### Compatibility With Existing Callers

Existing callers must continue to work:

- `tools/feature_extraction/feature_extraction_benchmark.py` can still call `extract_feature_evidence(...)`.
- `src/fpl26_agent/runtime/measurement.py` can still call `extract_feature_evidence(...)` and receive the same result shape.
- `src/fpl26_agent/planning/scripted.py` can still read `candidate_path_group_snapshot.current_most_critical_group_id` from the legacy feature snapshot passed through current runtime code.
- `features.llm_matrix` remains the compatibility wrapper for final matrix projection.

Do not migrate `runtime/measurement.py` to a new provider-based measurement flow. Do not migrate `runtime/loop.py`. Those changes belong to later prompts.

## Likely Files To Change

Expected production files:

```text
src/fpl26_agent/features/core/provider.py
src/fpl26_agent/features/core/__init__.py
src/fpl26_agent/features/extraction.py
src/fpl26_agent/features/views/runtime_scope_view.py
src/fpl26_agent/features/views/planning_view.py
src/fpl26_agent/features/views/__init__.py
src/fpl26_agent/features/__init__.py
```

Only change `features/extraction.py` if needed to share the pipeline or keep the wrapper output-stable. Only create or edit `runtime_scope_view.py` and `planning_view.py` if those views do not already exist or need narrow provider-facing additions.

Expected test files:

```text
tests/unit/test_feature_provider.py
tests/unit/test_feature_views.py
tests/unit/test_feature_snapshot_pipeline.py
```

Avoid editing DCP loading, checkpoint lifecycle, runtime loop, action schemas, recipes, Vivado session execution, RapidWright worker transport, Java worker code, benchmark control flow, or production docs unless a focused Phase 9 test proves a tiny compatibility adjustment is required.

Any additional file change must be justified in the final response and must remain strictly tied to Phase 9.

## Testing Requirements

Add focused provider tests. Prefer narrow fake extraction results and fixture snapshots over real Vivado/RapidWright in unit tests.

At minimum, prove:

- `FeatureProvider` is importable from `fpl26_agent.features.core.provider`.
- The provider computes the production extraction result once per instance and reuses it for later view calls.
- `get_feature_snapshot()` returns the same snapshot object or equivalent payload as the production extraction result.
- `get_global_features()` matches the Phase 2 global view builder output.
- `get_group_index()` matches the Phase 2 path-group index view builder output.
- `get_group_features(group_id)` matches the Phase 3 per-group view builder output.
- `get_group_features(...)` rejects unknown group IDs.
- `get_most_critical_group_features()` returns the current-most-critical group's per-group feature view.
- `get_most_critical_group_features()` returns `None` for a zero-failing-seed snapshot with no current group and no emitted groups.
- `get_overlap_summary()` and `get_overlap_features(left, right)` match the Phase 3 overlap view builders.
- `get_overlap_features(...)` rejects unknown, duplicate, or unavailable pairs according to the overlap view contract.
- `get_runtime_scope(group_ids)` validates group IDs and exposes generated Tcl/scope only for explicitly requested groups.
- Default global, index, group, overlap, and planning views do not expose generated Tcl, raw Tcl, raw Java/RW reports, full branch/PIP/node arrays, or bulky debug-only records.
- `extract_feature_evidence(...)` still returns the same public result shape. If it was refactored to share a private pipeline with the provider, add a regression test that catches recursion and output drift.
- Runtime/measurement tests still pass without migrating measurement to the provider.

Run focused tests:

```powershell
python -m pytest `
  tests\unit\test_feature_provider.py `
  tests\unit\test_feature_views.py `
  tests\unit\test_feature_snapshot_pipeline.py `
  -q
```

If `tests\unit\test_feature_views.py` is not the view test file name created by earlier phases, run the actual focused view test file instead and explain the substitution.

Run runtime compatibility tests:

```powershell
python -m pytest `
  tests\unit\test_measurement.py `
  tests\unit\test_runtime_loop_fake.py `
  -q
```

Run golden feature snapshot checks:

```powershell
python -m pytest `
  tests\golden\test_feature_snapshot_schema.py `
  tests\golden\test_feature_snapshot_determinism.py `
  -q
```

Run compile checks for touched packages:

```powershell
python -m compileall `
  src\fpl26_agent\features `
  src\fpl26_agent\runtime `
  tests\unit\test_feature_provider.py
```

### Lightweight Benchmark Verification

Nothing in this prompt should change production feature-extraction behavior, so verification must include a small benchmark smoke.

Run a dry-run first:

```powershell
$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
python tools\benchmark\run_recipe_portfolio_benchmark.py `
  --manifest tools\benchmark\benchmark_manifest.example.yaml `
  --dry-run `
  --filter vexriscv_re-place_2025.1 `
  --max-dcps 1 `
  --scenarios feature_extraction `
  --runtime loop `
  --planner null `
  --max-iterations 0 `
  --output-dir "tools\benchmark\outputs\restructure_phase9_dry_run_$stamp" `
  --work-dir "tools\benchmark\_work\restructure_phase9_dry_run_$stamp"
```

Then run one real-tool feature-only smoke outside the sandbox, because Vivado and the Java worker need unrestricted process/tool access:

```powershell
$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
python tools\benchmark\run_recipe_portfolio_benchmark.py `
  --manifest tools\benchmark\benchmark_manifest.example.yaml `
  --filter vexriscv_re-place_2025.1 `
  --max-dcps 1 `
  --scenarios feature_extraction `
  --runtime loop `
  --planner null `
  --max-iterations 0 `
  --output-dir "tools\benchmark\outputs\restructure_phase9_feature_only_$stamp" `
  --work-dir "tools\benchmark\_work\restructure_phase9_feature_only_$stamp"
```

If `vexriscv_re-place_2025.1` is unavailable locally, use `amd_mini-isp_2025.1`. Keep the run to one DCP.

If the general benchmark cannot exercise provider methods because runtime migration is intentionally deferred, that is acceptable only if unit tests directly prove the provider API and the benchmark proves legacy extraction output remains compatible.

Inspect the benchmark outputs, not just the exit code. Verify:

- feature-only scenario reaches the existing measure-only/extraction path,
- no candidate action is executed,
- `final_feature_matrix.json` remains present and compact,
- `candidate_path_group_snapshot.json` and `global_context.json` remain present,
- generated path-group artifacts such as `path_group_generated_tcl.json` and `path_group_tcl_resolution.json` remain present if the design has failing seed paths,
- default final matrix and planning-facing views do not include raw Tcl or bulky debug fields,
- benchmark summary reports success for the selected DCP,
- no production artifact names were renamed or removed.

A regression includes:

- output drift in `extract_feature_evidence(...)`,
- artifact name drift,
- missing final feature matrix,
- provider methods requiring callers to know internal extraction details,
- provider methods recomputing the full pipeline for every view call on the same instance,
- provider taking ownership of runtime execution, action validation, Vivado session execution, RapidWright transport, or checkpoint lifecycle,
- raw Tcl/debug payloads appearing in default views,
- runtime/measurement tests failing because legacy extraction compatibility changed.

## Failure Handling

Do not delete, skip, or weaken failing tests or benchmark validations merely to make Phase 9 pass.

A failing check should generally be preserved and the implementation fixed when it still represents intended behavior.

A check may be rewritten only when:

- it asserts behavior that has intentionally changed in Phase 9,
- the new intended behavior is documented in this prompt or the implementation plan,
- the rewritten check provides equivalent or better coverage,
- and the reason for the rewrite is explained in the final response.

A check may be removed only when:

- it is obsolete,
- it no longer corresponds to a valid requirement,
- replacement coverage exists where appropriate,
- and the final summary explains why removal was correct.

Benchmark failures must be investigated. Do not ignore failures that affect provider behavior, feature extraction output, final matrix construction, runtime measurement compatibility, benchmark scenario parsing, artifact names, or existing production control flow.

## Out Of Scope

Do not implement later phases:

- no Phase 10 cross-provider or stage-level `FeatureStageCache`,
- no cache keys based on `FeatureStageKey`,
- no cache hit/miss diagnostics beyond simple provider-instance reuse tests,
- no Phase 11 `MeasurementProvider`,
- no migration of `measure_current_best(...)` to `MeasurementProvider`,
- no Phase 12 `planner_boundary` request/response/dispatcher modules,
- no Phase 13 action gateway or boundary-safe physopt request translation,
- no Phase 14 runtime-loop provider migration,
- no Phase 15 rejected-candidate cache reuse,
- no Phase 16 or 17 diagnostics policy or artifact-retention gating,
- no Phase 18 benchmark boundary migration,
- no Java worker split,
- no compatibility-wrapper removal,
- no LLM JSON schemas,
- no LLM client integration.

Also do not change:

- path-group clustering decisions,
- path-group membership semantics,
- RapidWright branch extraction semantics,
- generated Tcl semantics,
- Vivado signoff or promotion rules,
- contest-clock Fmax calculation,
- action registry or action schemas,
- physopt recipe behavior,
- checkpoint ownership,
- DCP loading,
- Java/RW RPC payload contracts.

## Documentation

Do not broadly update production docs in this prompt. A final documentation cleanup phase owns stale production docs. Only add or adjust small developer-facing comments/docstrings where needed to make the provider API understandable.

If you notice stale production docs while implementing Phase 9, record the filenames and stale topics in your final response for the later documentation phase.

## Completion Criteria

You may finish only after:

- `FeatureProvider` exists under `features/core/provider.py`,
- all documented provider feature/view methods are implemented or a clearly justified equivalent exists,
- provider calls compute or reuse production evidence without callers needing to know which happened,
- `extract_feature_evidence(...)` remains compatible and output-stable,
- runtime scope is available only through the runtime-scope provider method/view,
- default feature/planning views remain compact and do not expose raw Tcl or bulky debug records,
- changes are limited to files required for Phase 9,
- relevant context from `context.md` has been respected,
- any external API or tool behavior used by the implementation has been verified through local docs, official docs, upstream source, vendor docs, or internet sources as appropriate,
- focused provider/view tests pass,
- existing feature extraction, golden snapshot, measurement, and runtime compatibility tests pass,
- the lightweight benchmark dry-run passes,
- a one-DCP real-tool benchmark smoke passes outside the sandbox, or a concrete environment/tool blocker is documented with the exact command that should be rerun,
- benchmark outputs/artifacts have been inspected for the invariants above,
- no known Phase 9 regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
- the final response summarizes what changed, how it was verified, what sources or docs were used, and what remains intentionally deferred.

Important implementation guidance:
MOST IMPORTANT: First of all keep code SIMPLE and MODULAR. Avoid enormous log dumps or convoluted code when easier/shorter code suffices.

Do not bypass established contracts in the repo. Keep the work limited to the provider compatibility layer and its direct view/pipeline seams. Do not touch DCP loading, checkpoint lifecycle, action execution, recipes, or unrelated code.

Editing the feature extraction benchmark is allowed only for focused Phase 9 verification or small log/artifact inspection support, and only if it does not break other benchmark functionality.

Never finish when the benchmark/tests do not prove that the Phase 9 implementation is working correctly.

Internet usage is always allowed. Use online documentation, upstream source references, API docs, tool manuals, issue trackers, examples, vendor documentation, or other authoritative external sources when useful. Do not rely on memory for external APIs, command behavior, generated artifact details, or Vivado/RapidWright tool behavior if this prompt requires touching them.

This prompt was generated with the assistance of an LLM. Treat it as authoritative guidance for the current implementation task, but do not treat every statement as absolute truth without applying engineering judgment. Your own engineering judgment is leading over the literal wording of this prompt when there is a clear conflict, ambiguity, or evidence from the codebase that the prompt is incomplete or slightly incorrect.

However, this does not give permission to invent broad reimplementations, expand the scope beyond Phase 9 without justification, or ignore established repository rules. Use judgment to implement the intended provider boundary correctly, not to redesign unrelated systems.

## Implementation guidance
Important implementation guidance:
MOST IMPORTANT: First of all keep code SIMPLE and MODULAR. Avoid enormous log dumps or convoluted code when easier/shorter code suffices

This prompt was generated with the assistance of an LLM. Treat it as authoritative guidance for the current implementation task, but do not treat every statement as absolute truth without applying engineering judgment. Your own engineering judgment is leading over the literal wording of this prompt when there is a clear conflict, ambiguity, or evidence from the codebase that the prompt is incomplete or slightly incorrect.

However, this does not give permission to invent broad reimplementations, expand the scope beyond the current seam without justification, or ignore established repository rules. Do not deviate from the rules, constraints, or workflows defined in AGENTS.md. Use judgment to implement the intended seam correctly, not to redesign unrelated systems.

Before doing any implementation work, check whether previous agents documented any deviations here:

docs/restructure_plan/implementation_deviations.md

If this file exists, read it and account for any relevant prior deviations before continuing. If it does not exist, create it only if you need to document a deviation yourself.

If you deviate from this prompt in any way, even for a justified reason, briefly document the deviation in:

docs/restructure_plan/implementation_deviations.md

The deviation note should be short but specific. It should explain what was changed or not followed, why the deviation was necessary, and what evidence supports the decision. Do this before continuing with implementation work that depends on the deviation, so future agents can understand the altered path.

Implement everything explicitly requested in this prompt. Do not treat any requested item as optional or defer it unless the prompt itself explicitly says otherwise.

In addition, if you identify missing behavior that is necessary for the feature extraction reimplementation to be correct, complete, or compatible with future seams, use your engineering judgment to decide whether to implement it now. If that behavior is not already implemented and is not specifically assigned to a later implementation stage, implement it as part of the current work rather than leaving a gap for future agents.

Do not leave required or necessary behavior unimplemented based on assumptions. If something appears necessary for the current seam, or necessary to prevent the current seam from becoming incomplete or inconsistent with later seams, and there is no explicit evidence that it belongs to a specific later stage, implement it now.

For additional context, consult the implementation overview for each seam here:

docs/restructure_plan/implementation_plan.md

If more context is needed, review the surrounding prompts here:

docs/restructure_plan/prompts

Use the current prompt, the implementation plan, the implementation deviations file, and the neighboring prompts together to determine the correct scope. However, do not use ambiguity as a reason to skip required work. Resolve reasonable ambiguities using the existing architecture, tests, benchmarks, implementation intent, and your engineering judgment.

You may edit the benchmark tool in any way you reasonably determine is necessary to support the current implementation. This includes adding extra log data, generating additional artifacts, fixing benchmark bugs, improving diagnostic output, or making the benchmark compatible with the new implementation changes. Benchmark edits should support verification and debugging; they should not hide failures, weaken correctness checks, or make incomplete implementations appear valid.

You may not stop until you are confident that everything that should be implemented up to this point is fully implemented. Do not allow uncertain, partial, placeholder, or “maybe later” implementations to propagate forward unless there is explicit evidence that the work is intentionally assigned to a specific later seam.

benchmark tool logs, artifacts, and test results must provide strong evidence that the current implementation is correct, complete, and functioning as intended. The implementation must not be considered complete if benchmark outputs contain suspicious or clearly invalid behavior, including but not limited to:

- Values that always appear to be zero without a valid explanation.
- Metrics, fields, or extraction paths that are only partially implemented.
- Edge cases or unresolved cases being collected into buckets and then ignored.
- Placeholder logic that makes benchmarks appear to pass without proving correctness.
- Silent failures, swallowed exceptions, or default values masking missing functionality.
- Artifacts that do not clearly demonstrate that the implementation works end-to-end.

Before ending the task, verify the implementation against the relevant tests, benchmarks, logs, and artifacts. Inspect outputs critically rather than assuming success from passing commands alone. Passing tests are not sufficient if the produced feature extraction outputs are obviously incomplete, degenerate, or inconsistent with the intended behavior.

Only finish once you are fully confident that the implementation for this seam is complete, correct, consistent with AGENTS.md, and supported by concrete evidence from the codebase, tests, benchmarks, logs, and generated artifacts.