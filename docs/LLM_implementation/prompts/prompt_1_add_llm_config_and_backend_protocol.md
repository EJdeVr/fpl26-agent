Prompt 1

First, read agents.md. Then rebuild the project context needed for this prompt,
assuming prior conversation context has been compacted or lost. Benchmarks
involving Vivado must be requested to run outside of the sandbox, otherwise
Vivado and Java/RapidWright will not start.

## Objective

Implement chunk 1 from `docs/LLM_implementation/implementation_plan.md`:

```text
Add LLM Config And Backend Protocol
```

This prompt creates the configuration and backend-client plumbing for later LLM
planner work. It must not change runtime optimizer behavior yet.

The backend seam must be independent from planning so Codex CLI, manual input,
and a future OpenRouter backend can be swapped without changing
planner-boundary logic.

## Scope

This prompt is responsible for:

- adding `RuntimeConfig` and `LlmConfig` to `src/fpl26_agent/config.py`,
- adding `runtime:` and `llm:` defaults to `configs/default.yaml`,
- parsing and validating the new config sections,
- adding a new `src/fpl26_agent/llm/` package,
- adding `src/fpl26_agent/llm/clients.py`,
- defining `LlmBackend`, `LlmRequest`, and `LlmResponse`,
- implementing `ManualTerminalBackend`,
- implementing `CodexCliBackend` with strict process isolation and timeout
  handling,
- keeping the implementation small, modular, and easy to use from later
  planner code.

This prompt is intentionally out of scope for:

- LLM response schemas,
- intent decoding,
- prompt rendering,
- `LlmPlanner`,
- planner-boundary action translation,
- benchmark planner modes such as `llm-manual` or `llm-codex`,
- runtime budget enforcement,
- no-promotion stop enforcement,
- OpenRouter network calls,
- DCP loading,
- Vivado/RapidWright feature extraction,
- path-group creation,
- physopt action or recipe behavior.

Do not touch DCP loading, checkpoint ownership, path-group creation, Vivado
sessions, RapidWright sessions, physopt recipes, or planner-boundary action
semantics for this prompt. Do not bypass established repo contracts. Keep
changes limited to the files required for this prompt and justify any extra
file changes in the final response.

## Required Context To Read

Read these files before editing:

- `AGENTS.md`: current architecture, contest rules, runtime invariants, tooling
  and testing expectations.
- `docs/LLM_implementation/implementation_plan.md`: use only chunk 1 as the
  implementation boundary.
- `docs/LLM_implementation/context.md`: extract the config/backend requirements
  and preserve the relevant constraints.
- `src/fpl26_agent/config.py`: existing config dataclasses, YAML loader,
  validation helpers, benchmark override validation style.
- `configs/default.yaml`: default config shape.
- `src/fpl26_agent/runtime/context.py`: reference only. `RunBudget` already has
  `max_seconds`, but this prompt must not wire runtime enforcement.
- `src/fpl26_agent/planning/base.py`: reference only for later planner
  integration; do not implement planner integration here.
- `docs/planning.md`: verify the current statement about live LLM support and
  update only if this prompt makes it stale.
- `docs/benchmarking.md`: reference the dry-run benchmark command only; do not
  add new benchmark planner modes in this prompt.

Use `rg` for additional targeted searches if needed. Do not inspect broad
historical directories or old prompts unless a current file points there.

Internet usage is allowed if it helps verify exact Codex CLI behavior. Do not
rely on memory for external CLI flags. Prefer official or upstream
documentation, installed `codex --help`, or authoritative examples. If exact
Codex CLI flags are not available in the environment, keep the backend
implementation conservative and make failures explicit.

## Current Behavior

There is currently no live LLM backend package.

`src/fpl26_agent/config.py` currently has:

- `PathConfig`,
- `ResourceConfig`,
- `VivadoConfig`,
- `RwWorkerConfig`,
- `FeatureExtractionConfig`,
- `PolicyThresholds`,
- `LoggingConfig`,
- `AgentConfig`.

`AgentConfig` currently does not expose `runtime` or `llm`.

`configs/default.yaml` currently has:

```yaml
schema_version: 1
contest_clock: clk_fpl26contest
paths: ...
resources: ...
vivado: ...
rw_worker: ...
feature_extraction: ...
policy: ...
logging: ...
```

`RunBudget` already supports:

```python
RunBudget.start(max_iterations=..., max_seconds=...)
```

but `RunContext.from_config(...)` currently calls it without `max_seconds`.
Do not change that behavior in this prompt. Runtime budget wiring belongs to a
later chunk.

## Desired Post-Implementation Behavior

`load_config()` should return an `AgentConfig` with:

```text
config.runtime
config.llm
```

The default YAML should include:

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

`runtime.run_wall_time_limit_sec` and `runtime.no_promotion_attempt_limit` are
general runtime limits, not LLM-specific limits. They must be parsed and
validated now, but not enforced yet.

Expected config validation:

- `runtime.run_wall_time_limit_sec`: positive integer, default `5400`.
- `runtime.no_promotion_attempt_limit`: positive integer, default `5`.
- `llm.enabled`: boolean, default `false`.
- `llm.backend`: string enum for currently implemented backends. Use
  `manual` and `codex` for now.
- `llm.debug`: boolean, default `false`.
- `llm.prompt_timeout_sec`: positive integer, default `120`.
- `llm.codex_cli_executable`: non-empty string, default `codex`.
- `llm.codex_reasoning_effort`: non-empty string, default `low`.
- `llm.max_feature_request_rounds_per_iteration`: positive integer, default
  `1`.

Prefer optional-section parsing style consistent with existing config helpers:
missing `runtime:` and missing `llm:` should still load with the defaults
above unless the repo's config discipline clearly requires explicit sections.
The default YAML should include the sections either way.

Update `AgentConfig.to_dict()` only if such a method exists or is added for a
local pattern. Do not add serialization methods solely for this prompt unless
needed by existing code. If another current `to_json_dict()` or diagnostics
path needs the new fields to avoid stale output, update it narrowly.

## LLM Backend Contract

Create:

```text
src/fpl26_agent/llm/__init__.py
src/fpl26_agent/llm/clients.py
```

Define a small protocol and dataclasses. A good target shape is:

```python
@dataclass(frozen=True)
class LlmRequest:
    prompt: str
    timeout_sec: int | float
    debug: bool = False
    reasoning_effort: str | None = None

@dataclass(frozen=True)
class LlmResponse:
    raw_text: str
    duration_sec: float
    backend_name: str
    exit_status: int | None = None
    failure_reason: str | None = None

class LlmBackend(Protocol):
    def complete(self, request: LlmRequest) -> LlmResponse: ...
```

You may adjust names or add tiny helper fields if that makes the implementation
cleaner, but keep the contract minimal. Do not add response JSON parsing or
intent schemas in this prompt.

Validation expectations:

- `LlmRequest.prompt` must be a string. Prefer requiring non-empty prompt text.
- `LlmRequest.timeout_sec` must be positive and finite.
- `LlmResponse.raw_text` must be a string.
- `duration_sec` must be non-negative.
- `backend_name` must be a non-empty string.
- `failure_reason` should be `None` on success and a clear compact string on
  expected backend failure.

If you add an exception class such as `LlmBackendError`, keep it local and
simple. Prefer returning `LlmResponse(failure_reason=...)` for expected backend
unavailability and process failures so later planner code can decide whether to
return `PlannerDecision.invalid(...)`.

## ManualTerminalBackend

Implement a manual backend that:

- prints or otherwise exposes the prompt,
- reads a model response from a human/operator,
- returns `LlmResponse(raw_text=<typed response>, backend_name="manual", ...)`,
- records duration,
- is smoke-testable without interactive input.

Make the backend injectable for local smoke checks. For example, allow
constructor arguments like:

```text
input_fn
output_fn
```

or another minimal equivalent so an inline Python smoke can provide a fake
response without blocking.

Do not parse JSON here. This backend returns raw text only.

## CodexCliBackend

Implement a Codex CLI backend that treats Codex as a restricted text model, not
as a coding agent with repository authority.

Requirements:

- run in a newly created empty temp directory,
- do not use the repo as cwd,
- do not mount or copy repo files,
- pass all context as prompt text through stdin or a single prompt file in the
  empty temp directory,
- request low reasoning effort by default,
- enforce a hard timeout,
- kill the process tree on timeout,
- capture stdout only as the model response,
- capture stderr only for compact failure diagnostics,
- treat non-zero exit status as a clear failed `LlmResponse`,
- delete the temp directory after the call unless preserving it is explicitly
  configured for debugging,
- do not contact OpenRouter or any remote API directly from Python in this
  prompt.

Verify the exact Codex CLI invocation before implementation when possible. Use
installed `codex --help`, official documentation, upstream source, or another
authoritative source. Do not invent flags from memory. If the exact command is
not verifiable in the environment, make the command assembly small and
localized so it is easy to change, and ensure a missing/failed Codex executable
returns a clear `failure_reason`.

Process cleanup must be cross-platform enough for this Windows workspace:

- On Windows, use a process-tree kill such as `taskkill /PID <pid> /T /F` after
  timeout.
- On POSIX, start a new session/process group and kill the process group after
  timeout.
- Use only the standard library unless you have a strong reason to add a
  dependency. Avoid adding dependencies for this prompt.

Do not give Codex CLI file-edit or shell authority through this backend if the
CLI supports disabling those capabilities. If the CLI does not expose a
verified flag for that in the current environment, rely on the empty cwd,
stdin/prompt-file-only context, timeout, and no repo-mounted files, and document
the limitation in code comments or final summary.

## OpenRouter

OpenRouter is out of scope for this prompt. Do not implement network calls.

It is acceptable to leave no OpenRouter class at all. If you add a tiny
placeholder, it must fail clearly and must not contact the network.

Remote contest LLM access is allowed only through OpenRouter with
`OPENROUTER_API_KEY`. No other remote LLM service should be added in this
prompt.

## Likely Files To Edit

Expected edits:

- `src/fpl26_agent/config.py`: add `RuntimeConfig`, `LlmConfig`, fields on
  `AgentConfig`, parsing, validation, defaults.
- `configs/default.yaml`: add `runtime:` and `llm:` sections.
- `src/fpl26_agent/llm/__init__.py`: export the small backend API.
- `src/fpl26_agent/llm/clients.py`: implement protocol, dataclasses, manual
  backend, Codex CLI backend.

Possible narrow edits:

- `docs/planning.md`: only if its statement that no live LLM client exists
  becomes stale after adding backend clients.
- `docs/LLM_implementation/context.md` or
  `docs/LLM_implementation/implementation_plan.md`: only if implementation
  reveals a necessary correction to the plan.

Do not edit `tools/benchmark/` unless a dry-run check reveals that config
loading is broken and the narrow fix belongs there. Editing benchmark tools is
allowed for validation/logging when necessary, but this prompt should not add
LLM planner modes.

## Deferred Behavior

Leave these for later prompts:

- JSON response schemas and strict intent decoding,
- prompt builder and prompt shape,
- previous-attempt summary,
- LLM planner implementation,
- planner-boundary feature/action dispatch from an LLM,
- runtime wall-clock budget enforcement,
- no-promotion stop enforcement,
- benchmark modes for `llm-manual` or `llm-codex`,
- live VexRiscv/amd_mini-isp Vivado benchmarks.

The new config values may be parsed and exposed, but no runtime behavior should
change yet.

## Verification

Do not add or edit files under the `tests/` suite for this prompt. Use narrow
prompt-specific checks instead.

Run:

```powershell
python -m compileall -q src\fpl26_agent tools\benchmark
```

Run a config-load smoke:

```powershell
python -c "from fpl26_agent.config import load_config; c=load_config(); print(c.runtime.run_wall_time_limit_sec, c.runtime.no_promotion_attempt_limit, c.llm.backend, c.llm.prompt_timeout_sec)"
```

Run a manual-backend noninteractive smoke with injected input/output. The exact
snippet may vary with your implementation, but it should prove that the manual
backend returns raw text without blocking, for example:

```powershell
python -c "from fpl26_agent.llm.clients import LlmRequest, ManualTerminalBackend; b=ManualTerminalBackend(input_fn=lambda prompt='': '{\"kind\":\"stop\",\"reason\":\"smoke\"}', output_fn=lambda text: None); r=b.complete(LlmRequest(prompt='hello', timeout_sec=5)); print(r.backend_name, r.raw_text)"
```

Run a Codex backend smoke that is safe if Codex CLI is unavailable. It should
either return raw text for a trivial prompt or return/raise a clear unavailable
or process-failed result. Do not require network access for this smoke. Do not
point the backend at the repo as cwd.

Run the benchmark dry-run to ensure config changes did not break the current
benchmark harness:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --dry-run
```

No live Vivado benchmark is required for this prompt because runtime behavior
is intentionally unchanged. If you choose to run any Vivado/RapidWright
benchmark anyway, request outside-sandbox execution and use a small DCP such as
`vexriscv_re-place_2025.1` or `amd_mini-isp_2025.1`.

Success means:

- compile passes,
- default config loads and exposes `config.runtime` and `config.llm`,
- manual backend can be smoke-tested without blocking,
- Codex backend failure mode is clear when the CLI is unavailable or exits
  non-zero,
- benchmark dry-run still passes,
- no runtime loop behavior has changed.

Regression examples:

- `load_config()` fails on existing default config,
- missing optional `runtime:` or `llm:` sections crash unexpectedly if defaults
  were intended,
- benchmark dry-run breaks,
- Codex backend runs from the repo root,
- Codex backend leaves child processes alive after timeout,
- manual backend cannot be smoke-tested without interactive input,
- code adds schema/prompt/planner behavior belonging to later chunks.

## Failure Handling

Do not delete failing checks or benchmark validations merely to make the run
pass. Investigate failures that affect this prompt's required behavior.

A check may be rewritten only when it asserts intentionally changed behavior,
the new behavior is documented, and the replacement gives equivalent or better
coverage. A check may be removed only when it is obsolete and the final summary
explains why.

If Codex CLI is not installed or its exact flags cannot be verified, do not
hand-wave it. Implement a clear failure path and report the limitation.

## Completion Criteria

Finish only when:

- the implementation for this prompt is complete,
- changes are limited to necessary files,
- all relevant context above has been respected,
- external CLI behavior used by `CodexCliBackend` has been verified or the
  uncertainty is safely isolated and reported,
- compile and config/backend smoke checks pass,
- benchmark dry-run passes,
- outputs/logs from the smoke checks have been inspected for correctness,
- no known prompt-related regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
- final response summarizes what changed, how it was verified, what external
  docs/help output were used, and what remains intentionally deferred.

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