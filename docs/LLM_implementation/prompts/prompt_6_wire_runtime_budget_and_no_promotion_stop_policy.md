Prompt 6

First, read agents.md. Then rebuild the project context needed for this prompt,
assuming prior conversation context has been compacted or lost. Benchmarks
involving Vivado must be requested to run outside of the sandbox, otherwise
Vivado and Java/RapidWright will not start.

## Objective

Implement chunk 6 from `docs/LLM_implementation/implementation_plan.md`:

```text
Wire Runtime Budget And No-Promotion Stop Policy
```

The runtime loop must enforce total elapsed time and stop after too many
executed candidate attempts without a promoted contest-clock Fmax improvement.
The planner may be informed that the next action is the last allowed attempt,
but runtime remains the authority for both stop conditions.

## Scope

This prompt is responsible for:

- ensuring general runtime config exists for:

```yaml
runtime:
  run_wall_time_limit_sec: 5400
  no_promotion_attempt_limit: 5
```

- passing `config.runtime.run_wall_time_limit_sec` into
  `RunBudget.start(max_seconds=...)` for all planner modes unless a caller
  explicitly overrides the run wall-clock budget,
- adding a narrow `RunContext.from_config(..., max_seconds=...)` or equivalent
  override path if one does not already exist,
- checking budget before planner calls,
- checking budget after candidate attempts,
- stopping cleanly with:

```text
wall_time_budget_exhausted
```

- tracking executed candidate attempts since the last promoted contest-clock
  Fmax improvement,
- incrementing that counter for rejected candidates, no-design-change/action
  failures, and accepted-neutral candidates,
- resetting that counter only for promoted Fmax improvements,
- stopping cleanly with:

```text
no_promotion_attempt_limit
```

- exposing warning metadata to planners before the final allowed action
  attempt, preferably through `PlanningRequest.planning_context`,
- keeping feature-only LLM requests out of the attempt count,
- adding only the benchmark/CLI/manifest override needed to exercise this
  runtime behavior if the existing harness has no way to set a tiny wall-clock
  budget.

This prompt is intentionally out of scope for:

- implementing LLM backend clients,
- decoding LLM responses,
- prompt rendering except consuming the warning metadata if already wired by
  earlier prompts,
- changing `LlmPlanner` policy authority,
- benchmark planner modes such as `llm-manual` or `llm-codex`,
- OpenRouter network access,
- DCP loading,
- Vivado/RapidWright feature extraction changes,
- path-group creation,
- physopt action/recipe behavior,
- promotion-gate policy behavior.

Do not touch DCP loading, checkpoint ownership, path-group creation, Vivado
sessions, RapidWright sessions, action schemas, or physopt Tcl generation. Do
not bypass established repo contracts. Keep changes limited to files required
for this prompt and justify any extra file changes in the final response.

## Required Context To Read

Read these files before editing:

- `AGENTS.md`: runtime ownership, contest-clock objective, promotion authority,
  official-output checkpoint rule, benchmark expectations, and docs update
  rules.
- `docs/LLM_implementation/implementation_plan.md`: use only chunk 6 as the
  implementation boundary.
- `docs/LLM_implementation/context.md`: read config ownership and runtime stop
  policies.
- `docs/LLM_implementation/prompts/prompt_1_add_llm_config_and_backend_protocol.md`:
  check whether `RuntimeConfig` already exists and what field names it uses.
- `docs/LLM_implementation/prompts/prompt_5_implement_llm_planner.md`: check
  what metadata `LlmPlanner` expects for the last-attempt warning.
- `src/fpl26_agent/config.py`: `AgentConfig`, config parsing, validation helper
  style, and whether `RuntimeConfig` already exists.
- `configs/default.yaml`: default `runtime:` values.
- `src/fpl26_agent/runtime/context.py`: `RunBudget`, `RunContext.from_config`,
  and `remaining_seconds()`.
- `src/fpl26_agent/runtime/loop.py`: `run_optimizer_loop(...)`,
  `_planning_request(...)`, candidate result handling, accepted checkpoint
  remeasurement, and stop reasons.
- `src/fpl26_agent/types.py`: `CandidateResult`, `CandidateOutcome`,
  `promoted`, `delta_fmax_mhz`, and serialization.
- `src/fpl26_agent/planning/base.py`: `PlanningRequest.planning_context` and
  `remaining_seconds`.
- `tools/benchmark/manifest.py`, `tools/benchmark/runtime_bridge.py`, and
  `tools/benchmark/run_recipe_portfolio_benchmark.py`: only if a benchmark or
  CLI override is needed for wall-clock smoke proof.
- `docs/runtime_loop.md`, `docs/planning.md`, and `docs/benchmarking.md`: update
  only if this prompt changes current runtime/planner/benchmark behavior.

Use `rg` for targeted searches. Do not inspect broad historical directories,
legacy docs, or unrelated prompt files.

Internet usage is allowed if useful, but this prompt should not need external
documentation. If you use any external API or command behavior, verify it with
authoritative docs or source rather than memory.

## Current Behavior

`RunBudget` already has:

```python
max_iterations: int
started_monotonic: float
max_seconds: float | None = None
remaining_seconds(...)
```

but current `RunContext.from_config(...)` may start the budget with only
`max_iterations`. If prompt 1 has already added runtime config, use that.
Otherwise add the minimal `RuntimeConfig` support here using the default values
above.

`run_optimizer_loop(...)` currently:

- measures the current best design,
- creates a `PlanningRequest`,
- calls `planner.choose(...)`,
- executes one candidate when the planner returns an action,
- sends candidates through the normal promotion gate,
- appends candidate records,
- remeasures after accepted checkpoints,
- stops at the iteration bound or planner stop.

The runtime already passes:

```text
remaining_seconds=context.budget.remaining_seconds()
```

into `PlanningRequest`. That value should now reflect a real configured
wall-clock budget.

The evaluator uses the latest `official_output.dcp`. Since every promoted
improvement is already mirrored to `official_output.dcp`, no special timeout
promotion path is needed.

## Config Ownership

Wall-clock and no-promotion limits are general runtime limits, not LLM config.
They must apply to every planner mode unless a caller explicitly overrides the
runtime budget.

Use:

```yaml
runtime:
  run_wall_time_limit_sec: 5400
  no_promotion_attempt_limit: 5
```

Validation expectations:

- `run_wall_time_limit_sec` must be a positive number or positive integer.
- `no_promotion_attempt_limit` must be a positive integer.
- Defaults should be present in `configs/default.yaml`.
- Config should expose `config.runtime.run_wall_time_limit_sec` and
  `config.runtime.no_promotion_attempt_limit`, unless prompt 1 already chose
  equivalent names. Prefer the names above for consistency with
  `docs/LLM_implementation/context.md`.

Do not reuse `policy.llm_disable_time_remaining_sec` or other policy
thresholds as the authority for runtime stop conditions.

## Wall-Clock Budget Behavior

The wall-clock timer starts when `RunBudget.start(...)` is called during
`RunContext.from_config(...)`, before the initial runtime measurement.

Before every planner call, check:

```python
context.budget.remaining_seconds() <= 0
```

If expired, append a clear runtime iteration/trace entry if the local structure
supports it, set:

```text
stop_reason = "wall_time_budget_exhausted"
```

and stop without calling the planner.

After every executed candidate attempt, check the budget again. If expired, set
the same stop reason and stop without starting another planner call or another
candidate.

If time expires after the planner returns an action but before execution
starts, stop with `wall_time_budget_exhausted` and do not execute that action.

Do not add a new checkpoint promotion path for timeout. The current official
output checkpoint remains final.

## No-Promotion Attempt Limit Behavior

Define the counter exactly as:

```text
executed candidate attempts since the last promoted contest-clock Fmax improvement
```

Increment the counter after each executed candidate attempt that is not a
promoted Fmax improvement:

- rejected candidates,
- no-design-change/action failures represented as rejected/no-mutation
  candidates,
- accepted-neutral candidates.

Reset the counter to zero after a promoted Fmax improvement. In the current
runtime this should correspond to a candidate with:

```text
result.promoted is True
result.outcome == CandidateOutcome.PROMOTED
```

If the counter reaches:

```text
config.runtime.no_promotion_attempt_limit
```

stop with:

```text
no_promotion_attempt_limit
```

Do not count feature-only requests. For LLM, internal
`request_more_features` rounds happen inside `LlmPlanner.choose(...)` before an
executed action exists, so they must not increment the runtime counter.

## Planner Warning Metadata

Before building each `PlanningRequest`, compute whether the next executed
candidate would be the final allowed candidate before no-promotion stop.

Expose this to planners through `PlanningRequest.planning_context` or another
small generic request metadata field. Prefer adding a small sub-dictionary to
`planning_context` so existing planner interfaces stay stable, for example:

```json
{
  "runtime_stop_policy": {
    "attempts_since_last_promotion": 4,
    "no_promotion_attempt_limit": 5,
    "is_last_no_promotion_attempt": true
  }
}
```

Do not overwrite feature-provider planning context. Merge this metadata with
the existing planning context returned by the feature provider.

The warning should be true only when:

```text
attempts_since_last_promotion == no_promotion_attempt_limit - 1
```

and the limit is enabled. It should not appear on earlier attempts.

`LlmPlanner` or the prompt builder may read this metadata to render the warning,
but runtime remains the authority. Do not make `LlmPlanner` enforce the stop
condition.

## Implementation Guidance

Likely files to edit:

```text
src/fpl26_agent/config.py
configs/default.yaml
src/fpl26_agent/runtime/context.py
src/fpl26_agent/runtime/loop.py
```

Possible benchmark/doc files, only if needed:

```text
tools/benchmark/manifest.py
tools/benchmark/runtime_bridge.py
tools/benchmark/run_recipe_portfolio_benchmark.py
docs/runtime_loop.md
docs/planning.md
docs/benchmarking.md
```

Suggested code shape:

1. Ensure `RuntimeConfig` exists with `run_wall_time_limit_sec` and
   `no_promotion_attempt_limit`.
2. Parse `runtime:` from config with defaults or required default-yaml entries,
   following existing config validation style.
3. Add `runtime` to `AgentConfig.to_dict()` if such serializer exists or is
   added by prompt 1.
4. Add `max_seconds: float | None = None` to `RunContext.from_config(...)`.
5. In `RunContext.from_config(...)`, choose:

```python
budget_seconds = (
    max_seconds
    if max_seconds is not None
    else config.runtime.run_wall_time_limit_sec
)
RunBudget.start(max_iterations=max_iterations, max_seconds=budget_seconds)
```

6. In `run_optimizer_loop(...)`, track:

```python
attempts_since_last_promotion = 0
```

7. Before each planner call, check wall-clock budget. Stop before calling the
   planner if expired.
8. Pass stop-policy metadata into `_planning_request(...)`.
9. After the planner returns an action but before execution, check wall-clock
   budget again.
10. After each executed candidate result:
    - reset counter on promoted Fmax improvement,
    - otherwise increment counter,
    - check budget,
    - then check no-promotion limit,
    - stop cleanly if either condition has fired.
11. Preserve existing accepted-checkpoint remeasurement behavior. If a
    candidate is accepted/promoted before stopping, keep the current logic that
    refreshes/remeasures accepted checkpoints before the next iteration when
    needed. Do not leave current metrics stale for accepted checkpoints.

If the ordering between remeasurement and no-promotion stop matters, prefer:

```text
record candidate
update attempt counter
perform existing accepted-checkpoint remeasurement when applicable
then stop before next planner call if a stop condition is reached
```

This preserves artifact/current-metric correctness.

## Edge Cases

Handle:

- `max_iterations=0` measure-only runs,
- budget exhausted before the first planner call,
- budget exhausted after planning but before action execution,
- budget exhausted after rejected candidate,
- budget exhausted after promoted candidate,
- no-promotion limit reached by repeated rejected candidates,
- no-promotion counter reset by a promoted candidate,
- accepted-neutral candidate increments the no-promotion counter,
- planner `stop` before any candidate does not increment the counter,
- planner `invalid` before any candidate does not increment the counter,
- LLM feature-only request rounds do not increment the counter because they do
  not leave `planner.choose(...)` as executed candidates.

## Verification

Do not add or edit files under `tests/`.

Run:

```powershell
python -m compileall -q src\fpl26_agent tools\benchmark
```

Run config/context smokes with `python -c` or a temporary script outside the
repo:

- loading `configs/default.yaml` exposes:

```text
config.runtime.run_wall_time_limit_sec == 5400
config.runtime.no_promotion_attempt_limit == 5
```

- `RunContext.from_config(...)` starts `RunBudget` with `max_seconds` from
  config by default,
- explicit `max_seconds` override wins over config.

Run narrow fake runtime smokes without live Vivado if practical. Use fake
sessions, fake `measure_fn`, fake `promotion_gate_fn`, and a scripted planner
or tiny custom planner. The smokes should prove:

1. Tiny wall-clock budget stops cleanly with:

```text
wall_time_budget_exhausted
```

before a planner/action starts when already expired, or after the first safe
checkpoint point if immediate expiry is hard to arrange.

2. Repeated rejected candidates stop with:

```text
no_promotion_attempt_limit
```

when the configured limit is reached.

3. A promoted candidate resets the no-promotion counter, so a later rejected
sequence gets a fresh limit.

4. The `PlanningRequest.planning_context` seen by a fake planner includes:

```text
runtime_stop_policy.is_last_no_promotion_attempt == true
```

only for the final allowed action attempt.

5. Planner stop/invalid decisions do not increment the no-promotion counter.

If fake runtime setup is too heavy for this repo shape, use the benchmark
harness with a small scripted/null scenario and a dry-run/manifest override
only if it exercises the production `run_optimizer_loop(...)`. Do not claim
proof from a benchmark dry-run path that bypasses the runtime loop logic under
test.

For benchmark-facing proof, use the smallest available DCP, typically:

```text
vexriscv_re-place_2025.1
amd_mini-isp_2025.1
```

If you run a live benchmark, request outside-sandbox execution. Keep it small:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py `
  --manifest tools\benchmark\benchmark_manifest.example.yaml `
  --runtime loop `
  --planner scripted `
  --filter vexriscv_re-place_2025.1 `
  --max-dcps 1 `
  --max-iterations 1
```

Only add CLI/manifest budget override flags if needed to make a tiny
wall-clock or no-promotion proof possible. Do not implement LLM benchmark modes
in this prompt.

Inspect relevant outputs/artifacts:

- runtime result `stop_reason`,
- planner trace / runtime iterations when present,
- candidate records,
- summary JSON/Markdown if a benchmark was run.

Success means:

- wall-clock expiry prevents more planner/action work,
- no-promotion limit is based on executed candidate attempts,
- promoted candidates reset the counter,
- feature-only requests do not count,
- warning metadata appears before only the final allowed action attempt,
- accepted/promoted candidates still update official output through existing
  promotion flow and remeasurement behavior remains correct.

Do not delete failing checks or benchmark validations merely to make the run
pass. Investigate failures that affect this prompt. Rewrite a check only when
it asserts intentionally changed behavior and the replacement gives equal or
better coverage. Remove a check only when it is obsolete and explain why.

## Completion Criteria

Finish only after:

- runtime config owns `run_wall_time_limit_sec` and
  `no_promotion_attempt_limit`,
- `RunBudget.max_seconds` is populated from config unless explicitly
  overridden,
- runtime checks budget before planner calls, after planner actions are chosen,
  and after candidate attempts,
- timeout stops cleanly with `wall_time_budget_exhausted`,
- runtime tracks executed candidate attempts since last promoted Fmax
  improvement,
- rejected/no-design-change/accepted-neutral candidates increment the counter,
- promoted candidates reset the counter,
- limit exhaustion stops cleanly with `no_promotion_attempt_limit`,
- planner warning metadata is exposed before only the final allowed action
  attempt,
- feature-only LLM request rounds do not count as attempts,
- runtime execution, promotion gate, action schemas, DCP loading, and physopt
  recipes are not otherwise changed,
- compile passes,
- fake/runtime/benchmark smokes prove the stop policies,
- any live benchmark needed for proof was requested outside the sandbox,
- outputs/artifacts have been inspected for the required invariants,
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