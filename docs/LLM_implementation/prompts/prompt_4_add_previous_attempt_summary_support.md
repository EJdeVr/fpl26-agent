Prompt 4

First, read agents.md. Then rebuild the project context needed for this prompt,
assuming prior conversation context has been compacted or lost. Benchmarks
involving Vivado must be requested to run outside of the sandbox, otherwise
Vivado and Java/RapidWright will not start.

## Objective

Implement chunk 4 from `docs/LLM_implementation/implementation_plan.md`:

```text
Add Previous-Attempt Summary Support
```

The goal is to give the future LLM planner compact structured history about
what already worked or failed, without invalidating current feature views and
without rerunning Vivado or RapidWright.

This is planner history, not new design evidence.

## Scope

This prompt is responsible for:

- adding a small prompt-history helper, preferably
  `src/fpl26_agent/planning/attempt_summary.py`,
- producing compact prompt-level previous-attempt records from existing runtime
  candidate/action/provenance data,
- reusing `PlanningRequest.previous_attempts` as the source that prompt
  builder / future `LlmPlanner` will read,
- minimally extending runtime previous-attempt collection if current records do
  not contain enough data,
- preserving rejected and rolled-back attempts as history only,
- ensuring rejected after-state data does not replace current-design feature
  payloads,
- keeping current feature-provider attempt overlays compatible with existing
  feature/global-context code.

This prompt is intentionally out of scope for:

- implementing LLM backend clients,
- decoding LLM responses,
- changing prompt text beyond wiring the existing prompt builder to consume the
  summary helper if prompt 3 already exists,
- implementing `LlmPlanner`,
- planner-boundary dispatch,
- runtime wall-clock/no-promotion stop policy,
- benchmark LLM planner modes,
- OpenRouter/Codex/manual backend calls,
- DCP loading,
- Vivado/RapidWright feature extraction changes,
- path-group creation,
- physopt recipe behavior changes,
- promotion-gate policy changes.

Do not touch DCP loading, checkpoint ownership, path-group creation, Vivado
sessions, RapidWright sessions, action schemas, or physopt Tcl generation. Do
not bypass established repo contracts. Keep changes limited to files required
for this prompt and justify any extra file changes in the final response.

## Required Context To Read

Read these files before editing:

- `AGENTS.md`: runtime loop ownership, contest-clock objective,
  planner-boundary invariant, promotion authority, and testing expectations.
- `docs/LLM_implementation/implementation_plan.md`: use only chunk 4 as the
  implementation boundary.
- `docs/LLM_implementation/context.md`: read the previous-attempt summary
  section and the prompt-history field requirements.
- `docs/LLM_implementation/prompts/prompt_3_add_prompt_builder.md`: understand
  how prompt history will be rendered and which fields must be omitted.
- `src/fpl26_agent/planning/base.py`: `PlanningRequest.previous_attempts`.
- `src/fpl26_agent/runtime/loop.py`: where candidates are executed, where
  `previous_attempt_records` are appended, where feature-provider overlays are
  recorded, and where `PlanningRequest` is built.
- `src/fpl26_agent/runtime/results.py`: `RuntimeRunResult`,
  `RuntimeIteration`, `ActionAttemptRecord`, and serialization.
- `src/fpl26_agent/types.py`: `CandidateResult.to_dict()`,
  `contest_before`, `contest_after`, `delta_fmax_mhz`,
  `rejection_reason`, and existing `previous_attempt_record`.
- `src/fpl26_agent/validation/promotion_gate.py`: current
  `_previous_attempt_record(...)` behavior and its scoped-group-only
  `previous_attempt_record_v1` shape.
- `src/fpl26_agent/features/global_context.py`: existing feature-overlay
  previous-attempt schema validation. This is the reason not to replace the
  old overlay record casually.
- `src/fpl26_agent/recipes/base.py`: `RecipeProvenance.to_dict()` and
  `scope_data`.
- `src/fpl26_agent/recipes/physopt_portfolio.py`: physopt.design provenance
  fields such as `global_timing`, `local_timing`, `target_candidate_group_ids`,
  `temporary_setup_wns_target_effective_ns`, and
  `temporary_setup_wns_target_source`.
- `src/fpl26_agent/recipes/physopt_directive.py`: physopt.directive
  provenance fields and the fact that directive runs have no local path-group
  timing.
- A recent `*.candidate.json` and recipe provenance artifact under
  `tools/benchmark/outputs/...` if available: use only as local examples of
  serialized candidate/provenance shape.

Use `rg` for targeted searches. Do not inspect broad historical directories,
legacy docs, or unrelated prompt files.

Internet usage is allowed if useful, but this prompt should not need external
documentation. If you use any external API or command behavior, verify it with
authoritative docs or source rather than memory.

## Current Behavior

`run_optimizer_loop(...)` keeps one list named `previous_attempt_records`.
Those records are passed to:

```text
PlanningRequest.previous_attempts
measurement / feature_provider previous-attempt overlay
```

Current promotion-gate `_previous_attempt_record(...)` emits
`previous_attempt_record_v1` only for generated scoped physopt groups. It
returns `None` for `path_group_source` values such as:

```text
none
vivado_existing
```

As a result, global physopt and `physopt.directive` attempts currently do not
show up in planner previous-attempt history through this path.

The current `previous_attempt_record_v1` contains:

```text
schema_version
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

That old shape is consumed by feature/global-context code. Do not replace it
with a new LLM prompt-history shape unless you also preserve compatibility for
feature extraction. The cleaner implementation is to keep feature-overlay
records separate from LLM prompt-history records.

Candidate records already contain useful fields:

```text
iteration
action_id
action_params
contest_before.wns_ns
contest_before.fmax_mhz
contest_after.wns_ns
contest_after.fmax_mhz
delta_fmax_mhz
outcome
promoted
rejection_reason
previous_attempt_record
```

Recipe provenance `scope_data` already contains useful physopt fields:

```text
global_timing.before.setup_wns_ns
global_timing.before.setup_tns_ns
global_timing.after.setup_wns_ns
global_timing.after.setup_tns_ns
local_timing[]
target_candidate_group_ids
physopt_command
physopt_option_names
physopt_directive_name
temporary_setup_wns_target_effective_ns
temporary_setup_wns_target_source
```

Use those existing records. Do not add Vivado or RapidWright calls to fill
history fields.

## Desired Prompt-Level History Shape

The helper should produce compact JSON-ready records for the LLM prompt. A
typical record should look like:

```json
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
```

Required prompt-level fields when available:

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

If a field is not available without extra tool calls, include `null` or omit
that optional field, but keep the rest of the record structured. Prefer actual
data already present in candidate/provenance/runtime records.

Do not include these fields in prompt history:

```text
candidate_id
target_source
temporary_setup_wns_target_source
outcome
path_count
```

They can remain in candidate artifacts, provenance, and trace artifacts.

For rejected candidates, show before/after metrics in the absolute original
constraint sense. If the candidate was rolled back, make rejection explicit
with `rejection_reason` when available. Do not mutate current feature views
with rejected after-state data.

## Implementation Guidance

### 1. Add A Prompt-History Helper

Prefer a new module:

```text
src/fpl26_agent/planning/attempt_summary.py
```

Define a small public function such as:

```python
def build_prompt_attempt_summary(
    *,
    candidate: Mapping[str, Any],
    provenance: Mapping[str, Any] | None = None,
    rationale: str | None = None,
    recipe_runtime_sec: float | None = None,
    controller_loop_runtime_sec: float | None = None,
) -> dict[str, Any]:
    ...
```

and a sequence helper if useful:

```python
def summarize_previous_attempts(
    attempts: Sequence[Mapping[str, Any]],
) -> tuple[dict[str, Any], ...]:
    ...
```

The exact names can differ, but keep the API small, typed, and JSON-ready.

The helper should:

- accept candidate/provenance-like mappings, not live objects that require
  Vivado/RapidWright,
- normalize numeric fields only from existing mappings,
- map `contest_before` and `contest_after` into `global_before` /
  `global_after`,
- use `scope_data.global_timing.before/after.setup_tns_ns` for TNS when
  present,
- use `scope_data.global_timing.before/after.setup_wns_ns` as a fallback for
  WNS when candidate contest metrics are missing,
- use `contest_before/after.fmax_mhz` for Fmax when present,
- use `scope_data.local_timing` for `local_results`,
- copy action params under `params`,
- include `temporary_setup_wns_target_effective_ns` only when non-null,
- include `rejection_reason` only when non-empty,
- include `rationale` when non-empty,
- omit forbidden prompt-history fields listed above,
- produce deterministic key ordering if practical.

### 2. Preserve Feature Overlay Compatibility

Do not break the existing `previous_attempt_record_v1` path consumed by
feature/global-context code.

The clean runtime shape is likely two lists:

```text
feature_attempt_overlay_records
prompt_attempt_records
```

or equivalent local names.

Use old feature-overlay records only for:

```text
measurement previous_attempts
feature_provider.record_attempt_overlay(...)
```

Use prompt-history records for:

```text
PlanningRequest.previous_attempts
future LLM prompt history
```

If you choose a different implementation, it must still prove these invariants:

- existing feature/global-context previous-attempt validation is not broken,
- rejected attempts remain visible to planner history,
- rejected attempts do not become current-design features,
- accepted/promoted checkpoints remeasure and refresh feature-provider state as
  before.

### 3. Minimal Runtime Enrichment

Extend runtime only as much as needed to produce the prompt records.

Useful data is available near `_execute_action_attempt(...)`:

```text
prepared_action.rationale
execution.action_params
execution.provenance
execution.provenance.scope_data
CandidateResult returned by the promotion gate
```

Consider measuring action execution elapsed time around:

```python
execution = executable_action.execute(...)
```

and store it as `recipe_runtime_sec`. This does not require tool queries.

`controller_loop_runtime_sec` means time from the previous LLM/planner call
until the current LLM/planner call. If adding this precisely would require a
larger runtime refactor, keep it `null` or omit it in this chunk and explain
that exact loop timing is deferred. Do not add misleading timing.

Failed/no-mutation action attempts should still produce a prompt-history record
when possible. Use candidate before/after metrics from the failed
`CandidateResult`; they will usually be identical. Include `rejection_reason`.

Global `physopt.design` and `physopt.directive` attempts should produce
prompt-history records even when no local path groups exist. In those cases,
omit `local_results` or render it as an empty list, according to the helper
style used by prompt 3.

### 4. Wire PlanningRequest Carefully

`PlanningRequest.previous_attempts` should contain compact prompt-history
records after this chunk.

The current `PlanningRequest` dataclass can probably stay unchanged because
the field is already:

```python
previous_attempts: tuple[Mapping[str, Any], ...] = ()
```

Only change the dataclass if absolutely needed.

Do not change planner decision semantics. Do not add LLM planner behavior in
this chunk.

### 5. Documentation

Update current docs only if the runtime/planning interface meaning changes.
Likely candidates:

```text
docs/planning.md
docs/runtime_loop.md
```

Keep documentation edits small and in-place. Do not edit `docs/legacy*`,
`docs/api_refs`, or `docs/sources`.

## Edge Cases

The helper/runtime wiring should handle:

- promoted candidates,
- rejected candidates,
- no-design-change/action failures,
- rollback cases,
- global physopt actions,
- scoped path-group physopt actions,
- directive physopt actions,
- actions with planner-requested temporary WNS,
- actions where the recipe applied the positive-WNS default,
- missing provenance,
- missing local timing,
- missing TNS,
- null effective temporary target,
- absent rationale.

No missing optional field should cause the runtime loop to fail after an action
has already completed. Prefer a compact partial record with null/omitted
optional fields. Still fail clearly for malformed data in direct helper smoke
tests if the helper contract is violated.

## Verification

Do not add or edit files under `tests/`.

Run:

```powershell
python -m compileall -q src\fpl26_agent tools\benchmark
```

Add narrow local smoke checks with `python -c` or a temporary script outside
the repo. The smoke should build synthetic candidate/provenance mappings and
prove:

- scoped physopt produces `iteration`, `action_id`, `params`,
  `global_before`, `global_after`, `local_results`, `delta_fmax_mhz`,
  `temporary_setup_wns_target_effective_ns`, and `rationale`,
- directive/global physopt produces a record with no required local group data,
- rejected candidate includes `rejection_reason`,
- null effective temporary target is omitted,
- forbidden prompt-history fields are omitted:
  `candidate_id`, `target_source`, `temporary_setup_wns_target_source`,
  `outcome`, `path_count`,
- missing TNS becomes `null` or is omitted without adding tool calls,
- the summary is JSON-serializable.

Run a runtime smoke with an existing scripted physopt scenario. Prefer the
small VexRiscv benchmark:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py `
  --manifest tools\benchmark\benchmark_manifest.example.yaml `
  --runtime loop `
  --planner scripted `
  --filter vexriscv_re-place_2025.1 `
  --max-dcps 1 `
  --max-iterations 2 `
  --scenarios physopt_design_most_critical_target_minus_0p5
```

If the scenario name does not exist, use the smallest existing scripted
physopt.design scenario. Because this benchmark involves Vivado/RapidWright, it
must be requested to run outside the sandbox. If real tools or DCPs are
unavailable, report that as an environment blocker and still run the compile
and synthetic helper smokes.

Inspect the resulting artifacts:

- `summary.json` or `summary.md`,
- `candidates.jsonl`,
- candidate JSON artifacts,
- planner trace or runtime result artifacts if present.

Success means:

- at least one executed candidate has a compact prompt-history record available
  for the next `PlanningRequest.previous_attempts`,
- rejected candidates appear as rejected in prompt history,
- rejected after-state does not replace current-design feature payloads,
- promoted/accepted checkpoints still trigger remeasurement and feature-provider
  refresh as before,
- global/local before-after values remain in original absolute constraint
  sense,
- no extra Vivado/RapidWright query was added solely for history.

Do not delete failing checks or benchmark validations merely to make the run
pass. Investigate failures that affect this prompt. Rewrite a check only when
it asserts intentionally changed behavior and the replacement gives equal or
better coverage. Remove a check only when it is obsolete and explain why.

## Completion Criteria

Finish only after:

- a compact prompt-history helper exists,
- `PlanningRequest.previous_attempts` can carry compact LLM prompt-history
  records,
- old feature-overlay previous-attempt compatibility is preserved,
- promoted, rejected, failed/no-mutation, scoped, global, and directive attempts
  are handled as far as current data allows,
- no Vivado/RapidWright calls are added for history,
- rejected after-state is not treated as current feature evidence,
- compile passes,
- synthetic helper smokes pass,
- a small runtime benchmark smoke has passed or the real-tool blocker is
  explicitly documented,
- benchmark/runtime artifacts have been inspected for the required invariants,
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