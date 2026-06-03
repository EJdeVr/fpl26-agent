Prompt 3

First, read agents.md. Then rebuild the project context needed for this prompt,
assuming prior conversation context has been compacted or lost. Benchmarks
involving Vivado must be requested to run outside of the sandbox, otherwise
Vivado and Java/RapidWright will not start.

## Objective

Implement chunk 3 from `docs/LLM_implementation/implementation_plan.md`:

```text
Add Prompt Builder
```

This prompt adds the deterministic prompt renderer for the future LLM planner.
It should take structured planner-boundary payloads and compact history data
that the controller already gathered, then render one inspectable prompt string.

The prompt builder must not call Vivado, RapidWright, `FeatureProvider`,
`FeatureGateway`, `ActionGateway`, `PlannerBoundaryDispatcher`, or any LLM
backend. It is a pure formatting boundary.

## Scope

This prompt is responsible for:

- adding `src/fpl26_agent/llm/prompt_builder.py`,
- defining a structured input object such as `LlmPromptContext`,
- rendering the required prompt sections in the exact order described below,
- rendering compact JSON blocks deterministically,
- rendering the compact path-group line only:

```text
Available path groups sorted by criticality: PG_AUTO_0 PG_AUTO_1 PG_AUTO_2
```

- rendering the global feature payload, most-critical group payload,
  most-critical route-pressure payload, overlap-summary payload, compact
  previous attempts, legal action descriptions, temporary-WNS explanation,
  extra-data request schema, and final response union,
- adding debug-field instructions only when debug mode is enabled,
- including feature-request follow-up responses when present,
- exporting the prompt-builder API from `src/fpl26_agent/llm/__init__.py` if
  that package exists or is created by this prompt.

This prompt is intentionally out of scope for:

- implementing LLM backend clients,
- decoding LLM responses,
- implementing `LlmPlanner`,
- planner-boundary dispatch,
- group existence validation,
- runtime previous-attempt enrichment,
- runtime wall-clock/no-promotion stop enforcement,
- benchmark planner modes,
- OpenRouter/Codex/manual backend calls,
- DCP loading,
- Vivado/RapidWright feature extraction,
- path-group creation,
- physopt action execution.

Do not touch DCP loading, checkpoint ownership, path-group creation, Vivado
sessions, RapidWright sessions, runtime execution, promotion, or physopt
recipes. Do not bypass established repo contracts. Keep changes limited to the
files required for this prompt and justify any extra file changes in the final
response.

## Required Context To Read

Read these files before editing:

- `AGENTS.md`: current architecture, contest-clock objective, planner-boundary
  invariant, and testing expectations.
- `docs/LLM_implementation/implementation_plan.md`: use only chunk 3 as the
  implementation boundary.
- `docs/LLM_implementation/context.md`: read the prompt shape, LLM response
  union, debug-field behavior, temporary-WNS explanation, previous-attempt
  prompt shape, and prompt-builder input contract.
- `docs/LLM_implementation/prompts/prompt_1_add_llm_config_and_backend_protocol.md`:
  understand the expected `src/fpl26_agent/llm/` package shape from prompt 1.
- `docs/LLM_implementation/prompts/prompt_2_add_strict_llm_intent_schemas.md`:
  understand the response union and decoder contract the prompt must describe.
- `src/fpl26_agent/planner_boundary/responses.py`: `PlannerBoundaryResponse`
  payload/envelope shape. The prompt should usually print response `payload`
  only.
- `src/fpl26_agent/planner_boundary/feature_gateway.py`: available feature
  methods and the fact that TCL-like fields are stripped from feature payloads.
- `src/fpl26_agent/planner_boundary/requests.py`: feature request names,
  physopt target/action request shape, and forbidden action-authority fields.
- `src/fpl26_agent/recipes/physopt_portfolio.py`: source of allowed
  `physopt.design` option names.
- `src/fpl26_agent/recipes/physopt_directive.py`: source of allowed
  `physopt.directive` directive names.
- `src/fpl26_agent/planning/base.py`: `PlanningRequest.previous_attempts` and
  `remaining_seconds` fields that later planner code will pass into this
  builder.
- `tools/benchmark/outputs/.../artifacts/planner_boundary_get_all_features.json`
  if a recent local artifact exists: use it only as an example of payload
  shape, especially `list_path_groups.response.payload.candidate_path_groups`.

Use `rg` for targeted searches if needed. Do not inspect broad historical
directories or unrelated prompt files.

Internet usage is allowed if useful, but this prompt should not need external
documentation. If you use any external API or library behavior, verify it with
authoritative docs or source rather than memory.

## Current Behavior

There is currently no production prompt-builder module.

The runtime already builds `PlanningRequest` with:

```text
iteration_index
planning_context
current_metrics
action_specs
previous_attempts
remaining_seconds
feature_provider
```

The future `LlmPlanner` will gather planner-boundary payloads first, then pass
plain data into this builder. This builder must therefore accept already
projected payloads, not providers or gateways.

The planner boundary exposes feature responses as `PlannerBoundaryResponse`.
For prompt text, print the `payload` JSON only, not the full response envelope,
except for optional debug/trace artifacts handled outside this builder.

The path-group index payload contains `candidate_path_groups` entries with
`candidate_group_id` and `criticality_rank`. The live prompt must not paste the
full `list_path_groups` payload because it dumps too much context. It should
receive or derive a compact ordered group-ID list and render one line.

The current executable LLM-relevant actions are:

```text
physopt.design
physopt.directive
```

`physopt.design` supports any unique combination of:

```text
routing_opt
critical_pin_opt
hold_fix
aggressive_hold_fix
clock_opt
restruct_opt
placement_opt
critical_cell_opt
```

The option list may be empty. Empty options mean plain:

```tcl
phys_opt_design
```

`physopt.design` target modes are:

```text
global
most_critical_group
groups
```

`physopt.directive` supports exactly these case-sensitive directives:

```text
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
```

Directive mode is global and must not mention path groups or option switches.
The Vivado command shape is:

```tcl
phys_opt_design -directive <Directive>
```

Both physopt actions support optional `temporary_setup_wns_target_ns` in:

```text
[-20.0, -0.01]
```

Rejecting and enforcing that range belongs to the decoder/planner boundary, not
this builder, but the prompt text must describe it accurately. Do not suggest
`0.0`; a zero target is not useful for physopt because it gives no negative
slack target to optimize toward.

If the planner omits the temporary target and current contest-clock setup WNS
is positive, the recipes currently default the effective temporary target to
`-0.2` ns. Provenance records the source as one of:

```text
planner_requested
auto_positive_wns_default
none
```

Prompt text must preserve this distinction. Do not imply AMD/Vivado docs say
`-0.2` is best; phrase it as this project's current default tradeoff.

## Desired API

Create a small pure API in `src/fpl26_agent/llm/prompt_builder.py`, for example:

```python
LLM_PROMPT_SCHEMA_VERSION = "llm_physopt_prompt_v1"

@dataclass(frozen=True)
class LlmPromptContext:
    iteration_index: int
    remaining_seconds: float | None
    is_last_no_promotion_attempt: bool = False
    no_promotion_attempt_limit: int | None = None
    attempts_since_last_promotion: int | None = None
    global_features: Mapping[str, Any] | None = None
    available_group_ids: tuple[str, ...] = ()
    most_critical_group_features: Mapping[str, Any] | None = None
    most_critical_route_pressure: Mapping[str, Any] | None = None
    overlap_summary_with_group_context: Mapping[str, Any] | None = None
    previous_attempts: tuple[Mapping[str, Any], ...] = ()
    extra_feature_responses: tuple[Mapping[str, Any], ...] = ()
    feature_request_round_index: int = 0
    debug: bool = False

def render_llm_prompt(context: LlmPromptContext) -> str: ...
```

You may adjust exact field names if the existing code from prompts 1 and 2
settled on a compatible naming style. Keep the interface narrow and pure.

Useful helper functions are acceptable when they stay pure, for example:

```python
available_group_ids_from_group_index(payload: Mapping[str, Any]) -> tuple[str, ...]
format_json_block(payload: Mapping[str, Any] | Sequence[Any]) -> str
```

`available_group_ids_from_group_index` should sort by numeric
`criticality_rank` when present and otherwise preserve payload order. It should
extract only non-empty string IDs from `candidate_group_id`, with `group_id` or
`id` as defensive read aliases if useful. It must not render the rest of the
path-group index in the prompt.

The prompt builder should not depend on a live `FeatureProvider`. It can accept
payload dictionaries from:

```text
FeatureGateway.get_global_features().payload
FeatureGateway.list_path_groups().payload projected to IDs
FeatureGateway.get_most_critical_group_features().payload
FeatureGateway.get_route_pressure_features(...).payload
FeatureGateway.get_overlap_summary_with_group_context().payload
PlanningRequest.previous_attempts
```

## Prompt Sections

Render sections in this order. Use stable section labels. JSON blocks should be
pretty-printed with sorted keys where that improves determinism; preserve list
order where list order is meaningful, especially path-group criticality order
and previous-attempt order.

### 1. Goal

Include this wording, or a very close equivalent:

```text
Optimize contest-clock Fmax of the current already placed and routed design by
choosing one bounded physopt recipe. If Fmax does not improve, the candidate is
rejected and rolled back. Prefer scopes that include the most critical path
group unless there is a clear reason not to. Hints are suggestions; use your
judgment.
```

Also state that the goal is to improve contest-clock Fmax as much as possible
over iterative accepted candidates. The goal is not merely to meet timing
constraints, and timing-clean designs may still be worth optimizing with a
temporary negative target. The contest clock, not generic overall WNS, is the
score target.

Do not include the Fmax formula in this prompt. It is not needed for the
model's first-order action choice.

### 2. Time Budget

Print:

```text
Total time left: <seconds or mm:ss>
```

If `remaining_seconds` is missing, print a clear `unknown` value rather than
failing.

If `is_last_no_promotion_attempt` is true, add:

```text
No promoted Fmax improvement in the last <N-1> executed attempts. If the next
candidate does not improve Fmax, this run stops. Consider broader or polishing
actions if they fit the evidence.
```

Use `attempts_since_last_promotion` when available; otherwise derive `<N-1>`
from `no_promotion_attempt_limit - 1` if possible. Do not count feature
requests as attempts in the wording.

### 3. Global Features

Print the global feature `payload` JSON only. It includes implementation state,
clocking, setup/hold timing, design size, and utilization. Fractions are unit
fractions, not percentages.

If no payload is available, print JSON `null` or a compact object explaining
that global features are unavailable; do not crash in the renderer.

### 4. Previous Attempts

Print compact structured JSON, not prose:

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
rejected or failed. Do not include these fields in prompt history:

```text
candidate_id
target_source
temporary_setup_wns_target_source
outcome
path_count
```

They can remain in artifacts and provenance.

For this chunk, do not modify runtime code to create richer history. The
builder should accept already compact previous-attempt dictionaries and may
sanitize/drop the forbidden history fields before rendering. Runtime enrichment
belongs to chunk 4.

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

Do not paste the full path-group index or full `list_path_groups` payload.
These IDs are the only path groups the LLM may name.

If no candidate groups exist, render:

```text
Available path groups sorted by criticality: none
```

### 6. Most Critical Group Features

Print the most-critical group `payload` JSON. This is the default local
evidence for the absolute worst current group.

If the payload is unavailable, print JSON `null` or a compact unavailable
object.

### 7. Local Route Pressure Utilization

Use the heading text:

```text
Local route pressure utilization
```

Print route pressure only for the most-critical group by default. The
controller supplies an already-computed route-pressure payload; the prompt
builder should only render that payload and should not describe tuning
arguments for collecting it.

Do not request or render route pressure for every group by default. If no route
pressure payload is available, render JSON `null` or a compact unavailable
object.

### 8. Overlap Summary

Include this wording:

```text
Overlap below compares the most critical group with other critical groups.
High route overlap suggests groups may benefit from being optimized together.
```

Print the overlap-summary-with-group-context payload JSON. It contains the same
overlap fields as today and, for candidate groups only, also:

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

Include option descriptions:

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

Include directive descriptions:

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

Include strategy guidance:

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

Show the `request_more_features` schema. Do not explain route-pressure tuning
values. The controller/provider owns route-pressure defaults, and the prompt
schema should expose only group IDs plus include flags.

### 12. Feature-Request Follow-Up Responses

If `extra_feature_responses` is non-empty, render them after the extra-data
request instructions and before the final response schema. This should be a
compact JSON block preserving the requested group IDs and payloads supplied by
the controller.

Do not include full planner-boundary response envelopes unless the caller
explicitly passed compact response metadata for debug. The normal payload shape
should be enough, for example:

```json
{
  "extra_feature_responses": [
    {
      "group_id": "PG_AUTO_1",
      "group_features": { "...": "..." },
      "route_pressure": { "...": "..." }
    }
  ]
}
```

### 13. Response Schema

End with the exact allowed JSON response union. Tell the LLM:

```text
Return exactly one JSON object matching one schema. No markdown. No prose.
Anything else is rejected.
```

Render these schemas.

Scoped physopt:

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

Rules:

```text
target.mode is one of global, most_critical_group, groups.
For groups, group_ids must be a non-empty list from the available group line.
For global and most_critical_group, group_ids must be omitted or empty.
options may be empty.
temporary_setup_wns_target_ns is optional and must be in [-20.0, -0.01].
```

Directive physopt:

```json
{
  "kind": "choose_physopt_directive",
  "directive": "Explore",
  "temporary_setup_wns_target_ns": -0.5,
  "rationale": "Try a global Explore directive because previous scoped attempts did not improve Fmax."
}
```

Rules:

```text
Directives are case-sensitive.
Directive requests have no target, no group_ids, and no options.
```

Extra features:

```json
{
  "kind": "request_more_features",
  "group_ids": ["PG_AUTO_1", "PG_AUTO_2"],
  "include_group_features": true,
  "include_route_pressure": true
}
```

Rules:

```text
Only available group IDs may be requested.
At least one include flag should be true.
```

Stop:

```json
{
  "kind": "stop",
  "reason": "No promising action remains within the time budget."
}
```

When `debug` is false, do not mention a debug field anywhere in the prompt.

When `debug` is true, add exactly this guidance near the response schema:

```text
Debug mode is active. Use the optional debug field for short thoughts about
unclear field meanings, missing information that would materially help,
suspected bad assumptions in the prompt, rejected alternative actions, or
planner-boundary actions/data that would be useful but are unavailable. If
everything is clear, set debug to an empty string.
```

Then explain that every response object may include:

```json
{
  "debug": "free-form comments about unclear fields, missing information, or useful future actions"
}
```

The debug field belongs in LLM trace artifacts only and must not become action
params.

## Determinism And Safety Requirements

- Rendering must be deterministic for the same `LlmPromptContext`.
- Do not include raw Tcl, generated Tcl, Vivado Tcl, checkpoint paths, full
  `list_path_groups` payloads, all-group route pressure, or full
  `planner_boundary_get_all_features.json`.
- Do not include response-envelope fields such as `schema_version`, `ok`,
  `evidence_refs`, `cache_status`, or `errors` unless the caller explicitly
  passed them in compact extra debug data. Normal feature sections should print
  payloads only.
- JSON rendering must handle ordinary JSON-like mappings/sequences and fail
  clearly for unsupported objects rather than producing Python repr blobs.
- Use ASCII text.
- Keep comments sparse.
- Do not add stale fallbacks, legacy aliases, or unused schema clutter.

## Implementation Guidance

1. Create `src/fpl26_agent/llm/prompt_builder.py`.
2. Define `LLM_PROMPT_SCHEMA_VERSION`.
3. Define `LlmPromptContext` with narrow fields for prompt rendering only.
4. Add `render_llm_prompt(context) -> str`.
5. Add small pure helpers for:
   - JSON block rendering,
   - available group ID projection from path-group index payload,
   - previous-attempt prompt sanitization,
   - optional time-left formatting.
6. Import allowed option/directive constants from the existing recipe modules
   instead of duplicating authoritative lists. The human descriptions can live
   in prompt-builder constants.
7. Export the prompt-builder API from `src/fpl26_agent/llm/__init__.py` if
   appropriate.

If prompts 1 and 2 have not yet created `src/fpl26_agent/llm/`, create the
package with only the files needed for this prompt. Do not implement chunks 1,
2, 4, 5, 6, 7, or 8 in this prompt.

## Verification

Do not add or edit files under `tests/`.

Run:

```powershell
python -m compileall -q src\fpl26_agent tools\benchmark
```

Add narrow local smoke checks with `python -c` or a temporary script outside
the repo if that is more readable. The smoke should build synthetic
`LlmPromptContext` objects and prove:

- section order is exactly:
  1. Goal
  2. Time Budget
  3. Global Features
  4. Previous Attempts
  5. Available Path Groups
  6. Most Critical Group Features
  7. Local route pressure utilization
  8. Overlap Summary
  9. Legal Actions
  10. Temporary WNS Target
  11. Extra Data Requests
  12. Feature-Request Follow-Up Responses, only when present
  13. Response Schema
- compact path-group line renders from `("PG_AUTO_0", "PG_AUTO_1")`,
- optional helper projects group IDs from a sample group-index payload sorted
  by `criticality_rank`,
- the full `candidate_path_groups` payload does not appear in the prompt,
- raw Tcl/checkpoint field names such as `generated_tcl`, `vivado_tcl`,
  `checkpoint_path`, and `params` do not appear,
- debug instructions and `debug` schema are absent when `debug=False`,
- debug instructions and `debug` schema are present when `debug=True`,
- previous-attempt rendering omits `candidate_id`, `target_source`,
  `temporary_setup_wns_target_source`, `outcome`, and `path_count`,
- `temporary_setup_wns_target_effective_ns` is rendered only when supplied,
- `rejection_reason` is rendered only when supplied,
- extra feature responses render only when supplied,
- temporary-WNS explanation includes planner_requested,
  auto_positive_wns_default, and none.

Run a lightweight benchmark dry-run only if the existing benchmark command is
already available and useful for proving imports still work:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --dry-run --scenarios physopt_design_most_critical_target_minus_0p5
```

If that scenario name does not exist in the current manifest, use the smallest
existing physopt scenario or skip the benchmark dry-run with a clear reason.
No live Vivado run is required for this prompt because the prompt builder is a
pure formatter. If you do run any Vivado benchmark, request outside-sandbox
execution.

Do not delete failing checks or benchmark validations merely to make the run
pass. Investigate failures that affect this prompt. Rewrite a check only when
it asserts intentionally changed behavior and the replacement gives equal or
better coverage. Remove a check only when it is obsolete and explain why.

## Completion Criteria

Finish only after:

- `prompt_builder.py` exists and exposes a pure deterministic renderer,
- the rendered prompt contains all required sections in order,
- the compact group ID line is used instead of a full path-group dump,
- global, most-critical group, route-pressure, overlap, previous-attempt, extra
  feature, legal-action, temporary-WNS, and response-schema sections render as
  specified,
- debug field guidance appears only in debug mode,
- forbidden authority strings and checkpoint/Tcl fields are not introduced by
  the builder,
- compile passes,
- prompt-render smoke checks prove the prompt shape and key exclusions,
- any benchmark dry-run attempted has passed or its prompt-unrelated failure is
  explained,
- no files under `tests/` are added or edited,
- no known prompt-related regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
- the final response summarizes what changed, how it was verified, any sources
  or docs used, and what remains intentionally deferred.

Keep code changes as small as possible while maintaining a clean modular
structure. Editing `tools/benchmark` is allowed only if needed for narrow
prompt-builder verification and only if it does not break existing benchmark
functionality. Internet usage is always allowed.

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