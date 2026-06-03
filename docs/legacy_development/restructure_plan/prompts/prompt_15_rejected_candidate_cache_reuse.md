Prompt 15

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Implement Phase 15: rejected-candidate cache reuse in the runtime loop/provider integration.

This prompt corresponds to Phase 15 in:

```text
docs/restructure_plan/implementation_plan.md
```

The runtime loop should reuse cached clean-best design evidence after rejected or no-design-change attempts. Previous-attempt records must remain planner overlay data and must appear in the next planner context without forcing expensive design-feature recomputation. Promoted attempts must advance the lifecycle-derived design state and naturally miss the old cache entry.

Do not implement diagnostics policy, debug artifact gating, benchmark boundary migration, Java worker splits, compatibility-wrapper removal, actual LLM JSON schemas, prompt templates, or an LLM client in this prompt.

## Required Reading

Read these files before changing code:

- `AGENTS.md`
  - Runtime invariants, checkpoint ownership, promotion authority, planner boundaries, action registry authority, docs policy, benchmark expectations, and real-tool benchmark requirements.
- `docs/restructure_plan/implementation_plan.md`
  - Use Phase 15 as the implementation boundary and acceptance criteria.
- `docs/restructure_plan/context.md`
  - Focus on runtime measurement/feature extraction coupling, lifecycle-aware design state, previous attempts as overlay data, `MeasurementProvider`, runtime-loop integration, diagnostics discipline, and non-goals.
- `docs/restructure_plan/current_state_inventory.md`
  - Phase 0 baseline and caller inventory. If this file is missing, stop and report that Phase 0 has not been completed.
- Existing Phase 9 through Phase 14 code:
  - `src/fpl26_agent/features/core/provider.py`
  - `src/fpl26_agent/features/core/cache.py`
  - `src/fpl26_agent/features/core/design_state.py`
  - `src/fpl26_agent/runtime/measurement_provider.py`
  - `src/fpl26_agent/planner_boundary/requests.py`
  - `src/fpl26_agent/planner_boundary/responses.py`
  - `src/fpl26_agent/planner_boundary/dispatcher.py`
  - `src/fpl26_agent/planner_boundary/feature_gateway.py`
  - `src/fpl26_agent/planner_boundary/action_gateway.py`
  - `src/fpl26_agent/planner_boundary/physopt_actions.py`
  - Phase 14 runtime-loop provider integration.
  - If these prior phase modules are missing, stop and report which prior phase appears missing. Do not rebuild earlier phases inside this prompt.

Inspect these implementation files only as needed:

- `src/fpl26_agent/runtime/loop.py`
  - Main control loop, initial measurement, planning request construction, previous-attempt list handling, `_measure(...)` or provider equivalent, candidate execution, promotion/rejection handling, final measurement/result assembly, and current remeasurement policy.
- `src/fpl26_agent/runtime/measurement_provider.py`
  - Current measurement assembly, design-fact cache interaction, previous-attempt overlay projection, and access to `FeatureProvider`.
- `src/fpl26_agent/features/core/provider.py`
  - Design evidence bundle access, planning-context view construction, cache use, `record_attempt_overlay(...)` or equivalent overlay API, and design-state refresh behavior.
- `src/fpl26_agent/features/core/cache.py`
  - `FeatureStageCache`, cache key/record/access metadata, and hit/miss behavior.
- `src/fpl26_agent/features/core/design_state.py`
  - `FeatureDesignState.from_lifecycle(...)`, `FeatureStageKey`, and fingerprint helpers.
- `src/fpl26_agent/runtime/context.py`
  - Existing provider/cache/factory fields, if Phase 14 added them.
- `src/fpl26_agent/runtime/measurement.py`
  - `CurrentMeasurement` compatibility shape and `measure_current_best(...)` wrapper.
- `src/fpl26_agent/validation/checkpoint_lifecycle.py`
  - `generation_id`, `feature_checkpoint_identity()`, clean-best/stale/unknown roles, `restore_after_rejection(...)`, and `promote_saved_candidate(...)`.
- `src/fpl26_agent/runtime/tool_state.py`
  - `ToolStateTracker.lifecycle`, restore/reload counts, and runtime state snapshots.
- `src/fpl26_agent/validation/promotion_gate.py`
  - `CandidateResult.previous_attempt_record`, `_previous_attempt_record(...)`, promotion/rejection lifecycle effects, and candidate persistence.
- `src/fpl26_agent/types.py`
  - `CandidateResult` serialization and `previous_attempt_record` field.
- `src/fpl26_agent/planning/base.py` and `src/fpl26_agent/planning/scripted.py`
  - Existing `PlanningRequest`, planner compatibility, and scripted physopt target selection.
- `tools/benchmark/runtime_bridge.py`
  - Benchmark construction of `RunContext` and `run_optimizer_loop(...)` calls.
- Relevant tests:
  - `tests/unit/test_runtime_loop_fake.py`
  - Phase 10 cache/provider tests
  - Phase 11 measurement-provider tests
  - Phase 14 runtime-loop provider migration tests
  - `tests/unit/test_checkpoint_lifecycle.py`
  - `tests/unit/test_tool_state.py`
  - `tests/unit/test_promotion_gate.py`, if present
  - `tests/unit/test_planning.py`
  - `tests/unit/test_action_registry.py`

Use `rg` to find direct references to:

```text
previous_attempt_record
previous_attempts
after_attempt_history_remeasurement
MeasurementProvider
FeatureProvider
FeatureDesignState
FeatureStageKey
FeatureStageCache
record_attempt_overlay
refresh_design_state
get_current_measurement
get_planning_context
feature_checkpoint_identity
restore_after_rejection
promote_saved_candidate
run_promotion_gate
```

Keep the context set focused. Do not inspect or edit broad unrelated feature-stage internals, Vivado session execution, RapidWright transport, Java worker code, DCP loading, action recipes, or benchmark-manifest syntax unless a narrow Phase 15 issue requires it.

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

The runtime/controller owns execution. Feature and planner-boundary modules are services it calls or exposes; they are not above the runtime loop in the execution authority hierarchy.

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

Current problem this phase fixes:

- `runtime.measurement.measure_current_best(...)` used to call full feature extraction.
- The runtime loop could recompute full feature evidence after a rejected edit only because attempt history changed.
- Rejected edits restore the clean best design. If the design state did not change, expensive design facts should be reused and only planner attempt history should be updated.

Do not invent a parallel design-state authority. `CheckpointLifecycle` already tracks:

- generation ID,
- durable best checkpoint,
- Vivado clean-best/candidate/unknown state,
- RapidWright clean-best/candidate/unknown state,
- current candidate handle,
- checkpoint identity.

Feature cache identity should be derived from lifecycle, normally through `feature_checkpoint_identity()`.

Required design-state shape from the plan:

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

This preserves lifecycle semantics. The provider must enforce that expensive features are normally computed from clean-best state and that unknown/stale engine state cannot silently serve RapidWright-dependent evidence.

Previous attempts must not be part of the expensive design-feature cache.

Separate:

```text
DesignEvidenceBundle
  stable facts for one lifecycle design state

PlannerContextOverlay
  previous attempts, iteration, history, planner-facing notes
```

If a candidate is rejected and lifecycle restores the clean best, the provider should reuse the same `DesignEvidenceBundle` and only update the overlay.

If a candidate is promoted, lifecycle advances to a new generation/checkpoint identity. The provider should refresh its design state. Cache misses should then naturally recompute requested features for the new design.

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

Runtime-loop integration target:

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

The runtime loop must keep authority for:

- registered action validation,
- tool-state readiness checks,
- candidate execution,
- candidate recording,
- promotion/rejection,
- rollback/restore,
- final run result assembly.

Do not move those responsibilities into feature providers, measurement providers, planners, planner-boundary modules, benchmarks, or actions.

Phase 15 requirements are:

- Teach the runtime loop/provider integration to reuse cached design evidence after rejected/no-design-change attempts.
- Keep previous attempts as planner overlay data.
- Add tests proving promoted candidates advance/invalidate design state while rejected candidates return to the clean-best cache entry.

Phase 15 acceptance criteria are:

- Rejected attempts reuse cached clean-best feature evidence when lifecycle state returns to the same design.
- Previous-attempt records appear in planner context without recomputing design facts.
- Promoted attempts advance design state and miss the old cache entry.
- Runtime tests cover accepted, rejected, and no-design-change paths.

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

Implement only rejected/no-design-change runtime cache reuse.

Likely files to edit:

```text
src/fpl26_agent/runtime/loop.py
src/fpl26_agent/runtime/measurement_provider.py
src/fpl26_agent/features/core/provider.py
src/fpl26_agent/features/core/cache.py
src/fpl26_agent/features/core/design_state.py
```

Possible supporting files, only if necessary:

```text
src/fpl26_agent/runtime/context.py
src/fpl26_agent/runtime/measurement.py
src/fpl26_agent/planning/base.py
src/fpl26_agent/planning/scripted.py
tools/benchmark/runtime_bridge.py
docs/runtime_loop.md
docs/planning.md
docs/architecture.md
```

Likely tests to add or update:

```text
tests/unit/test_runtime_loop_fake.py
tests/unit/test_runtime_loop_cache_reuse.py
tests/unit/test_measurement_provider.py
tests/unit/test_feature_stage_cache.py
tests/unit/test_feature_provider.py
```

Only edit other files when required for imports, provider construction, focused compatibility tests, or a narrow documentation update. If you touch any additional production file, explain why it was necessary.

Do not edit DCP loading, checkpoint lifecycle semantics, Vivado session execution, RapidWright transport, Java worker code, action registry semantics, physopt recipe behavior, promotion gate behavior, or path-group creation internals.

## Required Behavior

### Runtime Cache-Reuse Policy

After every action attempt, the loop must classify what happened using lifecycle-derived design state, not checkpoint path guesses or attempt history:

- If the attempt was promoted, lifecycle generation/checkpoint identity changed. Refresh the provider design state and let the next measurement/planning request miss the old cache entry.
- If the attempt was rejected and lifecycle restored to the same clean-best `FeatureDesignState`, keep the current cached design evidence and update only previous-attempt overlay.
- If an action produced no design mutation or otherwise returned to the same clean-best state, treat it as no design change. Do not recompute expensive design facts just because planner history changed.
- If lifecycle state cannot prove that the runtime is back on the same clean best, fail closed by refreshing provider design state or recomputing through the provider. Do not serve RapidWright-dependent evidence from unknown, stale, dirty, or candidate-owned state.

It is acceptable for the runtime loop to call `MeasurementProvider.get_current_measurement(previous_attempts=...)` after a rejected attempt, as long as the provider reuses the cached design facts for the same lifecycle-derived design state. Do not require the loop to manually edit feature snapshots or cache internals.

The previous Phase 14 behavior may have a branch like:

```python
if result.promoted or result.previous_attempt_record is not None:
    current_measurement = ...
```

Replace or refine that policy so `result.previous_attempt_record is not None` alone does not imply expensive design recomputation. A rejected attempt with a previous-attempt record should update planner overlay and final measurement compatibility views without invalidating cached design facts.

### Previous Attempts Overlay

Previous-attempt records remain planner overlay data.

Required behavior:

- Append `CandidateResult.previous_attempt_record` to the runtime attempt history in stable order.
- Ensure the next planner context includes the updated previous-attempt list.
- Ensure compatibility projections such as `PlanningRequest.previous_attempts` and, where still required, `feature_snapshot.global_context.previous_attempts`, reflect the updated list.
- Do not put previous attempts into `FeatureStageKey`, provider design-fact keys, dependency fingerprints, or any expensive design-feature cache key.
- Do not mutate cached `DesignEvidenceBundle`, cached `EvidenceFeatureSnapshot`, cached artifact dictionaries, or cached view objects when applying overlay data.
- Do not serialize overlay updates as new production debug artifacts by default.

The current promotion-gate previous-attempt record shape is produced from `previous_attempt_basis` and uses:

```text
schema_version = "previous_attempt_record_v1"
iteration
target_candidate_group_ids
action
accepted
global_wns_before_ns
global_wns_after_ns
global_tns_before_ns
global_tns_after_ns
per_group_result
```

Preserve that record shape unless a prior phase already changed it intentionally. This prompt is not a previous-attempt schema redesign.

### Provider And Measurement APIs

Use the provider boundary instead of making the runtime loop know cache internals.

If Phase 14 already added these methods, make them correct:

```python
feature_provider.record_attempt_overlay(previous_attempt_record)
feature_provider.refresh_design_state()
measurement_provider.refresh_design_state()
measurement_provider.get_current_measurement(previous_attempts=...)
```

If these exact methods do not exist, add the smallest equivalent API that lets the runtime loop express:

- update planner overlay only,
- refresh lifecycle-derived design state after promotion,
- request current measurement/planning context without knowing whether cached design facts were reused.

Provider behavior requirements:

- Build `FeatureDesignState` only from lifecycle/tool state or trusted explicit test state.
- Reuse cached design evidence when the lifecycle-derived `FeatureDesignState` is equal.
- Miss and recompute when generation ID, checkpoint identity, target clock, relevant config fingerprint, schema version, or dependency fingerprints change.
- Fail clearly if cache use would bypass clean-best/RapidWright state checks.
- Keep no-cache behavior compatible for callers that did not opt into a cache.

Measurement behavior requirements:

- `CurrentMeasurement` remains compatible:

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

- Contest-clock metrics and critical paths remain derived the same way as prior phases.
- `measure_current_best(...)` remains a compatibility wrapper.
- Existing fake measurement or fake provider seams remain easy to use in tests.
- A previous-attempt-only overlay update may produce a new `CurrentMeasurement` object for compatibility, but it must not recompute expensive design facts.

### Runtime Loop Authority

The runtime loop still owns:

- action validation and preparation through `ActionRegistry`,
- tool-state readiness checks,
- scratch candidate path allocation,
- `ActionExecutionRequest` construction,
- executable action execution,
- candidate store writes,
- recipe provenance indexing,
- promotion-gate invocation,
- equivalence artifact indexing,
- rollback/restore after failed or rejected candidates,
- official-output synchronization through the promotion gate,
- final `RuntimeRunResult` assembly.

Do not move these responsibilities into `FeatureProvider`, `MeasurementProvider`, planner-boundary modules, benchmarks, or planners.

### Edge Cases

Handle these explicitly in tests or implementation logic:

- Rejected candidate with a previous-attempt record and lifecycle restored to the same clean best: overlay updates, design evidence cache hit.
- Rejected candidate without a previous-attempt record: no unnecessary remeasurement or design recompute.
- Failed/no-mutation action that restores or remains on clean best: no design recompute caused by attempt bookkeeping.
- Promoted candidate: lifecycle generation/checkpoint changes, provider design state refreshes, old design evidence is not reused for the new design.
- Rejection cleanup that leaves an engine stale/unknown or changes design identity unexpectedly: do not serve old cached RapidWright-dependent evidence silently.
- `max_iterations=0`, null planner stop, invalid action, and action-validation failure remain compatible.
- Previous-attempt order remains stable across multiple iterations.

## Compatibility Requirements

- Existing `run_optimizer_loop(...)` callers keep working.
- Existing `NullPlanner` and `ScriptedPlanner` behavior remains compatible.
- Runtime action validation still goes through `ActionRegistry.validate_action_id(...)`, `ActionRegistry.validate_params(...)`, and `ActionRegistry.get_action(...)`.
- Boundary-safe physopt translation from Phase 13, if used, still cannot bypass runtime validation.
- Internal/manual action compatibility paths remain available outside the external planner boundary.
- Existing `RuntimeRunResult` fields remain compatible:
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
- Existing feature snapshot and final matrix schemas remain compatible.
- Default artifact output should not gain bulky debug files, raw Tcl dumps, raw Java reports, raw worker payloads, or cache timelines.

## Testing Requirements

Prefer narrow prompt-specific tests over broad suites. Use fake lifecycle/provider/measurement objects where possible so tests can prove cache reuse without Vivado/RapidWright.

Add or update tests to prove:

- same lifecycle-derived design state plus different previous attempts reuses cached design evidence,
- previous attempts are not included in `FeatureStageKey` or expensive design-fact cache identity,
- cached design evidence is not mutated when previous-attempt overlay is applied,
- runtime rejected attempt with a previous-attempt record updates the next planner context but does not increment expensive design-fact computation count,
- runtime rejected attempt returns to the clean-best cache entry when lifecycle state is unchanged,
- runtime no-design-change path does not recompute design facts,
- runtime promoted attempt advances lifecycle design state and misses the old cache entry,
- promoted candidate still triggers fresh measurement/planning evidence for the new design,
- null planner, max-iterations-zero, invalid action, and action-validation failure still behave as before,
- scripted physopt action still validates through `ActionRegistry`,
- candidate store writes, regression log writes, recipe provenance paths, equivalence artifact paths, planner/action records, and tool-state snapshots remain present as before,
- no runtime path accepts raw Tcl, generated Tcl, direct checkpoint mutations, unknown action IDs, or params that bypass `ActionRegistry`.

Suggested focused commands:

```powershell
python -m compileall -q src\fpl26_agent tools\benchmark tests
```

```powershell
python -m pytest `
  tests\unit\test_runtime_loop_fake.py `
  tests\unit\test_runtime_loop_cache_reuse.py `
  -q
```

```powershell
python -m pytest `
  tests\unit\test_measurement_provider.py `
  tests\unit\test_feature_stage_cache.py `
  tests\unit\test_feature_provider.py `
  -q
```

```powershell
python -m pytest `
  tests\unit\test_checkpoint_lifecycle.py `
  tests\unit\test_tool_state.py `
  tests\unit\test_planning.py `
  tests\unit\test_action_registry.py `
  -q
```

If the repository uses different test filenames after earlier phases, run the actual focused files and explain the substitution.

Do not use only benchmark output to prove cache reuse. The cache-reuse acceptance criteria must be proven by focused tests with observable compute/cache counters or hit/miss metadata.

## Benchmark Verification

This phase changes runtime loop/provider measurement policy, so benchmark proof matters. The benchmark is primarily to prove production control flow and artifact behavior did not regress; focused unit tests prove the cache-reuse policy itself.

Run a dry-run scripted physopt smoke inside the sandbox:

```powershell
$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
python tools\benchmark\run_recipe_portfolio_benchmark.py `
  --manifest tools\benchmark\benchmark_manifest.example.yaml `
  --dry-run `
  --runtime loop `
  --planner scripted `
  --scenarios physopt.runtime `
  --filter vexriscv_re-place_2025.1 `
  --max-dcps 1 `
  --max-iterations 1 `
  --output-dir "tools\benchmark\outputs\restructure_phase15_dry_run_$stamp" `
  --work-dir "tools\benchmark\_work\restructure_phase15_dry_run_$stamp"
```

Run a dry-run feature-only smoke:

```powershell
$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
python tools\benchmark\run_recipe_portfolio_benchmark.py `
  --manifest tools\benchmark\benchmark_manifest.example.yaml `
  --dry-run `
  --runtime loop `
  --planner null `
  --scenarios feature_extraction `
  --filter vexriscv_re-place_2025.1 `
  --max-dcps 1 `
  --max-iterations 0 `
  --output-dir "tools\benchmark\outputs\restructure_phase15_feature_dry_run_$stamp" `
  --work-dir "tools\benchmark\_work\restructure_phase15_feature_dry_run_$stamp"
```

When Vivado, Java/RapidWright, and the small DCPs are available, request outside-sandbox execution for one real physopt smoke through the normal loop:

```powershell
$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
python tools\benchmark\run_recipe_portfolio_benchmark.py `
  --manifest tools\benchmark\benchmark_manifest.example.yaml `
  --runtime loop `
  --planner scripted `
  --scenarios physopt.runtime `
  --filter vexriscv_re-place_2025.1 `
  --max-dcps 1 `
  --max-iterations 1 `
  --output-dir "tools\benchmark\outputs\restructure_phase15_physopt_$stamp" `
  --work-dir "tools\benchmark\_work\restructure_phase15_physopt_$stamp"
```

`amd_mini-isp_2025.1` is also an acceptable small representative DCP if `vexriscv_re-place_2025.1` is unavailable.

Inspect benchmark outputs, not just exit codes. Verify:

- the run executed through `runtime=loop`,
- the scripted planner still produced a normal registered action,
- action validation still passed through `ActionRegistry`,
- candidate execution still went through the normal executable action object,
- promotion or rejection still came from the promotion gate,
- official-output behavior is unchanged,
- previous-attempt records, when produced, appear in planner/runtime output in the expected place,
- no benchmark scenario accepted raw Tcl or direct boundary params,
- no output DCP, scratch DCP, raw Tcl dump, raw Java report, raw worker payload, cache timeline, or bulky debug artifact was retained unexpectedly.

A regression includes changed action validation semantics, changed promotion/rejection behavior, missing candidate/provenance/equivalence evidence, changed benchmark scenario parsing, planner compatibility failure, feature extraction scenario failure, official-output hash changes without promotion, previous attempts missing from planner context, previous attempts invalidating design-feature cache keys, promoted designs reusing stale clean-best evidence, or new bulky default artifacts.

If real tools or DCPs are unavailable, clearly report the environment blocker and the exact command that should be rerun. Do not claim real-tool proof from dry runs.

## Handling Failing Tests Or Benchmarks

Do not delete failing tests, checks, or benchmark validations just to make the run pass.

A failing check should generally be preserved and the implementation fixed when it still represents intended behavior.

A check may be rewritten only when:

- it asserts behavior that has intentionally changed in Phase 15,
- the new intended behavior is documented in this prompt and in code/docs where appropriate,
- the rewritten check provides equivalent or better coverage,
- and the reason for the rewrite is explained.

A check may be removed only when:

- it is obsolete,
- it no longer corresponds to a valid requirement,
- replacement coverage exists where appropriate,
- and the final summary explains why removal was correct.

Benchmark failures must be investigated. Do not ignore failures that affect rejected-candidate cache reuse, provider/measurement behavior, runtime control flow, promotion/rejection, planner compatibility, benchmark artifacts, or production-control behavior.

## Documentation

Update production docs for the behavior change if the prior Phase 14 docs do not already cover it.

Likely candidates:

- `docs/runtime_loop.md`
  - Explain that rejected/no-design-change attempts update previous-attempt overlay without recomputing design facts when lifecycle design state is unchanged, while promotions refresh design state.
- `docs/planning.md`
  - Explain previous attempts as planner overlay data if planner context shape changed.
- `docs/architecture.md`
  - Explain lifecycle-derived provider cache identity and runtime/provider relationship if not already documented.

Do not do the final all-docs stale-content pass here. A later documentation phase owns that. Keep documentation edits narrow and tied to Phase 15 behavior.

Do not edit `docs/legacy*`, `docs/api_refs/`, `docs/sources/`, `tools/phase6`, or `tools/phase7`.

## Out Of Scope

Do not implement later phases:

- no Phase 16 diagnostics policy skeleton,
- no Phase 17 gating of bulky diagnostics,
- no Phase 18 benchmark boundary migration,
- no Java worker split,
- no compatibility-wrapper removal,
- no production docs stale-content sweep,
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

## Completion Criteria

You may finish only after:

- rejected attempts reuse cached clean-best feature evidence when lifecycle state returns to the same design,
- previous-attempt records appear in planner context without recomputing design facts,
- previous-attempt records are not part of expensive design-feature cache keys,
- cached design facts are not mutated by overlay updates,
- promoted attempts advance lifecycle-derived design state and miss the old cache entry,
- accepted, rejected, and no-design-change runtime paths are covered by focused tests,
- runtime loop control authority remains unchanged,
- scripted and null planner behavior remains compatible,
- action validation still goes through `ActionRegistry`,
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