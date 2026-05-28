Prompt 18

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Implement Phase 18, "General Benchmark Boundary Compatibility", from `docs/restructure_plan/implementation_plan.md`.

Update the general benchmark so controller-style scenarios can drive the planner-boundary request path instead of constructing raw `PlannedAction` objects directly. Keep the `feature_extraction` scenario as the controller-compatible feature-only smoke. Treat `tools/feature_extraction/feature_extraction_benchmark.py` as legacy developer/stage tooling and stop adding production controller proof to it.

This phase must prove that boundary-driven benchmark scenarios get group IDs from `FeatureProvider`, turn physopt requests into actions only through the planner boundary and `ActionRegistry`, and still execute through the normal runtime loop and promotion/rejection path.

This is benchmark/controller compatibility work. It must not change optimization algorithms, path-group creation, generated Tcl semantics, DCP loading, checkpoint ownership, action execution semantics, promotion/equivalence rules, Vivado/RapidWright behavior, or Java worker internals.

## Required Reading

Read these first:

- `AGENTS.md`
  - Runtime authority, planner boundaries, action registry authority, promotion authority, benchmark expectations, real-tool benchmark requirements, docs policy, and restricted directories.
- `docs/restructure_plan/implementation_plan.md`
  - Use Phase 18 as the implementation boundary and acceptance criteria. Use Phase 17 only as immediate diagnostics context and Phase 19 only as a boundary for what not to implement.
- `docs/restructure_plan/context.md`
  - Focus on `Target Production Stack`, `Planner Request Boundary`, `Boundary Physopt Action Space`, `Benchmark Compatibility`, file-boundary rows for `tools/benchmark/*` and `tools/feature_extraction/feature_extraction_benchmark.py`, `Non-Goals`, and `Completion Direction`.
- Existing Phase 12 through Phase 17 code:
  - `src/fpl26_agent/planner_boundary/requests.py`
  - `src/fpl26_agent/planner_boundary/responses.py`
  - `src/fpl26_agent/planner_boundary/dispatcher.py`
  - `src/fpl26_agent/planner_boundary/feature_gateway.py`
  - `src/fpl26_agent/planner_boundary/action_gateway.py`
  - `src/fpl26_agent/planner_boundary/physopt_actions.py`
  - `src/fpl26_agent/features/core/provider.py`
  - `src/fpl26_agent/runtime/measurement_provider.py`
  - `src/fpl26_agent/diagnostics/policy.py`
  - If these prior phase modules are missing, stop and report which prior phase appears missing. Do not rebuild earlier phases inside this prompt except for tiny compatibility edits required by this phase.

Inspect these implementation files only as needed:

- `tools/benchmark/manifest.py`
  - Current `ScenarioSpec`, `FEATURE_EXTRACTION_SCENARIO`, manifest parsing, runtime/planner/action fields, action normalization, and validation.
- `tools/benchmark/runtime_bridge.py`
  - `run_one_scenario(...)`, `runtime_planner_for_scenario(...)`, `choose_compatibility_planner_decision(...)`, `RunContext.from_config(...)`, `run_optimizer_loop(...)`, feature-only `MEASURE_ONLY` behavior, scenario records, and artifacts.
- `tools/benchmark/dry_run.py`
  - Dry-run scenario records and how planner traces/actions are represented without Vivado/RapidWright.
- `tools/benchmark/artifacts.py`
  - Scenario summary, planner trace, timeline, tool-call output contracts, and where boundary proof should be serialized.
- `tools/benchmark/run_recipe_portfolio_benchmark.py`
  - CLI flags. Add or adjust flags only if needed for focused scenario selection or diagnostics profile support.
- `tools/benchmark/benchmark_manifest.example.yaml`
  - Existing small scenarios. Add the smallest useful boundary-driven feature-only and physopt scenarios if the manifest is the intended public smoke.
- `tools/benchmark/README.md` and relevant current docs under `docs/`
  - Update only if CLI/manifest/artifact behavior changes.
- `src/fpl26_agent/planning/base.py` and `src/fpl26_agent/planning/scripted.py`
  - Current `PlanningRequest`, `PlannedAction`, `PlannerDecision`, `ActionPlanner`, and scripted compatibility behavior.
- `src/fpl26_agent/actions/registry.py`
  - `ActionRegistry.validate_action_id(...)`, `validate_params(...)`, `get_spec(...)`, `get_action(...)`, executable flags, and compact specs.
- `src/fpl26_agent/actions/base.py`
  - `ActionSpec`, `PreparedAction`, and action executable protocol.
- `src/fpl26_agent/runtime/loop.py`
  - Read only to respect runtime authority and current `MEASURE_ONLY`, planner, action validation, candidate, promotion, rollback, and remeasurement behavior.
- `tools/feature_extraction/README.md` and `tools/feature_extraction/feature_extraction_benchmark.py`
  - Read only to identify current legacy developer-stage behavior. Avoid code edits here unless a narrow label/docs compatibility change is unavoidable.
- Focused tests:
  - Benchmark manifest, CLI, runtime bridge, dry-run, artifacts, and runner tests.
  - Planner-boundary and action-gateway tests from Phases 12/13.
  - Runtime-loop fake tests and action-registry/physopt-action tests.

Use `rg` to find exact local names for boundary request/response classes before editing:

```text
PlannerBoundaryDispatcher
PlannerBoundaryRequest
PlannerBoundaryResponse
GetGlobalFeatures
ListPathGroups
GetMostCriticalGroupFeatures
GetPathGroupFeatures
GetOverlapFeatures
GetOverlapSummary
GetRuntimeScope
ProposePhysopt
BoundaryPhysoptRequest
PhysoptTarget
ActionGateway
FeatureProvider
ActionRegistry
target_path_group_ids
vivado_path_groups
vivado_tcl
feature_extraction
```

Keep the context set focused. Do not inspect or edit broad recipe, Vivado-session, RapidWright-worker, Java, DCP-loading, checkpoint-lifecycle, feature-stage, or diagnostics code unless a narrow benchmark-boundary issue requires it.

Internet usage is allowed when useful. If you depend on YAML parsing, command-line behavior, serialization details, or external tool behavior, verify exact behavior from local references, official documentation, upstream source, vendor docs, or another authoritative source.

## Relevant Context To Preserve

This restructure is a boundary cleanup, not an algorithm rewrite. Preserve:

- current path-group creation semantics,
- current Vivado and RapidWright evidence semantics,
- current physopt recipe behavior,
- current action registry and promotion-gate authority,
- current checkpoint/lifecycle ownership model,
- current contest-clock Fmax calculation,
- current benchmark ability to exercise production behavior.

Production code should compute and return only the information needed by its caller. Do not add logs, timers, Java dumps, raw Tcl dumps, raw worker payload dumps, or debug artifacts merely because they are easy to add. Verbose observability must remain gated behind diagnostics policy.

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

The planner boundary is not an LLM integration phase. It is a Python request boundary that scripted planners, benchmarks, and a later LLM adapter can all use. Benchmarks may still contain direct developer-stage harnesses, but controller behavior should be proven through the same boundary used by the runtime.

The planner request boundary should be narrow and explicit. External callers should not call internal modules, recipes, Vivado, RapidWright, checkpoints, or raw Tcl. They should produce structured Python requests. Later those request objects can be backed by JSON schemas, but that is outside this restructure plan.

Feature request objects from `context.md`:

```python
GetGlobalFeatures()
ListPathGroups()
GetMostCriticalGroupFeatures()
GetPathGroupFeatures(group_id="PG_AUTO_0")
GetOverlapFeatures(left_group_id="PG_AUTO_0", right_group_id="PG_AUTO_1")
GetOverlapSummary()
GetRuntimeScope(group_ids=["PG_AUTO_0"])
```

Dispatcher shape from `context.md`:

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

Boundary responses should be compact envelopes with:

- response kind,
- schema/version,
- selected feature/action payload,
- evidence references,
- cache status,
- validation errors when rejected.

Boundary physopt action space:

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

Initial boundary-safe physopt scope should ignore custom RapidWright edit recipes such as reroute, detour movement, and clustered replication. Those can remain internal or later-stage work.

Benchmark compatibility context:

- Benchmark cleanup is not the goal. Existing benchmark harnesses may remain large and practical as long as they stay compatible with production behavior.
- `tools/benchmark/run_recipe_portfolio_benchmark.py` already uses the runtime loop and is close to the real controller path.
- `tools/feature_extraction/feature_extraction_benchmark.py` directly calls feature stages, `extract_feature_evidence`, `measure_current_best`, and smoke helpers. That is useful as a developer/stage harness.
- Once the planner boundary exists, controller-level benchmarks should drive boundary requests rather than constructing raw `PlannedAction` objects directly.

Example scenario shape from `context.md`:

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

The general benchmark is the controller/runtime proof. Its `feature_extraction` scenario is the controller-compatible feature-only mode. The legacy `tools/feature_extraction/feature_extraction_benchmark.py` harness should be treated as developer tooling only: do not add new production requirements to it, and retire it once direct stage tests plus the general benchmark `feature_extraction` scenario cover the required cases.

## Implementation Scope

This prompt is responsible for:

- Adding manifest/CLI support for controller-style planner-boundary benchmark scenarios.
- Translating manifest request records into the Phase 12/13 boundary request dataclasses.
- Executing feature requests through `PlannerBoundaryDispatcher` and `FeatureProvider`.
- Executing physopt proposal requests through `ActionGateway` and `ActionRegistry`.
- Feeding the resulting validated action into the normal runtime loop without bypassing runtime validation, action execution, candidate recording, promotion/rejection, rollback, or remeasurement.
- Keeping `feature_extraction` as the feature-only controller smoke through the general benchmark.
- Marking or documenting the legacy feature extraction benchmark as developer/stage tooling rather than production controller proof.
- Adding focused tests and benchmark artifact checks that prove the boundary path was used.

Likely files to edit:

- `tools/benchmark/manifest.py`
- `tools/benchmark/runtime_bridge.py`
- `tools/benchmark/dry_run.py`
- `tools/benchmark/artifacts.py`
- `tools/benchmark/run_recipe_portfolio_benchmark.py` if a narrow CLI option is needed
- `tools/benchmark/benchmark_manifest.example.yaml`
- `tools/benchmark/README.md` and relevant docs if user-facing benchmark syntax or outputs change
- New small helper module under `tools/benchmark/` if it keeps boundary request decoding or tracing out of `runtime_bridge.py`
- Focused tests under `tests/unit/` for manifest parsing, dry-run output, boundary request execution, benchmark artifact proof, and invalid boundary requests

Use the exact planner-boundary class/module names implemented by earlier phases. If earlier phases used different but equivalent names, adapt this prompt's examples to those local names.

Out of scope:

- Rebuilding missing FeatureProvider, MeasurementProvider, planner-boundary, action-gateway, diagnostics-policy, or artifact-gating phases.
- Java worker splits or Java output changes.
- LLM JSON schemas, LLM prompt policy, OpenRouter client integration, or live LLM calls.
- Adding custom RapidWright edit recipes to the boundary.
- Changing runtime loop action execution, checkpoint handling, promotion/equivalence, feature algorithms, generated Tcl, or path-group semantics.
- Moving production proof back into `tools/feature_extraction/feature_extraction_benchmark.py`.
- Broad benchmark refactors solely for neatness.

Keep changes as small as possible while maintaining a clean modular structure. Do not bypass established repo contracts. The work should stay limited to controller benchmark boundary compatibility. Do not touch DCP loading, checkpoint ownership, path-group creation internals, Java worker code, or unrelated feature stages.

## Required Behavior

### Manifest And Request Decoding

Support a compact manifest shape for boundary-driven scenarios. Use the local class names from Phase 12/13, but the YAML should stay close to:

```yaml
scenarios:
  - id: physopt_runtime_most_critical
    runtime: loop
    planner: boundary
    controller: planner_boundary
    requests:
      - type: get_global_features
      - type: list_path_groups
      - type: get_most_critical_group
      - type: propose_physopt
        action_id: physopt.runtime
        target:
          mode: most_critical_group
        rationale: benchmark boundary smoke
    max_iterations: 1
```

Also support a feature-only controller smoke:

```yaml
scenarios:
  - id: feature_extraction
    runtime: loop
    planner: null
    controller: planner_boundary
    requests:
      - type: get_global_features
      - type: list_path_groups
      - type: get_most_critical_group
      - type: get_overlap_summary
    max_iterations: 0
```

The implementation can choose `planner: boundary`, `controller: planner_boundary`, or an equivalent local field, but the manifest must make it explicit when a scenario is boundary-driven. Existing non-boundary `scripted`, `null`, and `current-policy` scenarios must continue to parse and run.

Reject invalid manifest requests before tool mutation when possible:

- unknown request type,
- missing `action_id` for `propose_physopt`,
- unsupported target mode,
- `groups` target without group IDs,
- raw Tcl fields such as `vivado_tcl`, `raw_tcl`, generated Tcl text, arbitrary `vivado_path_groups`, checkpoint paths, or direct recipe params,
- non-executable or non-physopt action IDs,
- unknown group IDs once a real `FeatureProvider` group index is available.

Validation errors should be structured and visible in dry-run/scenario artifacts.

### Boundary Execution In The Benchmark

Boundary-driven scenarios must route through the Phase 12/13 planner boundary, not construct raw `PlannedAction` objects directly from manifest action records.

For feature requests:

- Use `PlannerBoundaryDispatcher` or the locally implemented equivalent.
- Responses must come from `FeatureProvider`/feature gateway, including cache status/evidence refs where available.
- The feature-only `feature_extraction` scenario should prove the general benchmark can exercise feature views without using the legacy feature extraction benchmark as production proof.
- `feature_extraction` remains measure-only: `runtime: loop`, null/no-action planner, `max_iterations: 0`, no candidate action, stop reason `MEASURE_ONLY` or the local equivalent.

For physopt requests:

- `most_critical_group` must ask `FeatureProvider` for the current-most-critical group ID.
- Explicit `groups` must validate group IDs against `FeatureProvider.get_group_index()` or the local equivalent.
- `global` must not inject `target_path_group_ids`.
- The action request must be translated by `ActionGateway`/`physopt_actions.py`.
- `ActionRegistry.validate_action_id(...)`, `validate_params(...)`, and executable-action checks must remain the authority.
- The resulting planned/prepared action must run through the normal runtime loop. Runtime loop still owns final action validation, execution, candidate store writes, promotion/rejection, rollback, and remeasurement.

Do not add a benchmark-only shortcut that mutates Vivado/RapidWright, writes candidates, or calls recipes outside the normal runtime/action path.

### Artifacts And Proof

Scenario artifacts must make the boundary proof inspectable without log spelunking. Add compact fields such as `controller`, `boundary_request_trace`, or equivalent, with enough information to prove:

- each manifest request type was decoded into the expected boundary request class,
- the dispatcher handled it,
- feature responses include group IDs sourced from `FeatureProvider`,
- physopt proposal response came from `ActionGateway`,
- action validation passed through `ActionRegistry`,
- no raw Tcl or arbitrary path-group names were accepted,
- runtime loop started and ended normally for action scenarios,
- promotion/rejection evidence still comes from existing runtime/promotion artifacts.

Keep the proof compact and subject to `RunDiagnosticsPolicy` from Phase 16/17. Do not reintroduce bulky raw traces by default.

### Legacy Feature Extraction Harness

Do not add new production controller requirements to `tools/feature_extraction/feature_extraction_benchmark.py`. It may remain useful for developer-stage smoke and debugging. If docs mention it as production controller proof, update those docs to say the general benchmark `feature_extraction` scenario is the production controller smoke.

## Tests

Prefer narrow tests around the touched benchmark boundary:

- Manifest parsing accepts boundary-driven `feature_extraction` and `physopt_runtime_most_critical` scenarios with request sequences.
- Manifest parsing rejects raw Tcl, generated Tcl, arbitrary Vivado path-group names, checkpoint paths, direct recipe params, unknown request types, bad target modes, and missing action IDs.
- A fake `FeatureProvider` plus fake `ActionRegistry`/`ActionGateway` test proves `most_critical_group` uses the provider's group ID and the final planned action contains that group ID in validated params.
- A fake explicit-groups test proves unknown group IDs are rejected and known group IDs pass.
- A boundary scenario dry-run writes compact boundary request proof without importing or launching Vivado/RapidWright.
- Existing `scripted`, `null`, `current-policy`, and `feature_extraction` benchmark tests still pass.
- Runtime-loop fake or benchmark bridge tests prove boundary-driven physopt scenarios still call `run_optimizer_loop(...)` rather than mutating tools directly.
- Artifact tests prove scenario summaries include the boundary proof fields and retain correctness evidence.

Suggested focused commands:

```powershell
python -m compileall -q src\fpl26_agent tools\benchmark
python -m pytest tests\unit\test_benchmark_manifest.py tests\unit\test_benchmark_runtime_bridge.py tests\unit\test_benchmark_dry_run.py tests\unit\test_benchmark_artifacts.py tests\unit\test_benchmark_cli.py -q
python -m pytest tests\unit -q -k "planner_boundary or action_gateway or action_registry or physopt_action or runtime_loop"
```

If the exact test names differ after earlier phases, run the new/changed benchmark-boundary tests plus the nearest planner-boundary/action-gateway/runtime-loop tests.

Do not delete failing tests, checks, or benchmark validations merely to make the run pass. Preserve failing checks when they still represent intended behavior and fix the implementation. Rewrite a check only when it asserts intentionally changed behavior, the new intended behavior is documented, the rewritten check gives equivalent or better coverage, and the reason is explained. Remove a check only when it is obsolete, no longer corresponds to a valid requirement, replacement coverage exists where appropriate, and the final summary explains why removal was correct.

## Benchmark Verification

Use the general benchmark, not the legacy feature extraction benchmark, as the production controller proof.

First run a dry-run with a small boundary manifest. If you add the boundary scenarios to `tools/benchmark/benchmark_manifest.example.yaml`, this command is enough:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --dry-run --filter vexriscv_re-place_2025.1 --max-dcps 1 --output-dir .tmp\bench_boundary_dry
```

If the example manifest still includes unrelated scenarios and the benchmark supports scenario filtering, run only the boundary feature-only and physopt scenarios:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --dry-run --filter vexriscv_re-place_2025.1 --scenarios feature_extraction,physopt_runtime_most_critical --max-dcps 1 --output-dir .tmp\bench_boundary_dry
```

Inspect the dry-run outputs, especially `summary.json`, `summary.md`, `planner_trace.jsonl`, and any boundary request trace artifact. Success requires:

- boundary-driven scenarios are parsed and recorded as controller/planner-boundary scenarios,
- feature-only `feature_extraction` is measure-only/no-action and records boundary feature requests,
- physopt scenario records a `propose_physopt` request and validation proof,
- raw Tcl/direct recipe/checkpoint fields are absent from accepted requests,
- existing useful scripted/null/current-policy dry-run behavior still works.

Then run a small real-tool smoke outside the sandbox when Vivado, Java/RapidWright, and benchmark DCPs are available. Prefer `vexriscv_re-place_2025.1` or `amd_mini-isp_2025.1`:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --filter vexriscv_re-place_2025.1 --scenarios feature_extraction,physopt_runtime_most_critical --max-dcps 1 --max-iterations 1 --output-dir .tmp\bench_boundary_real
```

If the harness does not support manifest scenario filtering, use a focused temporary manifest or add a narrow supported filter. Do not make the real smoke run unrelated large scenarios just to satisfy this prompt.

Inspect the real benchmark artifacts. Success requires:

- the feature-only scenario extracts feature/provider data through the general benchmark and produces compact feature responses;
- the physopt scenario shows group IDs came from `FeatureProvider`, the action was prepared through `ActionGateway` and validated through `ActionRegistry`, and runtime loop executed normally;
- candidate/provenance/equivalence/promotion or rejection evidence remains present according to the scenario outcome;
- no raw Tcl, generated Tcl, or arbitrary Vivado path-group names were accepted as planner input;
- DCP retention/cleanup follows existing flags and Phase 16/17 policy behavior;
- existing useful developer-stage behavior is not broken accidentally.

Request outside-sandbox execution for Vivado benchmark runs. If real tools or DCPs are unavailable, report the environment blocker clearly and do not claim real-tool proof from dry runs or skipped tests.

Benchmark failures must be investigated. Do not ignore or hand-wave failures that affect boundary request routing, group-ID provenance, action-registry validation, runtime execution, or correctness evidence.

## Completion Criteria

Finish only after:

- Phase 18 implementation is complete and narrowly scoped.
- General benchmark supports controller-style planner-boundary scenarios.
- General benchmark can run `feature_extraction` as the feature-only controller smoke.
- Boundary-driven physopt scenarios prove group IDs come from `FeatureProvider`.
- Boundary-driven actions pass through `ActionGateway` and `ActionRegistry`.
- Runtime loop remains the execution path; promotion/rejection remains promotion-gate owned.
- Legacy `tools/feature_extraction/feature_extraction_benchmark.py` is not required for production controller proof and its useful developer-stage behavior is not broken.
- No DCP loading, checkpoint ownership, feature algorithms, generated Tcl semantics, path-group creation, action semantics, Vivado/RapidWright semantics, Java worker output, promotion/equivalence, or contest-clock calculation changed.
- Relevant API/CLI/serialization/tool behavior used by the implementation has been verified.
- Focused tests pass.
- Lightweight benchmark checks pass, and outputs/logs/artifacts are inspected for the invariants above.
- No prompt-related regression remains unexplained.
- No stale TODOs remain in implemented code paths.
- Final response summarizes what changed, how it was verified, what sources/docs were used, and what remains intentionally deferred.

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