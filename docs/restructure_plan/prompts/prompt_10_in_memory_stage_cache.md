Prompt 10

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Add the Phase 10 in-memory feature stage cache and wire it into the Phase 9 `FeatureProvider` without changing runtime-loop behavior.

This prompt corresponds to Phase 10 in:

```text
docs/restructure_plan/implementation_plan.md
```

Phase 10 introduces cache keys and cache records for provider stage outputs. Cache identity must be derived from lifecycle-aware design state, stage name, config/schema fingerprint, and dependency fingerprints. This is still a boundary cleanup, not a feature algorithm rewrite.

Do not implement `MeasurementProvider`, planner-boundary request/response modules, action gateway, runtime-loop migration, rejected-candidate cache reuse, diagnostics policy, Java worker splits, LLM JSON schemas, or an LLM client in this prompt.

## Required Reading

Read these files before changing code:

- `AGENTS.md`
  - Repository operating rules, runtime invariants, planner/action boundaries, benchmark expectations, docs policy, artifact retention rules, and real-tool benchmark requirements.
- `docs/restructure_plan/implementation_plan.md`
  - Use Phase 10 as this prompt's implementation boundary and acceptance criteria.
- `docs/restructure_plan/context.md`
  - Overall restructure context. For this prompt, focus on target production stack, target module shape, `FeatureProvider` API, lazy stage graph, lifecycle-aware design state, previous-attempt overlay rules, measurement-provider deferral, runtime-loop authority, diagnostics discipline, Phase 10 acceptance criteria, and non-goals.
- `docs/restructure_plan/current_state_inventory.md`
  - Phase 0 baseline and caller inventory. If this file is missing, the prompt sequence is out of order; stop and report that Phase 0 has not been completed.
- Existing Phase 1 through Phase 9 code:
  - `src/fpl26_agent/features/core/bundle.py`
  - `src/fpl26_agent/features/core/design_state.py`
  - `src/fpl26_agent/features/core/provider.py`
  - `src/fpl26_agent/features/core/pipeline.py`, if prior phases added it
  - `src/fpl26_agent/features/views/`
  - `src/fpl26_agent/features/path_groups/`
  - `src/fpl26_agent/features/enrichment/`
  - If prior phase modules are missing, stop and report which prior phase appears missing. Do not rebuild earlier phases inside this prompt.

Inspect these current implementation files only as needed:

- `src/fpl26_agent/features/core/design_state.py`
  - Existing `FeatureDesignState`, `FeatureStageKey` if Phase 1 added it, and fingerprint helpers such as `stable_fingerprint(...)`, `feature_config_fingerprint(...)`, or `schema_fingerprint(...)`.
- `src/fpl26_agent/features/core/provider.py`
  - Phase 9 provider construction, production extraction result memoization, view methods, runtime-scope method, and any provider-side planning view helper.
- `src/fpl26_agent/features/core/bundle.py`
  - Typed evidence bundle and stage-output containers, if provider returns or stores them.
- `src/fpl26_agent/features/extraction.py`
  - Existing `extract_feature_evidence(...)` compatibility wrapper, `FeatureEvidenceExtractionConfig`, `FeatureEvidenceExtractionResult`, `EvidenceFeatureSnapshot`, artifact keys, and result fields.
- `src/fpl26_agent/config.py`
  - `FeatureExtractionConfig`, `PolicyThresholds`, and existing `to_dict()` methods used by deterministic config fingerprints.
- `src/fpl26_agent/feature_extraction_limits.py`
  - Feature extraction limit metadata and policy names. Use for fingerprint inputs only if existing Phase 1 helpers already do so.
- `src/fpl26_agent/features/contracts.py`
  - Feature artifact names and schema/version constants relevant to schema fingerprints.
- `src/fpl26_agent/validation/checkpoint_lifecycle.py`
  - `CheckpointLifecycle`, `generation_id`, `feature_checkpoint_identity()`, `EngineRole.CLEAN_BEST`, `EngineRole.STALE`, `EngineRole.UNKNOWN`, and the fact that RapidWright clean-best identity is required for feature evidence.
- `src/fpl26_agent/runtime/tool_state.py`
  - `ToolStateTracker.lifecycle` and current state snapshot shape. Read for lifecycle integration only; do not migrate runtime loop.
- `src/fpl26_agent/runtime/measurement.py`
  - Current direct `extract_feature_evidence(...)` caller. Read to verify compatibility only; do not implement `MeasurementProvider`.
- Relevant tests:
  - Phase 1 core type/design-state tests.
  - Phase 9 provider tests.
  - `tests/unit/test_checkpoint_lifecycle.py`
  - `tests/unit/test_tool_state.py`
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
FeatureProvider
FeatureDesignState
FeatureStageKey
stable_fingerprint
feature_config_fingerprint
schema_fingerprint
extract_feature_evidence
previous_attempts
feature_checkpoint_identity
route_pressure_cache
```

`route_pressure_cache` is an existing RapidWright/worker feature and is not the cache being implemented here. Do not modify it unless a narrow import compatibility issue proves it necessary.

Keep the context set focused. Do not inspect or edit broad unrelated runtime, action, recipe, checkpoint, Java, or DCP-loading code unless a narrow Phase 10 compatibility issue requires it.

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
  cache.py             # FeatureStageCache and cache records
  design_state.py      # lifecycle-derived FeatureDesignState
  validation.py        # bundle and stage invariants
```

The central provider API should let callers request information by intent. Callers should not need to know whether a result was computed or reused:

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

The intended lazy stage graph is:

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

Phase 10 does not require a full rewrite of the extraction pipeline into the complete stage graph. It must introduce the cache infrastructure and wire the Phase 9 provider through it where the provider already has clear stage boundaries, especially full production evidence and provider view outputs. Keep changes incremental and behavior-preserving.

Lifecycle-aware design state is mandatory. Do not invent a parallel design-state authority. `CheckpointLifecycle` already tracks generation ID, durable best checkpoint, Vivado clean-best/candidate/unknown state, RapidWright clean-best/candidate/unknown state, current candidate handle, and checkpoint identity.

Feature cache identity should be derived from lifecycle, normally through `feature_checkpoint_identity()`:

```python
@dataclass(frozen=True)
class FeatureDesignState:
    generation_id: int
    checkpoint: CheckpointIdentity
    target_clock: str
```

Construct it only from lifecycle/tool state:

```python
FeatureDesignState.from_lifecycle(
    lifecycle=tool_state.lifecycle,
    target_clock=context.contest_clock,
)
```

Stage keys should include design state and stage-specific fingerprints:

```python
@dataclass(frozen=True)
class FeatureStageKey:
    design_state: FeatureDesignState
    stage: str
    config_fingerprint: str
    schema_version: str
    dependency_fingerprints: tuple[str, ...]
```

The hierarchy is:

```text
CheckpointLifecycle
  -> FeatureDesignState
       -> FeatureStageKey
            -> cached stage result
```

This preserves lifecycle semantics. The provider can enforce that expensive features are normally computed from clean-best state and that unknown/stale engine state cannot silently serve RapidWright-dependent evidence.

Previous attempts must not be part of the expensive design-feature cache.

Separate:

```text
DesignEvidenceBundle
  stable facts for one lifecycle design state

PlannerContextOverlay
  previous attempts, iteration, history, planner-facing notes
```

If a candidate is rejected and lifecycle restores the clean best, the provider should eventually reuse the same `DesignEvidenceBundle` and only update the overlay. If a candidate is promoted, lifecycle advances to a new generation/checkpoint identity and cache misses should naturally recompute requested features for the new design. Phase 15 will prove rejected/promoted runtime integration. Phase 10 must not cache previous-attempt overlay data as design evidence.

Run diagnostics policy is later work. Correctness evidence may include cache key and cache hit/miss status, but do not add logs, timelines, raw stage dumps, raw Tcl, raw worker payloads, Java reports, or bulky debug artifacts in this prompt.

Phase 10 requirements are:

- Add `features/core/cache.py`.
- Cache provider stage outputs by `FeatureDesignState`, stage name, config/schema fingerprint, and dependency fingerprints.
- Add tests for cache hit/miss behavior.
- Do not change runtime loop behavior yet.

Phase 10 acceptance criteria are:

- Cache keys include lifecycle-derived design state and relevant config/schema fingerprints.
- Equivalent requests hit the cache; changed design/config/schema inputs miss.
- Cache entries never bypass lifecycle clean-best/candidate state checks.
- Runtime behavior is unchanged because the loop has not migrated yet.

## Required Behavior

### Add `features/core/cache.py`

Create:

```text
src/fpl26_agent/features/core/cache.py
```

Use the existing `FeatureDesignState`, `FeatureStageKey`, and fingerprint helpers from `features/core/design_state.py` if Phase 1 already added them. If `FeatureStageKey` was deferred in Phase 1, add it now in the most natural core module. Keep the public import path stable and documented in tests.

Define a small in-memory cache API. Suggested shape:

```python
@dataclass(frozen=True)
class FeatureCacheAccess:
    key: FeatureStageKey
    hit: bool

@dataclass(frozen=True)
class FeatureCacheRecord:
    key: FeatureStageKey
    value: object

class FeatureStageCache:
    def get(self, key: FeatureStageKey) -> FeatureCacheRecord | None: ...
    def put(self, key: FeatureStageKey, value: object) -> FeatureCacheRecord: ...
    def get_or_compute(
        self,
        key: FeatureStageKey,
        compute: Callable[[], T],
    ) -> tuple[T, FeatureCacheAccess]: ...
    def clear(self) -> None: ...
```

Local naming may differ if it is cleaner, but the tests must prove the same behavior.

Cache rules:

- In-memory only.
- No disk persistence.
- No artifact writing.
- No logs or timelines.
- No hidden global singleton cache.
- No mutation of lifecycle/tool state.
- No caching of failed computations or exceptions.
- Validate keys before storage and lookup.
- Require non-empty stage names.
- Require non-empty schema/version strings.
- Require deterministic config fingerprints and dependency fingerprints.
- Use `FeatureDesignState` as part of every key.
- Preserve value identity for in-process reuse unless the codebase already requires copies for safety.
- Keep the cache simple. Do not add eviction, TTLs, background threads, metrics emitters, file locks, or process-wide registries.

Cache status is correctness evidence. It may be returned to tests or compact provider metadata, but it must not produce bulky debug output by default.

### Stage Keys And Fingerprints

Use the Phase 1 fingerprint helpers for key construction. They should use deterministic serialization, sorted mapping keys, compact JSON-like encoding, and SHA-256 hex digests.

Cache keys must vary when any of these change:

- lifecycle-derived `FeatureDesignState.generation_id`,
- lifecycle-derived `FeatureDesignState.checkpoint`,
- `target_clock`,
- provider stage name,
- feature extraction config values relevant to that stage,
- schema version for that stage/view,
- dependency fingerprints.

Dependency fingerprints must be explicit. Examples:

- A global view stage may depend on the production global-context evidence fingerprint.
- A group-index stage may depend on the candidate path-group snapshot fingerprint.
- A single-group view stage may include `group_id` in its config fingerprint and depend on the candidate path-group snapshot or group-index fingerprint.
- A pair-overlap view stage may include ordered `left_group_id` and `right_group_id` in its config fingerprint and depend on group feature fingerprints or the candidate path-group snapshot fingerprint.
- A runtime-scope view stage may include requested `group_ids` in order and depend on generated Tcl plus Tcl-resolution evidence fingerprints.
- A full production evidence stage may depend on feature extraction config/schema fingerprints and design state, with an empty dependency tuple if it is the root provider stage.

Do not use unstable Python object IDs, unordered set iteration, timestamps, process IDs, temporary paths, or arbitrary repr strings as fingerprints.

### Lifecycle Safety

Cache entries must never bypass lifecycle clean-best/candidate state checks.

When a provider is constructed with a lifecycle, build design state through:

```python
FeatureDesignState.from_lifecycle(
    lifecycle=lifecycle,
    target_clock=target_clock,
)
```

That path must call `lifecycle.feature_checkpoint_identity()`, which requires RapidWright clean-best state for RapidWright-dependent evidence. If the lifecycle is unknown, stale, on a dirty/saved candidate, missing a generation, or missing a clean RapidWright checkpoint, cache lookup must fail closed by propagating the lifecycle/design-state error. Do not silently fall back to a raw checkpoint path or stale durable best.

If the Phase 9 provider still supports a legacy constructor with only `checkpoint_identity`, keep that path compatible. Recommended behavior:

- If no `cache` is provided, keep the legacy provider behavior unchanged.
- If a `cache` is provided, require either lifecycle-derived `FeatureDesignState` or an explicit `FeatureDesignState` supplied by a trusted caller.
- Do not synthesize a cached design state from a raw checkpoint identity in a way that bypasses lifecycle checks.

This prompt must not change `CheckpointLifecycle` behavior. Add tests around provider/cache usage with lifecycle state, not broad lifecycle rewrites.

### Previous Attempts Are Overlay Data

Do not cache previous attempts as expensive design facts.

Current legacy extraction may include `previous_attempts` in `feature_snapshot.global_context.previous_attempts`. Until Phase 11 separates measurement/provider overlay assembly, be conservative:

- If a full legacy `FeatureEvidenceExtractionResult` includes caller-provided `previous_attempts`, do not store that full result in the design-feature cache unless the implementation strips overlay fields before caching and reapplies them outside the design cache.
- If `previous_attempts` is non-empty and overlay separation is not yet implemented, bypass the design cache for that full legacy result and document this as a Phase 11/15 deferral.
- Do not include `previous_attempts` in `FeatureStageKey` for expensive design evidence. That would make overlay changes invalidate design facts and violates the target model.

Add a focused test proving a previous-attempt-only change does not poison a cached design-fact entry. It is acceptable in Phase 10 for provider caching to bypass the full legacy result when `previous_attempts` is non-empty, as long as this is explicit and tested.

### Provider Integration

Update `src/fpl26_agent/features/core/provider.py` so `FeatureProvider` can accept and use the cache without changing existing callers.

Suggested constructor additions:

```python
cache: FeatureStageCache | None = None
lifecycle: CheckpointLifecycle | None = None
design_state: FeatureDesignState | None = None
```

Do not require runtime loop callers to provide these yet. Phase 14 owns runtime-loop migration.

Provider integration should:

- keep no-cache behavior identical to Phase 9,
- use lifecycle-derived `FeatureDesignState` when a lifecycle is provided,
- use explicit `FeatureDesignState` only for tests or already trusted callers,
- fail clearly when cache use is requested but no safe design state is available,
- cache the full production evidence/result only when it is safe to do so,
- cache compact provider view outputs where the provider has clear stage boundaries,
- expose compact cache access information only where useful for tests or correctness evidence,
- avoid making callers choose between cache and compute paths.

The provider still owns request-by-intent methods. Callers should not need to know whether evidence was computed or reused.

Do not change `extract_feature_evidence(...)` behavior or signature. It may continue to share the same pipeline as the provider. It does not need to expose cache parameters in Phase 10 unless the Phase 9 structure already made that a narrow compatibility need.

### Cacheable Provider Stages

At minimum, cache these provider stages when a safe design state and cache are available:

- full production evidence/result or full production bundle,
- global feature view,
- path-group index view,
- most-critical group feature view,
- per-group feature view,
- overlap summary,
- pair-overlap view,
- runtime scope view.

If the full extraction pipeline is not yet truly lazy, it is acceptable that requesting a view first computes and caches the full production evidence root stage before caching the view. Do not rewrite extraction algorithms just to fake the final lazy graph.

Cache key stage names should be stable strings. Avoid embedding unescaped group IDs directly into the stage name if those IDs can be stage parameters in the config fingerprint. For example:

```text
full_production_result
global_features
group_index
group_features
most_critical_group_features
overlap_summary
overlap_pair
runtime_scope
```

Use the config fingerprint for request-specific values such as `group_id`, `(left_group_id, right_group_id)`, and selected runtime-scope `group_ids`.

### Compatibility

Existing callers must continue to work:

- `tools/feature_extraction/feature_extraction_benchmark.py` can still call `extract_feature_evidence(...)`.
- `src/fpl26_agent/runtime/measurement.py` can still call `extract_feature_evidence(...)` and receive the same result shape.
- `src/fpl26_agent/runtime/loop.py` behavior is unchanged because it has not migrated to providers/cache yet.
- Feature view builders and `features.llm_matrix` compatibility wrappers remain stable.
- Existing artifact names and final matrix schemas remain stable.

Do not add cache use to benchmark production control flow except through provider unit tests or optional developer instrumentation. The general benchmark still proves that legacy production extraction behavior did not drift.

## Likely Files To Change

Expected production files:

```text
src/fpl26_agent/features/core/cache.py
src/fpl26_agent/features/core/__init__.py
src/fpl26_agent/features/core/design_state.py
src/fpl26_agent/features/core/provider.py
```

Only change these if narrowly required:

```text
src/fpl26_agent/features/core/pipeline.py
src/fpl26_agent/features/extraction.py
src/fpl26_agent/features/views/planning_view.py
src/fpl26_agent/features/views/runtime_scope_view.py
```

Expected test files:

```text
tests/unit/test_feature_stage_cache.py
tests/unit/test_feature_provider.py
tests/unit/test_feature_core_types.py
```

Avoid editing runtime loop, measurement provider files, action schemas, recipes, Vivado session execution, RapidWright worker transport, Java worker code, benchmark control flow, DCP loading, checkpoint lifecycle behavior, or production docs unless a focused Phase 10 test proves a tiny compatibility adjustment is required.

Any additional file change must be justified in the final response and must remain strictly tied to Phase 10.

## Testing Requirements

Add focused cache tests. Prefer fake lifecycle/design state and fake provider computations over real Vivado/RapidWright in unit tests.

At minimum, prove:

- `FeatureStageCache` is importable from `fpl26_agent.features.core.cache`.
- Cache stores and retrieves by `FeatureStageKey`.
- Equivalent keys hit.
- Changed `FeatureDesignState.generation_id` misses.
- Changed checkpoint identity misses.
- Changed target clock misses.
- Changed stage name misses.
- Changed config fingerprint misses.
- Changed schema version misses.
- Changed dependency fingerprint misses.
- `get_or_compute(...)` computes once for equivalent keys.
- Exceptions from the compute callback are not cached.
- Invalid keys fail clearly.
- Cache has no hidden global shared state between instances.
- `FeatureDesignState.from_lifecycle(...)` is used for provider cache keys when lifecycle is supplied.
- Provider cache lookup fails closed when lifecycle/RapidWright state is unknown or stale.
- Provider no-cache behavior remains identical to Phase 9.
- Provider with cache reuses the full production evidence/result or bundle for equivalent provider requests.
- Provider with cache reuses view outputs for equivalent view requests.
- Provider changed config/schema/design/request inputs miss.
- Provider does not cache previous-attempt overlay as expensive design evidence.
- `extract_feature_evidence(...)` output shape remains unchanged.
- Runtime loop fake behavior remains unchanged.

Run focused cache/provider tests:

```powershell
python -m pytest `
  tests\unit\test_feature_stage_cache.py `
  tests\unit\test_feature_provider.py `
  tests\unit\test_feature_core_types.py `
  -q
```

If earlier phases used different test filenames, run the actual focused core/provider test files and explain the substitution.

Run lifecycle and runtime compatibility tests:

```powershell
python -m pytest `
  tests\unit\test_checkpoint_lifecycle.py `
  tests\unit\test_tool_state.py `
  tests\unit\test_measurement.py `
  tests\unit\test_runtime_loop_fake.py `
  -q
```

Run feature snapshot compatibility checks:

```powershell
python -m pytest `
  tests\unit\test_feature_snapshot_pipeline.py `
  tests\golden\test_feature_snapshot_schema.py `
  tests\golden\test_feature_snapshot_determinism.py `
  -q
```

Run compile checks for touched packages:

```powershell
python -m compileall `
  src\fpl26_agent\features `
  src\fpl26_agent\runtime `
  tests\unit\test_feature_stage_cache.py
```

### Lightweight Benchmark Verification

Nothing in this prompt should change production feature-extraction or runtime-loop behavior, so verification must include a small benchmark smoke.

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
  --output-dir "tools\benchmark\outputs\restructure_phase10_dry_run_$stamp" `
  --work-dir "tools\benchmark\_work\restructure_phase10_dry_run_$stamp"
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
  --output-dir "tools\benchmark\outputs\restructure_phase10_feature_only_$stamp" `
  --work-dir "tools\benchmark\_work\restructure_phase10_feature_only_$stamp"
```

If `vexriscv_re-place_2025.1` is unavailable locally, use `amd_mini-isp_2025.1`. Keep the run to one DCP.

Because runtime loop migration is intentionally deferred, the general benchmark may not exercise provider cache hits. That is acceptable only if unit tests directly prove cache/provider hit-miss behavior and the benchmark proves legacy production extraction output remains compatible.

Inspect the benchmark outputs, not just the exit code. Verify:

- feature-only scenario reaches the existing measure-only/extraction path,
- no candidate action is executed,
- `final_feature_matrix.json` remains present and compact,
- `candidate_path_group_snapshot.json` and `global_context.json` remain present,
- generated path-group artifacts remain present if the design has failing seed paths,
- no production artifact names were renamed or removed,
- no cache debug dumps, raw Tcl dumps, raw Java reports, or raw worker payloads were added,
- benchmark summary reports success for the selected DCP.

A regression includes:

- runtime loop behavior changes,
- measurement behavior changes,
- output drift in `extract_feature_evidence(...)`,
- artifact name drift,
- missing final feature matrix,
- cache keys that do not include lifecycle-derived design state,
- cache keys that include previous-attempt overlay as expensive design identity,
- cache hits across changed design/config/schema/dependency inputs,
- cache lookup succeeding when lifecycle/RapidWright state is unknown, stale, dirty, or candidate-owned,
- provider callers needing to know whether data was computed or reused,
- raw cache/debug data appearing in production artifacts or default views.

## Failure Handling

Do not delete, skip, or weaken failing tests or benchmark validations merely to make Phase 10 pass.

A failing check should generally be preserved and the implementation fixed when it still represents intended behavior.

A check may be rewritten only when:

- it asserts behavior that has intentionally changed in Phase 10,
- the new intended behavior is documented in this prompt or the implementation plan,
- the rewritten check provides equivalent or better coverage,
- and the reason for the rewrite is explained in the final response.

A check may be removed only when:

- it is obsolete,
- it no longer corresponds to a valid requirement,
- replacement coverage exists where appropriate,
- and the final summary explains why removal was correct.

Benchmark failures must be investigated. Do not ignore failures that affect cache/provider behavior, feature extraction output, final matrix construction, runtime measurement compatibility, benchmark scenario parsing, artifact names, or existing production control flow.

## Out Of Scope

Do not implement later phases:

- no Phase 11 `MeasurementProvider`,
- no migration of `measure_current_best(...)` to a cached measurement provider,
- no provider/measurement separation of previous attempts beyond the Phase 10 fail-closed cache rule,
- no Phase 12 `planner_boundary` request/response/dispatcher modules,
- no Phase 13 action gateway or boundary-safe physopt request translation,
- no Phase 14 runtime-loop provider migration,
- no Phase 15 rejected-candidate cache reuse proof in runtime,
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
- RapidWright route-pressure worker cache behavior,
- generated Tcl semantics,
- Vivado signoff or promotion rules,
- contest-clock Fmax calculation,
- action registry or action schemas,
- physopt recipe behavior,
- checkpoint ownership,
- DCP loading,
- Java/RW RPC payload contracts.

## Documentation

Do not broadly update production docs in this prompt. A final documentation cleanup phase owns stale production docs. Only add or adjust small developer-facing docstrings where needed to make the cache API understandable.

If you notice stale production docs while implementing Phase 10, record the filenames and stale topics in your final response for the later documentation phase.

## Completion Criteria

You may finish only after:

- `features/core/cache.py` exists and exposes the in-memory cache API,
- cache keys include lifecycle-derived `FeatureDesignState`, stage name, config fingerprint, schema version, and dependency fingerprints,
- equivalent requests hit the cache,
- changed design/config/schema/dependency/request inputs miss,
- cache entries never bypass lifecycle clean-best/RapidWright state checks,
- provider cache integration is optional and preserves no-cache Phase 9 behavior,
- previous attempts are not cached as expensive design evidence,
- runtime loop behavior is unchanged,
- `extract_feature_evidence(...)` compatibility remains output-stable,
- changes are limited to files required for Phase 10,
- relevant context from `context.md` has been respected,
- any external API or tool behavior used by the implementation has been verified through local docs, official docs, upstream source, vendor docs, or internet sources as appropriate,
- focused cache/provider tests pass,
- lifecycle/tool-state, feature snapshot, measurement, and runtime compatibility tests pass,
- the lightweight benchmark dry-run passes,
- a one-DCP real-tool benchmark smoke passes outside the sandbox, or a concrete environment/tool blocker is documented with the exact command that should be rerun,
- benchmark outputs/artifacts have been inspected for the invariants above,
- no known Phase 10 regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
- the final response summarizes what changed, how it was verified, what sources or docs were used, and what remains intentionally deferred.

Important implementation guidance:
MOST IMPORTANT: First of all keep code SIMPLE and MODULAR. Avoid enormous log dumps or convoluted code when easier/shorter code suffices.

Do not bypass established contracts in the repo. Keep the work limited to the in-memory feature stage cache and direct provider integration. Do not touch DCP loading, checkpoint lifecycle behavior, action execution, recipes, or unrelated code.

Editing the feature extraction benchmark is allowed only for focused Phase 10 verification or small log/artifact inspection support, and only if it does not break other benchmark functionality.

Never finish when the benchmark/tests do not prove that the Phase 10 implementation is working correctly.

Internet usage is always allowed. Use online documentation, upstream source references, API docs, tool manuals, issue trackers, examples, vendor documentation, or other authoritative external sources when useful. Do not rely on memory for external APIs, command behavior, generated artifact details, or Vivado/RapidWright tool behavior if this prompt requires touching them.

This prompt was generated with the assistance of an LLM. Treat it as authoritative guidance for the current implementation task, but do not treat every statement as absolute truth without applying engineering judgment. Your own engineering judgment is leading over the literal wording of this prompt when there is a clear conflict, ambiguity, or evidence from the codebase that the prompt is incomplete or slightly incorrect.

However, this does not give permission to invent broad reimplementations, expand the scope beyond Phase 10 without justification, or ignore established repository rules. Use judgment to implement the intended cache boundary correctly, not to redesign unrelated systems.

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