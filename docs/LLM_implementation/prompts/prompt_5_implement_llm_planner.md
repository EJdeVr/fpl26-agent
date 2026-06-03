Prompt 5

First, read agents.md. Then rebuild the project context needed for this prompt,
assuming prior conversation context has been compacted or lost. Benchmarks
involving Vivado must be requested to run outside of the sandbox, otherwise
Vivado and Java/RapidWright will not start.

## Objective

Implement chunk 5 from `docs/LLM_implementation/implementation_plan.md`:

```text
Implement LlmPlanner
```

The goal is to add the core LLM planner controller: gather compact
planner-boundary feature payloads, render the prompt, call an LLM backend,
decode one strict JSON intent, optionally handle one bounded feature-request
round, dispatch action intents through the planner boundary, and return a
normal `PlannerDecision`.

This prompt proves the LLM only speaks JSON and the planner boundary remains
the action validator. Runtime execution remains unchanged.

## Scope

This prompt is responsible for:

- adding `src/fpl26_agent/planning/llm_planner.py`,
- implementing `LlmPlanner` as an `ActionPlanner`,
- taking a backend, action registry, LLM config, and optional trace sink /
  artifact writer in the constructor,
- requiring `PlanningRequest.feature_provider` in `choose(...)`,
- building `PlannerBoundaryDispatcher(FeatureGateway(provider),
  ActionGateway(provider, registry))`,
- dispatching initial feature requests:
  - `GetGlobalFeatures`,
  - `ListPathGroups`,
  - `GetMostCriticalGroupFeatures`,
  - `GetRoutePressureFeatures` for the most-critical group only, using
    defaults,
  - `GetOverlapSummaryWithGroupContext`,
- projecting available path group IDs into the compact prompt line,
- rendering the prompt with `llm.prompt_builder`,
- calling the configured `LlmBackend`,
- decoding the backend response with `llm.schemas`,
- handling `request_more_features` up to
  `llm.max_feature_request_rounds_per_iteration`,
- translating `choose_physopt` into `BoundaryPhysoptRequest`,
- translating `choose_physopt_directive` into
  `BoundaryPhysoptDirectiveRequest`,
- dispatching action requests through `ActionGateway`,
- returning the `planned_action` from the successful boundary response,
- returning `PlannerDecision.stop(...)` for stop intents,
- returning `PlannerDecision.invalid(...)` for missing feature provider,
  feature failures, decode errors, validation errors, backend failures, and
  feature-request loop-limit violations,
- recording compact trace data in `PlannerDecision.raw_response`,
- exporting `LlmPlanner` from `src/fpl26_agent/planning/__init__.py` if
  appropriate.

This prompt is intentionally out of scope for:

- adding or changing LLM backend client implementations except tiny test
  doubles used in local smoke checks,
- changing the strict response schema/decoder except for small integration
  fixes discovered while wiring,
- changing prompt text except for small integration fixes discovered while
  wiring,
- runtime wall-clock/no-promotion stop policy,
- benchmark planner modes such as `llm-manual` or `llm-codex`,
- CLI/manifest wiring,
- OpenRouter network access,
- DCP loading,
- Vivado/RapidWright feature extraction changes,
- path-group creation,
- physopt action/recipe behavior,
- promotion-gate behavior.

Do not touch DCP loading, checkpoint ownership, path-group creation, Vivado
sessions, RapidWright sessions, runtime execution, promotion, or physopt Tcl
generation. Do not bypass established repo contracts. Keep changes limited to
files required for this prompt and justify any extra file changes in the final
response.

## Required Context To Read

Read these files before editing:

- `AGENTS.md`: runtime ownership, contest-clock objective, planner-boundary
  invariant, promotion authority, contest rules, and testing expectations.
- `docs/LLM_implementation/implementation_plan.md`: use only chunk 5 as the
  implementation boundary.
- `docs/LLM_implementation/context.md`: read the LLM planner flow, response
  union, prompt-builder inputs, backend ownership, feature-request loop, and
  trace expectations.
- `docs/LLM_implementation/prompts/prompt_1_add_llm_config_and_backend_protocol.md`:
  understand `LlmBackend`, `LlmRequest`, `LlmResponse`, and `LlmConfig`.
- `docs/LLM_implementation/prompts/prompt_2_add_strict_llm_intent_schemas.md`:
  understand typed intents and `decode_llm_intent(...)`.
- `docs/LLM_implementation/prompts/prompt_3_add_prompt_builder.md`:
  understand `LlmPromptContext`, `render_llm_prompt(...)`, compact group ID
  projection, and feature follow-up rendering.
- `docs/LLM_implementation/prompts/prompt_4_add_previous_attempt_summary_support.md`:
  understand compact previous-attempt history.
- `src/fpl26_agent/planning/base.py`: `ActionPlanner`, `PlanningRequest`,
  `PlannerDecision`, and `PlannedAction`.
- `src/fpl26_agent/planning/__init__.py`: planner exports.
- `src/fpl26_agent/planner_boundary/dispatcher.py`: dispatcher ownership.
- `src/fpl26_agent/planner_boundary/feature_gateway.py`: feature gateway
  methods, feature errors, group validation, and route-pressure defaults.
- `src/fpl26_agent/planner_boundary/action_gateway.py`: action gateway returns
  `PlannerBoundaryResponse.planned_action`.
- `src/fpl26_agent/planner_boundary/requests.py`: request dataclasses and
  forbidden action fields.
- `src/fpl26_agent/planner_boundary/responses.py`: success/failure response
  shape.
- `src/fpl26_agent/actions/registry.py` or action registry construction site:
  use the existing registry protocol; do not invent action IDs.
- `src/fpl26_agent/runtime/loop.py`: reference only. This prompt must not
  change runtime loop execution or planner selection.

Use `rg` for targeted searches. Do not inspect broad historical directories,
legacy docs, or unrelated prompt files.

Internet usage is allowed if useful, but this prompt should not need external
documentation. If you use any external API or command behavior, verify it with
authoritative docs or source rather than memory.

## Current Behavior

`PlanningRequest` already carries:

```text
iteration_index
benchmark_id
scenario_id
feature_snapshot
snapshot_summary
planning_context
current_metrics
action_specs
previous_attempts
remaining_seconds
feature_provider
```

The planner interface is:

```python
class ActionPlanner(Protocol):
    def choose(self, request: PlanningRequest) -> PlannerDecision: ...
```

`ActionGateway` already translates and validates:

```text
BoundaryPhysoptRequest -> PlannedAction(action_id="physopt.design", ...)
BoundaryPhysoptDirectiveRequest -> PlannedAction(action_id="physopt.directive", ...)
```

The planner boundary must remain the post-LLM validator/translator. `LlmPlanner`
must never execute Vivado, write checkpoints, emit arbitrary Tcl, or construct
action params that bypass `ActionGateway` / `ActionRegistry`.

## LLM Planner Flow

Implement `LlmPlanner.choose(request)` with this flow:

1. If `request.feature_provider` is missing, return:

```python
PlannerDecision.invalid("llm planner requires FeatureProvider")
```

2. Build:

```python
dispatcher = PlannerBoundaryDispatcher(
    FeatureGateway(request.feature_provider),
    ActionGateway(request.feature_provider, action_registry),
)
```

3. Dispatch initial feature requests:

```text
GetGlobalFeatures
ListPathGroups
GetMostCriticalGroupFeatures
GetOverlapSummaryWithGroupContext
```

4. Project available group IDs from `ListPathGroups.response.payload` into the
compact ordered list for the prompt. Use prompt-builder helper if prompt 3
provided one. Sort by `criticality_rank` when present and otherwise preserve
payload order.

5. Determine the most-critical group ID from
`GetMostCriticalGroupFeatures.response.payload`, accepting
`candidate_group_id`, `group_id`, or nested `group.candidate_group_id` as
defensive read shapes. If present, dispatch:

```python
GetRoutePressureFeatures(
    group_id=<most_critical_group_id>,
    expansion_tiles=3,
    window_size_tiles=None,
    max_regions=None,
)
```

If no most-critical group exists, keep route pressure as `None`; do not fail
solely because the route-pressure section is absent.

6. Build compact previous-attempt summary from `request.previous_attempts`.
If prompt 4 added an attempt-summary helper, use it. Do not rerun Vivado or
feature extraction to fill missing history fields.

7. Render the initial prompt with `LlmPromptContext` / `render_llm_prompt(...)`.
Pass:

```text
iteration_index
remaining_seconds
is_last_no_promotion_attempt from request.planning_context if present,
otherwise false
no_promotion_attempt_limit / attempts_since_last_promotion if present
global_features payload
available_group_ids
most_critical_group_features payload
most_critical_route_pressure payload or None
overlap_summary_with_group_context payload
previous_attempts
debug from llm config
feature_request_round_index=0
extra_feature_responses=()
```

8. Call the backend with an `LlmRequest` carrying prompt text, timeout, debug,
and reasoning effort as supported by prompt 1.

9. Decode the backend raw text with:

```python
decode_llm_intent(raw_text, debug=llm_config.debug)
```

or the exact decoder name from prompt 2.

10. If the intent is `request_more_features`:

- enforce the configured maximum:

```text
llm.max_feature_request_rounds_per_iteration
```

default `1`,
- if the limit is exceeded, return `PlannerDecision.invalid(...)` with a clear
  reason,
- for each requested group, dispatch `GetPathGroupFeatures` when
  `include_group_features` is true,
- for each requested group, dispatch `GetRoutePressureFeatures` when
  `include_route_pressure` is true,
- use route-pressure defaults only:

```text
expansion_tiles=3
window_size_tiles=None
max_regions=None
```

- if any boundary feature response fails, return
  `PlannerDecision.invalid(...)` with compact error trace,
- append compact extra feature responses to a new prompt using
  `feature_request_round_index=1`,
- call the same backend again with the updated prompt,
- decode the second response.

Do not allow unbounded feature-request loops. Do not expose route-pressure
knobs to the LLM.

11. If the final intent is `choose_physopt`, translate to:

```python
BoundaryPhysoptRequest(
    target=PhysoptTarget(mode=intent.target.mode, group_ids=intent.target.group_ids),
    options=intent.options,
    temporary_setup_wns_target_ns=intent.temporary_setup_wns_target_ns,
    rationale=intent.rationale,
)
```

Then dispatch through `ActionGateway` via `dispatcher.handle(...)`. If the
boundary response is successful and has `planned_action`, return:

```python
PlannerDecision.choose_action(response.planned_action, raw_response=trace)
```

If the boundary response fails, return `PlannerDecision.invalid(...)`.

12. If the final intent is `choose_physopt_directive`, translate to:

```python
BoundaryPhysoptDirectiveRequest(
    directive=intent.directive,
    temporary_setup_wns_target_ns=intent.temporary_setup_wns_target_ns,
    rationale=intent.rationale,
)
```

Then dispatch through `ActionGateway`. The resulting planned action must be
`physopt.directive` and must not contain target/group fields.

13. If the final intent is `stop`, return:

```python
PlannerDecision.stop(intent.reason, raw_response=trace)
```

14. For decode errors, backend failures, feature failures, boundary validation
failures, and unexpected intent states, return `PlannerDecision.invalid(...)`
with a compact reason and trace.

## Trace Contract

Record compact trace data in `PlannerDecision.raw_response`. Include:

```text
backend
prompt_schema_version
prompt_hash or prompt_text_path
raw_response_hash or raw_response_text_path
decoded_intent
feature_request_rounds
boundary_request_trace
duration_sec
debug text when enabled
validation_error when present
```

Production diagnostics may keep hashes/compact records only. If you add an
optional trace sink, keep it simple, for example a callable receiving a
JSON-ready mapping or an object with `write_llm_trace(...)`. Benchmark/debug
full prompt/response artifact writing belongs mainly to chunk 7, so do not
build a large artifact subsystem here.

The trace must not include raw checkpoint paths, generated Tcl, raw Tcl, or
large all-feature artifacts unless an explicit debug artifact sink owns that
choice.

## Response Intent Mapping

The LLM response union is exactly:

```text
choose_physopt
choose_physopt_directive
request_more_features
stop
```

`choose_physopt` supports:

```text
target.mode: global | most_critical_group | groups
target.group_ids: non-empty only for groups
options: unique physopt option names, empty allowed
temporary_setup_wns_target_ns: optional, already decoder-normalized
rationale: string
debug: only when debug mode is enabled
```

`choose_physopt_directive` supports:

```text
directive: one case-sensitive directive
temporary_setup_wns_target_ns: optional, already decoder-normalized
rationale: string
debug: only when debug mode is enabled
```

Directive intents have no target and no options.

`request_more_features` supports:

```text
group_ids
include_group_features
include_route_pressure
debug: only when debug mode is enabled
```

Group existence validation happens through planner-boundary feature dispatch.
Unknown group IDs must be rejected by the planner boundary and returned as an
invalid planner decision.

## Config Expectations

Use the LLM config from prompt 1. It should provide, or be adaptable to:

```text
backend
debug
prompt_timeout_sec
codex_reasoning_effort / reasoning_effort
max_feature_request_rounds_per_iteration
```

Do not put runtime wall-clock or no-promotion stop authority inside
`LlmPlanner`. Runtime budget enforcement belongs to chunk 6. This planner may
display `remaining_seconds` and an optional `is_last_no_promotion_attempt`
warning when the runtime later provides that metadata, but it must not enforce
those stop conditions.

## Error Handling

Return `PlannerDecision.invalid(...)` instead of raising for expected planning
failures:

- missing feature provider,
- any required initial boundary feature response fails,
- backend returns failure status,
- backend returns empty/non-JSON/invalid output,
- decoder rejects response,
- feature-request limit exceeded,
- requested extra feature group is unknown,
- action boundary validation fails,
- successful action boundary response lacks `planned_action`.

Use clear short reasons. Preserve compact diagnostic details in
`raw_response`.

Unexpected programmer errors may still raise during local development, but the
normal LLM path should turn model/backend/boundary errors into invalid planner
decisions.

## Likely Files To Edit

Likely implementation files:

```text
src/fpl26_agent/planning/llm_planner.py
src/fpl26_agent/planning/__init__.py
src/fpl26_agent/llm/__init__.py
```

Only edit these if small integration fixes are required:

```text
src/fpl26_agent/llm/clients.py
src/fpl26_agent/llm/schemas.py
src/fpl26_agent/llm/prompt_builder.py
src/fpl26_agent/planning/attempt_summary.py
docs/planning.md
```

Do not implement benchmark planner wiring in this prompt.

## Verification

Do not add or edit files under `tests/`.

Run:

```powershell
python -m compileall -q src\fpl26_agent tools\benchmark
```

Add narrow local smoke checks with `python -c` or temporary scripts outside the
repo. Use a fake feature provider and a queue-backed fake `LlmBackend`; do not
need live Vivado for this chunk.

The fake feature provider should implement:

```text
get_global_features()
get_group_index()
get_most_critical_group_features()
get_group_features(group_id)
get_route_pressure_features(group_id=..., expansion_tiles=3, window_size_tiles=None, max_regions=None)
get_overlap_summary_with_group_context()
get_overlap_features(left_group_id, right_group_id) if needed
get_runtime_scope(group_ids) if required by protocol
```

Use at least two groups:

```text
PG_AUTO_0
PG_AUTO_1
```

and make `PG_AUTO_0` the most critical group.

Smoke cases to prove:

1. A backend response:

```json
{
  "kind": "choose_physopt",
  "target": {"mode": "most_critical_group", "group_ids": []},
  "options": ["routing_opt"],
  "temporary_setup_wns_target_ns": -0.5,
  "rationale": "Start with routed cleanup on the current worst group."
}
```

returns `PlannerDecision.kind == "action"` with:

```text
action_id == "physopt.design"
params.target_path_group_ids == ["PG_AUTO_0"]
params.physopt_options == ["routing_opt"]
```

2. A first backend response:

```json
{
  "kind": "request_more_features",
  "group_ids": ["PG_AUTO_1"],
  "include_group_features": true,
  "include_route_pressure": true
}
```

followed by a second `choose_physopt` response in the same planner iteration
returns a valid action, and the second prompt/trace includes appended extra
feature response data for `PG_AUTO_1`.

3. A `request_more_features` response for an unknown group such as
`PG_DOES_NOT_EXIST` returns `PlannerDecision.invalid(...)` through
planner-boundary validation.

4. A `choose_physopt_directive` response:

```json
{
  "kind": "choose_physopt_directive",
  "directive": "Explore",
  "temporary_setup_wns_target_ns": -0.5,
  "rationale": "Try a broad Explore pass."
}
```

returns `PlannerDecision.kind == "action"` with:

```text
action_id == "physopt.directive"
params.directive == "Explore"
no target_path_group_ids in params
no physopt_options in params
```

5. A backend response asking for more features twice exceeds
`max_feature_request_rounds_per_iteration` and returns invalid with a clear
reason.

6. A stop response returns `PlannerDecision.kind == "stop"` with the model
reason.

7. Invalid JSON / markdown-wrapped JSON returns `PlannerDecision.invalid(...)`
with compact raw-response trace.

8. The prompt text seen by the fake backend contains:

```text
Available path groups sorted by criticality: PG_AUTO_0 PG_AUTO_1
```

and does not contain full `candidate_path_groups`, raw Tcl, generated Tcl, or
checkpoint paths.

9. `PlannerDecision.raw_response` contains backend name, decoded intent or
validation error, feature-request round count, boundary request trace, and
prompt/response hashes or paths.

If `ManualTerminalBackend` exists and can be safely exercised, also run a tiny
manual or stdin-monkeypatched direct planner smoke. Do not require benchmark
CLI wiring for this prompt.

Run the existing benchmark dry-run only if useful to prove imports still work:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --dry-run
```

No live Vivado benchmark is required for this chunk because benchmark planner
mode wiring is chunk 7 and end-to-end live proof is chunk 8. If you choose to
run any Vivado benchmark anyway, request outside-sandbox execution.

Do not delete failing checks or benchmark validations merely to make the run
pass. Investigate failures that affect this prompt. Rewrite a check only when
it asserts intentionally changed behavior and the replacement gives equal or
better coverage. Remove a check only when it is obsolete and explain why.

## Completion Criteria

Finish only after:

- `LlmPlanner` implements `ActionPlanner`,
- missing feature provider returns invalid cleanly,
- initial boundary features are gathered through `PlannerBoundaryDispatcher`,
- available groups are projected into the compact prompt line,
- prompt rendering, backend call, response decode, and action translation work,
- one bounded `request_more_features` loop works and uses route-pressure
  defaults only,
- feature-request loops stop at the configured maximum,
- unknown group IDs are rejected by planner-boundary validation,
- `choose_physopt` returns a normal `physopt.design` `PlannedAction`,
- `choose_physopt_directive` returns a normal `physopt.directive`
  `PlannedAction` with no target field,
- stop/decode/backend/boundary failures return clear `PlannerDecision`
  stop/invalid results,
- compact trace data is present in `PlannerDecision.raw_response`,
- runtime execution and benchmark planner wiring are untouched,
- compile passes,
- local fake-provider/fake-backend planner smokes prove the required behavior,
- any benchmark dry-run attempted has passed or its prompt-unrelated failure is
  explained,
- no files under `tests/` are added or edited,
- no known prompt-related regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
- the final response summarizes what changed, how it was verified, any sources
  or docs used, and what remains intentionally deferred.

Keep code changes as small as possible while maintaining a clean modular
structure. Editing `tools/benchmark` is allowed only if needed for narrow
verification or extra artifact inspection and only if it does not break other
benchmark functionality. Internet usage is always allowed.

## Implementation guidance
Important implementation guidance:
MOST IMPORTANT: First of all keep code SIMPLE and MODULAR. Avoid enormous log dumps or convoluted code when easier/shorter code suffices

This prompt was generated with the assistance of an LLM. Treat it as authoritative guidance for the current implementation task, but do not treat every statement as absolute truth without applying engineering judgment. Your own engineering judgment is leading over the literal wording of this prompt when there is a clear conflict, ambiguity, or evidence from the codebase that the prompt is incomplete or slightly incorrect.

However, this does not give permission to invent broad reimplementations, expand the scope beyond the current seam without justification, or ignore established repository rules. Do not deviate from the rules, constraints, or workflows defined in AGENTS.md. Use judgment to implement the intended seam correctly, not to redesign unrelated systems.

Before doing any implementation work, check whether previous agents documented any deviations here:

docs/LLM_implementation/implementation_deviations.md

If this file exists, read it and account for any relevant prior deviations before continuing. If it does not exist, create it only if you need to document a deviation yourself.

If you deviate from this prompt in any way, even for a justified reason, briefly document the deviation in:

docs/LLM_implementation//implementation_deviations.md

The deviation note should be short but specific. It should explain what was changed or not followed, why the deviation was necessary, and what evidence supports the decision. Do this before continuing with implementation work that depends on the deviation, so future agents can understand the altered path.

Implement everything explicitly requested in this prompt. Do not treat any requested item as optional or defer it unless the prompt itself explicitly says otherwise.

In addition, if you identify missing behavior that is necessary for the LLM implementation to be correct, complete, or compatible with future seams, use your engineering judgment to decide whether to implement it now. NEVER ADD ANY EXTRA FIELDS OR TEXT TO THE LLM PROMPT BY YOURSELF. If that behavior is not already implemented and is not specifically assigned to a later implementation stage, implement it as part of the current work rather than leaving a gap for future agents.

Do not leave required or necessary behavior unimplemented based on assumptions. If something appears necessary for the current seam, or necessary to prevent the current seam from becoming incomplete or inconsistent with later seams, and there is no explicit evidence that it belongs to a specific later stage, implement it now.

For additional context, consult the implementation overview for each seam here:

docs/LLM_implementation/implementation_plan.md

If more context is needed, review the surrounding prompts here:

docs/LLM_implementation/prompts

Use the current prompt, the implementation plan, the implementation deviations file, and the neighboring prompts together to determine the correct scope. However, do not use ambiguity as a reason to skip required work. Resolve reasonable ambiguities using the existing architecture, tests, benchmarks, implementation intent, and your engineering judgment.

Now whenever applicable:
You may edit the  tools/benchmark in any way you reasonably determine is necessary to support the current implementation. This includes adding extra log data, generating additional artifacts, fixing benchmark bugs, improving diagnostic output, or making the benchmark compatible with the new implementation changes. Benchmark edits should support verification and debugging; they should not hide failures, weaken correctness checks, or make incomplete implementations appear valid.

You may not stop until you are confident that everything that should be implemented up to this point is fully implemented. Do not allow uncertain, partial, placeholder, or “maybe later” implementations to propagate forward unless there is explicit evidence that the work is intentionally assigned to a specific later seam.

Feature extraction benchmark logs, artifacts, and test results must provide strong evidence that the current implementation is correct, complete, and functioning as intended. The implementation must not be considered complete if benchmark outputs contain suspicious or clearly invalid behavior, including but not limited to:

- Values that always appear to be zero without a valid explanation.
- Metrics, fields, or extraction paths that are only partially implemented.
- Edge cases or unresolved cases being collected into buckets and then ignored.
- Placeholder logic that makes benchmarks appear to pass without proving correctness.
- Silent failures, swallowed exceptions, or default values masking missing functionality.
- Artifacts that do not clearly demonstrate that the implementation works end-to-end.

Do not treat “we collected the unresolved cases” as completion. Any unresolved cases must either be properly handled, explicitly justified as out of scope with evidence from the implementation plan, neighboring prompts, or documented deviations, or converted into actionable failures/tests so they cannot be silently ignored.
Example: If you have buckets containing things like; sink_pin_unresolved, source_pin_unresolved and net_unresolved then non zero counts should be a RED flag, especially when these counts are high. Treat this as a potential issue, find the root cause and argue if any improvements can be made.

Before ending the task, verify the implementation against the relevant tests, benchmarks, logs, and artifacts. Inspect outputs critically rather than assuming success from passing commands alone. Passing tests are not sufficient if the produced feature extraction outputs are obviously incomplete, degenerate, or inconsistent with the intended behavior.

Only finish once you are fully confident that the implementation for this seam is complete, correct, consistent with AGENTS.md, and supported by concrete evidence from the codebase, tests, benchmarks, logs, and generated artifacts.