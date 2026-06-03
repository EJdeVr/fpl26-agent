Prompt 7

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

Benchmarks involving Vivado must be requested to run outside of the sandbox, otherwise they will not work.

## Objective

Add benchmark and CLI wiring so the already-implemented `LlmPlanner` can be selected from the existing benchmark harness. The benchmark harness should become a proof path for LLM planning, but production planning code must remain under `src/fpl26_agent`; do not turn benchmark modules into the production planner.

This prompt is responsible for:

- adding benchmark planner modes for LLM planning, preferably explicit modes:

```text
llm-manual
llm-codex
```

- constructing `LlmPlanner` with the chosen backend during runtime benchmark setup,
- exposing only the small benchmark/config knobs needed to run those modes,
- writing useful LLM prompt/response trace artifacts under scenario artifacts in benchmark/debug diagnostics,
- keeping existing deterministic planner-boundary benchmark scenarios intact,
- updating the user-facing docs for the new benchmark planner modes.

## Required Context

The intended LLM control flow is:

```text
runtime/controller gathers compact planner-boundary feature payloads
LLM returns one strict JSON intent
Python decodes and validates that intent
planner boundary turns valid action requests into PlannedAction
runtime loop executes the normal registered action path
```

The LLM must never communicate with the planner boundary directly. Python owns all calls to `FeatureGateway`, `ActionGateway`, `PlannerBoundaryDispatcher`, `ActionRegistry`, and the runtime loop. The LLM receives text and response schemas only; it gets no Python method authority.

The planner boundary remains the post-LLM validator/translator. The runtime loop remains the executor. Recipes remain the only owners of Vivado physopt Tcl. Do not add paths where an LLM can emit arbitrary Tcl, direct checkpoint mutation, arbitrary RapidWright edits, or action IDs outside `ActionRegistry`.

Supported LLM actions are already expected to be:

- `physopt.design`, via `choose_physopt`
- `physopt.directive`, via `choose_physopt_directive`

Expected backend/config shape from earlier chunks:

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

`run_wall_time_limit_sec` and `no_promotion_attempt_limit` are general runtime policy values, not LLM-only values. Do not put runtime stop policy under `llm:`.

The backend seam should already be independent from planning:

- `LlmBackend.complete(LlmRequest) -> LlmResponse`
- `ManualTerminalBackend`
- `CodexCliBackend`
- `LlmPlanner` implementing `ActionPlanner`

`ManualTerminalBackend` prints the prompt to the terminal and reads/pastes one JSON response. It is for local development, cheap smoke proof, and debugging.

`CodexCliBackend` must be isolated defensively:

- run in a newly created empty temp directory,
- do not use this repository as cwd,
- do not mount or copy the repo,
- pass all context as prompt text/stdin or a prompt file,
- disable shell/network/tools/edit permission if the installed CLI exposes those controls,
- use low reasoning effort by default,
- enforce a hard timeout,
- kill the process tree on timeout,
- parse stdout only,
- return a clear unavailable-backend error if the executable is missing or unusable.

Do not add OpenRouter wiring in this prompt.

`tools/benchmark/boundary_controller.py` is the deterministic planner-boundary scenario controller. It can decode boundary request records, dispatch feature requests through `PlannerBoundaryDispatcher`, prepare physopt actions through `ActionGateway`, and hand `PlannedAction` to the normal runtime loop. Keep it deterministic. Do not merge live LLM logic into this module.

Planner trace expectations:

- `LlmPlanner` should record compact trace data in `PlannerDecision.raw_response`.
- Existing benchmark artifact plumbing writes `planner_trace.jsonl` from scenario records and runtime `planner_records`; extend this path rather than inventing a disconnected trace system if practical.
- Production diagnostics may keep hashes/compact records only.
- Benchmark/debug diagnostics may write full prompt and raw response text artifacts.
- Planner trace artifacts must identify backend, prompt hash/path, decoded intent, boundary validation trace, feature request rounds, duration, debug text when enabled, and final planner decision.

Prompt payloads should stay compact. Do not paste `planner_boundary_get_all_features.json` into the LLM. Use compact planner-boundary feature payloads and compact previous-attempt history only. Path group IDs are current-iteration generated IDs; do not assume they remain valid after a promoted candidate and remeasurement.

## Scope

Likely files to inspect and edit:

- `tools/benchmark/run_recipe_portfolio_benchmark.py`: CLI flags and `--planner` choices.
- `tools/benchmark/manifest.py`: scenario/run settings parsing and validation.
- `tools/benchmark/runtime_bridge.py`: planner construction for runtime scenarios and dry-run planner recognition.
- `tools/benchmark/artifacts.py`: planner trace serialization if additional LLM trace fields or artifact paths are needed.
- `tools/benchmark/paths.py`: scenario artifact paths if full prompt/response files need a standard location.
- `docs/benchmarking.md`: benchmark mode/flag documentation.
- `docs/planning.md`: how LLM planner is selected and what remains bounded.
- `docs/runtime_loop.md`: any runtime/planner selection or trace behavior that changed.

Useful source references:

- `src/fpl26_agent/planning/llm_planner.py`: constructor requirements, trace shape, `ActionPlanner` implementation.
- `src/fpl26_agent/llm/clients.py`: backend names and constructor/config requirements.
- `src/fpl26_agent/llm/schemas.py`: strict response intents.
- `src/fpl26_agent/llm/prompt_builder.py`: prompt artifact/hash helpers if present.
- `src/fpl26_agent/diagnostics/policy.py`: use existing diagnostics profiles to decide compact versus full traces.

Keep changes narrowly scoped to benchmark/CLI wiring and documentation. If you need to touch additional files, justify why they are required for this prompt.

Out of scope:

- implementing or redesigning `LlmPlanner`, prompt building, schemas, or backends beyond tiny integration fixes,
- adding OpenRouter,
- changing physopt recipes, planner-boundary action semantics, DCP loading, promotion gate behavior, or Vivado session logic,
- editing files under `tests/`,
- moving live LLM behavior into `tools/benchmark/boundary_controller.py`,
- broad live benchmark proof beyond the small wiring smoke described below.

## Implementation Plan

1. Add benchmark planner modes.

   Prefer explicit `llm-manual` and `llm-codex` modes. Update CLI choice validation and manifest parsing so both CLI overrides and manifest scenarios can select these modes. Keep existing planner modes unchanged.

2. Add minimal LLM benchmark/run settings.

   Wire only the knobs needed to instantiate the backends and planner:

   - backend/debug mode if not implied by planner mode,
   - prompt timeout,
   - Codex CLI executable,
   - Codex reasoning effort,
   - max feature request rounds per planner iteration.

   Runtime wall time and no-promotion attempt limits are general runtime settings. If benchmark overrides are needed for them, keep them under runtime/run settings, not `llm:`.

3. Instantiate `LlmPlanner` in benchmark runtime setup.

   Extend the planner factory in benchmark runtime ownership so:

   - `llm-manual` constructs `ManualTerminalBackend` and passes it to `LlmPlanner`,
   - `llm-codex` constructs `CodexCliBackend` and passes it to `LlmPlanner`,
   - the planner receives the `ActionRegistry`, LLM config, and any optional artifact writer/trace sink expected by the implementation from earlier chunks,
   - dry-run mode recognizes LLM planner modes without launching Vivado or requiring interactive LLM input by default.

   The runtime loop should still call the selected planner through the normal `ActionPlanner` interface.

4. Wire trace artifacts.

   Make benchmark/debug output sufficient to debug one LLM decision:

   - compact planner trace in `planner_trace.jsonl`,
   - backend name,
   - prompt hash and prompt artifact path when full artifact writing is enabled,
   - raw response hash and response artifact path when full artifact writing is enabled,
   - decoded intent,
   - boundary validation trace,
   - final planner decision.

   Avoid dumping full prompt/response text into every production-style record. Full text belongs in scenario artifacts only for benchmark/debug diagnostics.

5. Preserve deterministic boundary scenarios.

   Existing `planner: boundary` / boundary-controller scenarios must keep working exactly as deterministic planner-boundary tests. Do not route those through live LLM code.

6. Update docs.

   Update `docs/benchmarking.md`, `docs/planning.md`, and `docs/runtime_loop.md` with the new planner modes, relevant flags/manifest fields, trace artifact locations, and the fact that the runtime loop remains the executor and promotion authority.

## Error Handling

- Unknown LLM planner mode should fail manifest/CLI validation with a clear message.
- Missing Codex CLI should produce a clear unavailable-backend error, not a stack trace or silent fallback to another backend.
- Manual backend EOF/empty response should become a clean invalid/stop decision or clear benchmark failure, matching the existing planner decision style.
- Decode or planner-boundary validation failures should be visible in planner trace artifacts.
- Do not silently fallback from `llm-codex` to `llm-manual` or from an LLM mode to scripted/current policy.

## Verification

Do not add or edit files under `tests/`.

Run compile checks:

```powershell
python -m compileall -q src\fpl26_agent tools\benchmark
```

Run a dry benchmark or manifest parse smoke proving the new planner mode is recognized without launching Vivado. Use one of the small benchmark filters such as `vexriscv_re-place_2025.1` or `amd_mini-isp_2025.1`. Example shape:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py `
  --manifest tools\benchmark\benchmark_manifest.example.yaml `
  --dry-run `
  --runtime loop `
  --planner llm-manual `
  --filter vexriscv_re-place_2025.1 `
  --max-dcps 1 `
  --max-iterations 1
```

If the example manifest does not contain a suitable LLM scenario, use a small temporary manifest or add a narrow example scenario only if that is useful and does not clutter normal benchmark behavior.

Run a Codex backend trivial smoke when the CLI is available, or verify the clear unavailable-backend error when it is not. This can be a narrow Python smoke or a dry benchmark path; it should not require Vivado. The smoke only needs to prove `llm-codex` can call the backend boundary and return/record a response or a clear environment error.

Run one live manual-backend benchmark iteration on a small DCP outside the sandbox if Vivado/RapidWright are available. Use `vexriscv_re-place_2025.1` or `amd_mini-isp_2025.1`, one DCP, one iteration. When the manual backend prompts for JSON, paste a valid strict response such as:

```json
{"kind":"choose_physopt","target":{"mode":"most_critical_group","group_ids":[]},"options":["routing_opt"],"temporary_setup_wns_target_ns":-0.5,"rationale":"Start with routed cleanup on the current worst group."}
```

Inspect the resulting artifacts:

- `summary.json` / `summary.md`
- `planner_trace.jsonl`
- `candidates.jsonl`
- any LLM prompt/response artifact files
- timeline logs if needed

Success means:

- dry benchmark recognizes the new planner/backend mode,
- live manual backend can return a valid physopt action through `LlmPlanner`,
- runtime executes the normal registered action path,
- candidate promotion/rejection still flows through the normal promotion gate,
- planner trace artifacts identify backend, prompt hash/path, decoded intent, boundary validation trace, and final planner decision,
- deterministic boundary-controller scenarios remain deterministic and are not merged with live LLM logic.

Benchmark failures must be investigated. Do not delete or weaken checks just to make the run pass. A check may be rewritten only when it asserts behavior that intentionally changed and the replacement gives equivalent or better coverage.

## Completion Criteria

Finish only after:

- implementation is complete and changes are limited to necessary files,
- relevant config/CLI/manifest behavior is wired cleanly,
- `python -m compileall -q src\fpl26_agent tools\benchmark` passes,
- dry benchmark recognizes the new planner/backend mode,
- Codex backend smoke either works or reports a clear unavailable-backend error,
- one small live manual-backend benchmark iteration has run outside the sandbox when tools are available,
- the relevant summary/planner trace/artifacts have been inspected,
- no stale TODOs or unused legacy fallback code remain in implemented paths,
- docs are updated in place,
- the final response summarizes what changed, how it was verified, which docs or APIs were consulted, and what remains intentionally deferred.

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