# General Runtime, Feature, Diagnostics, And Planner Boundary Restructure Context

## Purpose

This document is the source context for restructuring the controller/runtime,
feature extraction interfaces, diagnostics policy, caching, and the future
planner request boundary.

The goal is to make the current system simpler, more modular, and safer to call
from scripted planners, benchmarks, and a future LLM planner while preserving
the existing internal logic and contest/runtime behavior.

This is primarily a boundary cleanup, not an algorithm rewrite. Preserve:

- the current path-group creation semantics,
- the current Vivado and RapidWright evidence semantics,
- the current physopt recipe behavior,
- the current action registry and promotion-gate authority,
- the current checkpoint/lifecycle ownership model,
- the current contest-clock Fmax calculation,
- the current benchmark ability to exercise production behavior.

Do not add logs, timers, Java dumps, raw Tcl dumps, or debug artifacts merely
because they are easy to add. Production code should compute and return only
the information needed by its caller. Verbose observability must be gated behind
explicit diagnostics policy.

## Current Problems

The system has grown through implementation seams and benchmark validation.
Most of the logic should be preserved, but several boundaries are now blurry.

### Feature Extraction Is The Internal Bus

`src/fpl26_agent/features/extraction.py` currently owns too many
responsibilities:

- live Vivado and RapidWright orchestration,
- feature-stage sequencing,
- path-group stage sequencing,
- feature snapshot construction,
- artifact assembly,
- bundle validation,
- final feature/planning matrix creation,
- runtime measurement support.

It should become a compatibility wrapper over smaller feature/provider modules,
not the primary internal bus for every feature concern.

### The Planning View Is Downstream Of A Debug-Shaped Snapshot

The current planner-facing feature matrix is projected from a large feature
snapshot that also carries verbose diagnostic/debug fields. This makes the
planning view implicitly coupled to a debug-rich artifact shape.

The desired model is:

- core computations return typed evidence objects,
- production feature views project only the fields needed by the caller,
- debug artifacts serialize additional internal detail only when requested.

### Feature Views Are Not Separately Requestable

The final system should support independently requesting:

- global design features,
- generated path-group index,
- most-critical group features,
- features for one specific path group,
- overlap statistics between two path groups,
- compact overlap summary across groups,
- runtime path-group scope for selected groups.

The planner boundary should not receive the full feature dump by default. It
should receive the minimal planning context first and request more detail only
when useful.

### Runtime Measurement And Feature Extraction Are Too Coupled

`runtime.measurement.measure_current_best(...)` currently calls full feature
extraction. The runtime loop may recompute full feature evidence after a
rejected edit only because the attempt history changed.

Rejected edits restore the clean best design. If the design state did not
change, expensive design facts should be reused and only planner attempt
history should be updated.

### Runtime Loop Mixes Control Flow And Trace Policy

`src/fpl26_agent/runtime/loop.py` is the right authority for action execution,
candidate recording, promotion/rejection, and remeasurement, but it currently
mixes:

- planning request construction,
- action validation and preparation,
- action execution,
- candidate/provenance artifact indexing,
- tool-state snapshot capture,
- planner/action traces,
- measurement and remeasurement policy.

The loop should keep control authority, but diagnostics and measurement should
move behind explicit interfaces.

### Planning Still Receives A Full Snapshot

`PlanningRequest` can carry the full feature snapshot. That is useful for old
scripted behavior, but it is not the desired request boundary. The future
planner request should carry compact feature views plus requestable references,
not a large internal artifact.

### Action Schemas Are Internal, Not Boundary-Safe

`actions/physopt.py` exposes internal/manual params such as `vivado_tcl` and
`vivado_path_groups`. Those can remain for internal compatibility, but the
planner boundary should not expose them directly.

External planners should choose a registered action and a legal target scope.
They should not provide raw Tcl, generated path-group Tcl, arbitrary Vivado
path-group names, or direct recipe parameters that bypass the normal validation
path.

### Diagnostics Are Scattered Across Feature, Runtime, Tool, And Benchmark Code

The current benchmark and runtime code records feature evidence, runtime
traces, tool calls, candidate/provenance artifacts, promotion-gate evidence,
DCP retention, and safety classification. These are different concerns.

A feature-only debug policy is too narrow. The system needs a run-level
diagnostics/evidence policy with feature diagnostics as one sub-policy.

### Java Candidate Group Feature Code Is Too Monolithic

`java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupFeatureService.java`
is a large service containing:

- RPC entry logic,
- input parsing,
- group mapping,
- placement geometry,
- fanout,
- route-branch feature extraction,
- route pressure,
- congestion/pressure overlap,
- JSON rendering,
- many internal model classes.

It should be split into cohesive Java services while preserving output
contracts and behavior.

## Design Principles

1. Preserve behavior first.
2. Split by ownership, not by arbitrary file size.
3. Use typed internal evidence objects instead of large dicts as the internal
   bus.
4. Treat artifacts as projections of internal evidence, not as the internal
   source of truth.
5. Treat external planners as narrow request-boundary callers, not as direct
   access to runtime internals.
6. Do not let external planners call Vivado, RapidWright, recipes,
   checkpoints, or raw Tcl directly.
7. Reuse lifecycle state as the authority for design identity.
8. Keep previous attempts as planner overlay data, not part of cached design
   facts.
9. Gate verbose diagnostics and bulky artifacts behind explicit policy.
10. Keep production runs quiet and compact by default.
11. Keep benchmarks compatible with the public boundary once it exists, without
    making benchmark refactoring a goal by itself.

## Target Production Stack

The runtime/controller owns execution. Feature and planner-boundary modules are
services it uses; they are not above the runtime loop in the execution
authority hierarchy.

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

The planner boundary is not an LLM integration phase. It is a Python request
boundary that scripted planners, benchmarks, and a later LLM adapter can all
use. Benchmarks may still contain direct developer stage harnesses, but
controller behavior should be proven through the same boundary used by the
runtime.

## Target Module Shape

The exact file names can shift as implementation reveals better local names,
but ownership should remain clear.

```text
src/fpl26_agent/features/core/
  provider.py          # FeatureProvider: lazy cached public API
  pipeline.py          # stage orchestration, no artifact-writing policy
  bundle.py            # typed DesignEvidenceBundle and stage outputs
  cache.py             # FeatureStageCache and cache records
  design_state.py      # lifecycle-derived FeatureDesignState
  validation.py        # bundle and stage invariants

src/fpl26_agent/features/path_groups/
  service.py           # path-group orchestration facade
  seed_pool.py         # failing seed-pool export wrapper
  branch_extraction.py # branch extraction stage wrapper
  anchor_resolution.py # anchor resolution stage wrapper
  clustering.py        # cluster/fallback group builder wrapper
  generated_tcl.py     # generated Tcl rendering and resolution wrapper

src/fpl26_agent/features/views/
  global_view.py       # compact global feature view
  group_view.py        # one path-group feature view
  overlap_view.py      # pair and summary overlap views
  runtime_scope_view.py# runtime path-group Tcl/scope view
  planning_view.py     # combines requested planner-facing views only

src/fpl26_agent/features/artifacts/
  writer.py            # production/debug artifact writing
  manifests.py         # artifact manifests and filenames

src/fpl26_agent/runtime/
  measurement_provider.py # cached measurement facade over FeatureProvider
  diagnostics.py          # runtime diagnostics policy/projection helpers

src/fpl26_agent/diagnostics/
  policy.py            # run-level diagnostics/evidence policy
  events.py            # compact event model, if needed
  retention.py         # output/scratch/failure artifact retention policy

src/fpl26_agent/planner_boundary/
  requests.py          # decoded request objects, later JSON schema compatible
  responses.py         # compact response envelopes
  dispatcher.py        # maps requests to provider/action gateway calls
  feature_gateway.py   # feature-view request handling
  action_gateway.py    # validates proposed actions through ActionRegistry
  physopt_actions.py   # boundary-safe physopt request translation
```

The current `extract_feature_evidence(...)` can remain as a compatibility
wrapper during migration:

```python
def extract_feature_evidence(...):
    provider = FeatureProvider(...)
    bundle = provider.get_full_production_bundle()
    return legacy_result_from_bundle(bundle)
```

This allows tests and benchmark harnesses to keep working while internals move
behind cleaner boundaries.

## Feature Provider API

The central feature interface should be a lazy cached provider. Callers ask for
information by intent. They should not know whether the result was cached or
computed.

Suggested shape:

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

The controller loop and planner boundary should use this provider instead of
calling low-level feature extraction modules directly.

## Lazy Stage Graph

Feature stages should form a cached dependency graph. The provider computes
only the missing stages needed for the requested view.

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

Examples:

- Asking for global features should not require building every path-group
  enrichment view.
- Asking for `PG_AUTO_0` should compute only the missing stages needed for that
  group.
- Asking for overlap between two groups should reuse their already computed
  group features.
- Asking for runtime scope should expose generated Tcl and cleanup commands to
  runtime execution, but not to the default planning feature view.

## Lifecycle-Aware Design State

Do not invent a parallel design-state authority. The feature cache should be a
consumer of the existing lifecycle/tool-state code.

`CheckpointLifecycle` already tracks:

- generation ID,
- durable best checkpoint,
- Vivado clean-best/candidate/unknown state,
- RapidWright clean-best/candidate/unknown state,
- current candidate handle,
- checkpoint identity.

Feature cache identity should be derived from lifecycle, normally through
`feature_checkpoint_identity()`.

Suggested type:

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

This preserves lifecycle semantics. The provider can enforce that expensive
features are normally computed from clean-best state and that unknown/stale
engine state cannot silently serve RapidWright-dependent evidence.

## Previous Attempts Are An Overlay

Previous attempts must not be part of the expensive design-feature cache.

Separate:

```text
DesignEvidenceBundle
  stable facts for one lifecycle design state

PlannerContextOverlay
  previous attempts, iteration, history, planner-facing notes
```

If a candidate is rejected and lifecycle restores the clean best, the provider
should reuse the same `DesignEvidenceBundle` and only update the overlay.

If a candidate is promoted, lifecycle advances to a new generation/checkpoint
identity. The provider should refresh its design state. Cache misses should
then naturally recompute requested features for the new design.

## Measurement Provider

`measure_current_best(...)` should eventually become a compatibility wrapper
over a cached measurement provider.

Target shape:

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

The runtime loop should not decide whether a feature view was cached or
computed. It should ask for a measurement/planning context and let the provider
resolve cache state internally.

Rejected/no-design-change attempts should update only the planner overlay.
Promoted candidates should advance lifecycle state and naturally invalidate
feature stage keys for the new design.

## Runtime Loop Integration

The runtime loop should keep authority for:

- registered action validation,
- tool-state readiness checks,
- candidate execution,
- candidate recording,
- promotion/rejection,
- rollback/restore,
- final run result assembly.

It should depend on feature/measurement providers and diagnostics policy rather
than directly owning every feature and trace concern.

Target shape:

```python
feature_provider = FeatureProvider(
    lifecycle=tool_state.lifecycle,
    vivado_session=active_vivado,
    rw_worker=active_rw,
    target_clock=context.contest_clock,
    cache=feature_cache,
)

planning_context = feature_provider.get_planning_context(
    PlanningContextRequest(
        include_global=True,
        include_most_critical_group=True,
        include_overlap_summary=True,
    )
)

decision = planner.choose(planning_context)
execution = action_gateway.execute(decision)

if rejected:
    feature_provider.record_attempt_overlay(previous_attempt_record)
    # no design recompute

if promoted:
    feature_provider.refresh_design_state()
    # recompute lazily when requested
```

The provider hides cache/recompute details from the controller.

## Run Diagnostics Policy

Do not make feature debug the master switch. The system needs a run-level
diagnostics/evidence policy because feature evidence, runtime traces, tool
calls, benchmark timelines, DCP retention, and promotion evidence are separate
concerns.

Suggested shape:

```python
@dataclass(frozen=True)
class RunDiagnosticsPolicy:
    profile: Literal["production", "audit", "debug", "benchmark"] = "production"
    feature: FeatureDiagnosticsPolicy = FeatureDiagnosticsPolicy()
    runtime: RuntimeDiagnosticsPolicy = RuntimeDiagnosticsPolicy()
    tool: ToolDiagnosticsPolicy = ToolDiagnosticsPolicy()
    benchmark: BenchmarkDiagnosticsPolicy = BenchmarkDiagnosticsPolicy()
    retention: ArtifactRetentionPolicy = ArtifactRetentionPolicy()
```

The important distinction:

- Always keep correctness evidence.
- Gate observability/debug evidence.
- Gate artifact retention separately.

Correctness evidence should remain available in production:

- checkpoint identity,
- lifecycle generation/design state,
- cache key and cache hit/miss status,
- contest-clock metrics,
- action params after validation,
- prepared action ID and attempt key,
- candidate result,
- recipe certificate/provenance,
- promotion-gate result,
- equivalence result,
- final official checkpoint identity.

Debug/observability evidence should be opt-in:

- timelines,
- raw feature stage dumps,
- full critical path dumps,
- full branch/PIP/node records,
- raw Java reports,
- raw worker payloads,
- raw Tcl text,
- full planner traces,
- full Vivado/RapidWright stdout tails.

Retention should be separate:

- output DCPs,
- scratch DCPs,
- rejected candidate DCPs,
- failure-forensics DCPs,
- raw logs.

## Diagnostics Sub-Policies

Example sub-policy shapes:

```python
@dataclass(frozen=True)
class FeatureDiagnosticsPolicy:
    write_stage_artifacts: bool = False
    include_operation_timeline: bool = False
    include_raw_seed_paths: bool = False
    include_branch_segments: bool = False
    include_branch_pips_and_nodes: bool = False
    include_anchor_candidates: bool = False
    include_anchor_rejection_samples: bool = False
    include_emit_resolution_attempts: bool = False
    include_generated_tcl_text: bool = False
    include_route_branch_diagnostics: bool = False
    include_fanout_diagnostics: bool = False
    include_overlap_diagnostics: bool = False
    include_java_raw_reports: bool = False

@dataclass(frozen=True)
class RuntimeDiagnosticsPolicy:
    include_planner_trace: bool = False
    include_action_prepared_record: bool = False
    include_action_execution_record: bool = False
    include_tool_state_snapshots: bool = False

@dataclass(frozen=True)
class ToolDiagnosticsPolicy:
    include_vivado_tcl_scripts: bool = False
    include_vivado_stdout_tail: bool = False
    include_rw_raw_requests: bool = False
    include_rw_raw_responses: bool = False
    include_tool_timeline: bool = False

@dataclass(frozen=True)
class BenchmarkDiagnosticsPolicy:
    include_case_timeline: bool = True
    include_safety_classification: bool = True
    include_full_feature_snapshot_summary: bool = False
    include_per_call_artifacts: bool = False
```

Prefer booleans plus caps instead of unlimited dumps:

```python
max_branch_segments: int = 0
max_anchor_candidates: int = 0
max_rejection_samples: int = 0
max_stdout_tail_lines: int = 50
max_raw_payload_bytes: int = 0
```

Production should be boring: compact summaries and required provenance.
Benchmark/debug profiles can ask for noisy evidence explicitly.

## Production Feature Summaries

Keep compact production summaries:

- design identity and cache status,
- contest-clock Fmax, WNS, TNS, and clock period,
- seed count and worst path identity,
- generated group IDs, kinds, counts, widths, and coverage,
- current most-critical group ID,
- emit-through object summary,
- generated Tcl resolution status,
- cross-group summary,
- derived evidence flag summary,
- runtime/action scope summary when requested.

Gate these behind diagnostics policy:

- full branch segment lists,
- PIP and node arrays,
- full anchor candidate lists,
- all rejected anchor samples,
- all emit-through resolution attempts,
- raw generated Tcl in planning views,
- raw Java enrichment reports,
- route branch diagnostics,
- fanout sink samples,
- full overlap region diagnostics,
- benchmark timelines in production runs,
- large Java dumps and raw worker payloads.

Generated Tcl may still be needed internally by runtime scope execution. It
should live in the runtime scope/cache, not in the default planning feature
view.

## Artifact Policy

Artifact writing should move out of core extraction.

Suggested writers:

```python
FeatureArtifactWriter.write_production_bundle(bundle, views)
FeatureArtifactWriter.write_debug_bundle(bundle, diagnostics_policy)
```

Production artifacts should be compact and stable. Debug artifacts may preserve
verbose branch, anchor, Tcl, and Java details only when explicitly requested.

The core pipeline should return evidence. It should not decide which bulky
debug files to write.

## Planner Request Boundary

The planner request boundary should be narrow and explicit. It is not the LLM
integration itself. It is the Python API that scripted planners, benchmarks,
and a future LLM adapter can use without reaching into runtime internals.

External callers should not call internal modules, recipes, Vivado,
RapidWright, checkpoints, or raw Tcl. They should produce structured Python
requests. Later those request objects can be backed by JSON schemas, but that
is outside this restructure plan.

Example feature request objects:

```python
GetGlobalFeatures()
ListPathGroups()
GetMostCriticalGroupFeatures()
GetPathGroupFeatures(group_id="PG_AUTO_0")
GetOverlapFeatures(left_group_id="PG_AUTO_0", right_group_id="PG_AUTO_1")
GetOverlapSummary()
GetRuntimeScope(group_ids=["PG_AUTO_0"])
```

Dispatcher shape:

```python
class PlannerBoundaryDispatcher:
    def handle(self, request: PlannerBoundaryRequest) -> PlannerBoundaryResponse:
        if isinstance(request, GetGlobalFeatures):
            return self._features.get_global_features()
        if isinstance(request, GetPathGroupFeatures):
            return self._features.get_group_features(request.group_id)
        if isinstance(request, ProposePhysopt):
            return self._action_gateway.prepare_physopt(request)
```

The boundary should return compact response envelopes with:

- response kind,
- schema/version,
- selected feature/action payload,
- evidence references,
- cache status,
- validation errors when rejected.

## Boundary Physopt Action Space

External planners should not see the raw `ActionRegistry` schema directly.
Internal schemas can keep manual/internal params, but the boundary should expose
a safer physopt request shape.

Suggested request shape:

```python
@dataclass(frozen=True)
class BoundaryPhysoptRequest:
    action_id: str
    target: PhysoptTarget
    rationale: str = ""
    evidence_refs: tuple[str, ...] = ()

@dataclass(frozen=True)
class PhysoptTarget:
    mode: Literal["global", "most_critical_group", "groups"]
    group_ids: tuple[str, ...] = ()
```

Boundary translation:

```text
global
  -> no target_path_group_ids

most_critical_group
  -> ask FeatureProvider for current-most-critical candidate group ID

groups
  -> validate group IDs against FeatureProvider.get_group_index()

action_id
  -> must be executable, registered, and tagged physopt

final params
  -> validated through ActionRegistry.validate_params(...)
```

The external planner never supplies raw Tcl. It never supplies generated
path-group Tcl. It does not invent Vivado path-group names. It only chooses a
registered physopt action and a legal target scope.

`action_gateway.py` should be the only place that turns a boundary-facing
action request into a `PlannedAction`.

Action flow:

```text
Planner structured request
  -> Python decode
  -> PlannerBoundaryDispatcher
  -> ActionGateway
  -> ActionRegistry validation
  -> PreparedAction / PlannedAction
  -> normal runtime/action execution
  -> promotion gate remains the only durable promotion path
```

Initial boundary-safe physopt scope should ignore custom RapidWright edit
recipes such as reroute, detour movement, and clustered replication. Those can
remain internal or later-stage work.

## Benchmark Compatibility

Benchmark cleanup is not the goal. Existing benchmark harnesses may remain
large and practical as long as they stay compatible with production behavior.

There are currently two benchmark worlds:

- `tools/benchmark/run_recipe_portfolio_benchmark.py` already uses the runtime
  loop and is close to the real controller path.
- `tools/feature_extraction/feature_extraction_benchmark.py` directly calls
  feature stages, `extract_feature_evidence`, `measure_current_best`, and
  smoke helpers. That is useful as a developer/stage harness.

Once the planner boundary exists, controller-level benchmarks should drive
boundary requests rather than constructing raw `PlannedAction` objects
directly.

Example scenario shape:

```yaml
scenarios:
  - id: physopt_runtime_most_critical
    controller: planner_boundary
    requests:
      - type: get_global_features
      - type: get_most_critical_group
      - type: propose_physopt
        action_id: physopt.runtime
        target:
          mode: most_critical_group
```

The benchmark should verify:

- request went through the planner boundary dispatcher,
- action went through `ActionRegistry`,
- group IDs came from `FeatureProvider`,
- no raw Tcl was accepted from the request,
- runtime executed the normal loop,
- promotion/rejection still came from the promotion gate.

The general benchmark is the controller/runtime proof. Its `feature_extraction`
scenario is the controller-compatible feature-only mode. The legacy
`tools/feature_extraction/feature_extraction_benchmark.py` harness should be
treated as developer tooling only: do not add new production requirements to
it, and retire it once direct stage tests plus the general benchmark
`feature_extraction` scenario cover the required cases.

## Java Worker Restructure

Split `CandidateGroupFeatureService.java` into cohesive services while keeping
the RPC output contract stable.

Suggested Java split:

```text
CandidateGroupFeatureService.java      # thin RPC/service facade
CandidateGroupInputParser.java         # request parsing and validation
CandidateGroupMapper.java              # predicate/group object mapping
PlacementGeometryService.java          # geometry and placement balance
FanoutFeatureService.java              # fanout and hot-net evidence
RouteBranchFeatureService.java         # route branch geometry/evidence
RoutePressureService.java              # full-design route pressure and cache
CongestionOverlapService.java          # Vivado/RW overlap computation
CandidateGroupJsonWriter.java          # response serialization
CandidateGroupModels.java              # shared model classes
RapidWrightDesignAnalysisCache.java    # per-loaded-design reusable indices
```

Preserve current behavior. This is a move/split cleanup, not a logic rewrite.

The Java worker can maintain an explicit design-analysis cache for reusable
internal lookups:

- net to routed graph,
- `(net, source_pin, sink_pin)` to branch walk result,
- logical pin to candidate site pins,
- cell/pin coordinates,
- route pressure windows,
- macro/site classification.

The cache must be keyed by loaded checkpoint identity and relevant config caps.
It must not return stale evidence for a changed checkpoint.

## Ownership And Extraction Targets

Focus cleanup on boundaries that block the future controller/planner request
interface. Each migration should preserve public behavior and leave a wrapper
behind until direct callers have moved.

| Current area | Current problem | New owner | Compatibility rule |
| --- | --- | --- | --- |
| `src/fpl26_agent/features/extraction.py` | Orchestration, stage sequencing, artifact assembly, validation, final matrix construction, and legacy result assembly are mixed. | `features/core/pipeline.py`, `features/core/provider.py`, `features/core/bundle.py`, `features/artifacts/writer.py` | `extract_feature_evidence(...)` remains as the compatibility wrapper until runtime, tests, and benchmarks use the provider. |
| `src/fpl26_agent/features/llm_matrix.py` | Planner-facing features are projected from the full debug-shaped feature snapshot. | `features/views/global_view.py`, `group_view.py`, `overlap_view.py`, `planning_view.py` | Keep the existing final matrix artifact as a compatibility view during migration. |
| `src/fpl26_agent/features/vivado_timing.py` | Seed-pool export and detailed timing-path conversion are feature stages but are not owned by a provider stage boundary. | `features/path_groups/seed_pool.py` and timing stage result types | Timing export behavior and artifact shape stay unchanged at first. |
| `src/fpl26_agent/features/path_group_branch_extraction.py` | Python branch extraction orchestration and report projection should be a stage boundary. | `features/path_groups/branch_extraction.py` | RapidWright RPC inputs/outputs stay compatible. |
| `src/fpl26_agent/features/path_group_anchor_resolution.py` | Candidate construction, lazy resolver interaction, selected-anchor summaries, and diagnostics projection are together. | `features/path_groups/anchor_candidates.py`, `anchor_resolution.py`, `anchor_diagnostics.py` | Anchor ranking, lazy resolution, fallback behavior, and invariants stay unchanged. |
| `src/fpl26_agent/features/path_group_creation.py` | Group models, clustering algorithm, serialization, sanity checks, and compatibility helpers are together. | `features/path_groups/models.py`, `clustering.py`, `serialization.py`, `validation.py` | Generated group IDs, group kinds, metadata, and Tcl contract stay unchanged. |
| `src/fpl26_agent/features/vivado_path_groups.py` | Generated Tcl rendering and cheap Tcl resolution are stage behavior but also runtime-critical helpers. | `features/path_groups/generated_tcl.py` and `features/views/runtime_scope_view.py` | Runtime still receives generated create/cleanup Tcl through a validated runtime scope. |
| `src/fpl26_agent/features/rapidwright_mapping.py` | Payload validation, enrichment projection, summaries, and feature-view preparation are mixed. | `features/enrichment/rapidwright_mapping.py`, `features/views/group_view.py` | Enrichment output contracts stay stable during migration. |
| `src/fpl26_agent/features/cross_group.py` | Cross-group evidence is both production feature data and an overlap view source. | `features/enrichment/cross_group.py`, `features/views/overlap_view.py` | Existing cross-group diagnostics and final feature fields remain available. |
| `src/fpl26_agent/features/derived_evidence.py` | Derived flags should be a compact projection over core evidence, not a reason to keep debug snapshots as the internal bus. | `features/views/derived_flags_view.py` or `features/views/global_view.py` | Existing derived flag names and values stay stable. |
| `src/fpl26_agent/features/contracts.py` | Artifact names, schema versions, and feature contracts are scattered through extraction code. | `features/artifacts/manifests.py` plus existing contract constants as needed | Do not rename artifacts during early migration. |
| `src/fpl26_agent/feature_extraction_limits.py`, `src/fpl26_agent/config.py`, `configs/default.yaml` | Limits and config fields need stable fingerprints for cache keys and diagnostics policy. | `features/core/design_state.py`, `features/core/cache.py`, diagnostics policy types | Config semantics stay unchanged; only add fingerprints/ownership. |
| `src/fpl26_agent/runtime/measurement.py` | Full measurement, feature extraction, previous-attempt injection, and result assembly are coupled. | `runtime/measurement_provider.py` | `measure_current_best(...)` remains as a wrapper. |
| `src/fpl26_agent/runtime/loop.py` | Control authority is correct, but measurement policy, planning context assembly, candidate traces, and artifact indexing are mixed. | Runtime loop keeps control; `MeasurementProvider`, planner boundary, diagnostics policy, and history stores own the rest. | Promotion/rejection, rollback, and remeasurement semantics must not change. |
| `src/fpl26_agent/runtime/context.py` | Runtime context has no single place for provider/cache/diagnostics configuration. | Add provider/cache/diagnostics fields only when callers need them | Existing construction paths remain compatible. |
| `src/fpl26_agent/runtime/tool_state.py`, `src/fpl26_agent/validation/checkpoint_lifecycle.py` | Lifecycle is the design-state authority and must not be bypassed by a parallel cache key. | `features/core/design_state.py` consumes lifecycle state | Lifecycle remains authoritative for clean best, candidate, rejected, and promoted states. |
| `src/fpl26_agent/planning/base.py`, `src/fpl26_agent/planning/scripted.py` | Planners receive full snapshots and scripted behavior scrapes current-most-critical groups from snapshot shape. | `PlanningContextView` and planner-boundary feature responses | Scripted planner behavior stays supported through adapters. |
| `src/fpl26_agent/actions/physopt.py` | Internal schema exposes manual/unsafe fields that should not be on the external planner boundary. | `planner_boundary/action_gateway.py`, `planner_boundary/physopt_actions.py` | Internal action schema stays; boundary exposes only safe target modes. |
| `src/fpl26_agent/actions/registry.py` | Registry must remain the final action validator. | Boundary action gateway delegates to the registry | No action execution bypasses the registry. |
| `src/fpl26_agent/recipes/physopt_portfolio.py` | Recipe behavior is production logic and should not be mixed into boundary request decoding. | Recipe stays recipe-owned; boundary only produces validated action params | Physopt provenance/certificates stay unchanged. |
| `src/fpl26_agent/sessions/vivado_session.py` | Tcl validation/helpers and high-level session execution are intertwined. | Session keeps execution; Tcl validation/helpers may move to focused modules after behavior is pinned. | Vivado Tcl behavior and safety checks remain identical. |
| `src/fpl26_agent/sessions/rw_worker_client.py` | Transport, payload construction, and response validation are coupled. | Client transport plus feature/RW payload modules | RPC protocol behavior remains compatible. |
| `src/fpl26_agent/history/candidate_store.py`, `src/fpl26_agent/history/regression_log.py` | Candidate/provenance artifacts and retention are correctness evidence, not random debug output. | Retention policy and history stores | Required provenance is always retained. |
| `src/fpl26_agent/validation/promotion_gate.py`, `equivalence.py`, `recipe_certificates.py` | These are correctness authorities, not diagnostics. | Keep as validation-owned modules | Do not gate or suppress required promotion/equivalence/certificate evidence. |
| `tools/benchmark/*` | Benchmark should remain practical, not necessarily beautiful. | General benchmark should exercise the planner boundary once available | Broad benchmark cleanup is not a restructure goal. |
| `tools/feature_extraction/feature_extraction_benchmark.py` | Legacy developer/stage harness. | Retire after general benchmark `feature_extraction` mode plus focused tests cover the needed cases | Do not add new production requirements to this harness. |
| `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupFeatureService.java` | RPC facade, parsing, feature services, models, and JSON rendering are in one large file. | Smaller Java services with the same RPC output contract | Split after Python contracts are stable. |
| `java/rw_worker/src/main/java/com/fpl26/rw/PathGroupBranchExtractionService.java` | Branch extraction diagnostics and route-walk support should remain separate from candidate-group enrichment. | Keep as branch extraction service; add shared cache only if proven useful | Branch extraction output remains compatible. |

## Prompt-Sized Implementation Plan

Each phase should be small enough for one implementation prompt. A phase should
finish with focused tests and, where it touches runtime behavior, a small
general-benchmark smoke. Do not merge phases merely because they are related.

### Phase 0: Baseline And Inventory

- Record current general benchmark behavior for `feature_extraction` and one
  physopt scenario.
- Add or preserve tests around feature snapshots, runtime loop behavior,
  physopt provenance, benchmark scenario parsing, and promotion/rejection.
- Produce a short module inventory mapping current callers of
  `extract_feature_evidence(...)`, `measure_current_best(...)`, and the final
  feature matrix.
- No code movement beyond tests or tiny compatibility fixes.

Acceptance criteria:

- The inventory identifies all direct production callers of the current feature
  extraction and measurement entry points.
- Existing focused tests for feature snapshots, runtime loop behavior,
  physopt provenance, benchmark manifest/scenario parsing, and promotion
  behavior pass.
- The general benchmark `feature_extraction` scenario and one physopt scenario
  run on the small DCP when Vivado/RapidWright are available.
- No behavior-changing restructure is included in this phase.

### Phase 1: Core Feature Types

- Add `features/core/bundle.py` with typed containers for current stage outputs.
- Add `features/core/design_state.py` with lifecycle-derived
  `FeatureDesignState`.
- Add config/schema fingerprint helpers needed later by cache keys.
- Keep all existing extraction behavior and artifact writing in place.

Acceptance criteria:

- New core types are importable and covered by focused unit tests.
- `FeatureDesignState` is constructed from lifecycle/checkpoint identity rather
  than a parallel design-state source.
- Fingerprints are deterministic for equivalent config/schema inputs.
- Existing feature extraction tests and runtime loop fake tests still pass.

### Phase 2: Feature View Modules

- Move global feature projection out of `llm_matrix.py` into
  `features/views/global_view.py`.
- Add path-group index and most-critical group view builders.
- Keep `llm_matrix.py` as a compatibility wrapper over the new views.
- Preserve final feature matrix output byte-for-byte where practical.

Acceptance criteria:

- Global, path-group index, and most-critical group views can be built without
  callers importing `llm_matrix.py`.
- `llm_matrix.py` delegates to the new view builders.
- Existing final matrix/schema/determinism tests pass or intentional output
  differences are documented and covered.
- No feature extraction stage behavior changes.

### Phase 3: Group And Overlap Views

- Add per-group feature view and overlap summary/pair view builders.
- Move only projection logic from `llm_matrix.py`, `cross_group.py`, and
  derived-evidence consumers.
- Do not change RapidWright enrichment, cross-group evidence, or derived flag
  semantics.

Acceptance criteria:

- Per-group, overlap summary, and pair-overlap views are separately callable.
- View builders reuse existing evidence and do not trigger new extraction
  behavior.
- Cross-group and derived-evidence tests pass with unchanged values.
- The final feature matrix remains compatible through the wrapper path.

### Phase 4: Artifact Writer Boundary

- Add `features/artifacts/writer.py` and `features/artifacts/manifests.py`.
- Move feature artifact assembly out of `features/extraction.py`.
- Keep artifact names, schemas, and required production artifacts unchanged.
- Do not debug-gate artifacts yet except for clearly optional new outputs.

Acceptance criteria:

- `features/extraction.py` delegates artifact writing to the new writer.
- Required artifact filenames and schema versions remain unchanged.
- Golden/schema/artifact tests pass.
- A small feature-only benchmark writes the same required production artifacts.

### Phase 5: Path-Group Stage Wrappers

- Add `features/path_groups/service.py`, `seed_pool.py`,
  `branch_extraction.py`, and `generated_tcl.py` as wrappers over existing
  modules.
- Route `features/extraction.py` through these wrappers.
- Do not move clustering or anchor logic yet.
- Verify generated group artifacts and runtime Tcl contracts are unchanged.

Acceptance criteria:

- Extraction reaches seed-pool export, branch extraction, and generated Tcl via
  the new wrappers.
- Generated group snapshots, generated Tcl artifacts, and Tcl resolution
  artifacts remain compatible.
- Runtime physopt tests still resolve generated candidate groups correctly.
- No clustering, anchor ranking, or fallback behavior changes.

### Phase 6: Path-Group Creation Split

- Split `path_group_creation.py` into models, clustering, serialization, and
  validation modules.
- Keep the public imports or compatibility wrappers used by tests and runtime.
- Preserve group IDs, group kinds, generated metadata, width caps, and fallback
  behavior.

Acceptance criteria:

- Old public imports continue to work or are updated in one controlled pass.
- Unit tests for path-group creation, generated Tcl, and feature snapshots pass.
- Generated groups are byte-for-byte or semantically equivalent to pre-split
  outputs.
- No runtime/controller behavior changes.

### Phase 7: Anchor Resolution Split

- Split `path_group_anchor_resolution.py` into candidate construction,
  resolver interaction, selected-anchor summaries, and diagnostics projection.
- Preserve lazy resolution ranking and unresolved/non-routed classification.
- Keep diagnostics compact by default.

Acceptance criteria:

- Anchor resolution tests pass with unchanged selected anchors and fallback
  reasons where deterministic.
- Non-routed, unresolved, and disconnected classifications remain stable.
- Default production output does not grow new bulky diagnostics.
- A focused feature-only benchmark shows generated groups still pass sanity
  checks.

### Phase 8: Enrichment And Derived Evidence Split

- Split RapidWright mapping payload validation, enrichment projection,
  cross-group projection, and derived flag projection into smaller Python
  modules.
- Keep Java/RW RPC payloads and outputs compatible.
- Keep final feature matrix fields stable.

Acceptance criteria:

- RapidWright mapping payload-limit tests and worker feature-source tests pass.
- Cross-group and derived-evidence outputs remain compatible.
- Final feature matrix schema/determinism tests pass.
- Java/RW RPC payload names and required fields are unchanged.

### Phase 9: FeatureProvider Compatibility Layer

- Add `features/core/provider.py`.
- Initially delegate to the existing pipeline and wrappers.
- Expose methods for global features, path groups, most-critical group,
  per-group features, overlap, and runtime scope.
- Keep `extract_feature_evidence(...)` as the legacy wrapper.

Acceptance criteria:

- `FeatureProvider` can serve all documented feature/view methods.
- `extract_feature_evidence(...)` delegates through the provider or shares the
  same pipeline without output drift.
- Existing feature extraction and runtime tests pass.
- Provider callers do not need to know whether evidence was computed or reused.

### Phase 10: In-Memory Stage Cache

- Add `features/core/cache.py`.
- Cache provider stage outputs by `FeatureDesignState`, stage name,
  config/schema fingerprint, and dependency fingerprints.
- Add tests for cache hit/miss behavior.
- Do not change runtime loop behavior yet.

Acceptance criteria:

- Cache keys include lifecycle-derived design state and relevant config/schema
  fingerprints.
- Equivalent requests hit the cache; changed design/config/schema inputs miss.
- Cache entries never bypass lifecycle clean-best/candidate state checks.
- Runtime behavior is unchanged because the loop has not migrated yet.

### Phase 11: MeasurementProvider

- Add `runtime/measurement_provider.py`.
- Make `measure_current_best(...)` delegate through the provider while keeping
  its public return shape.
- Separate design facts from previous-attempt overlay in measurement assembly.
- Add tests proving previous-attempt-only changes do not require recomputing
  cached design facts.

Acceptance criteria:

- `measure_current_best(...)` returns the same `CurrentMeasurement` shape.
- Previous-attempt overlay changes do not invalidate cached design evidence.
- Promoted/new design state still forces fresh measurement when required.
- Runtime loop fake tests pass without behavior changes.

### Phase 12: Planner Boundary Types And Feature Gateway

- Add `planner_boundary/requests.py`, `responses.py`, `dispatcher.py`, and
  `feature_gateway.py`.
- Support feature requests only: global, group index, most-critical group,
  per-group, overlap summary, pair overlap, runtime scope.
- This is not LLM integration and does not add JSON schemas or an LLM client.

Acceptance criteria:

- Feature requests return compact typed responses through the dispatcher.
- Unknown request kinds and invalid group IDs fail with clear boundary errors.
- Runtime-scope responses expose Tcl only for runtime execution requests, not
  default planning summaries.
- No action execution path is added in this phase.

### Phase 13: Boundary Action Gateway For Physopt

- Add `planner_boundary/action_gateway.py` and `physopt_actions.py`.
- Translate boundary-safe physopt target modes into normal action params.
- Validate all actions through `ActionRegistry`.
- Reject raw Tcl, generated Tcl, unknown group IDs, and non-executable actions.
- Do not add custom RapidWright edit recipes.

Acceptance criteria:

- Boundary physopt requests produce validated planned actions only through
  `ActionRegistry`.
- `global`, `most_critical_group`, and explicit `groups` targets translate to
  the expected internal params.
- Raw Tcl, generated Tcl, arbitrary Vivado path-group names, unknown group IDs,
  and non-executable actions are rejected by tests.
- Existing internal/manual action paths remain available outside the boundary.

### Phase 14: Runtime Loop Provider Migration

- Update `runtime/loop.py` to request planning context through
  `MeasurementProvider`/`FeatureProvider` where possible.
- Keep action execution, candidate recording, promotion/rejection, rollback,
  and remeasurement authority in the runtime loop.
- Preserve scripted planner behavior through compatibility adapters.

Acceptance criteria:

- Runtime loop still supports existing scripted planners and action registry
  validation.
- Promotion/rejection, candidate store writes, rollback, and remeasurement
  behavior are unchanged.
- Runtime loop fake tests and physopt portfolio/equivalence tests pass.
- A small physopt benchmark still executes through the normal loop.

### Phase 15: Rejected-Candidate Cache Reuse

- Teach the runtime loop/provider integration to reuse cached design evidence
  after rejected/no-design-change attempts.
- Keep previous attempts as planner overlay data.
- Add tests proving promoted candidates advance/invalidate design state while
  rejected candidates return to the clean-best cache entry.

Acceptance criteria:

- Rejected attempts reuse cached clean-best feature evidence when lifecycle
  state returns to the same design.
- Previous-attempt records appear in planner context without recomputing design
  facts.
- Promoted attempts advance design state and miss the old cache entry.
- Runtime tests cover accepted, rejected, and no-design-change paths.

### Phase 16: Diagnostics Policy Skeleton

- Add run-level diagnostics and retention policy types.
- Thread the policy through `RunContext`, measurement/provider construction,
  and benchmark entry points without changing default outputs.
- Keep correctness evidence always enabled.

Acceptance criteria:

- Diagnostics policy types are available from one module and have
  production-safe defaults.
- `RunContext`, provider construction, and benchmark setup can carry the policy.
- Default artifact output is unchanged.
- Correctness evidence cannot be disabled by the policy.

### Phase 17: Gate Bulky Diagnostics

- Move optional feature, runtime, tool, Java, and benchmark dumps behind
  `RunDiagnosticsPolicy`.
- Keep production summaries and required provenance.
- Add tests that production mode does not write bulky debug-only artifacts.

Acceptance criteria:

- Production mode avoids raw stage dumps, raw Tcl dumps, raw Java reports, full
  branch/PIP/node lists, and uncapped traces.
- Debug/benchmark profiles can opt into the needed diagnostics.
- Required recipe provenance, certificates, promotion evidence, equivalence
  evidence, and compact summaries are still written.
- Tests cover production versus debug artifact behavior.

### Phase 18: General Benchmark Boundary Compatibility

- Update the general benchmark to drive planner-boundary requests for
  controller-style scenarios once the boundary is available.
- Keep the `feature_extraction` scenario as the feature-only controller smoke.
- Mark `tools/feature_extraction/feature_extraction_benchmark.py` as legacy
  developer tooling and stop adding new production checks to it.

Acceptance criteria:

- General benchmark can run feature-only and physopt scenarios through the
  controller-compatible path.
- Boundary-driven scenarios prove group IDs come from `FeatureProvider` and
  actions pass through `ActionRegistry`.
- The legacy feature extraction benchmark is no longer required for production
  controller proof.
- Existing useful developer-stage benchmark behavior is not broken
  accidentally.

### Phase 19: Java Split, Facade First

- Split `CandidateGroupFeatureService.java` into parser, models, JSON writer,
  and thin facade classes.
- Keep service behavior and output JSON compatible.
- Run focused Java/RW worker source tests.

Acceptance criteria:

- Java source compiles.
- Existing worker feature-source tests pass.
- RPC request/response JSON is compatible with pre-split output.
- The facade remains thin and contains no large feature algorithms.

### Phase 20: Java Feature Services Split

- Split geometry, fanout, route pressure, congestion overlap, and candidate
  mapping into cohesive Java services.
- Keep `PathGroupBranchExtractionService.java` focused on branch extraction.
- Add shared design-analysis cache only if it preserves outputs and has clear
  benefit.

Acceptance criteria:

- Java source compiles and focused worker tests pass.
- Candidate-group enrichment output is compatible with pre-split output.
- `PathGroupBranchExtractionService.java` remains branch-extraction focused.
- Any shared Java cache is keyed by loaded design identity and covered by tests
  or omitted.

### Phase 21: Remove Compatibility Wrappers

- Remove old direct snapshot/matrix/provider compatibility paths only after
  runtime, tests, and benchmarks no longer depend on them.
- Keep public artifacts and validation evidence required by current workflows.

Acceptance criteria:

- `rg` confirms removed wrappers have no production/test callers.
- Public artifact contracts and required validation evidence remain available.
- Full focused unit/golden tests pass.
- General benchmark feature-only and one physopt scenario still pass when
  tools are available.

### Phase 22: Production Documentation Refresh

- Audit current production-facing docs for stale descriptions of feature
  extraction, runtime measurement, planner/action boundaries, diagnostics,
  artifact contracts, benchmark usage, and Java/RapidWright worker structure.
- Update docs that describe current behavior, including relevant files under
  `docs/`, `README.md`, `tools/benchmark/README.md` or equivalent benchmark
  docs, artifact docs, architecture docs, and developer setup docs.
- Do not rewrite historical prompt files, legacy-development notes, old design
  records, or archived benchmark output.
- Make docs describe the final implemented structure, not planned future work.

Acceptance criteria:

- `rg` audits for removed module names, stale artifact names, obsolete feature
  extraction flow descriptions, old benchmark guidance, and old planner/action
  boundary language have been reviewed.
- Current production docs describe `FeatureProvider`, measurement/provider
  behavior, planner boundary, diagnostics policy, artifact retention, and
  benchmark modes accurately.
- Historical/legacy docs are left untouched except for links that must point to
  current production docs.
- Documentation examples match the implemented CLI/API names.
- Documentation-only changes do not alter code or generated artifacts.

Actual LLM JSON schemas, LLM client integration, and prompt policy are outside
this restructure plan. The plan creates the Python boundary they can use later.

## Non-Goals

Do not do these during the restructuring cleanup:

- change path-group clustering decisions,
- broaden path-group membership beyond failing seed paths,
- change RapidWright branch extraction semantics,
- change generated Tcl semantics,
- change Vivado signoff or promotion rules,
- change contest-clock Fmax calculation,
- change action semantics,
- integrate custom RapidWright edit recipes into the planner boundary,
- let external planners bypass `ActionRegistry`,
- let external planners provide raw Tcl as an execution substitute,
- change checkpoint ownership,
- use debug output as production state,
- add broad logging or raw dumps by default,
- restructure benchmark code solely for cleanliness.

## Completion Direction

The desired final state:

- feature extraction is a set of cached, separately callable stage services,
- lifecycle remains the source of truth for design state,
- expensive feature computations are reused after rejected edits,
- previous attempts are planner overlay data,
- artifacts and planning views are projections of typed evidence,
- diagnostics are controlled by a run-level policy,
- debug data is opt-in,
- the planner boundary is a narrow Python dispatcher over feature views and
  registered actions,
- physopt requests from external planners are target-scoped and Tcl-free,
- controller-level benchmarks can exercise the same boundary requests,
- production runs are compact, deterministic, and not cluttered with
  diagnostic dumps.
