Prompt 13

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Add the Phase 13 boundary action gateway for safe physopt requests:

```text
src/fpl26_agent/planner_boundary/action_gateway.py
src/fpl26_agent/planner_boundary/physopt_actions.py
```

This phase extends the planner boundary from feature requests to boundary-safe physopt action proposals. External callers may choose a registered physopt action and a legal target scope. They must not provide raw Tcl, generated path-group Tcl, arbitrary Vivado path-group names, direct recipe params, checkpoint paths, or schema-bypass action params.

The output of this boundary should be a validated `PlannedAction` or a compact boundary response containing that planned action, ready for the normal runtime loop/action registry path. This prompt must not execute actions.

Do not implement runtime-loop provider migration, rejected-candidate cache reuse, benchmark controller-boundary scenarios, diagnostics policy, Java worker splits, actual LLM JSON schemas, prompt templates, or an LLM client in this prompt.

## Required Reading

Read these files before changing code:

- `AGENTS.md`
  - Runtime authority, planner boundaries, action registry authority, promotion authority, benchmark expectations, docs policy, and real-tool benchmark requirements.
- `docs/restructure_plan/implementation_plan.md`
  - Use Phase 13 as the implementation boundary and acceptance criteria.
- `docs/restructure_plan/context.md`
  - Focus on target production stack, planner request boundary, boundary physopt action space, action schemas being internal/not boundary-safe, `FeatureProvider` group-index/most-critical-group API, benchmark compatibility direction, and non-goals.
- `docs/restructure_plan/current_state_inventory.md`
  - Phase 0 inventory and caller map. If this file is missing, stop and report that Phase 0 has not been completed.
- Existing Phase 12 planner-boundary code:
  - `src/fpl26_agent/planner_boundary/requests.py`
  - `src/fpl26_agent/planner_boundary/responses.py`
  - `src/fpl26_agent/planner_boundary/dispatcher.py`
  - `src/fpl26_agent/planner_boundary/feature_gateway.py`
  - If Phase 12 modules are missing, stop and report that Phase 12 has not been completed. Do not rebuild Phase 12 inside this prompt except for the narrow edits needed to register Phase 13 request routing.

Inspect these implementation files only as needed:

- `src/fpl26_agent/actions/physopt.py`
  - Current internal physopt action specs, strict params schema, allowed `target_path_group_ids`, internal/manual `vivado_path_groups`, internal/manual `vivado_tcl`, preset merge behavior, and `PhysOptAction.prepare(...)`.
- `src/fpl26_agent/actions/registry.py`
  - `ActionRegistry.validate_action_id(...)`, `validate_params(...)`, `get_spec(...)`, `get_action(...)`, metadata-only behavior, and `build_default_action_registry(...)`.
- `src/fpl26_agent/actions/base.py`
  - `ActionSpec`, `PreparedAction`, action executable protocol, and compact spec serialization.
- `src/fpl26_agent/planning/base.py`
  - `PlannedAction`, `PlannerDecision`, `PlanningRequest`, and current planner compatibility semantics.
- `src/fpl26_agent/types.py`
  - Current `ActionId` values for executable physopt actions and metadata-only custom RapidWright edit recipes.
- `src/fpl26_agent/features/core/provider.py`
  - `get_group_index()` and `get_most_critical_group_features()` behavior.
- `src/fpl26_agent/features/views/group_view.py`
  - Group-index and most-critical-group view shapes.
- `src/fpl26_agent/runtime/loop.py`
  - Read only to respect the existing action preparation/execution authority. Do not migrate runtime loop in this prompt.
- `tools/benchmark/manifest.py` and `tools/benchmark/runtime_bridge.py`
  - Current benchmark planner/action compatibility path. Phase 18 owns benchmark boundary request scenarios.
- Relevant tests:
  - `tests/unit/test_action_registry.py`
  - `tests/unit/test_physopt_action.py`
  - `tests/unit/test_planning.py`
  - Phase 12 planner-boundary tests
  - `tests/unit/test_runtime_loop_fake.py`

Use `rg` to find any additional direct references to:

```text
BoundaryPhysoptRequest
ProposePhysopt
PhysoptTarget
ActionGateway
PlannerBoundaryDispatcher
PlannerBoundaryRequest
PlannerBoundaryResponse
validate_params
get_action
PlannedAction
target_path_group_ids
vivado_path_groups
vivado_tcl
physopt_directive
physopt_mode
```

Keep the context set focused. Do not inspect or edit broad unrelated recipe, Vivado-session, RapidWright-worker, Java, DCP-loading, checkpoint-lifecycle, feature-stage, or diagnostics code unless a narrow Phase 13 compatibility issue requires it.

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

The planner boundary is not an LLM integration phase. It is a Python request boundary that scripted planners, benchmarks, and a later LLM adapter can all use without reaching into runtime internals.

External callers should not call internal modules, recipes, Vivado, RapidWright, checkpoints, or raw Tcl. They should produce structured Python requests. Later those request objects can be backed by JSON schemas, but that is outside this restructure plan.

`actions/physopt.py` currently exposes internal/manual params such as `vivado_tcl` and `vivado_path_groups`. Those can remain for internal compatibility, but the planner boundary must not expose them directly.

External planners should choose a registered action and a legal target scope. They should not provide raw Tcl, generated path-group Tcl, arbitrary Vivado path-group names, or direct recipe parameters that bypass the normal validation path.

Boundary-safe physopt request shape from the plan:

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

The external planner never supplies raw Tcl. It never supplies generated path-group Tcl. It does not invent Vivado path-group names. It only chooses a registered physopt action and a legal target scope.

`action_gateway.py` should be the only place that turns a boundary-facing action request into a `PlannedAction`.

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

For this prompt, stop at the validated `PlannedAction` or compact response containing it. The runtime loop remains responsible for actual preparation, tool-state readiness checks, candidate execution, candidate recording, promotion/rejection, rollback, and remeasurement.

Initial boundary-safe physopt scope should ignore custom RapidWright edit recipes such as reroute, detour movement, and clustered replication. Those can remain internal or later-stage work.

The benchmark direction after the planner boundary exists is:

- request goes through the planner boundary dispatcher,
- action goes through `ActionRegistry`,
- group IDs come from `FeatureProvider`,
- no raw Tcl is accepted from the request,
- runtime executes the normal loop,
- promotion/rejection still comes from the promotion gate.

Phase 18 owns benchmark controller-boundary scenario migration. Do not do that migration in this prompt.

Non-goals that matter here:

- do not change generated Tcl semantics,
- do not change Vivado signoff or promotion rules,
- do not change contest-clock Fmax calculation,
- do not change action semantics,
- do not integrate custom RapidWright edit recipes into the planner boundary,
- do not let external planners bypass `ActionRegistry`,
- do not let external planners provide raw Tcl as an execution substitute,
- do not change checkpoint ownership,
- do not add broad logging or raw dumps by default.

## Implementation Scope

Implement only the boundary-safe physopt action gateway.

Likely files to create:

```text
src/fpl26_agent/planner_boundary/action_gateway.py
src/fpl26_agent/planner_boundary/physopt_actions.py
```

Likely files to edit narrowly:

```text
src/fpl26_agent/planner_boundary/__init__.py
src/fpl26_agent/planner_boundary/requests.py
src/fpl26_agent/planner_boundary/responses.py
src/fpl26_agent/planner_boundary/dispatcher.py
```

Likely tests to create or extend:

```text
tests/unit/test_planner_boundary_action_gateway.py
tests/unit/test_planner_boundary_dispatcher.py
```

Only edit other files when required for imports, packaging, or focused tests. If you touch any additional production file, explain why it was necessary.

Do not edit DCP loading, checkpoint lifecycle, Vivado session execution, RapidWright transport, Java worker code, recipe implementation, promotion gate, runtime-loop execution, or path-group creation internals for this phase.

## Required Behavior

### Boundary Physopt Request Types

Define boundary-safe physopt request objects. Use the Phase 12 request style and naming conventions. If Phase 12 already introduced a base request union, extend it narrowly.

Required conceptual shape:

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

If the Phase 12 dispatcher uses verb-style names, an alias such as `ProposePhysopt` is acceptable, but the request must expose only the fields above.

Validation expectations:

- `action_id` must be a non-empty string.
- `target.mode` must be exactly one of `global`, `most_critical_group`, or `groups`.
- `target.group_ids` must normalize to a tuple of non-empty strings.
- `target.mode == "groups"` requires at least one group ID.
- `target.mode in {"global", "most_critical_group"}` must reject non-empty `group_ids`.
- Duplicate group IDs should be rejected before building action params.
- `rationale` must be a string.
- `evidence_refs` must normalize to a tuple of non-empty strings and should respect the existing physopt schema cap if they are translated to `evidence_used`.
- The request type, mapping decoder, or dispatcher must reject unknown fields if Phase 12 has a mapping decoder. In particular reject `vivado_tcl`, `generated_tcl`, `vivado_path_groups`, `target_path_group_ids`, `physopt_mode`, `physopt_directive`, `params`, checkpoint paths, and recipe-specific fields.

Do not expose raw `ActionRegistry` params schema directly through this boundary.

### Physopt Target Translation

Implement physopt target translation in `physopt_actions.py` or a similarly focused helper.

Translation rules:

- `global`
  - Produce no `target_path_group_ids`.
  - Do not emit `vivado_path_groups`.
  - Do not emit Tcl.
- `most_critical_group`
  - Ask `FeatureProvider.get_most_critical_group_features()` for the current-most-critical candidate group.
  - Extract the group ID using the Phase 9/12 view contract.
  - Validate the extracted group ID against `FeatureProvider.get_group_index()` when the group-index view makes that possible.
  - Reject clearly if no most-critical group exists.
  - Produce `target_path_group_ids` with exactly that group ID.
- `groups`
  - Validate all explicit group IDs against `FeatureProvider.get_group_index()`.
  - Preserve caller order after validation.
  - Produce `target_path_group_ids` with those group IDs.

The boundary must never accept arbitrary Vivado path-group names. Generated group IDs must come from `FeatureProvider` views, not from raw Tcl or direct path-group internals.

### ActionGateway

Create `ActionGateway` as the only planner-boundary action facade for this phase.

Suggested constructor:

```python
class ActionGateway:
    def __init__(
        self,
        *,
        feature_provider: FeatureProvider,
        action_registry: ActionRegistry,
    ) -> None: ...
```

If Phase 12 already has a feature gateway object that should be reused for group validation, use it rather than duplicating view extraction logic.

Required behavior:

- Accept only boundary-safe physopt requests.
- Validate `action_id` through `ActionRegistry.validate_action_id(...)`.
- Fetch the action spec through `ActionRegistry.get_spec(...)`.
- Require the spec to be executable.
- Require the spec to be tagged as physopt. Do not allow metadata-only custom RapidWright edit recipes such as reroute, detour movement, or clustered replication through this boundary.
- Confirm `ActionRegistry.get_action(action_id)` succeeds to prove the runtime has an executable action object.
- Translate the safe target into action params.
- Optionally translate `evidence_refs` into `evidence_used` only if that is consistent with the current physopt schema; otherwise keep evidence refs in the boundary response metadata. In either case, validate the final params through `ActionRegistry.validate_params(...)`.
- Create a `PlanningRequest`-compatible `PlannedAction` with:
  - `action_id` from the request,
  - translated params,
  - request rationale,
  - a source such as `planner_boundary`.
- Return the planned action directly or in the Phase 12 compact response envelope. If using the response envelope, include a JSON-ready planned-action payload and a typed/object field or helper that lets runtime adapters retrieve the `PlannedAction` without reparsing fragile dicts.

Do not call `Action.prepare(...)` in this gateway unless the Phase 12 local design explicitly requires it. The runtime loop already owns action preparation, attempt keys, candidate metadata, tool-state checks, execution, and promotion/rejection.

### Dispatcher Integration

Update `PlannerBoundaryDispatcher` so it routes feature requests to `FeatureGateway` and physopt action requests to `ActionGateway`.

Expected behavior:

- Feature requests from Phase 12 still work unchanged.
- Physopt requests are the only action request kind accepted in Phase 13.
- Unknown request kinds still fail with clear boundary errors.
- Action-gateway validation failures return the same error style as Phase 12 boundary validation failures.
- The dispatcher must not execute actions.
- The dispatcher must not import recipes, Vivado sessions, RapidWright sessions, checkpoint managers, or runtime execution helpers.

If the dispatcher previously had no action-gateway dependency, add one narrowly and make it required only for action requests. A dispatcher constructed for feature-only tests should still route feature requests without needing an action registry unless Phase 12 already chose a stricter constructor.

### Internal Compatibility

Keep internal/manual action paths available outside the boundary:

- Do not remove `vivado_tcl` or `vivado_path_groups` from `actions/physopt.py` schemas.
- Do not change `PhysOptAction.prepare(...)` behavior.
- Do not change `PhysoptPortfolioRecipe` behavior.
- Do not change runtime loop validation or execution behavior.
- Do not change benchmark scripted planner actions that currently use `PlannedAction` directly.

The boundary is stricter than the internal action schema. That is intentional.

## Error Handling Expectations

Use the Phase 12 boundary error style. Validation failures should be clear enough for scripted callers and future JSON adapters to inspect.

Cover at least these errors:

- unknown action ID,
- registered but non-executable action,
- registered executable action that is not tagged physopt,
- raw Tcl or generated Tcl field present in decoded request input,
- `vivado_path_groups` present in decoded request input,
- direct `target_path_group_ids`, `physopt_mode`, `physopt_directive`, or arbitrary `params` present in decoded request input,
- unknown group ID,
- duplicate group ID,
- `most_critical_group` requested but no current group exists,
- final params rejected by `ActionRegistry.validate_params(...)`.

Do not hide registry validation errors behind generic messages. Wrap them only enough to identify that the planner-boundary request was rejected.

## Testing Requirements

Prefer narrow prompt-specific tests over broad suites.

Add unit tests using a fake `FeatureProvider` and the real `build_default_action_registry()` where practical. The tests should prove:

- `BoundaryPhysoptRequest(action_id="physopt.runtime", target=PhysoptTarget(mode="global"))` produces a validated `PlannedAction` with no `target_path_group_ids`, no `vivado_path_groups`, and no Tcl.
- `most_critical_group` asks the provider for the current-most-critical group and translates to `target_path_group_ids=["PG_AUTO_0"]` or the fake provider's current group ID.
- explicit `groups` validates IDs against `get_group_index()` and preserves order in `target_path_group_ids`.
- `ActionRegistry.validate_params(...)` is called on the final translated params, either directly checked with a recording fake registry or indirectly by malformed IDs/counts failing with the registry error.
- unknown group IDs fail before creating a `PlannedAction`.
- duplicate group IDs fail clearly.
- unknown action IDs fail clearly.
- metadata-only or non-executable actions fail even if they are present in a registry built with `include_metadata_only=True`.
- registered non-physopt actions, if represented by a local fake registry/spec, fail because they are not tagged physopt.
- raw Tcl, generated Tcl, `vivado_path_groups`, direct `target_path_group_ids`, `physopt_mode`, `physopt_directive`, arbitrary `params`, and checkpoint paths cannot be supplied through boundary request decoding.
- Phase 12 feature requests still route through the dispatcher unchanged.
- Physopt requests route through `PlannerBoundaryDispatcher` to `ActionGateway`.
- Dispatcher/action gateway never executes the action and never calls Vivado/RapidWright/session code.
- Existing internal/manual action tests still pass, proving the boundary did not remove internal compatibility.

Run focused checks such as:

```powershell
python -m compileall -q src\fpl26_agent tests
python -m pytest tests\unit\test_planner_boundary_action_gateway.py tests\unit\test_planner_boundary_dispatcher.py -q
python -m pytest tests\unit\test_action_registry.py tests\unit\test_physopt_action.py tests\unit\test_planning.py -q
python -m pytest tests\unit\test_runtime_loop_fake.py -q
```

Also run Phase 12 boundary tests and any provider/view tests touched by imports or group-id extraction helpers.

## Benchmark Verification

This phase should not change the production runtime loop. The benchmark is used as a regression guard for action selection and runtime behavior, while unit tests are the primary proof that the new boundary action gateway works.

Run a dry-run scripted physopt smoke inside the sandbox:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --dry-run --runtime loop --planner scripted --scenarios physopt.runtime --filter vexriscv_re-place_2025.1 --max-dcps 1 --max-iterations 1
```

Run a dry-run feature-only smoke to confirm feature extraction scenario compatibility is unchanged:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --dry-run --runtime loop --planner null --scenarios feature_extraction --filter vexriscv_re-place_2025.1 --max-dcps 1 --max-iterations 0
```

When Vivado, Java/RapidWright, and the small DCPs are available, request outside-sandbox execution for one real physopt smoke:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --runtime loop --planner scripted --scenarios physopt.runtime --filter vexriscv_re-place_2025.1 --max-dcps 1 --max-iterations 1
```

`amd_mini-isp_2025.1` is also an acceptable small representative DCP if `vexriscv_re-place_2025.1` is unavailable.

Inspect the benchmark summary/artifacts enough to confirm:

- the selected scenario completed successfully or failed only for an environment/tool reason that is documented,
- existing scripted planner actions still go through normal runtime-loop action validation,
- no benchmark scenario accepted a raw Tcl boundary request,
- no output DCP, scratch DCP, or bulky debug artifact was retained unexpectedly,
- promotion/rejection remains controlled by the promotion gate.

A regression includes changed action validation semantics, metadata-only actions becoming planner-selectable, raw Tcl or Vivado path-group names becoming boundary-selectable, runtime-loop behavior changes, benchmark scenario parsing drift, or new bulky debug/Tcl artifacts in default outputs.

If real tools or DCPs are unavailable, clearly report the environment blocker. Do not claim real-tool proof from dry runs.

## Handling Failing Tests Or Benchmarks

Do not delete failing tests, checks, or benchmark validations just to make the run pass.

A failing check should generally be preserved and the implementation fixed when it still represents intended behavior.

A check may be rewritten only when:

- it asserts behavior that has intentionally changed in Phase 13,
- the new intended behavior is documented in this prompt and in code/docs where appropriate,
- the rewritten check provides equivalent or better coverage,
- and the reason for the rewrite is explained.

A check may be removed only when:

- it is obsolete,
- it no longer corresponds to a valid requirement,
- replacement coverage exists where appropriate,
- and the final summary explains why removal was correct.

Benchmark failures must be investigated. Do not ignore failures that affect Phase 13 behavior or production-control compatibility.

## Documentation

Update production docs only if this phase changes current developer-facing interfaces. Likely candidates:

- `docs/planning.md` for the new boundary-safe physopt proposal API.
- `docs/action_registry.md` to clarify that internal/manual physopt params remain in the registry schema but are not exposed through the external planner boundary.
- `docs/architecture.md` if the new planner-boundary action gateway should be reflected in the architecture overview.

Keep docs concise and current. Do not edit `docs/legacy*`, `docs/api_refs/`, `docs/sources/`, `tools/phase6`, or `tools/phase7`.

## Completion Criteria

You may finish only after:

- Phase 13 `physopt_actions.py` and `action_gateway.py` are implemented,
- dispatcher/request/response exports are updated only as needed,
- changes are limited to necessary files and any extra file changes are justified,
- all relevant context from `context.md` has been respected,
- boundary physopt requests produce validated `PlannedAction` objects only through `ActionRegistry` validation,
- `global`, `most_critical_group`, and explicit `groups` targets translate to expected internal params,
- raw Tcl, generated Tcl, arbitrary Vivado path-group names, direct internal action params, unknown group IDs, unknown actions, and non-executable actions are rejected by tests,
- existing internal/manual action paths remain available outside the boundary,
- runtime-loop behavior remains unchanged,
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