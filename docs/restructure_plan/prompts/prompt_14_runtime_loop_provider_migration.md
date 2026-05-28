Prompt 14

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Migrate the runtime loop to request measurement and planner-facing feature context through the Phase 9-13 provider and planner-boundary services where possible, while preserving the loop's existing authority over action execution, candidate recording, promotion/rejection, rollback, and remeasurement.

This prompt corresponds to Phase 14 in:

```text
docs/restructure_plan/implementation_plan.md
```

The runtime loop should stop treating full feature extraction as the only internal planning context source. It should use `MeasurementProvider` and `FeatureProvider` to obtain the current measurement and compact planning views, then adapt those views back into the existing planner interface where compatibility requires it.

Do not implement rejected-candidate cache reuse, diagnostics policy, benchmark boundary scenario migration, Java worker splits, actual LLM JSON schemas, prompt templates, or an LLM client in this prompt.

## Required Reading

Read these files before changing code:

- `AGENTS.md`
  - Runtime invariants, planner boundaries, action registry authority, promotion authority, benchmark expectations, docs policy, and real-tool benchmark requirements.
- `docs/restructure_plan/implementation_plan.md`
  - Use Phase 14 as the implementation boundary and acceptance criteria.
- `docs/restructure_plan/context.md`
  - Focus on target production stack, previous attempts as overlay, `MeasurementProvider`, runtime-loop integration, planner request boundary, boundary physopt action space, benchmark compatibility direction, diagnostics discipline, and non-goals.
- `docs/restructure_plan/current_state_inventory.md`
  - Phase 0 inventory and caller map. If this file is missing, stop and report that Phase 0 has not been completed.
- Existing Phase 9 through Phase 13 code:
  - `src/fpl26_agent/features/core/provider.py`
  - `src/fpl26_agent/features/core/cache.py`
  - `src/fpl26_agent/runtime/measurement_provider.py`
  - `src/fpl26_agent/planner_boundary/requests.py`
  - `src/fpl26_agent/planner_boundary/responses.py`
  - `src/fpl26_agent/planner_boundary/dispatcher.py`
  - `src/fpl26_agent/planner_boundary/feature_gateway.py`
  - `src/fpl26_agent/planner_boundary/action_gateway.py`
  - `src/fpl26_agent/planner_boundary/physopt_actions.py`
  - If these prior phase modules are missing, stop and report which prior phase appears missing. Do not rebuild earlier phases inside this prompt.

Inspect these current implementation files only as needed:

- `src/fpl26_agent/runtime/loop.py`
  - Main control loop, `_measure(...)`, `_planning_request(...)`, `_prepare_runtime_action(...)`, `_execute_action_attempt(...)`, promotion-gate call, candidate store writes, rollback/restore, and remeasurement policy.
- `src/fpl26_agent/runtime/context.py`
  - Existing `RunContext` fields and construction paths. Add provider/cache/factory fields only if callers need them, and keep construction compatible.
- `src/fpl26_agent/runtime/measurement.py`
  - `CurrentMeasurement` shape and `measure_current_best(...)` compatibility wrapper.
- `src/fpl26_agent/runtime/measurement_provider.py`
  - Phase 11 provider API, current measurement assembly, feature-provider access, previous-attempt overlay behavior, and cache interaction.
- `src/fpl26_agent/features/core/provider.py`
  - Planning-context and feature-view APIs available to the loop.
- `src/fpl26_agent/features/views/planning_view.py`
  - Compact planning context request/response helpers, if prior phases added them.
- `src/fpl26_agent/planner_boundary/dispatcher.py`
  - Boundary request routing for feature and physopt requests. Use only if it naturally fits the runtime path; do not force benchmark-style boundary scenarios into the runtime loop.
- `src/fpl26_agent/planner_boundary/action_gateway.py`
  - Safe physopt proposal translation into `PlannedAction`. The runtime loop still owns runtime action validation and execution.
- `src/fpl26_agent/planning/base.py`
  - Existing `PlanningRequest`, `PlannerDecision`, `PlannedAction`, and `ActionPlanner` compatibility interface.
- `src/fpl26_agent/planning/scripted.py`
  - Scripted planner behavior, including default physopt target selection from most-critical group data. Preserve this behavior through compatibility adapters.
- `src/fpl26_agent/actions/registry.py`
  - Runtime action validation and executable action lookup.
- `tools/benchmark/runtime_bridge.py`
  - Current benchmark construction of `RunContext`, planners, dry-run handling, and `run_optimizer_loop(...)` calls.
- `tools/benchmark/manifest.py`
  - Current scenario parsing. Phase 18 owns controller-boundary scenario syntax.
- Relevant tests:
  - `tests/unit/test_runtime_loop_fake.py`
  - `tests/unit/test_planning.py`
  - Phase 11 measurement-provider tests
  - Phase 12/13 planner-boundary tests
  - `tests/unit/test_action_registry.py`
  - `tests/unit/test_physopt_action.py`
  - `tests/unit/test_physopt_portfolio.py`
  - `tests/unit/test_equivalence.py`

Use `rg` to find any additional direct references to:

```text
run_optimizer_loop
measure_current_best
MeasurementProvider
FeatureProvider
get_planning_context
PlanningRequest
PlannerDecision
PlannedAction
ScriptedPlanner
previous_attempts
feature_snapshot
snapshot_summary
target_path_group_ids
ActionRegistry
run_promotion_gate
```

Keep the context set focused. Do not inspect or edit broad unrelated recipe, Vivado-session, RapidWright-worker, Java, DCP-loading, feature-stage, diagnostics, or benchmark-manifest migration code unless a narrow Phase 14 compatibility issue requires it.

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

The runtime loop should keep authority for:

- registered action validation,
- tool-state readiness checks,
- candidate execution,
- candidate recording,
- promotion/rejection,
- rollback/restore,
- final run result assembly.

It should depend on feature/measurement providers and diagnostics policy rather than directly owning every feature and trace concern. Diagnostics policy is later work; do not add it here.

Current problem this phase starts to address:

- `runtime.loop` mixes planning request construction, action validation/preparation, action execution, candidate/provenance artifact indexing, tool-state snapshots, planner/action traces, measurement, and remeasurement policy.
- `PlanningRequest` can carry the full feature snapshot. That is useful for old scripted behavior, but it is not the desired request boundary. Future planner requests should carry compact feature views plus requestable references, not a large internal artifact.

`MeasurementProvider` target shape:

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

The runtime loop should not decide whether a feature view was cached or computed. It should ask for a measurement or planning context and let the provider resolve cache state internally.

Previous attempts must not be part of expensive design-feature cache. Separate:

```text
DesignEvidenceBundle
  stable facts for one lifecycle design state

PlannerContextOverlay
  previous attempts, iteration, history, planner-facing notes
```

Phase 15 owns explicit rejected-candidate cache reuse after no-design-change attempts. In this Phase 14 prompt, do not change remeasurement policy just to optimize rejected candidates. Preserve the existing runtime behavior first, even if that still remeasures after a rejected attempt with previous-attempt history.

Target runtime-loop integration direction:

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

For this Phase 14 implementation:

- Use `MeasurementProvider` and `FeatureProvider` where possible.
- Preserve existing `ActionPlanner.choose(PlanningRequest) -> PlannerDecision` compatibility unless earlier phases already introduced a new runtime planner protocol.
- Preserve scripted planner behavior through adapters.
- Keep action execution, candidate recording, promotion/rejection, rollback, and remeasurement authority in the runtime loop.
- Do not implement the rejected/no-design-change cache optimization shown above; that is Phase 15.

The planner request boundary is a Python API for scripted planners, benchmarks, and a later LLM adapter. It is not an LLM integration phase. External callers should not call internal modules, recipes, Vivado, RapidWright, checkpoints, or raw Tcl. They should produce structured Python requests.

Boundary-safe physopt requests from Phase 13 should choose only:

- a registered executable physopt action,
- a legal target scope: `global`, `most_critical_group`, or explicit generated group IDs from `FeatureProvider`.

External planners never supply raw Tcl, generated path-group Tcl, arbitrary Vivado path-group names, or direct recipe params.

Non-goals that matter here:

- do not change path-group clustering decisions,
- do not broaden path-group membership beyond failing seed paths,
- do not change RapidWright branch extraction semantics,
- do not change generated Tcl semantics,
- do not change Vivado signoff or promotion rules,
- do not change contest-clock Fmax calculation,
- do not change action semantics,
- do not integrate custom RapidWright edit recipes into the planner boundary,
- do not let external planners bypass `ActionRegistry`,
- do not let external planners provide raw Tcl as an execution substitute,
- do not change checkpoint ownership,
- do not use debug output as production state,
- do not add broad logging or raw dumps by default,
- do not restructure benchmark code solely for cleanliness.

## Implementation Scope

Implement only the runtime-loop provider migration.

Likely files to edit:

```text
src/fpl26_agent/runtime/loop.py
src/fpl26_agent/runtime/context.py
```

Possible supporting files, only if necessary:

```text
src/fpl26_agent/runtime/measurement_provider.py
src/fpl26_agent/planning/base.py
src/fpl26_agent/planning/scripted.py
src/fpl26_agent/planner_boundary/dispatcher.py
src/fpl26_agent/planner_boundary/action_gateway.py
tools/benchmark/runtime_bridge.py
docs/runtime_loop.md
docs/planning.md
docs/architecture.md
```

Likely tests to add or update:

```text
tests/unit/test_runtime_loop_fake.py
tests/unit/test_runtime_loop_provider_migration.py
tests/unit/test_planning.py
```

Only edit other files when required for imports, provider construction, or focused compatibility tests. If you touch any additional production file, explain why it was necessary.

Do not edit DCP loading, checkpoint lifecycle semantics, Vivado session execution, RapidWright transport, Java worker code, action registry semantics, physopt recipe behavior, promotion gate behavior, or path-group creation internals.

## Required Behavior

### Measurement Provider Construction

The loop should obtain current measurement through `MeasurementProvider` where possible.

Expected behavior:

- Initial measurement still occurs after `ToolStateTracker.load_initial_best(...)`.
- Measurement uses the lifecycle-derived checkpoint identity from the loaded clean best, as it does today.
- Contest-clock metrics, critical paths, fast gate, worker feature compatibility fields, and `CurrentMeasurement` shape remain unchanged.
- `measure_current_best(...)` remains usable as a compatibility wrapper and as a test injection path.
- If existing tests inject `measure_fn`, keep that path or replace it with a provider/factory injection that is just as easy to fake.
- Provider construction should consume the existing Vivado session, RapidWright worker, lifecycle/tool-state, target clock, config, thresholds, benchmark ID, and feature cache from prior phases.
- If `RunContext` needs provider/cache/factory fields, add them narrowly with defaults that preserve all existing construction paths.

Do not add broad lifecycle bypasses. `CheckpointLifecycle` and `ToolStateTracker` remain the authority for clean-best/candidate/unknown state and feature checkpoint identity.

### Planning Context

The loop should request planner-facing feature context through `FeatureProvider` or `MeasurementProvider.get_feature_provider()` where possible.

Target compact default planning request content:

- global features,
- group index or current most-critical group reference,
- most-critical group features when available,
- compact overlap summary when available,
- current contest metrics,
- compact executable action specs from `ActionRegistry`,
- previous attempts overlay,
- iteration and remaining budget.

Compatibility expectations:

- Existing planners still receive an object they can use through `ActionPlanner.choose(...)`.
- Existing `NullPlanner` behavior is unchanged.
- Existing `ScriptedPlanner` behavior is unchanged, including default physopt targeting of the current most-critical generated group when no target is supplied.
- If scripted compatibility still requires a legacy `feature_snapshot` dictionary, provide a compatibility projection from provider-backed views or from `CurrentMeasurement.feature_snapshot`. Do not remove the legacy field in this phase unless all existing tests and benchmark planners are updated with equivalent coverage.
- Prefer adding a compact `snapshot_summary`, `planning_context`, or equivalent field over forcing future planners to inspect the full debug-shaped feature snapshot.
- Do not expose raw generated Tcl in default planning context. Runtime-scope Tcl remains requestable only through the runtime-scope view.

### Planner Boundary / Action Gateway

Use the Phase 12/13 planner-boundary services only where they fit naturally:

- It is acceptable to let the loop keep accepting `PlannerDecision` and `PlannedAction` from existing `ActionPlanner` implementations.
- It is acceptable to add a small adapter that turns boundary-safe physopt responses into `PlannerDecision.choose_action(...)`, if earlier phases made that natural.
- Do not make runtime planners call Vivado, RapidWright, recipes, or checkpoints directly.
- Do not allow a boundary action response to bypass the runtime loop's own action validation.
- Runtime action validation must still call `ActionRegistry.validate_action_id(...)`, `ActionRegistry.validate_params(...)`, and `ActionRegistry.get_action(...)` before preparation and execution.
- Runtime execution must still flow through executable action objects and deterministic recipes.

### Remeasurement Policy

Preserve current remeasurement behavior in this phase:

- Baseline measurement occurs once before iteration.
- Promoted candidates trigger remeasurement.
- Existing previous-attempt-history remeasurement behavior remains unchanged unless the Phase 11 `MeasurementProvider` wrapper already proves it is equivalent.
- Do not implement the Phase 15 optimization that reuses cached clean-best evidence after rejected/no-design-change attempts.
- Do not stop passing previous attempts into planner context.
- Do not put previous attempts into feature stage cache keys.

### Control Authority

The runtime loop must continue to own:

- action validation and preparation,
- tool-state readiness checks,
- scratch candidate path allocation,
- `ActionExecutionRequest` construction,
- candidate execution,
- candidate store writes,
- recipe provenance indexing,
- promotion-gate invocation,
- equivalence artifact indexing,
- rollback/restore after failed or rejected candidates,
- official-output synchronization through the promotion gate,
- final `RuntimeRunResult` assembly.

Do not move any of those responsibilities into `FeatureProvider`, `MeasurementProvider`, planner-boundary modules, benchmarks, or planners.

## Compatibility Requirements

- `run_optimizer_loop(...)` call sites in `tools/benchmark/runtime_bridge.py` keep working.
- `RunContext.from_config(...)` remains backward compatible.
- The `measure_fn` test seam or an equivalent fake-provider seam remains available for runtime-loop fake tests.
- `CurrentMeasurement` shape remains compatible with existing runtime, benchmark, and artifact code.
- `PlanningRequest.to_json_dict()` remains compatible with existing planner trace artifacts unless intentionally extended with compact planning context.
- Runtime result fields remain compatible:
  - baseline/current/final metrics,
  - final feature snapshot,
  - candidate records,
  - iterations,
  - action attempts,
  - promotion summary,
  - action catalog,
  - planner/action trace records,
  - tool-state snapshots,
  - artifact paths.
- Existing internal/manual action paths remain available outside the boundary.
- Default artifact output should not gain bulky debug files, raw Tcl dumps, raw Java reports, or raw worker payloads.

## Testing Requirements

Prefer narrow prompt-specific tests over broad suites.

Add or update unit tests to prove:

- runtime loop constructs or uses `MeasurementProvider`/`FeatureProvider` for current measurement and planning context when no `measure_fn` test override is provided,
- fake provider/factory injection can drive runtime-loop tests without starting Vivado/RapidWright,
- initial measurement still happens after initial clean-best load,
- `NullPlanner` still stops without candidate mutation,
- `max_iterations=0` still returns measure-only behavior,
- scripted unknown action still fails before tool mutation,
- scripted physopt action still records one attempt and validates through `ActionRegistry`,
- scripted physopt default target behavior still uses the current most-critical group or equivalent compatibility projection,
- promoted candidate still triggers remeasurement,
- rejected candidate still restores clean-best tool state,
- candidate store writes, regression log writes, recipe provenance paths, equivalence artifact paths, planner/action records, and tool-state snapshots are still present as before,
- previous attempts still appear in planner context after attempts,
- previous-attempt-only cache reuse is not asserted in this phase unless already guaranteed by Phase 11 wrappers without changing loop behavior,
- no runtime path accepts raw Tcl, generated Tcl, direct checkpoint mutations, unknown action IDs, or params that bypass `ActionRegistry`.

Run focused checks such as:

```powershell
python -m compileall -q src\fpl26_agent tools\benchmark tests
python -m pytest tests\unit\test_runtime_loop_fake.py tests\unit\test_runtime_loop_provider_migration.py -q
python -m pytest tests\unit\test_planning.py tests\unit\test_action_registry.py tests\unit\test_physopt_action.py -q
python -m pytest tests\unit\test_physopt_portfolio.py tests\unit\test_equivalence.py -q
```

Also run Phase 11 measurement-provider tests and Phase 12/13 planner-boundary tests if imports or adapters touch them.

## Benchmark Verification

This phase changes runtime-loop integration, so benchmark proof matters.

Run a dry-run scripted physopt smoke inside the sandbox:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --dry-run --runtime loop --planner scripted --scenarios physopt.runtime --filter vexriscv_re-place_2025.1 --max-dcps 1 --max-iterations 1
```

Run a dry-run feature-only smoke:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --dry-run --runtime loop --planner null --scenarios feature_extraction --filter vexriscv_re-place_2025.1 --max-dcps 1 --max-iterations 0
```

When Vivado, Java/RapidWright, and the small DCPs are available, request outside-sandbox execution for one real physopt smoke through the normal loop:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --runtime loop --planner scripted --scenarios physopt.runtime --filter vexriscv_re-place_2025.1 --max-dcps 1 --max-iterations 1
```

`amd_mini-isp_2025.1` is also an acceptable small representative DCP if `vexriscv_re-place_2025.1` is unavailable.

Inspect the benchmark summary/artifacts enough to confirm:

- the run executed through `runtime=loop`,
- the scripted planner still produced a normal `PlannedAction`,
- action validation still passed through `ActionRegistry`,
- candidate execution still went through the normal executable action object,
- promotion or rejection still came from the promotion gate,
- official-output behavior is unchanged,
- no benchmark scenario accepted raw Tcl or direct boundary params,
- no output DCP, scratch DCP, raw Tcl dump, raw Java report, raw worker payload, or bulky debug artifact was retained unexpectedly.

A regression includes changed action validation semantics, changed promotion/rejection behavior, missing candidate/provenance/equivalence evidence, changed benchmark scenario parsing, planner compatibility failure, feature extraction scenario failure, official-output hash changes without promotion, or new bulky default artifacts.

If real tools or DCPs are unavailable, clearly report the environment blocker. Do not claim real-tool proof from dry runs.

## Handling Failing Tests Or Benchmarks

Do not delete failing tests, checks, or benchmark validations just to make the run pass.

A failing check should generally be preserved and the implementation fixed when it still represents intended behavior.

A check may be rewritten only when:

- it asserts behavior that has intentionally changed in Phase 14,
- the new intended behavior is documented in this prompt and in code/docs where appropriate,
- the rewritten check provides equivalent or better coverage,
- and the reason for the rewrite is explained.

A check may be removed only when:

- it is obsolete,
- it no longer corresponds to a valid requirement,
- replacement coverage exists where appropriate,
- and the final summary explains why removal was correct.

Benchmark failures must be investigated. Do not ignore failures that affect runtime-loop provider migration or production-control compatibility.

## Documentation

Update production docs for runtime-facing interface changes. Likely candidates:

- `docs/runtime_loop.md`
  - Measurement provider usage, planning context construction, compatibility adapter behavior, and unchanged action/promotion authority.
- `docs/planning.md`
  - Any new compact planning context field or adapter behavior exposed to planners.
- `docs/architecture.md`
  - Cross-cutting runtime/provider/planner-boundary relationship if it changed.
- `docs/benchmarking.md`
  - Only if benchmark commands, outputs, or scenario behavior changed.

Keep docs concise and current. Do not edit `docs/legacy*`, `docs/api_refs/`, `docs/sources/`, `tools/phase6`, or `tools/phase7`.

## Completion Criteria

You may finish only after:

- runtime loop uses `MeasurementProvider`/`FeatureProvider` for measurement and planner-facing context where possible,
- scripted and null planner behavior is preserved through compatibility adapters,
- action validation, preparation, execution, candidate recording, promotion/rejection, rollback, and remeasurement authority remain in the runtime loop,
- Phase 15 rejected-candidate cache reuse is not implemented prematurely,
- changes are limited to necessary files and any extra file changes are justified,
- all relevant context from `context.md` has been respected,
- existing runtime result and artifact shapes remain compatible,
- no raw Tcl, generated Tcl, arbitrary Vivado path-group names, direct checkpoint mutations, or schema-bypass params become planner/runtime inputs,
- any external API or tool behavior used by the implementation has been verified from local or authoritative documentation,
- focused unit tests pass,
- lightweight benchmark checks pass or real-tool blockers are reported honestly,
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