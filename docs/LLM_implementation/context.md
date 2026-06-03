# LLM Planner Implementation Context

This document defines the implementation target for adding an LLM-backed
planner to the current runtime loop. The goal is not to give the model tool
authority. The goal is:

```text
runtime/controller gathers compact planner-boundary feature payloads
LLM returns one strict JSON intent
Python decodes and validates that intent
planner boundary turns valid action requests into PlannedAction
runtime loop executes the normal registered action path
```

The LLM must never call Python methods directly, emit arbitrary Tcl, mutate
checkpoints, invent action IDs, or bypass `ActionRegistry`. It sees prompt text
and returns JSON. The controller owns all calls to `FeatureGateway`,
`ActionGateway`, `PlannerBoundaryDispatcher`, `ActionRegistry`, and the runtime
loop.

This work is specifically for the currently supported physopt actions:

```text
physopt.design
physopt.directive
```

The initial backends are:

```text
Codex CLI backend
manual terminal backend
```

OpenRouter can be added behind the same backend protocol later. Remote contest
LLM access is only allowed through OpenRouter with `OPENROUTER_API_KEY`; no
other remote LLM service is allowed.

Do not add or update tests in the `tests/` suite for this implementation pass.
Validation should use compile checks, dry benchmark/manifest checks, manual
backend smoke, Codex CLI backend smoke when available, and real benchmark runs
outside restrictive sandboxes.

## Current Repo Shape

The runtime execution owner is:

```text
src/fpl26_agent/runtime/loop.py
```

`run_optimizer_loop(context)` already:

- measures the current best DCP,
- builds `PlanningRequest`,
- calls `ActionPlanner.choose(...)`,
- validates the returned `PlannedAction` through `ActionRegistry`,
- prepares and executes the executable action,
- records candidate/provenance/equivalence artifacts,
- promotes only through the promotion gate,
- appends compact `previous_attempt_records`,
- remeasures only after accepted checkpoints,
- preserves current-design feature caches after rejected candidates.

The planner interface is:

```python
class ActionPlanner(Protocol):
    def choose(self, request: PlanningRequest) -> PlannerDecision: ...
```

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

`remaining_seconds` already exists, but `RunBudget.start(...)` currently only
receives `max_iterations` through `RunContext.from_config(...)`. The global
wall-clock budget needs to become config/CLI backed and passed into
`RunBudget.start(max_seconds=...)`.

The planner boundary is:

```text
src/fpl26_agent/planner_boundary/
```

Feature requests currently include:

```text
GetGlobalFeatures
ListPathGroups
GetMostCriticalGroupFeatures
GetPathGroupFeatures
GetOverlapSummaryWithGroupContext
GetOverlapFeatures
GetRoutePressureFeatures
GetRuntimeScope
```

Action requests currently include:

```text
BoundaryPhysoptRequest
BoundaryPhysoptDirectiveRequest
```

`FeatureGateway` validates candidate group IDs through `FeatureProvider`.
`ActionGateway` validates physopt action requests through `FeatureProvider`,
`ActionRegistry`, and action parameter schemas, then returns a `PlannedAction`.
It does not execute Vivado.

The current executable action IDs are:

```text
physopt.design
physopt.directive
```

`physopt.design` accepts:

```text
physopt_options: any unique combination of:
  routing_opt
  critical_pin_opt
  hold_fix
  aggressive_hold_fix
  clock_opt
  restruct_opt
  placement_opt
  critical_cell_opt

target:
  global
  most_critical_group
  groups with generated candidate group IDs

temporary_setup_wns_target_ns:
  optional number in [-20.0, -0.01]
```

`physopt.directive` accepts:

```text
directive:
  Default
  Explore
  AggressiveExplore
  ExploreWithHoldFix
  ExploreWithAggressiveHoldFix
  AddRetime
  AlternateFlowWithRetiming
  AlternateReplication
  AggressiveFanoutOpt
  RuntimeOptimized

temporary_setup_wns_target_ns:
  optional number in [-20.0, -0.01]
```

`physopt.directive` must not accept path groups, `physopt_options`, raw Tcl, or
other Vivado args. The Vivado command remains:

```tcl
phys_opt_design -directive <Directive>
```

Both physopt recipes already support `temporary_setup_wns_target_ns`. If the
planner omits it and current contest-clock setup WNS is positive, recipes
automatically use `-0.2` ns as the effective target. Provenance records:

```text
temporary_setup_wns_target_effective_ns
temporary_setup_wns_target_source
```

where source is:

```text
planner_requested
auto_positive_wns_default
none
```

Prompt text must preserve this distinction. Do not imply that AMD/Vivado docs
mandate `-0.2`; phrase it as this project's current default tradeoff.

The benchmark controller already has a planner-boundary path in:

```text
tools/benchmark/boundary_controller.py
```

It can decode boundary request records, dispatch feature requests through
`PlannerBoundaryDispatcher`, prepare physopt actions through `ActionGateway`,
and hand the resulting `PlannedAction` to the normal runtime loop. Completed
runtime scenarios already write:

```text
artifacts/planner_boundary_get_all_features.json
```

This is useful proof material, but the live LLM prompt must be smaller than
that artifact.

## Design Principles

Keep the LLM integration boring and bounded.

The LLM should receive compact JSON payloads and a short list of legal response
objects. It should not receive implementation internals, full path-group dumps,
generated Tcl, checkpoint paths, raw Vivado reports, raw RapidWright payloads,
or large all-feature artifacts.

The planner boundary remains the post-LLM validator/translator. The runtime
loop remains the executor. Recipes remain the only owners of Vivado physopt Tcl.

Every prompt/action iteration starts a new blank LLM agent. No conversational
memory should be reused across optimizer iterations. If the LLM requests extra
features within one iteration, that one short conversation may continue until
it chooses an action or stops. After a recipe is selected and executed, the next
optimizer iteration starts a fresh agent with a fresh prompt and structured
previous-attempt history.

Additional feature requests are allowed but bounded. The model should usually
act from the initial prompt. It should request extra data only when that data is
likely to improve the decision.

## Backend Ownership

Add a new LLM package:

```text
src/fpl26_agent/llm/
  __init__.py
  clients.py
  prompt_builder.py
  schemas.py
```

Add the planner implementation in:

```text
src/fpl26_agent/planning/llm_planner.py
```

Use a backend protocol such as:

```python
class LlmBackend(Protocol):
    def complete(self, request: LlmRequest) -> LlmResponse: ...
```

The request should carry only prompt text plus small execution options:

```text
prompt
timeout_sec
debug
reasoning_effort
```

The response should carry:

```text
raw_text
duration_sec
backend_name
exit_status or failure reason
```

Initial backend implementations:

```text
CodexCliBackend
ManualTerminalBackend
```

Future backend behind the same protocol:

```text
OpenRouterBackend
```

The manual backend prints the prompt to the terminal and reads/pastes a JSON
response. It is for local development, cheap smoke proof, and debugging.

The Codex CLI backend must be isolated defensively:

- run in a newly created empty temp directory,
- do not use the repo as cwd,
- do not mount or copy repo files,
- pass all context as prompt text/stdin or one prompt file only,
- disable file-edit/tool authority if the CLI supports it,
- disable shell/network if configurable,
- request low reasoning effort,
- enforce a hard timeout,
- kill the process tree on timeout,
- parse stdout only,
- treat non-JSON stdout as an invalid LLM response.

Do not make the Codex CLI agent share this repository workspace. The point is
to use it as a restricted text model, not as another coding agent.

## Config Ownership

Add explicit runtime and LLM config sections rather than scattering constants.
The wall-clock and no-promotion limits are general runtime limits, not
LLM-specific limits, and must hold for all planner modes unless a caller
explicitly overrides them.

```yaml
runtime:
  run_wall_time_limit_sec: 5400
  no_promotion_attempt_limit: 5

llm:
  enabled: false
  backend: manual
  debug: false
  prompt_timeout_sec: 120
  codex_cli_executable: codex
  codex_reasoning_effort: low
  max_feature_request_rounds_per_iteration: 1
```

`run_wall_time_limit_sec` default is 90 minutes. The wall-clock timer starts at
the very start of the control loop, before the initial measurement. When it
expires, the optimizer stops cleanly and whatever `official_output.dcp` is
current at that moment is the final output.

`no_promotion_attempt_limit` is not "last 5 recipe executions" in a vague
sense. Define it exactly as:

```text
stop after N executed candidate attempts since the last promoted improvement
```

Rejected candidates count as attempts. No-design-change candidates count as
attempts. Accepted-neutral candidates count as attempts unless they are also a
promoted Fmax improvement. Feature-only requests do not count. LLM invalid JSON
responses do not count unless the runtime converts them into an executed
candidate, which it should not.

A promotion with positive contest-clock Fmax delta resets the counter to zero.

When the next executed candidate would hit the limit, the prompt must include a
short warning that this is the last LLM action call before the no-improvement
stop. The warning should suggest considering broader or polishing actions, but
the LLM's judgment remains leading.

Existing `PolicyThresholds.llm_*` values should not become the primary owner
for backend/runtime controls. Keep policy thresholds for QoR heuristics, put
general loop stopping limits under `runtime`, and put only model/backend
controls under `llm`.

## LLM Response Union

Keep the response schema a tiny union. The LLM must return exactly one JSON
object. Anything else is rejected.

### Choose Scoped Physopt

```json
{
  "kind": "choose_physopt",
  "target": {
    "mode": "groups",
    "group_ids": ["PG_AUTO_0"]
  },
  "options": ["routing_opt", "placement_opt"],
  "temporary_setup_wns_target_ns": -0.5,
  "rationale": "Improve the current worst routed group with routing and placement cleanup."
}
```

Allowed `target.mode` values:

```text
global
most_critical_group
groups
```

For `groups`, `group_ids` must be a non-empty list of candidate group IDs from
the current prompt's available group line. For `global` and
`most_critical_group`, `group_ids` must be omitted or empty.

`options` may be empty. Empty options mean plain:

```tcl
phys_opt_design
```

If target is `global`, the action runs on every current negative-slack path
that Vivado physopt can see. If target is `groups`, the action is scoped to
generated candidate groups. If the selected groups become invalid by the time
the request is decoded, `ActionGateway` rejects the request.

`temporary_setup_wns_target_ns` is optional. When present it must be in:

```text
[-20.0, -0.01]
```

Reject `0.0`. A temporary target of exactly zero gives physopt no useful
negative-slack target to optimize toward, so the least aggressive valid target
should be a small negative value such as `-0.01` ns.

### Choose Directive Physopt

```json
{
  "kind": "choose_physopt_directive",
  "directive": "Explore",
  "temporary_setup_wns_target_ns": -0.5,
  "rationale": "Try a global Explore directive because previous scoped attempts did not improve Fmax."
}
```

Directive requests have no target and no option list. They work globally on
Vivado's current negative-slack paths. Directives are case-sensitive.

### Request More Features

```json
{
  "kind": "request_more_features",
  "group_ids": ["PG_AUTO_1", "PG_AUTO_2"],
  "include_group_features": true,
  "include_route_pressure": true
}
```

This response does not end the planner conversation. The controller validates
the group IDs, calls planner-boundary feature methods, appends the compact
feature responses to the same in-iteration prompt, and asks the same LLM agent
for one final action/stop response.

Allowed fields:

```text
kind
group_ids
include_group_features
include_route_pressure
debug only when debug mode is enabled
```

Route-pressure requests may specify only group IDs. The controller must use the
default route-pressure settings:

```text
expansion_tiles = 3
window_size_tiles = config/default provider value, currently 5x5
max_regions = config/default provider value, currently 25
```

No LLM knobs for route-pressure expansion/window/max-region values.

The controller should allow at most:

```text
llm.max_feature_request_rounds_per_iteration
```

rounds, default `1`. If the limit is reached and the LLM asks for more data
again, return `PlannerDecision.invalid(...)` or a clean stop with a clear
reason, depending on the chosen runtime policy. Prefer invalid during
development so misuse is visible.

### Stop

```json
{
  "kind": "stop",
  "reason": "No promising action remains within the time budget."
}
```

The runtime loop stops cleanly and keeps the current official output checkpoint.

### Debug Field

When `llm.debug` is false, the LLM must not be told about a debug field and
the decoder should reject unknown fields.

When `llm.debug` is true, every response object may include:

```json
{
  "debug": "free-form comments about unclear fields, missing information, or useful future actions"
}
```

When debug mode is active, add explicit prompt text:

```text
Debug mode is active. Use the optional debug field for short thoughts about
unclear field meanings, missing information that would materially help,
suspected bad assumptions in the prompt, rejected alternative actions, or
planner-boundary actions/data that would be useful but are unavailable. If
everything is clear, set debug to an empty string.
```

Do not feed the debug text into action params. It belongs in LLM trace
artifacts only.

## Decoding Into Planner Boundary Requests

Add typed intent objects in `llm/schemas.py`, for example:

```text
ChoosePhysoptIntent
ChoosePhysoptDirectiveIntent
RequestMoreFeaturesIntent
StopIntent
```

The decoder should:

- parse exactly one JSON object,
- reject markdown fences around JSON,
- reject unknown fields unless debug mode allows `debug`,
- enforce simple type/length constraints,
- normalize strings by stripping whitespace,
- reject duplicate group IDs,
- reject unknown `kind`,
- reject extra action authority such as `params`, raw Tcl, checkpoint paths,
  generated Tcl, direct target path group params, or Vivado path-group names.

Then translate:

```text
choose_physopt -> BoundaryPhysoptRequest
choose_physopt_directive -> BoundaryPhysoptDirectiveRequest
request_more_features -> internal FeatureRequestIntent
stop -> PlannerDecision.stop(...)
```

`ActionGateway` remains responsible for validating action IDs, option names,
directives, generated group IDs, and final action params against
`ActionRegistry`.

## Prompt Shape

Prompts should be as short as possible while still carrying all decision
authority and context. Use stable section labels and JSON blocks so the model
can scan and return strict JSON.

Do not paste the full `list_path_groups` payload. It dumps too much context.
Instead, call `get_group_index()` or `ListPathGroups` internally and project a
single prompt line:

```text
Available path groups sorted by criticality: PG_AUTO_0 PG_AUTO_1 PG_AUTO_2
```

These are the only path-group IDs the LLM may name. The order is criticality
order from the current feature/path-group evidence. The exact groups are likely
to change after every promoted candidate and may also change after accepted
remeasurement.

The prompt should contain these sections in this order.

### 1. Goal

Short wording:

```text
Optimize contest-clock Fmax of the current already placed and routed design by
choosing one bounded physopt recipe. If Fmax does not improve, the candidate is
rejected and rolled back. Prefer scopes that include the most critical path
group unless there is a clear reason not to. Hints are suggestions; use your
judgment.
```

Also explain that the goal is to improve contest-clock Fmax as much as possible
over iterative accepted candidates. The goal is not merely to meet timing
constraints, and timing-clean designs may still be worth optimizing with a
temporary negative target. The contest clock, not generic overall WNS, is the
score target.

### 2. Time Budget

Print:

```text
Total time left: <seconds or mm:ss>
```

If this is the last action call before no-promotion stop, add:

```text
No promoted Fmax improvement in the last <N-1> executed attempts. If the next
candidate does not improve Fmax, this run stops. Consider broader or polishing
actions if they fit the evidence.
```

Do not count feature requests as attempts.

### 3. Global Features

Call:

```python
FeatureGateway.get_global_features()
```

Print the `PlannerBoundaryResponse.payload` JSON only, not the whole response
envelope, unless debug mode asks for response metadata.

This payload includes implementation state, clocking, timing setup/hold, and
design-size/utilization features. Fractions are unit fractions, not
percentages.

### 4. Previous Attempts

Print compact structured JSON, not prose. Include zero or more records:

```json
{
  "previous_attempts": [
    {
      "iteration": 1,
      "action_id": "physopt.design",
      "params": {
        "physopt_options": ["routing_opt"],
        "target_path_group_ids": ["PG_AUTO_0"],
        "temporary_setup_wns_target_ns": -0.5
      },
      "temporary_setup_wns_target_effective_ns": -0.5,
      "recipe_runtime_sec": 31.2,
      "controller_loop_runtime_sec": 44.8,
      "global_before": {
        "wns_ns": -1.654,
        "tns_ns": -31.22,
        "fmax_mhz": 310.17
      },
      "global_after": {
        "wns_ns": -0.886,
        "tns_ns": -12.44,
        "fmax_mhz": 407.16
      },
      "local_results": [
        {
          "candidate_group_id": "PG_AUTO_0",
          "worst_slack_before_ns": -1.654,
          "worst_slack_after_ns": -0.981
        }
      ],
      "delta_fmax_mhz": 96.99,
      "rationale": "Improve the current worst routed group."
    }
  ]
}
```

Only include `temporary_setup_wns_target_effective_ns` when a temporary target
was actually applied. Only include `rejection_reason` when the attempt was
rejected or failed. Do not include `candidate_id`, `target_source`,
`temporary_setup_wns_target_source`, `outcome`, or local `path_count` in the
prompt history; those can remain in artifacts and provenance.

This summarizer is a new method/helper. It should use data already recorded in
candidate records, action execution evidence, recipe provenance, promotion
results, and runtime loop timestamps. It must work for:

- promoted candidates,
- rejected candidates,
- no-design-change/action failures,
- rollback cases,
- global actions,
- scoped path-group actions,
- directive actions,
- actions with planner-requested temporary WNS,
- actions where the recipe applied the positive-WNS default.

For rejected candidates, show before/after metrics in the absolute original
constraint sense. If the candidate was rolled back, make the rejection explicit
with `rejection_reason` when available. Do not mutate current feature views
with rejected after-state data.

`controller_loop_runtime_sec` means time from the previous LLM call until the
current LLM call. `recipe_runtime_sec` means time spent executing the selected
recipe/action itself, using existing action/timeline timing where available and
adding small runtime timing if needed.

### 5. Available Path Groups

Print exactly one compact line:

```text
Available path groups sorted by criticality: PG_AUTO_0 PG_AUTO_1 PG_AUTO_2
```

Then briefly explain:

```text
Path groups are generated from the top failing setup paths that share routed
resources. They are current-iteration IDs only and may change after the design
changes.
```

Do not paste the full path-group index in the prompt.

### 6. Most Critical Group Features

Call:

```python
FeatureGateway.get_most_critical_group_features()
```

Print the `payload` JSON. This is the default local evidence for the absolute
worst current group.

### 7. Local Route Pressure Utilization

Use the heading text:

```text
Local route pressure utilization
```

Call for only the most critical group:

```python
FeatureGateway.get_route_pressure_features(
    group_id=<most_critical_group_id>,
    expansion_tiles=3,
    window_size_tiles=None,
    max_regions=None,
)
```

Print the payload JSON. Do not request route pressure for every group by
default.

### 8. Overlap Summary

Short wording:

```text
Overlap below compares the most critical group with other critical groups.
High route overlap suggests groups may benefit from being optimized together.
```

Call:

```python
FeatureGateway.get_overlap_summary_with_group_context()
```

Print the payload JSON. It contains the same overlap fields as today and, for
candidate groups only, also:

```text
candidate_group_wns_ns
candidate_group_path_count
```

These extra fields are not added for the reference group.

### 9. Legal Actions

Describe scoped physopt:

```text
choose_physopt runs phys_opt_design with zero or more option switches.
Target may be global, most_critical_group, or explicit available groups.
If target is global, Vivado operates on current negative-slack paths globally.
If options is empty, this is plain phys_opt_design.
```

Option descriptions should be a few words:

```text
routing_opt: routing-focused physical cleanup
critical_pin_opt: critical pin placement/rewire
hold_fix: setup run with hold repair
aggressive_hold_fix: stronger hold repair
clock_opt: clocking-aware physical cleanup
restruct_opt: physical restructuring
placement_opt: placement-focused physical cleanup
critical_cell_opt: critical cell optimization
```

Describe directive physopt:

```text
choose_physopt_directive runs global phys_opt_design -directive <Directive>.
No path groups or option switches are allowed with directives.
```

Directive descriptions should be a few words:

```text
Default: default directive behavior
Explore: broader optimization exploration
AggressiveExplore: stronger broader exploration
ExploreWithHoldFix: exploration plus hold repair
ExploreWithAggressiveHoldFix: exploration plus stronger hold repair
AddRetime: includes retiming-oriented optimization
AlternateFlowWithRetiming: alternate retiming flow
AlternateReplication: alternate replication strategy
AggressiveFanoutOpt: stronger fanout optimization
RuntimeOptimized: faster lower-effort directive
```

### 10. Temporary WNS Target

Explain:

```text
temporary_setup_wns_target_ns is optional and per-action only. It temporarily
changes the contest-clock setup target around phys_opt_design, then restores
the original clock constraint before after-timing is recorded. Global and local
before/after metrics remain in the original absolute WNS/Fmax sense.
```

Also explain:

```text
Physopt usually works on negative-slack paths. If all current setup WNS is
positive and you omit temporary_setup_wns_target_ns, this project currently
defaults the effective temporary target to -0.2 ns. Provenance records whether
the target was planner_requested, auto_positive_wns_default, or none.
```

Strategy guidance:

```text
Good temporary target values are design-state dependent. Wide/global actions
often use looser targets to limit runtime. Small scoped groups may afford a
tighter target. Global or aggressive actions can be cheap and high-QoR on small
designs, but expensive on large designs. Use previous runtime and QoR results.
```

Do not say Vivado docs state `-0.2` is best.

### 11. Extra Data Requests

Explain:

```text
You may request extra group features and/or route pressure for one or more
available groups before choosing an action. Only request extra data if it will
likely improve the decision. Prefer no extra request.
```

Show the `request_more_features` schema and mention that route pressure uses
defaults only.

### 12. Response Schema

End with the exact allowed JSON response union. Tell the LLM:

```text
Return exactly one JSON object matching one schema. No markdown. No prose.
Anything else is rejected.
```

When debug mode is on, add the debug-field instruction. When debug mode is off,
do not mention debug.

## Prompt Builder Inputs

`llm/prompt_builder.py` should accept a structured object such as:

```text
LlmPromptContext
  iteration_index
  remaining_seconds
  is_last_no_promotion_attempt
  global_features
  available_group_ids
  most_critical_group_features
  most_critical_route_pressure
  overlap_summary_with_group_context
  previous_attempts
  action_options
  directive_options
  debug
  feature_request_round_index
  extra_feature_responses
```

The prompt builder should not call Vivado, RapidWright, or `FeatureProvider`
itself. The LLM planner/controller gathers feature payloads first, then passes
plain data into the builder. This keeps prompt rendering deterministic and easy
to inspect.

## LLM Planner Flow

Add `LlmPlanner` implementing `ActionPlanner`.

High-level flow for `choose(request)`:

1. Require `request.feature_provider`; otherwise return
   `PlannerDecision.invalid("llm planner requires FeatureProvider")`.
2. Build `PlannerBoundaryDispatcher(FeatureGateway(provider),
   ActionGateway(provider, registry))`.
3. Dispatch `GetGlobalFeatures`.
4. Dispatch `ListPathGroups` or call `provider.get_group_index()` internally,
   then project only sorted candidate group IDs for the prompt.
5. Dispatch `GetMostCriticalGroupFeatures`.
6. If a most-critical group exists, dispatch `GetRoutePressureFeatures` for
   that group using defaults.
7. Dispatch `GetOverlapSummaryWithGroupContext`.
8. Build compact previous-attempt summary from `request.previous_attempts` plus
   any runtime/candidate/provenance data made available to the planner.
9. Render prompt.
10. Call backend.
11. Decode strict JSON into an intent.
12. If `request_more_features`, validate group IDs and dispatch
    `GetPathGroupFeatures` and/or `GetRoutePressureFeatures` for those groups
    using defaults. Append responses and call the same backend conversation
    again, but only up to
    `llm.max_feature_request_rounds_per_iteration`.
13. If `choose_physopt`, translate to `BoundaryPhysoptRequest`, dispatch
    through `ActionGateway`, and return `PlannerDecision.choose_action(...)`.
14. If `choose_physopt_directive`, translate to
    `BoundaryPhysoptDirectiveRequest`, dispatch through `ActionGateway`, and
    return `PlannerDecision.choose_action(...)`.
15. If `stop`, return `PlannerDecision.stop(...)`.
16. On decode/validation failure, return `PlannerDecision.invalid(...)` with
    compact raw response metadata.

The LLM planner should record a trace object in `PlannerDecision.raw_response`
with:

```text
backend
prompt_schema_version
prompt_text_path or prompt hash
raw_response_text_path or response hash
decoded_intent
feature_request_rounds
boundary_request_trace
duration_sec
debug text when enabled
validation_error when present
```

Production diagnostics can keep hashes/compact records; benchmark/debug
diagnostics can write full prompt/response text artifacts.

## Previous Attempt Summary

Add a dedicated helper, for example:

```text
src/fpl26_agent/planning/attempt_summary.py
```

or keep it under `llm/prompt_builder.py` if it stays prompt-specific.

The helper should produce compact JSON records for the prompt and should not
alter feature extraction output schemas.

Inputs can include:

```text
PlanningRequest.previous_attempts
RuntimeRunResult.candidate_records
planner/action trace records
recipe provenance records
current_metrics / baseline metrics
runtime timeline timestamps
```

For first implementation, use the records already passed in
`PlanningRequest.previous_attempts` and extend the runtime's previous-attempt
record creation if needed. Do not rerun Vivado or feature extraction just to
fill history fields.

Required prompt-level fields:

```text
iteration
action_id
params
recipe_runtime_sec
controller_loop_runtime_sec
global_before: wns_ns, tns_ns, fmax_mhz
global_after: wns_ns, tns_ns, fmax_mhz
local_results when applicable
delta_fmax_mhz
rationale
temporary_setup_wns_target_effective_ns only when applied
rejection_reason only when rejected or failed
```

If some field is not available without extra tool calls, include `null` or omit
that specific optional field, but keep the rest of the record structured. Do
not add Vivado queries for history.

## Runtime Stop Policies

Add two generic runtime stop checks to `run_optimizer_loop(...)` without
action-specific branches.

### Wall-Clock Budget

Before asking the planner and after each action attempt, check:

```python
context.budget.remaining_seconds() <= 0
```

If expired, stop with a clear reason such as:

```text
wall_time_budget_exhausted
```

Do not start a new LLM call when no time remains. Do not start a new candidate
action if time has expired after planning but before execution.

The evaluator uses the latest official output checkpoint. Since every promoted
improvement is already mirrored to `official_output.dcp`, no extra promotion
path is needed at timeout.

### No-Promotion Attempt Limit

Track executed candidate attempts since the last promoted Fmax improvement.
Rejected and no-design-change attempts increment the counter. Promoted Fmax
improvements reset it. Feature requests do not count.

If the counter reaches `runtime.no_promotion_attempt_limit`, stop with:

```text
no_promotion_attempt_limit
```

The prompt needs an `is_last_no_promotion_attempt` boolean so the model sees
the warning before the final allowed attempt.

Keep this as a generic runtime/planner policy. Do not hard-code it only inside
`LlmPlanner`, because the stop condition is about executed candidates and
promotion outcomes, which the runtime loop owns.

## Chunk 1: Add LLM Config And Backend Protocol

Goal: create the LLM plumbing without changing runtime behavior.

Implement:

- Add `RuntimeConfig` and `LlmConfig` to `src/fpl26_agent/config.py`.
- Add `runtime:` and `llm:` defaults to `configs/default.yaml`.
- Add config parsing/validation for backend, debug, prompt timeout, Codex CLI
  executable, reasoning effort, and feature request round limit.
- Add config parsing/validation for general runtime wall-clock seconds and
  no-promotion attempt limit.
- Add `src/fpl26_agent/llm/clients.py`.
- Define `LlmBackend`, `LlmRequest`, `LlmResponse`.
- Implement `ManualTerminalBackend`.
- Implement `CodexCliBackend` with empty temp cwd, hard timeout, stdout-only
  parsing, and process-tree cleanup.
- Keep OpenRouter as a future class stub only if useful; do not wire remote
  network access in this chunk.

Exit criteria:

- `python -m compileall -q src\fpl26_agent tools\benchmark` passes.
- Loading `configs/default.yaml` returns the new `AgentConfig.llm`.
- Manual backend can return a pasted JSON object in a tiny local smoke.
- Codex backend either returns JSON from a trivial prompt or fails with a clear
  environment error if Codex CLI is unavailable.
- No runtime loop behavior changes yet.

Reason:

The backend seam must be independent from planning so Codex CLI, manual, and
future OpenRouter can be swapped without changing planner-boundary logic.

## Chunk 2: Add Strict LLM Intent Schemas

Goal: decode model output into typed intents before any planner-boundary call.

Implement:

- Add `src/fpl26_agent/llm/schemas.py`.
- Add typed intent dataclasses for:
  - `choose_physopt`,
  - `choose_physopt_directive`,
  - `request_more_features`,
  - `stop`.
- Add strict JSON decoder.
- Reject markdown/prose/non-object output.
- Reject unknown fields unless debug mode allows `debug`.
- Enforce allowed physopt option names and directive names by reusing existing
  constants from the physopt recipes/actions.
- Validate `temporary_setup_wns_target_ns` with the existing timing-constraint
  normalizer.
- Validate `request_more_features` shape but leave group existence validation
  to planner-boundary dispatch.

Exit criteria:

- Compile passes.
- Local decoder smoke examples for all four response kinds pass.
- Invalid examples fail clearly:
  - raw Tcl,
  - unknown group/action fields,
  - duplicate group IDs,
  - invalid directive case,
  - route-pressure knobs,
  - markdown-wrapped JSON.
- No files under `tests/` are added or edited.

Reason:

The model should have a small language for intent, and Python should own all
normalization before planner-boundary validation.

## Chunk 3: Add Prompt Builder

Goal: produce the exact compact prompt shape from structured data.

Implement:

- Add `src/fpl26_agent/llm/prompt_builder.py`.
- Define `LlmPromptContext`.
- Render the prompt sections listed in this document.
- Print `get_global_features` payload.
- Print compact previous attempts as JSON.
- Print only:

```text
Available path groups sorted by criticality: ...
```

- Print most-critical group features.
- Print route pressure only for the most-critical group by default.
- Print overlap summary with group context.
- Print legal action schemas and option/directive descriptions.
- Add debug-field instructions only when debug mode is enabled.
- Include feature-request follow-up responses when present.

Exit criteria:

- Compile passes.
- A local prompt-render smoke produces the expected section order.
- The prompt does not contain raw Tcl, generated Tcl, checkpoint paths, full
  `list_path_groups` payloads, all-group route pressure, or full all-feature
  artifacts.
- The prompt includes the temporary-WNS source explanation exactly: planner
  requested, auto positive-WNS default, or none.

Reason:

Prompt text is part of the control contract. Keeping it deterministic and
separate from provider calls makes it inspectable and cheaper to iterate.

## Chunk 4: Add Previous-Attempt Summary Support

Goal: give the model compact history without invalidating current feature
views or rerunning tools.

Implement:

- Add a prompt-history helper.
- Reuse `PlanningRequest.previous_attempts` as the primary source.
- Extend runtime previous-attempt records only if needed to include:
  - action params,
  - rationale,
  - rejection reason,
  - delta Fmax,
  - global before/after WNS/TNS/Fmax,
  - local before/after group WNS/path count when recipe provenance has it,
  - temporary target effective value when applied,
  - recipe runtime,
  - controller-loop runtime.
- Do not add Vivado queries for missing history fields.
- Keep rejected/rolled-back attempts as history overlay only.

Exit criteria:

- Compile passes.
- A runtime smoke with an existing scripted physopt scenario records a compact
  previous-attempt object after the first candidate.
- Rejected candidates appear as rejected and do not replace current-design
  feature payloads.
- Promoted candidates reset the design-state feature provider as they do today.

Reason:

The LLM needs to know what has already failed or worked. That information is
planner history, not new design evidence.

## Chunk 5: Implement LlmPlanner

Goal: make a planner that gathers boundary features, calls the backend, handles
one bounded feature-request loop, and returns a normal `PlannerDecision`.

Implement:

- Add `src/fpl26_agent/planning/llm_planner.py`.
- Constructor takes:
  - backend,
  - action registry,
  - LLM config,
  - optional artifact writer/trace sink.
- In `choose(request)`, require `request.feature_provider`.
- Build `PlannerBoundaryDispatcher`.
- Dispatch global, group-index/list, most-critical group, most-critical route
  pressure, and overlap summary.
- Project available group IDs into the compact line.
- Render prompt.
- Call backend.
- Decode response.
- Handle `request_more_features` up to configured limit.
- Translate action intents to existing boundary action requests.
- Dispatch action requests through `ActionGateway`.
- Return the planned action from the boundary response.
- Return stop/invalid decisions for stop/decode errors/validation errors.
- Record compact trace in `PlannerDecision.raw_response`.

Exit criteria:

- Compile passes.
- Manual backend can choose `physopt.design` scoped to `most_critical_group`
  and produce a `PlannedAction`.
- Manual backend can request extra features for `PG_AUTO_1`, receive appended
  data, then choose an action in the same planner iteration.
- Unknown group ID is rejected by planner-boundary validation.
- `choose_physopt_directive` returns a `physopt.directive` planned action with
  no target field.
- Feature request loops stop at the configured maximum.

Reason:

This is the core controller logic. It proves the LLM only speaks JSON and the
planner boundary remains the action validator.

## Chunk 6: Wire Runtime Budget And No-Promotion Stop Policy

Goal: make the runtime enforce total time and no-improvement limits.

Implement:

- Pass `config.runtime.run_wall_time_limit_sec` into `RunBudget.start(...)`
  for all planner modes unless the CLI/benchmark explicitly overrides the run
  time budget.
- Add CLI/manifest override if the benchmark runner needs to set wall-clock
  budget independently.
- Check budget before planner calls and after candidate attempts.
- Track executed candidate attempts since last promoted Fmax improvement.
- Stop with `no_promotion_attempt_limit` when the configured limit is reached.
- Expose `is_last_no_promotion_attempt` to `LlmPlanner` through
  `PlanningRequest.planning_context`, a small request metadata field, or a
  planner-specific wrapper input. Prefer a generic field if useful to future
  planners.
- Keep feature requests out of the attempt count.

Exit criteria:

- Compile passes.
- A dry/fake runtime smoke with a tiny wall-clock limit stops cleanly with
  `wall_time_budget_exhausted`.
- A fake/scripted runtime smoke with repeated rejected candidates stops with
  `no_promotion_attempt_limit`.
- A promoted improvement resets the no-promotion counter.
- The prompt warning appears only for the last allowed action attempt.

Reason:

Runtime owns elapsed time and candidate outcomes. The planner can be informed,
but it should not be the authority for these stop conditions.

## Chunk 7: Add Benchmark And CLI Wiring

Goal: make LLM planner usable from the existing benchmark harness without
turning benchmark code into production control flow.

Implement:

- Add a planner mode such as:

```text
llm
```

or explicit backend modes:

```text
llm-manual
llm-codex
```

in `tools/benchmark/manifest.py` / runner ownership.
- Wire benchmark runtime context construction to instantiate `LlmPlanner` with
  the chosen backend.
- Add manifest fields for backend/debug/prompt timeout/max feature request
  rounds/time budget/no-promotion limit if needed.
- Keep `tools/benchmark/boundary_controller.py` as the deterministic
  planner-boundary scenario controller; do not merge live LLM logic into it.
- Write prompt/response traces under scenario artifacts in debug/benchmark
  profile.
- Update `docs/benchmarking.md`, `docs/planning.md`, and
  `docs/runtime_loop.md` after implementation.

Exit criteria:

- Compile passes.
- Dry benchmark recognizes the new planner/backend mode.
- Manual backend can run one benchmark iteration on a small scenario and return
  a valid physopt action.
- Codex backend can run a trivial dry prompt smoke when the CLI is available,
  or emits a clear unavailable-backend error.
- Planner trace artifacts identify backend, prompt hash/path, decoded intent,
  boundary validation trace, and final planner decision.

Reason:

Benchmark integration is the proof path, but production planning code should
live under `src/fpl26_agent`, not inside benchmark-only modules.

## Chunk 8: Live Smoke Proof

Goal: prove the end-to-end path on a real small DCP without adding test-suite
files.

Run outside restrictive sandboxes so Vivado and Java/RapidWright can start.

Suggested manual backend smoke:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py `
  --manifest tools\benchmark\benchmark_manifest.example.yaml `
  --runtime loop `
  --planner llm-manual `
  --filter vexriscv_re-place_2025.1 `
  --max-dcps 1 `
  --max-iterations 1 `
  --compile-worker always
```

When prompted, return a scoped action such as:

```json
{
  "kind": "choose_physopt",
  "target": {
    "mode": "most_critical_group",
    "group_ids": []
  },
  "options": ["routing_opt"],
  "temporary_setup_wns_target_ns": -0.5,
  "rationale": "Start with routed cleanup on the current worst group."
}
```

Suggested directive smoke:

```json
{
  "kind": "choose_physopt_directive",
  "directive": "Explore",
  "temporary_setup_wns_target_ns": -0.5,
  "rationale": "Try a broad Explore pass on the small design."
}
```

Exit criteria:

- Real VexRiscv run starts Vivado and RapidWright.
- Prompt includes global features, compact group ID line, most-critical group,
  most-critical route pressure, overlap summary, previous attempts, legal
  schemas, and time budget.
- Manual or Codex backend response decodes.
- Planner boundary validates the selected action.
- Runtime executes the registered physopt action.
- Candidate is promoted or rejected through the normal promotion gate.
- Summary/candidate/planner trace/provenance artifacts are written.
- Temporary WNS provenance records effective value/source when used.
- Global and local after-timing remain in original absolute constraint sense.

Reason:

Dry runs prove shape; real VexRiscv proves the planner can drive the actual
control loop and registered Vivado recipes.

## Acceptance Criteria

This implementation is complete when:

- `LlmPlanner` implements `ActionPlanner` and can be selected by config or
  benchmark planner mode.
- The LLM prompt is built only from compact planner-boundary feature payloads
  and compact previous-attempt history.
- The prompt uses a compact path-group ID line, not the full `list_path_groups`
  payload.
- The LLM can choose `physopt.design`.
- The LLM can choose `physopt.directive`.
- The LLM can request extra group features and/or route pressure for selected
  groups, bounded by config.
- Route pressure extra requests accept only group IDs and use provider defaults.
- LLM responses are strict JSON objects from the tiny union.
- Unknown fields, raw Tcl, checkpoint paths, generated Tcl, arbitrary Vivado
  path groups, route-pressure knobs, and direct action params are rejected.
- `ActionGateway` and `ActionRegistry` remain the authority for action
  validation.
- Runtime loop remains the executor and promotion authority remains the
  promotion gate.
- The global wall-clock budget starts at the beginning of the control loop.
- Timeout keeps the current official output checkpoint as final.
- No-promotion stopping is based on executed candidate attempts since last
  promoted Fmax improvement.
- Rejected/no-design-change candidates count toward no-promotion stopping.
- Feature-only requests do not count toward no-promotion stopping.
- Promotions reset the no-promotion counter.
- Previous attempts are shown as compact structured JSON with global/local
  before/after, effective temporary target when applied, runtime, rejection
  reason when applicable, delta Fmax, and LLM rationale.
- Debug field is only available and documented when debug mode is on, and the
  prompt tells the model what useful debug notes to include or to leave it
  empty when everything is clear.
- Codex CLI backend runs in an empty restricted temp directory and cannot read
  or edit the repo.
- Manual backend works for local development.
- No files under `tests/` are added or edited for this implementation pass.
- Compile checks and benchmark smokes provide the validation evidence.

## Caveats

- The LLM does not communicate with the planner boundary directly. Python does.
- The LLM receives no method authority, only text and response schemas.
- Prompt payloads should stay compact. Do not paste
  `planner_boundary_get_all_features.json` into the model.
- Path group IDs are current-iteration generated IDs. Do not assume they remain
  valid after a promoted candidate and remeasurement.
- `physopt.directive` and `physopt.design` are intentionally separate because
  directive mode does not mix with option/path-group args.
- Temporary WNS targets are optimizer-aggressiveness hints, not final timing
  truth. Metrics shown to the LLM after a run must remain absolute to the
  restored original constraints.
- Do not add Vivado/RapidWright calls solely for prompt history. Use already
  collected measurement, candidate, provenance, and planner trace data.
- Real benchmark proof must be run outside restrictive sandboxes. Dry runs do
  not prove Vivado/RapidWright behavior.
