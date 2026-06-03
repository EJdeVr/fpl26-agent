Prompt 12

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Add the Phase 12 planner-boundary feature request layer:

```text
src/fpl26_agent/planner_boundary/requests.py
src/fpl26_agent/planner_boundary/responses.py
src/fpl26_agent/planner_boundary/dispatcher.py
src/fpl26_agent/planner_boundary/feature_gateway.py
```

This phase creates a narrow Python request boundary for feature views only. It lets scripted planners, benchmarks, and a later LLM adapter ask for compact feature views without reaching into runtime internals or full debug-shaped feature snapshots.

This is not LLM integration. Do not add JSON schemas, prompt templates, an OpenRouter client, action execution, physopt action translation, runtime-loop migration, diagnostics policy, or benchmark controller-boundary migration in this prompt.

## Required Reading

Read these files before changing code:

- `AGENTS.md`
  - Runtime authority, planner boundaries, action registry authority, benchmark expectations, docs policy, and real-tool benchmark requirements.
- `docs/restructure_plan/implementation_plan.md`
  - Use Phase 12 as the implementation boundary and acceptance criteria.
- `docs/restructure_plan/context.md`
  - Focus on target production stack, feature views being separately requestable, `FeatureProvider` API, production feature summaries, planner request boundary, benchmark compatibility direction, boundary physopt section as future/out-of-scope context, and non-goals.
- `docs/restructure_plan/current_state_inventory.md`
  - Phase 0 inventory and caller map. If this file is missing, stop and report that Phase 0 was not completed.
- Existing Phase 1 through Phase 11 code:
  - `src/fpl26_agent/features/core/bundle.py`
  - `src/fpl26_agent/features/core/design_state.py`
  - `src/fpl26_agent/features/core/cache.py`
  - `src/fpl26_agent/features/core/provider.py`
  - `src/fpl26_agent/features/views/`
  - `src/fpl26_agent/runtime/measurement_provider.py`
  - If these prior phase modules are missing, stop and report which prior phase appears missing. Do not rebuild earlier phases inside this prompt.

Inspect these implementation files only as needed:

- `src/fpl26_agent/features/core/provider.py`
  - Public `FeatureProvider` methods, view return shapes, cache-status metadata, error behavior, and runtime-scope method.
- `src/fpl26_agent/features/views/global_view.py`
  - Compact global feature payload shape.
- `src/fpl26_agent/features/views/group_view.py`
  - Group index, most-critical group, and per-group feature payload shapes.
- `src/fpl26_agent/features/views/overlap_view.py`
  - Pair overlap and compact overlap-summary payload shapes.
- `src/fpl26_agent/features/views/runtime_scope_view.py`
  - Runtime path-group scope shape and where generated Tcl/cleanup Tcl is intentionally exposed.
- `src/fpl26_agent/features/views/planning_view.py`
  - Existing planning-context view helpers, if prior phases added them.
- `src/fpl26_agent/planning/base.py`
  - Current `PlanningRequest`, `PlannedAction`, `PlannerDecision`, and `ActionPlanner` compatibility interfaces.
- `src/fpl26_agent/planning/scripted.py`
  - Current scripted planner behavior that still scrapes most-critical group data from old snapshot shape. Do not migrate it here unless a narrow adapter is required by tests.
- `src/fpl26_agent/runtime/loop.py`
  - Read only to respect authority boundaries. The loop remains the owner of execution, candidate recording, promotion/rejection, rollback, and remeasurement.
- `tools/benchmark/manifest.py` and `tools/benchmark/runtime_bridge.py`
  - Current benchmark scenario parsing and planner compatibility path. Phase 18 owns controller benchmark boundary migration; do not move benchmark scenarios to the new boundary in this prompt unless a tiny smoke hook is needed for verification.
- Relevant tests from prior phases:
  - Provider tests from Phase 9.
  - Cache/provider tests from Phase 10.
  - Measurement-provider tests from Phase 11.
  - Runtime-loop fake tests that confirm no production control-flow drift.

Use `rg` to find direct references to:

```text
FeatureProvider
get_global_features
get_group_index
get_group_features
get_most_critical_group_features
get_overlap_features
get_overlap_summary
get_runtime_scope
PlanningRequest
PlannedAction
PlannerDecision
ActionRegistry
```

Keep the context set focused. Do not inspect or edit broad unrelated recipe, Vivado-session, RapidWright-worker, Java, DCP-loading, checkpoint-lifecycle, or action code unless a narrow Phase 12 compatibility issue requires it.

## Relevant Context From The Restructure Plan

This restructure is a boundary cleanup, not an algorithm rewrite. Preserve:

- current path-group creation semantics,
- current Vivado and RapidWright evidence semantics,
- current physopt recipe behavior,
- current action registry and promotion-gate authority,
- current checkpoint/lifecycle ownership model,
- current contest-clock Fmax calculation,
- current benchmark ability to exercise production behavior.

Production code should compute and return only the information needed by its caller. Do not add logs, timers, Java dumps, raw Tcl dumps, raw worker payload dumps, or debug artifacts merely because they are easy to add. Verbose observability is later diagnostics-policy work.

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

The planner boundary is a Python request boundary that scripted planners, benchmarks, and a later LLM adapter can use. It is not itself the LLM integration phase.

The final system should support independently requesting:

- global design features,
- generated path-group index,
- most-critical group features,
- features for one specific path group,
- overlap statistics between two path groups,
- compact overlap summary across groups,
- runtime path-group scope for selected groups.

The planner boundary should not receive the full feature dump by default. It should receive minimal planning context first and request more detail only when useful.

The central `FeatureProvider` interface should let callers ask for information by intent. Callers should not know whether the result was cached or computed:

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

The provider should compute only the missing stages needed for the requested view:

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

- Asking for global features should not require building every path-group enrichment view.
- Asking for `PG_AUTO_0` should compute only the missing stages needed for that group.
- Asking for overlap between two groups should reuse their already computed group features.
- Asking for runtime scope should expose generated Tcl and cleanup commands to runtime execution, but not to the default planning feature view.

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

Gate these behind later diagnostics policy, not this boundary:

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

Generated Tcl may still be needed internally by runtime scope execution. It should live in the runtime scope/cache, not in the default planning feature view.

The planner request boundary should be narrow and explicit. External callers should not call internal modules, recipes, Vivado, RapidWright, checkpoints, or raw Tcl. They should produce structured Python requests. Later those request objects can be backed by JSON schemas, but that is outside this restructure plan.

Feature request objects for this phase:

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
```

The Phase 13 dispatcher will add action handling later:

```python
        if isinstance(request, ProposePhysopt):
            return self._action_gateway.prepare_physopt(request)
```

Do not add that action path in this prompt.

The boundary should return compact response envelopes with:

- response kind,
- schema/version,
- selected feature payload,
- evidence references,
- cache status,
- validation errors when rejected.

Boundary-safe physopt requests, `ActionGateway`, `physopt_actions.py`, `ActionRegistry` validation through the boundary, and rejection of raw Tcl in action requests are Phase 13 work. External planners must never bypass `ActionRegistry`, but this prompt should not implement action proposal or execution.

## Implementation Scope

Implement only the feature-request planner boundary.

Likely files to create:

```text
src/fpl26_agent/planner_boundary/__init__.py
src/fpl26_agent/planner_boundary/requests.py
src/fpl26_agent/planner_boundary/responses.py
src/fpl26_agent/planner_boundary/feature_gateway.py
src/fpl26_agent/planner_boundary/dispatcher.py
```

Likely tests to create:

```text
tests/unit/test_planner_boundary_feature_gateway.py
tests/unit/test_planner_boundary_dispatcher.py
```

Only edit other files when required for imports, packaging, or focused tests. If you touch any additional production file, explain why it was necessary.

Do not edit DCP loading, checkpoint lifecycle, Vivado session execution, RapidWright transport, Java worker code, action registry, recipes, promotion gate, or runtime-loop execution for this phase.

## Required Behavior

### Requests

Create immutable, typed request objects for feature-only boundary calls. Use simple dataclasses or an equivalent local style consistent with the repository.

Required request types:

```python
GetGlobalFeatures()
ListPathGroups()
GetMostCriticalGroupFeatures()
GetPathGroupFeatures(group_id="PG_AUTO_0")
GetOverlapSummary()
GetOverlapFeatures(left_group_id="PG_AUTO_0", right_group_id="PG_AUTO_1")
GetRuntimeScope(group_ids=("PG_AUTO_0",))
```

Define a `PlannerBoundaryRequest` type/union/base that currently covers only these feature requests.

Validation expectations:

- Group IDs must be non-empty strings after normalization.
- Runtime-scope `group_ids` must normalize to a tuple and must not silently mean "all groups" when empty. Either reject empty input at the request or gateway layer, or document and test a deliberate empty-scope behavior if existing `FeatureProvider` already requires it.
- Pair-overlap requests must reject empty IDs and should reject `left_group_id == right_group_id` unless the existing overlap view explicitly supports self-overlap as meaningful production data.
- Request objects must not contain raw Tcl fields, generated Tcl fields, arbitrary Vivado path-group names, recipe params, checkpoint paths, or action params.

Do not add `ProposePhysopt`, `BoundaryPhysoptRequest`, `PhysoptTarget`, action IDs, or action params in this phase.

### Responses

Create compact typed response envelopes. A suggested shape is:

```python
@dataclass(frozen=True)
class PlannerBoundaryErrorDetail:
    code: str
    message: str
    field: str | None = None

@dataclass(frozen=True)
class PlannerBoundaryResponse:
    kind: str
    schema_version: str
    ok: bool
    payload: Mapping[str, Any] | None = None
    evidence_refs: tuple[str, ...] = ()
    cache_status: Mapping[str, Any] | None = None
    errors: tuple[PlannerBoundaryErrorDetail, ...] = ()
    request_kind: str | None = None
```

You may adjust names or add small helpers to match prior phase style, but keep the same contract:

- success responses are typed and compact,
- validation failures are explicit,
- response kind and schema/version are always present,
- payload contains only the requested feature view,
- evidence references and cache status are compact summaries, not full debug artifacts,
- errors are structured enough for a scripted planner or future JSON adapter to inspect.

Provide a deterministic serialization helper such as `to_json_dict()` only if it fits existing local patterns. Do not add JSON schema files.

### Feature Gateway

Create `FeatureGateway` as the only planner-boundary feature facade over `FeatureProvider`.

Expected data flow:

```text
PlannerBoundaryDispatcher.handle(request)
  -> FeatureGateway.handle(request)
       -> FeatureProvider.get_* view method
       -> PlannerBoundaryResponse
```

Required gateway methods may include:

```python
handle(request: PlannerBoundaryRequest) -> PlannerBoundaryResponse
get_global_features() -> PlannerBoundaryResponse
list_path_groups() -> PlannerBoundaryResponse
get_most_critical_group_features() -> PlannerBoundaryResponse
get_group_features(group_id: str) -> PlannerBoundaryResponse
get_overlap_summary() -> PlannerBoundaryResponse
get_overlap_features(left_group_id: str, right_group_id: str) -> PlannerBoundaryResponse
get_runtime_scope(group_ids: Sequence[str]) -> PlannerBoundaryResponse
```

Validation expectations:

- Validate explicit group IDs against `FeatureProvider.get_group_index()` before calling per-group, pair-overlap, or runtime-scope methods when the group-index view makes that possible.
- Unknown group IDs must fail with a clear boundary error. Do not fall back to the most-critical group, the first group, or all groups.
- No request should call low-level feature extraction modules directly.
- No request should call Vivado, RapidWright, recipes, actions, checkpoints, or runtime-loop execution directly.
- Preserve provider cache behavior. The boundary should not decide whether a view was cached or computed.
- Surface provider cache status if the prior provider/view response exposes compact cache metadata. Do not invent bulky trace logging.
- Surface evidence references only as compact stable references if the provider/view exposes them.

Tcl exposure rule:

- Default planning summaries and feature responses must not include raw generated Tcl text.
- `GetRuntimeScope` is the one feature request in this phase that may expose generated create/cleanup Tcl or resolved runtime scope data, because that view is explicitly for runtime execution.
- Add tests proving Tcl-bearing fields, if present in fake provider data, appear only in the runtime-scope response and are absent from global, group-index, most-critical, per-group, overlap-summary, and pair-overlap responses.

### Dispatcher

Create `PlannerBoundaryDispatcher` as the public request router for this phase.

Expected behavior:

- Accept only Phase 12 feature request objects.
- Route all supported feature requests to `FeatureGateway`.
- Return compact typed responses.
- Unknown request objects or unsupported request kinds must fail with a clear boundary error or a structured error response. Choose one consistent pattern and test it.
- Do not import `ActionRegistry`, action modules, recipes, Vivado/RapidWright sessions, runtime execution helpers, or `PlannedAction`.
- Do not add an action gateway constructor dependency yet unless prior local architecture already requires a placeholder. If a placeholder is unavoidable, it must not be callable in Phase 12 and tests must prove no action path exists.

## Compatibility Requirements

- Existing `PlanningRequest`, `PlannerDecision`, `PlannedAction`, `ActionPlanner`, `NullPlanner`, and `ScriptedPlanner` behavior must remain compatible.
- Existing `measure_current_best(...)`, `MeasurementProvider`, `FeatureProvider`, feature extraction wrappers, and runtime-loop behavior must not change.
- Existing feature extraction artifacts and final feature/planning matrix compatibility views must not change.
- Benchmark scenario parsing and runtime bridge behavior must remain unchanged except for a narrowly justified test hook.
- The boundary must be usable by scripted callers without prior conversation context and without importing feature internals.
- Runtime-loop migration to consume this boundary is Phase 14. General benchmark controller-boundary migration is Phase 18.

## Out Of Scope

Do not implement:

- actual LLM calls, OpenRouter client code, prompt templates, model policies, or JSON schemas,
- `planner_boundary/action_gateway.py`,
- `planner_boundary/physopt_actions.py`,
- `ProposePhysopt`, `BoundaryPhysoptRequest`, or `PhysoptTarget`,
- conversion of boundary action requests into `PlannedAction`,
- any action execution path,
- direct `ActionRegistry` validation from the boundary,
- runtime-loop provider or boundary migration,
- rejected-candidate cache reuse,
- diagnostics policy,
- benchmark manifest request syntax for boundary scenarios,
- Java worker restructuring,
- path-group clustering or anchor-resolution behavior changes,
- generated Tcl semantics changes,
- Vivado signoff, promotion, equivalence, DCP loading, or checkpoint ownership changes.

## Testing Requirements

Prefer narrow prompt-specific tests over broad suites.

Add unit tests using a fake `FeatureProvider` that records calls and returns deterministic compact payloads. The tests should prove:

- every supported request routes through `PlannerBoundaryDispatcher` to the expected gateway/provider method,
- responses are compact typed envelopes with response kind, schema/version, requested payload, evidence refs, cache status, and no unrelated data,
- unknown request objects or unsupported request kinds fail with a clear boundary error or structured error response,
- invalid group IDs fail clearly and do not call per-group, overlap, or runtime-scope provider methods,
- `GetRuntimeScope` validates all requested group IDs against the group index,
- runtime-scope responses can expose Tcl/scope data while default feature/planning responses do not expose raw Tcl,
- no Phase 12 module imports or constructs action execution objects,
- request classes reject or normalize invalid group ID inputs deterministically,
- existing planning compatibility classes still import and behave as before.

Run focused checks such as:

```powershell
python -m compileall -q src\fpl26_agent tests
python -m pytest tests\unit\test_planner_boundary_feature_gateway.py tests\unit\test_planner_boundary_dispatcher.py -q
python -m pytest tests\unit\test_runtime_loop_fake.py -q
```

Also run any existing provider/cache/measurement tests touched by imports or response helpers.

## Benchmark Verification

This phase should not change production runtime behavior. The benchmark is therefore used as a regression guard, not as proof that the runtime already uses the new boundary.

Run a dry-run benchmark inside the sandbox:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --dry-run --runtime loop --planner null --scenarios feature_extraction --filter vexriscv_re-place_2025.1 --max-dcps 1 --max-iterations 0
```

Run a dry-run scripted physopt smoke to confirm the existing planner/action control path still parses and does not accidentally use the new feature boundary:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --dry-run --runtime loop --planner scripted --scenarios physopt.runtime --filter vexriscv_re-place_2025.1 --max-dcps 1 --max-iterations 1
```

When Vivado, Java/RapidWright, and the small DCPs are available, request outside-sandbox execution for a real feature-only smoke:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --runtime loop --planner null --scenarios feature_extraction --filter vexriscv_re-place_2025.1 --max-dcps 1 --max-iterations 0
```

`amd_mini-isp_2025.1` is also an acceptable small representative DCP if `vexriscv_re-place_2025.1` is unavailable.

Inspect the benchmark summary/artifacts enough to confirm:

- the selected scenario completed successfully,
- the feature extraction scenario still requires `runtime=loop`, `planner=null`, and `max_iterations=0`,
- no production benchmark scenario accepted raw Tcl or a boundary action request,
- no output DCP, scratch DCP, or bulky debug artifact was retained unexpectedly,
- no runtime-loop promotion/rejection behavior changed.

A regression includes any changed benchmark scenario parsing, new required planner fields for existing scenarios, action validation drift, runtime-loop failure not explained by environment, missing compact feature artifacts, or new bulky debug/Tcl artifacts in default outputs.

If real tools or DCPs are unavailable, clearly report the environment blocker. Do not claim real-tool proof from dry runs.

## Handling Failing Tests Or Benchmarks

Do not delete failing tests, checks, or benchmark validations just to make the run pass.

A failing check should generally be preserved and the implementation fixed when it still represents intended behavior.

A check may be rewritten only when:

- it asserts behavior that has intentionally changed in Phase 12,
- the new intended behavior is documented in this prompt and in code/docs where appropriate,
- the rewritten check provides equivalent or better coverage,
- and the reason for the rewrite is explained.

A check may be removed only when:

- it is obsolete,
- it no longer corresponds to a valid requirement,
- replacement coverage exists where appropriate,
- and the final summary explains why removal was correct.

Benchmark failures must be investigated. Do not ignore failures that affect Phase 12 behavior or production-control compatibility.

## Documentation

Update production docs only if this phase changes current user-facing architecture or developer-facing interfaces. Likely candidates:

- `docs/planning.md` if the planner-boundary feature gateway becomes a supported developer interface.
- `docs/architecture.md` if the new `planner_boundary` package should be reflected in the architecture overview.

Keep docs concise and current. Do not edit `docs/legacy*`, `docs/api_refs/`, `docs/sources/`, `tools/phase6`, or `tools/phase7`.

## Completion Criteria

You may finish only after:

- Phase 12 request, response, dispatcher, and feature-gateway modules are implemented,
- changes are limited to necessary files and any extra file changes are justified,
- all relevant context from `context.md` has been respected,
- the boundary supports only feature requests and no action execution path exists,
- unknown request kinds and invalid group IDs fail clearly,
- runtime-scope Tcl exposure is limited to runtime-scope responses,
- existing planning/runtime/provider compatibility behavior remains unchanged,
- any external API or tool behavior used by the implementation has been verified from local or authoritative documentation,
- focused unit tests pass,
- the lightweight benchmark checks pass or real-tool blockers are reported honestly,
- outputs, logs, or artifacts have been inspected for correctness,
- no prompt-related regression remains unexplained,
- no stale TODOs remain in implemented code paths,
- and the final response summarizes what changed, how it was verified, what sources/docs were used, and what remains intentionally deferred.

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