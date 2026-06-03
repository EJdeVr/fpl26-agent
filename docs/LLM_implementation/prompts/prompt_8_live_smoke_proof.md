Prompt 8

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

Benchmarks involving Vivado must be requested to run outside of the sandbox, otherwise they will not work.

## Objective

Prove the LLM planner path end to end on a real small DCP without adding files under the `tests/` suite.

This prompt is primarily a live smoke-proof prompt. It may make small, scoped code or benchmark fixes only when the smoke exposes a bug in the LLM integration from earlier chunks. Do not turn this into a broader refactor.

The proof must show:

- the benchmark can select an LLM planner backend,
- Vivado and RapidWright start on a real small DCP,
- the LLM prompt contains the required compact planning context,
- the manual or Codex backend response decodes,
- the planner boundary validates the selected physopt action,
- the runtime executes the registered action path,
- the candidate reaches the normal promotion gate and is promoted or rejected there,
- summary, candidate, planner trace, and recipe/provenance artifacts are written,
- temporary WNS provenance records effective value/source when used,
- global and local after-timing remain in original absolute constraint sense after any temporary constraint is restored.

## Required Context

The intended LLM control flow is:

```text
runtime/controller gathers compact planner-boundary feature payloads
LLM returns one strict JSON intent
Python decodes and validates that intent
planner boundary turns valid action requests into PlannedAction
runtime loop executes the normal registered action path
```

The LLM must never communicate with the planner boundary directly. Python owns all calls to `FeatureGateway`, `ActionGateway`, `PlannerBoundaryDispatcher`, `ActionRegistry`, and the runtime loop. The LLM receives no method authority, only prompt text and strict JSON response schemas.

The planner boundary remains the post-LLM validator/translator. The runtime loop remains the executor. Recipes remain the only owners of Vivado physopt Tcl. Do not add any path where an LLM can emit arbitrary Tcl, generated Tcl, checkpoint paths, direct checkpoint mutation, arbitrary Vivado path groups, arbitrary RapidWright edits, or action IDs outside `ActionRegistry`.

The LLM implementation should already support:

- `physopt.design`, via `choose_physopt`
- `physopt.directive`, via `choose_physopt_directive`
- `request_more_features`, bounded by config
- `stop`

`physopt.directive` and `physopt.design` are intentionally separate because directive mode does not mix with option/path-group args.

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

## Scope

Likely files to inspect:

- `tools/benchmark/run_recipe_portfolio_benchmark.py`: current benchmark CLI flags and planner mode selection.
- `tools/benchmark/manifest.py`: manifest planner/runtime scenario settings.
- `tools/benchmark/runtime_bridge.py`: runtime planner construction and benchmark result flow.
- `tools/benchmark/artifacts.py`: `summary`, `candidates`, `planner_trace`, and artifact serialization.
- `tools/benchmark/paths.py`: scenario output/artifact locations.
- `src/fpl26_agent/planning/llm_planner.py`: expected trace shape and decision flow.
- `src/fpl26_agent/llm/clients.py`: manual/Codex backend behavior.
- `src/fpl26_agent/llm/schemas.py`: valid strict JSON response objects.
- physopt recipe/provenance modules if artifact inspection reveals temporary WNS or recipe provenance is missing.

Likely docs to consult only if you change behavior:

- `docs/benchmarking.md`
- `docs/planning.md`
- `docs/runtime_loop.md`
- `docs/artifacts.md`

Keep changes narrowly scoped to defects that block this live proof. If the benchmark already works, do not edit code. If you must change additional files, explain why each change is necessary.

Out of scope:

- adding tests under `tests/`,
- adding OpenRouter,
- redesigning prompt building, schemas, planner boundary requests, physopt actions, recipes, DCP loading, promotion gate behavior, or Vivado session logic,
- moving live LLM logic into `tools/benchmark/boundary_controller.py`,
- weakening validation so a bad LLM response can pass,
- deleting failing checks or benchmark validations merely to make the run pass.

## Live Smoke Commands

First run compile:

```powershell
python -m compileall -q src\fpl26_agent tools\benchmark
```

Then run a dry benchmark parse/selection smoke if useful to confirm the LLM planner mode is available without launching Vivado:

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

Run the real manual-backend smoke outside the sandbox so Vivado and Java/RapidWright can start:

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

When prompted, return a scoped physopt action:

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

Also prove the directive action path with a small live smoke. Use the same VexRiscv DCP unless runtime is prohibitive; otherwise use another small benchmark such as `amd_mini-isp_2025.1` and explain the choice. The manual response should be:

```json
{
  "kind": "choose_physopt_directive",
  "directive": "Explore",
  "temporary_setup_wns_target_ns": -0.5,
  "rationale": "Try a broad Explore pass on the small design."
}
```

If the Codex CLI backend is available, run a trivial non-Vivado smoke proving it can return or record one strict JSON response. If the CLI is unavailable, verify the error is clear and actionable. Do not use Codex CLI as another coding agent sharing this repo; it must run through the restricted backend behavior from the earlier implementation.

## Artifact Inspection

For each live run, inspect the latest scenario output under:

```text
tools/benchmark/outputs/<run_id>/<benchmark_id>/<scenario_id>/
```

Required artifacts to inspect:

- `summary.json`
- `summary.md`
- `candidates.jsonl`
- `planner_trace.jsonl`
- `metrics_before.json`
- `metrics_after.json`
- `logs/timeline.md`
- recipe/provenance artifacts under `artifacts/`
- any LLM prompt/response artifacts written by benchmark/debug diagnostics

Confirm these invariants:

- the prompt includes global features, compact group ID line, most-critical group, most-critical route pressure, overlap summary, previous attempts, legal schemas, and time budget,
- manual or Codex response decodes into the expected strict intent,
- planner boundary validation trace shows the selected action was accepted,
- the final planner decision chooses `physopt.design` for the scoped smoke and `physopt.directive` for the directive smoke,
- runtime executes the registered physopt action path,
- candidate outcome is recorded as promoted or rejected by the normal promotion gate,
- temporary WNS provenance records the effective value and source when `temporary_setup_wns_target_ns` is used,
- after-timing/global/local metrics are absolute to the restored original constraints,
- no full prompt dump appears in normal compact records unless benchmark/debug artifact writing intentionally stores it as a separate artifact,
- deterministic `planner: boundary` scenarios are not routed through live LLM code.

Promotion is not required for success. A legitimate rejection is fine if the candidate reached the normal promotion gate and artifacts explain the outcome.

## Fix Policy

If a smoke fails, investigate it. Make the smallest clean fix that restores the intended contract.

Do not:

- bypass `ActionGateway` or `ActionRegistry`,
- bypass the promotion gate,
- skip Vivado/RapidWright validation to make the run pass,
- silently fallback from one backend to another,
- remove provenance or trace requirements,
- delete failing checks or benchmark validations.

A check may be rewritten only when it asserts behavior that intentionally changed and the rewritten check provides equivalent or better coverage. Explain any rewrite in the final response.

## Completion Criteria

Finish only after:

- `python -m compileall -q src\fpl26_agent tools\benchmark` passes,
- the real VexRiscv run starts Vivado and RapidWright outside the sandbox,
- the scoped `physopt.design` LLM path is proven on a live small DCP,
- the `physopt.directive` LLM path is proven on a live small DCP,
- manual or Codex backend response decoding is proven,
- planner boundary validation, runtime action execution, and promotion-gate outcome are visible in artifacts,
- temporary WNS effective value/source and restored absolute timing behavior are verified when temporary WNS is used,
- summary/candidate/planner trace/provenance artifacts have been inspected,
- any prompt-related regressions are fixed or clearly documented as blockers,
- no stale TODOs or unused fallback code remain in changed paths,
- no `tests/` files are added or edited,
- the final response summarizes commands run, artifact paths inspected, outcomes, any code changes made, and anything intentionally deferred.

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