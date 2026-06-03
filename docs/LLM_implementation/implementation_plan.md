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