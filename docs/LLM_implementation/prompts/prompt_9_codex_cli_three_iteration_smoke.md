Prompt 9

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

Benchmarks involving Vivado must be requested to run outside of the sandbox, otherwise they will not work.

## Objective

Prove the full Codex CLI LLM control loop on `vexriscv_re-place_2025.1` for three optimizer iterations.

Before running that benchmark, add one live-updated benchmark artifact file containing every LLM conversation turn: prompts and responses. Then run the Codex CLI benchmark. If the run logs or artifacts expose integration issues, fix the issues and rerun until the logs prove the Codex CLI planner path works as intended.

This prompt is responsible for:

- adding a live-updated LLM conversation artifact to benchmark outputs,
- running the real `llm-codex` benchmark path for three iterations on VexRiscv,
- inspecting the LLM conversation artifact and normal benchmark artifacts,
- fixing only real defects found by those logs,
- rerunning until the artifacts prove the full path works.

## Required Context

The intended LLM control flow is:

```text
runtime/controller gathers compact planner-boundary feature payloads
LLM returns one strict JSON intent
Python decodes and validates that intent
planner boundary turns valid action requests into PlannedAction
runtime loop executes the normal registered action path
```

The LLM must never communicate with the planner boundary directly. Python owns all calls to `FeatureGateway`, `ActionGateway`, `PlannerBoundaryDispatcher`, `ActionRegistry`, and the runtime loop. The LLM receives prompt text and strict JSON response schemas only.

The planner boundary remains the post-LLM validator/translator. The runtime loop remains the executor. Recipes remain the only owners of Vivado physopt Tcl. Do not add any path where an LLM can emit arbitrary Tcl, generated Tcl, checkpoint paths, direct checkpoint mutation, arbitrary Vivado path groups, arbitrary RapidWright edits, or action IDs outside `ActionRegistry`.

The Codex CLI backend must be treated as a restricted text model, not as another coding agent:

- run it in a newly created empty temp directory,
- do not use this repository as cwd,
- do not mount or copy the repo,
- pass all context as prompt text/stdin or a prompt file,
- disable shell/network/tools/edit permission if the installed CLI exposes those controls,
- use low reasoning effort by default,
- enforce a hard timeout,
- kill the process tree on timeout,
- parse stdout only,
- treat non-JSON stdout as an invalid LLM response.

Every optimizer iteration starts a fresh LLM agent. No conversational memory should be reused across optimizer iterations. If the LLM requests extra features within one iteration, that one short conversation may continue until it chooses an action or stops. After a recipe is selected and executed, the next optimizer iteration starts a fresh agent with a fresh prompt and structured previous-attempt history.

Prompt payload expectations:

- use compact planner-boundary feature payloads,
- include global features,
- include a compact path-group ID line, not the full `list_path_groups` payload,
- include the most-critical group,
- include most-critical route pressure,
- include overlap summary,
- include compact previous attempts,
- include legal response schemas,
- include remaining time budget / last-attempt warning when applicable,
- do not paste `planner_boundary_get_all_features.json` into the model.

Temporary WNS targets are optimizer-aggressiveness hints, not final timing truth. Metrics shown after a run must remain absolute to the restored original constraints. Do not add Vivado or RapidWright calls solely for prompt history; use already collected measurement, candidate, provenance, and planner trace data.

Runtime policy expectations:

- `runtime.run_wall_time_limit_sec` default is `5400`,
- `runtime.no_promotion_attempt_limit` default is `5`,
- these are general runtime policy values, not LLM-only values,
- no-promotion stopping is based on executed candidate attempts since last promoted Fmax improvement,
- rejected/no-design-change candidates count,
- feature-only requests do not count,
- promotions reset the counter.

## Add The Live LLM Conversation Artifact First

Before the live benchmark, add an artifact file to each benchmark scenario output:

```text
artifacts/llm_conversations.jsonl
```

Use JSONL so the file can be updated live and remains useful if the run crashes or the Codex CLI hangs. Append and flush records immediately. Do not wait until the end of the benchmark to write the conversations.

The artifact must contain full prompt and response text for every LLM backend call made by the scenario. A simple schema is enough, but include enough context to debug the run:

```json
{
  "schema_version": 1,
  "event": "prompt",
  "timestamp_utc": "2026-06-03T00:00:00Z",
  "benchmark_id": "vexriscv_re-place_2025.1",
  "scenario_id": "llm_codex",
  "iteration_index": 0,
  "conversation_id": "iter_0000",
  "turn_index": 0,
  "feature_request_round": 0,
  "backend": "codex",
  "prompt_sha256": "...",
  "prompt": "full prompt text"
}
```

```json
{
  "schema_version": 1,
  "event": "response",
  "timestamp_utc": "2026-06-03T00:00:10Z",
  "benchmark_id": "vexriscv_re-place_2025.1",
  "scenario_id": "llm_codex",
  "iteration_index": 0,
  "conversation_id": "iter_0000",
  "turn_index": 0,
  "feature_request_round": 0,
  "backend": "codex",
  "response_sha256": "...",
  "raw_response": "{\"kind\":\"choose_physopt\",...}",
  "duration_sec": 10.2,
  "exit_status": 0,
  "decoded_intent": {
    "kind": "choose_physopt"
  },
  "error": null
}
```

If decoding or backend execution fails, still write a response/error record with `raw_response` when available and a clear `error` field. The artifact may contain full prompts and responses because it is a benchmark/debug artifact, but normal compact planner records should continue using hashes/paths instead of dumping full prompt text inline.

Likely implementation locations:

- `tools/benchmark/paths.py`: add the scenario path for `artifacts/llm_conversations.jsonl`, or use `artifact_root / "llm_conversations.jsonl"` consistently.
- `tools/benchmark/runtime_bridge.py`: pass a conversation artifact writer/path into `LlmPlanner` when benchmark diagnostics are active.
- `src/fpl26_agent/planning/llm_planner.py`: emit prompt and response/error records around each backend call.
- `src/fpl26_agent/llm/` helper module if a tiny reusable writer keeps the planner clean.
- `tools/benchmark/artifacts.py`: include the conversation artifact path in summary/planner trace if useful.
- `docs/artifacts.md` and `docs/benchmarking.md`: document the new artifact if behavior changes user-visible outputs.

Keep this implementation small. Do not build a large tracing framework. Do not duplicate existing planner trace records unless needed for live full prompt/response inspection.

## Scope

Likely files to inspect:

- `src/fpl26_agent/planning/llm_planner.py`: backend-call loop, feature request rounds, trace shape.
- `src/fpl26_agent/llm/clients.py`: Codex CLI backend behavior, timeout, stdout parsing, error handling.
- `src/fpl26_agent/llm/schemas.py`: decoded intent shape for artifact records.
- `src/fpl26_agent/llm/prompt_builder.py`: prompt text and prompt metadata/hash helpers if present.
- `tools/benchmark/run_recipe_portfolio_benchmark.py`: CLI flags and planner mode.
- `tools/benchmark/manifest.py`: scenario/run settings.
- `tools/benchmark/runtime_bridge.py`: `LlmPlanner` construction and scenario runtime context.
- `tools/benchmark/paths.py`: scenario output paths.
- `tools/benchmark/artifacts.py`: summary and planner trace artifact plumbing.
- `docs/benchmarking.md`, `docs/artifacts.md`, `docs/planning.md`, `docs/runtime_loop.md`: update only where user-facing behavior changes.

Out of scope:

- adding tests under `tests/`,
- adding OpenRouter,
- changing physopt action semantics or recipes unless the live run exposes a real bug in current intended behavior,
- changing DCP loading,
- bypassing `ActionGateway`, `ActionRegistry`, or the promotion gate,
- moving live LLM behavior into `tools/benchmark/boundary_controller.py`,
- weakening validation to make an invalid Codex response pass.

If Codex CLI is unavailable, do not silently switch to manual backend and call the proof successful. Report it as an environment blocker after verifying the error is clear. The intended proof for this prompt is `llm-codex`.

## Benchmark Command

After adding the conversation artifact and running compile checks, run the real benchmark outside the sandbox:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py `
  --runtime loop `
  --planner llm-codex `
  --scenarios policy `
  --filter vexriscv_re-place_2025.1 `
  --max-dcps 1 `
  --max-iterations 3 `
  --compile-worker always
```

Do not use `tools\benchmark\benchmark_manifest.example.yaml` for this final Codex CLI proof unless it has been changed to contain a dedicated LLM scenario. The example manifest defines its own scenarios and run settings; in the current benchmark runner, manifest scenario planners/settings can override the CLI planner and iteration intent. For this proof the LLM must choose the action, so use a CLI-selected planner scenario with no forced `action_id`, such as `--scenarios policy`.

If the benchmark runner supports a diagnostics/debug profile flag, use the benchmark/debug profile so full LLM prompt/response artifacts are enabled. Do not change the command to a different DCP unless VexRiscv is unavailable; if that happens, stop and report the blocker rather than substituting a weaker proof.

## Inspect And Fix Loop

After each run, inspect:

- `artifacts/llm_conversations.jsonl`
- `planner_trace.jsonl`
- `summary.json`
- `summary.md`
- `candidates.jsonl`
- `metrics_before.json`
- `metrics_after.json`
- `logs/timeline.md`
- recipe/provenance artifacts under `artifacts/`

The logs must prove:

- three optimizer iterations were attempted unless a legitimate runtime stop condition fired first,
- Codex CLI was the backend for every LLM call,
- every LLM call wrote a prompt record before the backend call,
- every LLM call wrote a response or error record after the backend call,
- the prompt includes compact global/group/route-pressure/overlap/previous-attempt/schema/time-budget context,
- responses are strict JSON objects from the allowed union,
- decoded intents are recorded,
- planner-boundary validation accepted valid actions or rejected invalid responses cleanly,
- registered physopt actions executed through the normal runtime path,
- candidates reached the promotion gate and were promoted or rejected there,
- temporary WNS provenance records effective value/source when used,
- global/local after-timing remains absolute to restored original constraints,
- no Codex CLI process has repository tool/edit authority.

If any issue appears in the logs, fix the smallest owning module and rerun the same three-iteration VexRiscv command. Continue until the artifacts prove the intended behavior or until a true external blocker remains.

Promotion is not required. A rejected candidate is acceptable if it reached the normal promotion gate and artifacts explain the reason.

## Verification

Run compile before live benchmark and after any code changes:

```powershell
python -m compileall -q src\fpl26_agent tools\benchmark
```

Do not add or edit files under `tests/`.

Do not delete or weaken checks merely to make the benchmark pass. A check may be rewritten only when it asserts behavior that intentionally changed and the rewritten check provides equivalent or better coverage.

## Completion Criteria

Finish only after:

- `artifacts/llm_conversations.jsonl` is implemented and updated live during benchmark execution,
- `python -m compileall -q src\fpl26_agent tools\benchmark` passes,
- the three-iteration `llm-codex` VexRiscv benchmark has been run outside the sandbox,
- any issues found in logs have been fixed and the benchmark rerun,
- the final run artifacts prove Codex CLI backend calls, prompt/response capture, JSON decoding, planner-boundary validation, runtime action execution, promotion-gate outcome, temporary WNS provenance when used, and restored absolute timing metrics,
- no prompt-related regressions remain unexplained,
- no stale TODOs or unused fallback code remain in changed paths,
- no `tests/` files are added or edited,
- relevant docs are updated if user-visible artifact or command behavior changed,
- the final response lists commands run, exact output artifact paths inspected, what issues were found/fixed, and what remains intentionally deferred or blocked.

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
