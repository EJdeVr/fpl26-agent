Prompt 11

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Add the Phase 11 `MeasurementProvider` compatibility layer and make `measure_current_best(...)` delegate through it while preserving the existing `CurrentMeasurement` shape and runtime behavior.

This prompt corresponds to Phase 11 in:

```text
docs/restructure_plan/implementation_plan.md
```

Phase 11 separates cached design facts from planner attempt overlay during measurement assembly. Previous-attempt-only changes must not force recomputing expensive feature evidence. Promoted or otherwise new design state must still force fresh feature evidence through the lifecycle-derived design-state cache keys introduced in Phase 10.

Do not implement planner-boundary request/response modules, action gateway, runtime-loop provider migration, rejected-candidate runtime cache reuse, diagnostics policy, Java worker splits, LLM JSON schemas, or an LLM client in this prompt.

## Required Reading

Read these files before changing code:

- `AGENTS.md`
  - Repository operating rules, runtime invariants, measurement expectations, planner/action boundaries, benchmark expectations, docs policy, artifact retention rules, and real-tool benchmark requirements.
- `docs/restructure_plan/implementation_plan.md`
  - Use Phase 11 as this prompt's implementation boundary and acceptance criteria.
- `docs/restructure_plan/context.md`
  - Overall restructure context. For this prompt, focus on target production stack, `FeatureProvider` API, lifecycle-aware design state, previous-attempt overlay, `MeasurementProvider`, runtime-loop integration direction, diagnostics discipline, Phase 11 acceptance criteria, and non-goals.
- `docs/restructure_plan/current_state_inventory.md`
  - Phase 0 baseline and caller inventory. If this file is missing, the prompt sequence is out of order; stop and report that Phase 0 has not been completed.
- Existing Phase 1 through Phase 10 code:
  - `src/fpl26_agent/features/core/bundle.py`
  - `src/fpl26_agent/features/core/design_state.py`
  - `src/fpl26_agent/features/core/cache.py`
  - `src/fpl26_agent/features/core/provider.py`
  - `src/fpl26_agent/features/core/pipeline.py`, if prior phases added it
  - `src/fpl26_agent/features/views/`
  - If prior phase modules are missing, stop and report which prior phase appears missing. Do not rebuild earlier phases inside this prompt.

Inspect these current implementation files only as needed:

- `src/fpl26_agent/runtime/measurement.py`
  - Current `CurrentMeasurement` dataclass, `measure_current_best(...)` signature, feature extraction config coercion, runtime critical-path limit validation, contest metrics extraction, critical path conversion, fast-gate call, and `worker_features` fields.
- `src/fpl26_agent/features/core/provider.py`
  - Phase 9 provider API and Phase 10 cache integration.
- `src/fpl26_agent/features/core/cache.py`
  - `FeatureStageCache`, cache records, cache access metadata, and key behavior.
- `src/fpl26_agent/features/core/design_state.py`
  - `FeatureDesignState`, `FeatureStageKey`, and deterministic fingerprint helpers.
- `src/fpl26_agent/features/extraction.py`
  - `EvidenceFeatureSnapshot`, `FeatureEvidenceExtractionResult`, `FeatureEvidenceExtractionConfig`, `extract_feature_evidence(...)`, `final_feature_matrix_from_snapshot(...)`, current result fields, artifact keys, and how `previous_attempts` currently enters `global_context`.
- `src/fpl26_agent/features/global_context.py`
  - Existing `previous_attempts` payload shape in global context.
- `src/fpl26_agent/features/contracts.py`
  - Artifact names for global context, final feature matrix, and final feature extraction payloads if measurement overlay updates compatibility artifacts.
- `src/fpl26_agent/runtime/loop.py`
  - Current `measure_fn` injection point, `_measure_current(...)`, `_planning_request(...)`, and how runtime passes `previous_attempts`. Read to preserve compatibility only. Do not migrate the loop in this prompt.
- `src/fpl26_agent/runtime/context.py`
  - Only if a narrow optional provider/cache field is needed. Do not broadly refactor runtime context.
- `src/fpl26_agent/validation/checkpoint_lifecycle.py`
  - `feature_checkpoint_identity()`, generation IDs, clean-best/stale/unknown states, and promotion generation changes.
- `src/fpl26_agent/runtime/tool_state.py`
  - `ToolStateTracker.lifecycle` as the runtime owner of lifecycle state.
- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Current use of `measure_current_best(...)`, `feature_extraction_result`, and post-physopt `previous_attempts` smoke output.
- `tools/benchmark/runtime_bridge.py`
  - Current general benchmark feature-extraction and runtime-loop result handling.
- Relevant tests:
  - `tests/unit/test_measurement.py`
  - Phase 9 provider tests
  - Phase 10 cache/provider tests
  - `tests/unit/test_runtime_loop_fake.py`
  - `tests/unit/test_checkpoint_lifecycle.py`
  - `tests/unit/test_tool_state.py`
  - `tests/unit/test_feature_snapshot_pipeline.py`
  - `tests/golden/test_feature_snapshot_schema.py`
  - `tests/golden/test_feature_snapshot_determinism.py`

Use `rg` to find any additional direct imports of:

```text
measure_current_best
CurrentMeasurement
MeasurementProvider
feature_extraction_result
previous_attempts
FeatureProvider
FeatureStageCache
FeatureDesignState
extract_feature_evidence
run_fast_gate
query_contest_clock
query_contest_critical_paths
```

Keep the context set focused. Do not inspect or edit broad unrelated action, recipe, planner-boundary, Java, Vivado-session, RapidWright-transport, or DCP-loading code unless a narrow Phase 11 compatibility issue requires it.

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

Lifecycle-aware design state is mandatory. Do not invent a parallel design-state authority. `CheckpointLifecycle` tracks generation ID, durable best checkpoint, Vivado clean-best/candidate/unknown state, RapidWright clean-best/candidate/unknown state, current candidate handle, and checkpoint identity.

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

Previous attempts must not be part of expensive design-feature cache identity.

Separate:

```text
DesignEvidenceBundle
  stable facts for one lifecycle design state

PlannerContextOverlay
  previous attempts, iteration, history, planner-facing notes
```

If a candidate is rejected and lifecycle restores the clean best, the provider should reuse the same `DesignEvidenceBundle` and only update the overlay. If a candidate is promoted, lifecycle advances to a new generation/checkpoint identity. Cache misses should naturally recompute requested features for the new design.

`measure_current_best(...)` should become a compatibility wrapper over a cached measurement provider.

Target shape from `context.md`:

```python
class MeasurementProvider:
    def get_current_measurement(
        self,
        *,
        previous_attempts: Sequence[Mapping[str, Any]] = (),
    ) -> CurrentMeasurement: ...

    def get_contest_metrics(self) -> ContestClockMetrics: ...
    def get_critical_paths(self) -> tuple[ContestCriticalPath, ...]: ...
    def get_feature_provider(self) -> FeatureProvider: ...
```

The runtime loop should not decide whether a feature view was cached or computed. It should ask for a measurement/planning context and let the provider resolve cache state internally. Runtime-loop migration itself is Phase 14, not this prompt.

Rejected/no-design-change attempts should update only planner overlay data. Promoted candidates should advance lifecycle state and naturally invalidate feature stage keys for the new design.

The runtime loop keeps authority for registered action validation, tool-state readiness checks, candidate execution, candidate recording, promotion/rejection, rollback/restore, and final run result assembly. Phase 11 must not move these responsibilities.

Run diagnostics policy is later work. Correctness evidence may include compact cache status, but do not add logs, timelines, raw stage dumps, raw Tcl, raw worker payloads, Java reports, or bulky debug artifacts in this prompt.

Phase 11 requirements are:

- Add `runtime/measurement_provider.py`.
- Make `measure_current_best(...)` delegate through the provider while keeping its public return shape.
- Separate design facts from previous-attempt overlay in measurement assembly.
- Add tests proving previous-attempt-only changes do not require recomputing cached design facts.

Phase 11 acceptance criteria are:

- `measure_current_best(...)` returns the same `CurrentMeasurement` shape.
- Previous-attempt overlay changes do not invalidate cached design evidence.
- Promoted/new design state still forces fresh measurement when required.
- Runtime loop fake tests pass without behavior changes.

## Required Behavior

### Add `runtime/measurement_provider.py`

Create:

```text
src/fpl26_agent/runtime/measurement_provider.py
```

Add a `MeasurementProvider` class that owns measurement assembly over `FeatureProvider`.

Suggested constructor inputs:

```python
vivado_session: Any
rw_worker: Any
checkpoint_identity: CheckpointIdentity
benchmark_id: str
contest_clock: str
feature_extraction: FeatureExtractionConfig
thresholds: PolicyThresholds
critical_path_count: int | None = None
vivado_congestion_report_path: Path | None = None
feature_evidence_config: FeatureEvidenceExtractionConfig | None = None
feature_cache: FeatureStageCache | None = None
lifecycle: CheckpointLifecycle | None = None
design_state: FeatureDesignState | None = None
feature_provider: FeatureProvider | None = None
```

Local naming may differ if it better matches Phase 9/10 provider constructors. Keep construction simple and testable.

Required methods:

```python
def get_current_measurement(
    self,
    *,
    previous_attempts: Sequence[Mapping[str, Any]] = (),
) -> CurrentMeasurement: ...

def get_contest_metrics(self) -> ContestClockMetrics: ...
def get_critical_paths(self) -> tuple[ContestCriticalPath, ...]: ...
def get_feature_provider(self) -> FeatureProvider: ...
```

It is acceptable to add small internal helpers for:

- resolving `FeatureEvidenceExtractionConfig`,
- building or reusing `FeatureProvider`,
- deriving metrics from `EvidenceFeatureSnapshot`,
- deriving contest critical paths from `vivado_critical_path_export`,
- applying a previous-attempt overlay to a snapshot/result without mutating cached design facts,
- building the current `worker_features` payload.

### Keep `CurrentMeasurement` Compatible

The public `CurrentMeasurement` shape must remain compatible:

```python
@dataclass(frozen=True)
class CurrentMeasurement:
    checkpoint_identity: CheckpointIdentity
    benchmark_id: str
    contest_clock: str
    metrics: ContestClockMetrics
    critical_paths: tuple[object, ...]
    fast_gate: FastGateResult
    feature_snapshot: EvidenceFeatureSnapshot
    worker_features: Mapping[str, Any]
    feature_extraction_result: FeatureEvidenceExtractionResult | None = None
```

Existing imports from `fpl26_agent.runtime.measurement import CurrentMeasurement` must continue to work.

You may either keep `CurrentMeasurement` in `measurement.py`, or move it to a small shared module and re-export it from `measurement.py`. Avoid circular imports between `measurement.py` and `measurement_provider.py`.

### Make `measure_current_best(...)` Delegate

Update `src/fpl26_agent/runtime/measurement.py` so `measure_current_best(...)` delegates to `MeasurementProvider.get_current_measurement(...)`.

Keep the public `measure_current_best(...)` signature and behavior compatible:

```python
def measure_current_best(
    *,
    vivado_session: Any,
    rw_worker: Any,
    checkpoint_identity: CheckpointIdentity,
    benchmark_id: str,
    contest_clock: str,
    feature_extraction: FeatureExtractionConfig,
    thresholds: PolicyThresholds,
    critical_path_count: int | None = None,
    vivado_congestion_report_path: Path | None = None,
    feature_evidence_config: FeatureEvidenceExtractionConfig | None = None,
    previous_attempts: Sequence[Mapping[str, Any]] = (),
) -> CurrentMeasurement:
    ...
```

Adding optional keyword-only parameters for `feature_cache`, `lifecycle`, or `design_state` is allowed if needed for provider/cache tests, but do not break any current caller and do not require runtime loop to pass them yet.

Preserve current validation behavior:

- Validate `runtime_critical_path_count` before making tool calls.
- Build `FeatureEvidenceExtractionConfig.from_runtime_config(...)` when no explicit `feature_evidence_config` is supplied.
- If `feature_evidence_config.runtime_critical_path_count` is `None`, set it to the requested runtime path count.
- If `feature_evidence_config.runtime_critical_path_count` conflicts with requested path count, raise the same kind of clear `ValueError`.
- Do not call legacy `query_contest_clock(...)`, `query_contest_critical_paths(...)`, or `query_contest_clock_and_critical_paths(...)`.

Preserve current tool behavior:

- Feature evidence remains the timing/path source of truth.
- Contest metrics are derived from `feature_snapshot.global_context.baseline_timing`.
- Critical paths are derived from `feature_result.vivado_critical_path_export`.
- `vivado_session.run_fast_gate()` is still called for `fast_gate`.
- Existing fake tests should still observe feature extraction/feature provider work before the fast gate unless a focused test and implementation reason justify otherwise.

Preserve current `worker_features` compatibility fields:

```text
producer
source_of_truth = "evidence_first_feature_extraction"
legacy_flat_feature_source = False
legacy_contest_critical_path_query_run = False
metrics_source = "global_context.baseline_timing"
critical_paths_source = "vivado_critical_path_export"
critical_path_compatibility
artifact_names
operation_log
```

You may add compact cache/provider status fields if useful for correctness evidence, but do not remove or rename the existing fields and do not emit bulky debug data.

### Separate Design Facts From Previous-Attempt Overlay

This is the core behavior for Phase 11.

The expensive design evidence requested from `FeatureProvider` should be independent of `previous_attempts`. Build or request cached design facts with an empty previous-attempt overlay.

Then, inside measurement assembly, apply previous attempts to the measurement-facing snapshot:

```text
cached design FeatureEvidenceExtractionResult
  -> immutable design feature_snapshot with stable global_context
  -> measurement overlay copies global_context
  -> overlay sets/replaces global_context["previous_attempts"]
  -> CurrentMeasurement.feature_snapshot uses overlay snapshot
```

Important requirements:

- Do not mutate the cached `FeatureEvidenceExtractionResult`.
- Do not mutate cached `EvidenceFeatureSnapshot.global_context`.
- Do not mutate cached artifact dictionaries.
- Do not include `previous_attempts` in `FeatureStageKey` or any expensive design-feature cache key.
- Previous-attempt-only changes must reuse cached design facts.
- Measurement-facing `feature_snapshot.to_dict()["global_context"]["previous_attempts"]` must still reflect the `previous_attempts` argument for compatibility with existing planners and benchmarks.

If `CurrentMeasurement.feature_extraction_result` is present, it must be safe for current callers:

- It may be a non-mutating dataclass replacement of the cached design result with the overlay snapshot.
- If artifacts are exposed through this compatibility result, update only the measurement-facing copy of overlay-sensitive artifacts such as `global_context.json` and `final_feature_matrix.json`, keeping artifact names unchanged.
- Do not write these overlay artifacts to disk from measurement provider.
- Do not poison the provider cache with overlayed artifacts or overlayed snapshots.

Use existing projection helpers such as `final_feature_matrix_from_snapshot(...)` if a compatibility artifact needs to be rebuilt for the overlay copy.

### Cached Measurement Behavior

`MeasurementProvider` should use the Phase 10 cache through `FeatureProvider` where a safe lifecycle/design state is available.

Tests must prove:

- Same design state + same feature config + different `previous_attempts` reuses cached design evidence.
- The measurement-facing snapshots differ only in the previous-attempt overlay.
- Changed design state forces fresh feature evidence. Use a different `FeatureDesignState.generation_id`, checkpoint identity, or target clock in a focused test.
- Changed feature extraction config forces fresh feature evidence.

If no lifecycle/design state/cache is provided, `MeasurementProvider` must remain compatible with Phase 9/legacy behavior. Runtime loop has not migrated yet and must continue to work with its current `measure_fn` injection.

### Runtime Loop Compatibility

Do not migrate `runtime/loop.py` to own or construct `MeasurementProvider` directly in this prompt unless a tiny import compatibility change is unavoidable.

Current runtime flow should remain:

```text
runtime loop
  -> _measure_current(...)
       -> measure_fn(...)
            -> measure_current_best(...)
                 -> MeasurementProvider.get_current_measurement(...)
```

The runtime loop still owns:

- action validation,
- tool-state readiness checks,
- candidate execution,
- candidate recording,
- promotion/rejection,
- rollback/restore,
- final run result assembly.

Phase 14 will migrate the runtime loop to request planning context through providers. Phase 15 will prove rejected-candidate runtime cache reuse. Do not implement those here.

## Likely Files To Change

Expected production files:

```text
src/fpl26_agent/runtime/measurement_provider.py
src/fpl26_agent/runtime/measurement.py
src/fpl26_agent/runtime/__init__.py
```

Only change these if narrowly required:

```text
src/fpl26_agent/features/core/provider.py
src/fpl26_agent/features/core/cache.py
src/fpl26_agent/features/extraction.py
src/fpl26_agent/runtime/context.py
```

Expected test files:

```text
tests/unit/test_measurement_provider.py
tests/unit/test_measurement.py
tests/unit/test_runtime_loop_fake.py
```

Avoid editing runtime loop control flow, action schemas, recipes, Vivado session execution, RapidWright worker transport, Java worker code, benchmark control flow, DCP loading, checkpoint lifecycle behavior, or production docs unless a focused Phase 11 test proves a tiny compatibility adjustment is required.

Any additional file change must be justified in the final response and must remain strictly tied to Phase 11.

## Testing Requirements

Add focused measurement-provider tests. Prefer fake feature providers, fake cache/design states, and fixture snapshots over real Vivado/RapidWright in unit tests.

At minimum, prove:

- `MeasurementProvider` is importable from `fpl26_agent.runtime.measurement_provider`.
- `measure_current_best(...)` delegates through `MeasurementProvider`.
- `measure_current_best(...)` returns a `CurrentMeasurement` with the same fields and values current tests expect.
- Runtime critical-path count limit validation still happens before tool calls.
- Explicit `feature_evidence_config.runtime_critical_path_count` handling remains compatible.
- Legacy Vivado timing query fallbacks are not called.
- Fast gate is still called exactly once per measurement.
- Contest metrics still come from `global_context.baseline_timing`.
- Critical paths still come from `vivado_critical_path_export`.
- `worker_features` retains the compatibility fields listed above.
- Previous-attempt-only changes do not cause cached design evidence recomputation.
- Measurement-facing snapshots include the requested previous attempts.
- Cached design results do not get mutated by later previous-attempt overlays.
- New/promoted design state forces fresh feature evidence.
- Changed feature extraction config forces fresh feature evidence.
- Runtime loop fake tests pass without changing runtime loop behavior.

Run focused measurement tests:

```powershell
python -m pytest `
  tests\unit\test_measurement_provider.py `
  tests\unit\test_measurement.py `
  -q
```

Run provider/cache compatibility tests:

```powershell
python -m pytest `
  tests\unit\test_feature_provider.py `
  tests\unit\test_feature_stage_cache.py `
  tests\unit\test_feature_core_types.py `
  -q
```

If earlier phases used different focused test filenames, run the actual provider/cache test files and explain the substitution.

Run runtime/lifecycle compatibility tests:

```powershell
python -m pytest `
  tests\unit\test_runtime_loop_fake.py `
  tests\unit\test_checkpoint_lifecycle.py `
  tests\unit\test_tool_state.py `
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
  src\fpl26_agent\runtime `
  src\fpl26_agent\features `
  tests\unit\test_measurement_provider.py
```

### Lightweight Benchmark Verification

Nothing in this prompt should change production measurement or runtime-loop behavior, so verification must include a small benchmark smoke.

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
  --output-dir "tools\benchmark\outputs\restructure_phase11_dry_run_$stamp" `
  --work-dir "tools\benchmark\_work\restructure_phase11_dry_run_$stamp"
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
  --output-dir "tools\benchmark\outputs\restructure_phase11_feature_only_$stamp" `
  --work-dir "tools\benchmark\_work\restructure_phase11_feature_only_$stamp"
```

If `vexriscv_re-place_2025.1` is unavailable locally, use `amd_mini-isp_2025.1`. Keep the run to one DCP.

Because Phase 11 specifically protects previous-attempt overlay behavior, also run a focused real-tool smoke that exercises a post-action measurement when Vivado/RapidWright are available:

```powershell
$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
python tools\feature_extraction\feature_extraction_benchmark.py `
  --filter vexriscv_re-place_2025.1 `
  --max-dcps 1 `
  --compile-worker auto `
  --max-paths 200 `
  --nworst 10 `
  --top-k-candidate-groups 5 `
  --exercise-physopt-integration `
  --physopt-action physopt.runtime `
  --output-dir "tools\feature_extraction\outputs\restructure_phase11_physopt_$stamp" `
  --work-dir "tools\feature_extraction\_work\restructure_phase11_physopt_$stamp"
```

If this focused physopt smoke is blocked by local tool/runtime availability, document the blocker and rely on the focused unit tests for previous-attempt cache/overlay proof. Do not claim real-tool previous-attempt proof unless the smoke actually ran and the output was inspected.

Inspect benchmark outputs, not just exit codes. Verify:

- feature-only scenario reaches the existing measure-only/extraction path,
- no candidate action is executed in the feature-only general benchmark,
- `final_feature_matrix.json` remains present and compact,
- `candidate_path_group_snapshot.json` and `global_context.json` remain present,
- generated path-group artifacts remain present if the design has failing seed paths,
- no production artifact names were renamed or removed,
- no measurement/provider cache debug dumps, raw Tcl dumps, raw Java reports, or raw worker payloads were added,
- benchmark summary reports success for the selected DCP,
- if the physopt integration smoke ran, `post_physopt_feature_extraction.json` contains the expected `previous_attempts` overlay in the post-measurement feature snapshot.

A regression includes:

- `measure_current_best(...)` return shape drift,
- runtime loop fake behavior changes,
- runtime loop control flow changes,
- measurement calling legacy contest-clock/path query fallbacks,
- contest Fmax calculation changes,
- fast gate missing or called extra times,
- previous attempts causing design evidence recomputation for the same design state,
- previous attempts missing from measurement-facing snapshots,
- cached design facts mutated by overlay application,
- promoted/new design state reusing stale feature evidence,
- output drift in feature snapshot artifacts,
- artifact name drift,
- raw cache/debug data appearing in production artifacts or default views.

## Failure Handling

Do not delete, skip, or weaken failing tests or benchmark validations merely to make Phase 11 pass.

A failing check should generally be preserved and the implementation fixed when it still represents intended behavior.

A check may be rewritten only when:

- it asserts behavior that has intentionally changed in Phase 11,
- the new intended behavior is documented in this prompt or the implementation plan,
- the rewritten check provides equivalent or better coverage,
- and the reason for the rewrite is explained in the final response.

A check may be removed only when:

- it is obsolete,
- it no longer corresponds to a valid requirement,
- replacement coverage exists where appropriate,
- and the final summary explains why removal was correct.

Benchmark failures must be investigated. Do not ignore failures that affect measurement/provider behavior, previous-attempt overlay, feature extraction output, final matrix construction, runtime compatibility, benchmark scenario parsing, artifact names, or existing production control flow.

## Out Of Scope

Do not implement later phases:

- no Phase 12 `planner_boundary` request/response/dispatcher modules,
- no Phase 13 action gateway or boundary-safe physopt request translation,
- no Phase 14 runtime-loop provider migration,
- no Phase 15 rejected-candidate cache reuse proof in runtime loop,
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

Do not broadly update production docs in this prompt. A final documentation cleanup phase owns stale production docs. Only add or adjust small developer-facing docstrings where needed to make `MeasurementProvider` understandable.

If you notice stale production docs while implementing Phase 11, record the filenames and stale topics in your final response for the later documentation phase.

## Completion Criteria

You may finish only after:

- `runtime/measurement_provider.py` exists and exposes `MeasurementProvider`,
- `measure_current_best(...)` delegates through `MeasurementProvider`,
- `measure_current_best(...)` returns the same `CurrentMeasurement` shape,
- previous-attempt overlay changes do not invalidate cached design evidence,
- measurement-facing snapshots still include requested previous attempts,
- cached design facts are not mutated by overlay application,
- promoted/new design state forces fresh feature evidence,
- runtime loop fake tests pass without behavior changes,
- contest-clock metrics and critical paths still come from feature evidence,
- fast gate behavior remains compatible,
- changes are limited to files required for Phase 11,
- relevant context from `context.md` has been respected,
- any external API or tool behavior used by the implementation has been verified through local docs, official docs, upstream source, vendor docs, or internet sources as appropriate,
- focused measurement/provider/cache tests pass,
- lifecycle/tool-state, feature snapshot, and runtime compatibility tests pass,
- the lightweight benchmark dry-run passes,
- a one-DCP real-tool feature-only benchmark smoke passes outside the sandbox, or a concrete environment/tool blocker is documented with the exact command that should be rerun,
- the previous-attempt physopt smoke passes outside the sandbox when tools are available, or a concrete blocker is documented and focused unit tests prove overlay/cache behavior,
- benchmark outputs/artifacts have been inspected for the invariants above,
- no known Phase 11 regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
- the final response summarizes what changed, how it was verified, what sources or docs were used, and what remains intentionally deferred.

Important implementation guidance:
MOST IMPORTANT: First of all keep code SIMPLE and MODULAR. Avoid enormous log dumps or convoluted code when easier/shorter code suffices.

Do not bypass established contracts in the repo. Keep the work limited to the measurement-provider compatibility layer and its direct provider/cache integration. Do not touch DCP loading, checkpoint lifecycle behavior, action execution, recipes, or unrelated code.

Editing the feature extraction benchmark is allowed only for focused Phase 11 verification or small log/artifact inspection support, and only if it does not break other benchmark functionality.

Never finish when the benchmark/tests do not prove that the Phase 11 implementation is working correctly.

Internet usage is always allowed. Use online documentation, upstream source references, API docs, tool manuals, issue trackers, examples, vendor documentation, or other authoritative external sources when useful. Do not rely on memory for external APIs, command behavior, generated artifact details, or Vivado/RapidWright tool behavior if this prompt requires touching them.

This prompt was generated with the assistance of an LLM. Treat it as authoritative guidance for the current implementation task, but do not treat every statement as absolute truth without applying engineering judgment. Your own engineering judgment is leading over the literal wording of this prompt when there is a clear conflict, ambiguity, or evidence from the codebase that the prompt is incomplete or slightly incorrect.

However, this does not give permission to invent broad reimplementations, expand the scope beyond Phase 11 without justification, or ignore established repository rules. Use judgment to implement the intended measurement boundary correctly, not to redesign unrelated systems.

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