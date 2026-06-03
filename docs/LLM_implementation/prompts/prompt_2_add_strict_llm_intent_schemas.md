Prompt 2

First, read agents.md. Then rebuild the project context needed for this prompt,
assuming prior conversation context has been compacted or lost. Benchmarks
involving Vivado must be requested to run outside of the sandbox, otherwise
Vivado and Java/RapidWright will not start.

## Objective

Implement chunk 2 from `docs/LLM_implementation/implementation_plan.md`:

```text
Add Strict LLM Intent Schemas
```

This prompt adds the strict local JSON response decoder that turns raw LLM text
into typed planner intents. It does not call the LLM, build prompts, dispatch
planner-boundary requests, or execute any action.

The model should have a tiny language for intent, and Python should own all
normalization before planner-boundary validation.

## Scope

This prompt is responsible for:

- adding `src/fpl26_agent/llm/schemas.py`,
- adding typed intent dataclasses for:
  - `choose_physopt`,
  - `choose_physopt_directive`,
  - `request_more_features`,
  - `stop`,
- adding a strict JSON decoder from raw model text to those typed intents,
- rejecting markdown/prose/non-object output,
- rejecting unknown fields unless debug mode allows `debug`,
- enforcing allowed physopt option names and directive names using current
  recipe/action constants,
- validating `temporary_setup_wns_target_ns`,
- validating `request_more_features` shape while leaving group existence
  validation to later planner-boundary dispatch,
- exporting the schema API from `src/fpl26_agent/llm/__init__.py` if that file
  exists or is created by this prompt.

This prompt is intentionally out of scope for:

- LLM backend clients, unless prompt 1 has not created the package and a tiny
  package stub is needed for `schemas.py`,
- prompt rendering,
- `LlmPlanner`,
- `PlanningRequest` or `PlannerDecision` changes,
- planner-boundary dispatch,
- feature-provider calls,
- group existence validation,
- benchmark planner modes,
- runtime wall-clock/no-promotion enforcement,
- OpenRouter or Codex CLI calls,
- DCP loading,
- Vivado/RapidWright feature extraction,
- path-group creation,
- physopt action execution.

Do not touch DCP loading, checkpoint ownership, path-group creation, Vivado
sessions, RapidWright sessions, runtime execution, or physopt recipes except
for the narrow temporary-WNS validation constant described below. Do not bypass
established repo contracts. Keep changes limited to files required for this
prompt and justify any extra file changes in the final response.

## Required Context To Read

Read these files before editing:

- `AGENTS.md`: current architecture, contest rules, planner-boundary invariant,
  and testing expectations.
- `docs/LLM_implementation/implementation_plan.md`: use only chunk 2 as the
  implementation boundary.
- `docs/LLM_implementation/context.md`: read the LLM response union, debug
  field, temporary-WNS range, and decoding requirements.
- `docs/LLM_implementation/prompts/prompt_1_add_llm_config_and_backend_protocol.md`:
  understand the expected `src/fpl26_agent/llm/` package shape from prompt 1.
- `src/fpl26_agent/planner_boundary/requests.py`: existing
  `BoundaryPhysoptRequest`, `BoundaryPhysoptDirectiveRequest`, `PhysoptTarget`,
  forbidden action fields, and validation style.
- `src/fpl26_agent/recipes/physopt_portfolio.py`: source of
  `ALLOWED_PHYSOPT_OPTION_NAMES`.
- `src/fpl26_agent/recipes/physopt_directive.py`: source of
  `PHYSOPT_DIRECTIVE_NAMES`.
- `src/fpl26_agent/recipes/physopt_timing_constraint.py`: source of
  `normalize_temporary_setup_wns_target` and temporary WNS constants.
- `src/fpl26_agent/types.py`: source of action IDs if needed.
- `docs/planning.md`: only to check whether the "no JSON schemas" wording
  becomes stale after this prompt.

Use `rg` for targeted searches if needed. Do not inspect broad historical
directories or unrelated prompt files.

Internet usage is allowed if useful, but this prompt should not need external
documentation. If you use any external API or library behavior, verify it with
authoritative docs or source rather than memory.

## Current Behavior

There is currently no strict LLM intent decoder in production source.

The planner boundary already has safe request dataclasses:

```text
BoundaryPhysoptRequest
BoundaryPhysoptDirectiveRequest
PhysoptTarget
```

and already rejects fields such as:

```text
checkpoint
checkpoint_path
generated_tcl
params
physopt_directive
physopt_mode
recipe_params
target_path_group_ids
vivado_path_groups
vivado_tcl
```

Do not duplicate execution authority. The LLM decoder is a model-output parser.
Planner-boundary dispatch and group existence validation are later-prompt work.

Physopt option names come from:

```python
fpl26_agent.recipes.physopt_portfolio.ALLOWED_PHYSOPT_OPTION_NAMES
```

Directive names come from:

```python
fpl26_agent.recipes.physopt_directive.PHYSOPT_DIRECTIVE_NAMES
```

Temporary WNS validation currently belongs in:

```python
fpl26_agent.recipes.physopt_timing_constraint.normalize_temporary_setup_wns_target
```

The LLM context now requires valid temporary targets to be:

```text
[-20.0, -0.01]
```

and explicitly rejects `0.0`, because a target of exactly zero gives physopt no
useful negative-slack target to optimize toward. If the shared timing helper
still allows `0.0`, update the shared constant/normalizer narrowly so the LLM
decoder, action schemas, planner-boundary request dataclasses, and recipes
agree. Do not otherwise change physopt behavior.

## Desired Intent Union

The LLM must return exactly one JSON object matching one of these shapes. The
decoder must reject everything else.

### choose_physopt

Example:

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

Allowed fields:

```text
kind
target
options
temporary_setup_wns_target_ns
rationale
debug only when debug mode is enabled
```

`target.mode` must be one of:

```text
global
most_critical_group
groups
```

For `groups`, `target.group_ids` must be a non-empty list of unique non-empty
strings. For `global` and `most_critical_group`, `group_ids` must be omitted or
empty.

`options` must be a list of unique allowed physopt option names. It may be
empty. Empty options mean plain `phys_opt_design`, but the decoder does not
execute anything.

`temporary_setup_wns_target_ns` is optional. When present it must be finite and
within `[-20.0, -0.01]`.

`rationale` should be a string. Empty is acceptable if the model omits useful
reasoning, but prefer normalizing missing rationale to `""`.

### choose_physopt_directive

Example:

```json
{
  "kind": "choose_physopt_directive",
  "directive": "Explore",
  "temporary_setup_wns_target_ns": -0.5,
  "rationale": "Try a global Explore directive because previous scoped attempts did not improve Fmax."
}
```

Allowed fields:

```text
kind
directive
temporary_setup_wns_target_ns
rationale
debug only when debug mode is enabled
```

`directive` must be one of `PHYSOPT_DIRECTIVE_NAMES` and is case-sensitive.

Directive intents must not include target, group IDs, options, path groups, or
any other Vivado args.

### request_more_features

Example:

```json
{
  "kind": "request_more_features",
  "group_ids": ["PG_AUTO_1", "PG_AUTO_2"],
  "include_group_features": true,
  "include_route_pressure": true
}
```

Allowed fields:

```text
kind
group_ids
include_group_features
include_route_pressure
debug only when debug mode is enabled
```

`group_ids` must be a non-empty list of unique non-empty strings. Do not
validate whether the groups exist in this decoder. Existence validation belongs
to planner-boundary feature dispatch in a later prompt.

At least one of `include_group_features` or `include_route_pressure` must be
true. Both must be booleans. Route-pressure requests may specify only group IDs;
reject expansion/window/max-region knobs.

### stop

Example:

```json
{
  "kind": "stop",
  "reason": "No promising action remains within the time budget."
}
```

Allowed fields:

```text
kind
reason
debug only when debug mode is enabled
```

`reason` should be a string. Empty is acceptable but normalize missing reason
to `""`.

## Debug Field

When debug mode is false, the decoder must reject unknown fields, including
`debug`.

When debug mode is true, every intent object may include:

```json
{
  "debug": "free-form comments about unclear fields, missing information, or useful future actions"
}
```

Store debug text on the typed intent as a string. If absent, normalize it to
`""`. Do not feed debug text into action params or planner-boundary request
payloads.

## Decoder Requirements

Add a decoder function with a clear name such as:

```python
decode_llm_intent(raw_text: str, *, debug: bool = False) -> LlmIntent
```

The exact public function name may differ, but it must be obvious and exported
from `fpl26_agent.llm`.

The decoder must:

- accept raw model text as a string,
- strip leading/trailing whitespace,
- parse exactly one JSON object,
- reject empty text,
- reject markdown fences around JSON,
- reject prose before or after JSON,
- reject JSON arrays, strings, numbers, booleans, or null as top-level values,
- reject unknown fields unless debug mode allows `debug`,
- enforce simple type and length constraints,
- strip whitespace from strings,
- reject blank required strings,
- reject duplicate group IDs,
- reject duplicate physopt options,
- reject unknown `kind`,
- reject raw/generated tool authority fields such as:
  - `params`,
  - `checkpoint`,
  - `checkpoint_path`,
  - `generated_tcl`,
  - `vivado_tcl`,
  - `target_path_group_ids`,
  - `vivado_path_groups`,
  - `physopt_directive`,
  - `physopt_mode`,
  - `recipe_params`,
- reject route-pressure knobs:
  - `expansion_tiles`,
  - `window_size_tiles`,
  - `max_regions`,
- reject action IDs supplied by the model. The intent kind selects the action
  family; the later planner-boundary translation owns action IDs.

Use a small local exception such as:

```python
class LlmIntentDecodeError(ValueError): ...
```

Error messages should be compact and useful enough for `PlannerDecision.invalid`
in later prompts. Prefer including the offending field name when practical.

## Typed Intent Shape

Use dataclasses or another simple typed structure. A good shape is:

```text
ChoosePhysoptIntent
  kind = "choose_physopt"
  target_mode
  group_ids
  options
  temporary_setup_wns_target_ns
  rationale
  debug

ChoosePhysoptDirectiveIntent
  kind = "choose_physopt_directive"
  directive
  temporary_setup_wns_target_ns
  rationale
  debug

RequestMoreFeaturesIntent
  kind = "request_more_features"
  group_ids
  include_group_features
  include_route_pressure
  debug

StopIntent
  kind = "stop"
  reason
  debug
```

Also define a type alias such as:

```python
LlmIntent = ChoosePhysoptIntent | ChoosePhysoptDirectiveIntent | RequestMoreFeaturesIntent | StopIntent
```

For later integration, provide a JSON-like serializer such as `to_json_dict()`
on each intent or one helper function. It should return only normalized intent
fields and should not include forbidden/unknown input.

It is acceptable to add pure conversion helpers that create existing
`BoundaryPhysoptRequest` or `BoundaryPhysoptDirectiveRequest` from action
intents, as long as they do not dispatch, validate group existence, access a
`FeatureProvider`, return `PlannerDecision`, or execute anything. If adding
those helpers would make the module less focused, defer conversion to the
future `LlmPlanner` prompt.

## Likely Files To Edit

Expected edits:

- `src/fpl26_agent/llm/schemas.py`: new typed intents and decoder.
- `src/fpl26_agent/llm/__init__.py`: export schema API if the package exists
  or is created here.

Possible narrow edits:

- `src/fpl26_agent/recipes/physopt_timing_constraint.py`: only to align the
  shared temporary WNS max with `-0.01` if it still allows `0.0`.
- `src/fpl26_agent/actions/physopt.py`: likely no direct edit needed if it
  already derives schema bounds from `physopt_timing_constraint` constants.
- `docs/planning.md`: only if its statement that no JSON schemas exist becomes
  stale and should be updated.

Do not edit `tools/benchmark/` unless a dry-run check reveals a narrow config
or import issue caused by this prompt. Editing benchmark tools is allowed for
validation/logging when necessary, but this prompt should not add LLM planner
modes.

## Deferred Behavior

Leave these for later prompts:

- prompt builder,
- previous-attempt summary,
- LLM planner orchestration,
- planner-boundary dispatch,
- group existence validation,
- feature-provider calls,
- runtime stop policies,
- benchmark LLM planner modes,
- live LLM backend calls,
- OpenRouter integration,
- live Vivado benchmark proof.

## Verification

Do not add or edit files under the `tests/` suite for this prompt. Use narrow
prompt-specific checks instead.

Run:

```powershell
python -m compileall -q src\fpl26_agent tools\benchmark
```

Run local decoder smoke checks with inline Python or a temporary scratch script
outside `tests/`. These checks should prove all four valid response kinds and
the important rejection cases. Example shape:

```powershell
python -c "from fpl26_agent.llm.schemas import decode_llm_intent; print(decode_llm_intent('{\"kind\":\"stop\",\"reason\":\"done\"}').to_json_dict())"
```

Valid smoke cases must include:

- `choose_physopt` with `target.mode="groups"`, one group, two valid options,
  and `temporary_setup_wns_target_ns=-0.5`,
- `choose_physopt` with empty options,
- `choose_physopt` with `target.mode="global"` and no group IDs,
- `choose_physopt_directive` with `Explore`,
- `request_more_features` with two group IDs and both booleans true,
- `stop` with a reason,
- debug mode true with a `debug` field.

Invalid smoke cases must fail clearly:

- markdown-wrapped JSON,
- prose before or after JSON,
- top-level JSON array,
- unknown `kind`,
- unknown field when debug is false,
- `debug` field when debug is false,
- raw Tcl / `vivado_tcl`,
- `generated_tcl`,
- `params`,
- `target_path_group_ids`,
- `vivado_path_groups`,
- route-pressure knobs such as `window_size_tiles`,
- duplicate group IDs,
- duplicate physopt options,
- invalid physopt option,
- invalid directive case such as `explore`,
- `temporary_setup_wns_target_ns=0.0`,
- non-finite or non-number temporary target,
- `request_more_features` with both include booleans false.

Run the benchmark dry-run to ensure this prompt did not break current benchmark
imports or config behavior:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --dry-run
```

No live Vivado benchmark is required for this prompt because no runtime
execution behavior changes. If you choose to run a Vivado/RapidWright
benchmark anyway, request outside-sandbox execution and use a small DCP such as
`vexriscv_re-place_2025.1` or `amd_mini-isp_2025.1`.

Success means:

- compile passes,
- decoder valid smoke cases produce the correct intent dataclasses,
- invalid smoke cases fail with clear decode errors,
- `0.0` temporary WNS is rejected,
- debug field is accepted only when debug mode is true,
- benchmark dry-run still passes,
- no planner/runtime behavior changes were introduced.

Regression examples:

- decoder accepts markdown fences or prose,
- decoder silently ignores unknown fields,
- decoder accepts raw Tcl or direct action params,
- decoder accepts `0.0` temporary target,
- decoder validates group existence itself,
- decoder calls planner-boundary dispatch or runtime code,
- benchmark dry-run breaks,
- implementation adds prompt builder or `LlmPlanner` code belonging to later
  chunks.

## Failure Handling

Do not delete failing checks or benchmark validations merely to make the run
pass. Investigate failures that affect this prompt's required behavior.

A check may be rewritten only when it asserts intentionally changed behavior,
the new behavior is documented, and the replacement gives equivalent or better
coverage. A check may be removed only when it is obsolete and the final summary
explains why.

Benchmark failures must be investigated. Do not ignore or hand-wave failures
that affect this prompt's required behavior.

## Completion Criteria

Finish only when:

- the implementation for this prompt is complete,
- changes are limited to necessary files,
- all relevant context above has been respected,
- any external API/tool behavior used by the implementation has been verified,
- compile and decoder smoke checks pass,
- benchmark dry-run passes,
- outputs/logs from smoke checks have been inspected for correctness,
- no known prompt-related regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
- final response summarizes what changed, how it was verified, what sources or
  docs were used, and what remains intentionally deferred.

Keep the code small and clean. Do not maintain stale or unused legacy fallback
code, schema clutter, or references to old fields that are irrelevant to this
prompt.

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