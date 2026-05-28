Prompt 0

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Establish the production-code restructure baseline and produce a concise current-state inventory before any behavior-changing restructure begins.

This prompt corresponds to Phase 0 in:

```text
docs/restructure_plan/implementation_plan.md
```

Phase 0 is intentionally conservative. It should record the current behavior of the general benchmark, preserve or add narrow tests around the existing control-flow surfaces, and document the current direct callers of the key feature extraction and measurement entry points.

Do not move feature code, introduce `FeatureProvider`, add cache layers, split modules, change runtime control flow, or alter production behavior in this prompt. Later prompts own those migrations.

## Required Reading

Read these files before changing anything:

- `AGENTS.md`
  - Repository operating rules, current architecture, runtime invariants, benchmark expectations, checkpoint ownership, promotion authority, docs policy, and real-tool benchmark rules.
- `docs/restructure_plan/implementation_plan.md`
  - Use Phase 0 as the implementation boundary.
- `docs/restructure_plan/context.md`
  - Source context for the overall restructure. For this prompt, focus on the purpose, design principles, current-problem descriptions, target authority boundaries, benchmark compatibility, Phase 0 acceptance criteria, and non-goals.

Inspect these current code and test surfaces only as needed for the baseline/inventory:

- `src/fpl26_agent/features/extraction.py`
  - Current `extract_feature_evidence(...)`, `FeatureEvidenceExtractionResult`, `EvidenceFeatureSnapshot`, and `final_feature_matrix_from_snapshot(...)`.
- `src/fpl26_agent/features/llm_matrix.py`
  - Current final feature/planning matrix projection helpers.
- `src/fpl26_agent/runtime/measurement.py`
  - Current `measure_current_best(...)` behavior and its dependency on `extract_feature_evidence(...)`.
- `src/fpl26_agent/runtime/loop.py`
  - Current `run_optimizer_loop(...)`, `MEASURE_ONLY`, action execution, promotion/rejection, and measure-only behavior.
- `src/fpl26_agent/controller.py`
  - Current baseline harness caller of `measure_current_best(...)`.
- `tools/benchmark/run_recipe_portfolio_benchmark.py`
  - General benchmark CLI and scenario flags.
- `tools/benchmark/manifest.py`
  - `feature_extraction` scenario normalization and scenario contract.
- `tools/benchmark/runner.py`
  - Scenario iteration handling and benchmark output layout.
- `tools/benchmark/runtime_bridge.py`
  - General benchmark runtime-loop bridge, `feature_extraction` measure-only path, safety classification, and tool-call evidence.

Useful focused tests to inspect or extend only if needed:

- `tests/unit/test_measurement.py`
- `tests/unit/test_feature_snapshot_pipeline.py`
- `tests/golden/test_feature_snapshot_schema.py`
- `tests/golden/test_feature_snapshot_determinism.py`
- `tests/unit/test_runtime_loop_fake.py`
- `tests/unit/test_benchmark_manifest.py`
- `tests/unit/test_benchmark_runner.py`
- `tests/unit/test_benchmark_runtime_bridge.py`
- `tests/unit/test_physopt_portfolio.py`
- `tests/unit/test_equivalence.py`

Do not inspect historical docs under `docs/legacy*` unless a focused failure requires it. Do not edit `docs/legacy*`, `docs/api_refs`, `docs/sources`, `tools/phase6`, or `tools/phase7`.

## Context

The restructure plan is a boundary cleanup, not an algorithm rewrite. Preserve:

- current path-group creation semantics,
- current Vivado and RapidWright evidence semantics,
- current physopt recipe behavior,
- current `ActionRegistry` and promotion-gate authority,
- current checkpoint/lifecycle ownership model,
- current contest-clock Fmax calculation,
- current general benchmark ability to exercise production behavior.

The current code has several blurry boundaries that later phases will address:

- `features/extraction.py` is currently the internal bus for live Vivado/RapidWright orchestration, feature-stage sequencing, path-group stage sequencing, feature snapshot construction, artifact assembly, bundle validation, final feature/planning matrix creation, and runtime measurement support.
- The current planner-facing matrix is projected from a large feature snapshot that also carries verbose diagnostic/debug fields.
- Feature views are not yet separately requestable as global features, generated path-group index, most-critical group features, per-group features, pair overlap, overlap summary, and runtime scope.
- `runtime.measurement.measure_current_best(...)` currently calls full feature extraction. Later phases will separate cached design facts from planner attempt overlays, but this prompt must only document the current state.
- `runtime.loop.run_optimizer_loop(...)` owns the right control authority for action execution, candidate recording, promotion/rejection, rollback, and remeasurement. Do not change these semantics.
- `PlanningRequest` can still carry the full feature snapshot. Later prompts will introduce smaller planning views, not this prompt.
- `actions/physopt.py` still exposes internal/manual params such as `vivado_tcl` and `vivado_path_groups`. Later prompts will add a boundary-safe adapter, not this prompt.
- Diagnostics are currently scattered across feature, runtime, tool, and benchmark code. Later prompts will add policy/gating, not this prompt.

The runtime/controller owns execution. Feature and planner-boundary modules are future services, not execution authorities:

```text
RuntimeLoop
  -> MeasurementProvider / FeatureProvider
  -> PlannerBoundary / ActionGateway
  -> ActionRegistry
  -> Recipes
  -> Vivado / RapidWright sessions
```

External planner request path in the later architecture:

```text
PlannerBoundary
  -> FeatureProvider
  -> ActionGateway
       -> ActionRegistry
       -> RuntimeLoop execution path
```

Actual LLM JSON schemas, LLM client integration, prompt policy, `FeatureProvider`, `MeasurementProvider`, planner boundary modules, diagnostics policy, artifact writer movement, Java splitting, cache introduction, and compatibility-wrapper removal are all out of scope for this prompt.

## Required Phase 0 Behavior

Implement only the Phase 0 baseline and inventory work:

1. Record current general benchmark behavior for:
   - `feature_extraction`,
   - one `physopt.runtime` scenario.
2. Add or preserve narrow tests around:
   - current feature snapshots and final feature matrix behavior,
   - runtime loop behavior including `MEASURE_ONLY`,
   - physopt provenance/certificate behavior where relevant,
   - benchmark manifest/scenario parsing,
   - promotion/rejection behavior.
3. Produce a short module inventory mapping current callers of:
   - `extract_feature_evidence(...)`,
   - `measure_current_best(...)`,
   - `final_feature_matrix_from_snapshot(...)`,
   - `build_llm_feature_matrix(...)` and related final matrix projection helpers.
4. Avoid behavior-changing restructure. Code movement is out of scope.

The inventory should be concise and useful for later prompts. Prefer creating:

```text
docs/restructure_plan/current_state_inventory.md
```

The inventory should include:

- current commit or working-tree baseline identifier,
- direct production callers and important test/developer callers for the feature extraction entry points,
- current measurement data flow from runtime/baseline harness into `measure_current_best(...)`,
- current final feature matrix projection data flow,
- current general benchmark scenario behavior for `feature_extraction` and `physopt.runtime`,
- exact test commands run and their results,
- exact benchmark commands run and their output directories,
- short notes on outputs inspected and any suspicious behavior or blockers.

Do not turn the inventory into a broad architecture essay. It should be the baseline map future prompt agents can use before moving code.

## Likely Files To Change

Expected changes should be limited to:

- `docs/restructure_plan/current_state_inventory.md`
  - New Phase 0 inventory and baseline notes.
- Focused tests listed above
  - Only if current coverage is missing or needs a tiny baseline assertion.

Avoid production code changes. A tiny compatibility fix is allowed only if a focused baseline test or benchmark reveals an existing issue that blocks Phase 0 verification. If that happens, explain why the fix is necessary and keep it narrowly scoped.

Do not edit `docs/restructure_plan/context.md` or `docs/restructure_plan/implementation_plan.md` unless they are materially wrong for Phase 0. Do not edit benchmark behavior unless the general benchmark cannot run the required Phase 0 scenarios due to an existing bug.

## Suggested Inventory Commands

Use targeted `rg` commands to identify current callers. Exclude generated benchmark outputs so the inventory is not polluted by historical logs.

Example:

```powershell
rg -n "extract_feature_evidence\(|measure_current_best\(|final_feature_matrix_from_snapshot\(|build_llm_feature_matrix\(" `
  src tools tests `
  -g "*.py" `
  -g "!tools/feature_extraction/outputs/**" `
  -g "!tools/benchmark/outputs/**" `
  -g "!tools/benchmark/_work/**"
```

Also inspect the relevant function definitions directly rather than relying only on grep hits.

## Testing Requirements

Run focused tests that prove current baseline behavior is intact. Adjust only if file names have changed locally:

```powershell
python -m pytest `
  tests\unit\test_measurement.py `
  tests\unit\test_feature_snapshot_pipeline.py `
  tests\golden\test_feature_snapshot_schema.py `
  tests\golden\test_feature_snapshot_determinism.py `
  tests\unit\test_runtime_loop_fake.py `
  tests\unit\test_benchmark_manifest.py `
  tests\unit\test_benchmark_runner.py `
  tests\unit\test_benchmark_runtime_bridge.py `
  -q
```

If you touch physopt provenance/certificate tests, also run:

```powershell
python -m pytest tests\unit\test_physopt_portfolio.py tests\unit\test_equivalence.py -q
```

Do not run the full suite unless a focused failure indicates broader fallout.

## Lightweight Benchmark Requirements

Run the general benchmark in dry-run mode first to prove scenario parsing and artifact writing:

```powershell
$stamp = Get-Date -Format "yyyyMMddTHHmmss"
python tools\benchmark\run_recipe_portfolio_benchmark.py `
  --dry-run `
  --filter amd_mini-isp_2025.1 `
  --max-dcps 1 `
  --compile-worker never `
  --scenarios feature_extraction,physopt.runtime `
  --runtime loop `
  --planner scripted `
  --max-iterations 1 `
  --output-dir "tools\benchmark\outputs\restructure_phase0_dry_run_$stamp" `
  --work-dir "tools\benchmark\_work\restructure_phase0_dry_run_$stamp"
```

Then run the real feature-only benchmark on a small DCP:

```powershell
$stamp = Get-Date -Format "yyyyMMddTHHmmss"
python tools\benchmark\run_recipe_portfolio_benchmark.py `
  --filter amd_mini-isp_2025.1 `
  --max-dcps 1 `
  --compile-worker auto `
  --scenarios feature_extraction `
  --runtime loop `
  --planner null `
  --output-dir "tools\benchmark\outputs\restructure_phase0_feature_only_$stamp" `
  --work-dir "tools\benchmark\_work\restructure_phase0_feature_only_$stamp"
```

Then run one real physopt smoke:

```powershell
$stamp = Get-Date -Format "yyyyMMddTHHmmss"
python tools\benchmark\run_recipe_portfolio_benchmark.py `
  --filter amd_mini-isp_2025.1 `
  --max-dcps 1 `
  --compile-worker auto `
  --scenarios physopt.runtime `
  --runtime loop `
  --planner scripted `
  --max-iterations 1 `
  --output-dir "tools\benchmark\outputs\restructure_phase0_physopt_runtime_$stamp" `
  --work-dir "tools\benchmark\_work\restructure_phase0_physopt_runtime_$stamp"
```

Use `vexriscv_re-place_2025.1` instead if `amd_mini-isp_2025.1` is unavailable.

Real Vivado/RapidWright benchmark runs must be requested outside the sandbox. Do not replace real benchmark proof with dry runs unless the environment truly lacks tools or DCPs; document the blocker clearly.

Inspect and summarize:

- benchmark exit status,
- aggregate `control_loop_benchmark.json`,
- aggregate Markdown summary,
- scenario `summary.json` and `summary.md`,
- scenario timeline,
- event counts,
- final metrics,
- for `feature_extraction`: `stop_reason == measure_only`, zero candidates, no physopt attempt, normal measurement artifacts present,
- for `physopt.runtime`: action attempt recorded, runtime loop used normal action validation/execution, promotion/rejection outcome is coherent, recipe provenance/certificates are present when a candidate is produced.

Success means the benchmark proves current production control flow still works before the restructure begins.

## Failure Handling

Do not delete, skip, or weaken failing tests or benchmark validations merely to make Phase 0 pass.

A failing check should generally be preserved and the implementation fixed when it still represents intended behavior.

A check may be rewritten only when:

- it asserts behavior that has intentionally changed,
- the new intended behavior is documented,
- the rewritten check provides equivalent or better coverage,
- and the reason for the rewrite is explained.

A check may be removed only when:

- it is obsolete,
- it no longer corresponds to a valid requirement,
- replacement coverage exists where appropriate,
- and the final summary explains why removal was correct.

Benchmark failures must be investigated. Do not ignore failures that affect:

- `feature_extraction` scenario parsing,
- measure-only runtime loop behavior,
- feature snapshot construction,
- final feature matrix construction,
- `measure_current_best(...)`,
- `physopt.runtime` action validation/execution,
- promotion/rejection,
- recipe provenance/certificates,
- benchmark artifact writing.

## Out Of Scope

Do not implement later restructure phases:

- no `FeatureProvider`,
- no `MeasurementProvider`,
- no planner boundary modules,
- no cache layer,
- no artifact writer movement,
- no feature view module split,
- no path-group module split,
- no anchor resolution split,
- no Java service split,
- no diagnostics policy/gating,
- no runtime loop migration,
- no LLM schemas or LLM client work,
- no checkpoint lifecycle changes,
- no DCP loading changes,
- no promotion gate changes,
- no path-group clustering changes,
- no Vivado/RapidWright evidence semantic changes.

Code changes should stay as small as possible. Do not add broad logging, raw dumps, or convoluted diagnostic paths. Do not bypass established contracts in the repo. Production behavior should remain unchanged.

## Internet And Documentation

Internet use is allowed whenever useful. You may consult online documentation, upstream source references, API docs, tool manuals, issue trackers, examples, or other authoritative sources to verify benchmark command behavior, external tool behavior, or file-format details.

Prefer local current docs first:

- `docs/benchmarking.md`
- `docs/runtime_loop.md`
- `docs/planning.md`
- `docs/action_registry.md`
- `docs/artifacts.md`
- `docs/testing.md`

Do not rely on memory for external APIs or tool behavior. Mention any external sources used in the final response.

## Completion Criteria

You may finish only when:

- Phase 0 inventory exists and identifies all direct production callers of current feature extraction and measurement entry points,
- current feature extraction/final matrix data flow is documented,
- current benchmark `feature_extraction` and `physopt.runtime` behavior is recorded,
- no behavior-changing restructure has been introduced,
- changes are limited to Phase 0 files or are explicitly justified,
- focused tests pass,
- dry-run benchmark passes,
- real feature-only and physopt smoke benchmarks pass on a small DCP, or real tool/DCP blockers are investigated and documented,
- benchmark outputs/logs/artifacts are inspected for correctness,
- no prompt-related regressions remain unexplained,
- no stale TODOs remain in any changed code path,
- final response summarizes what changed, how it was verified, what sources/docs were used, and what remains intentionally deferred to later phases.

## Implementation guidance
Important implementation guidance:
MOST IMPORTANT: First of all keep code SIMPLE and MODULAR. Avoid enormous log dumps or convoluted code when easier/shorter code suffices

This prompt was generated with the assistance of an LLM. Treat it as authoritative guidance for the current implementation task, but do not treat every statement as absolute truth without applying engineering judgment. Your own engineering judgment is leading over the literal wording of this prompt when there is a clear conflict, ambiguity, or evidence from the codebase that the prompt is incomplete or slightly incorrect.

However, this does not give permission to invent broad reimplementations, expand the scope beyond the current seam without justification, or ignore established repository rules. Do not deviate from the rules, constraints, or workflows defined in AGENTS.md. Use judgment to implement the intended seam correctly, not to redesign unrelated systems.

Before doing any implementation work, check whether previous agents documented any deviations here:

docs/restructure_plan/implementation_deviations.md

If this file exists, read it and account for any relevant prior deviations before continuing. If it does not exist, create it only if you need to document a deviation yourself.

If you deviate from this prompt in any way, even for a justified reason, briefly document the deviation in:

docs/restructure_plan/implementation_deviations.md

The deviation note should be short but specific. It should explain what was changed or not followed, why the deviation was necessary, and what evidence supports the decision. Do this before continuing with implementation work that depends on the deviation, so future agents can understand the altered path.

Implement everything explicitly requested in this prompt. Do not treat any requested item as optional or defer it unless the prompt itself explicitly says otherwise.

In addition, if you identify missing behavior that is necessary for the feature extraction reimplementation to be correct, complete, or compatible with future seams, use your engineering judgment to decide whether to implement it now. If that behavior is not already implemented and is not specifically assigned to a later implementation stage, implement it as part of the current work rather than leaving a gap for future agents.

Do not leave required or necessary behavior unimplemented based on assumptions. If something appears necessary for the current seam, or necessary to prevent the current seam from becoming incomplete or inconsistent with later seams, and there is no explicit evidence that it belongs to a specific later stage, implement it now.

For additional context, consult the implementation overview for each seam here:

docs/restructure_plan/implementation_plan.md

If more context is needed, review the surrounding prompts here:

docs/restructure_plan/prompts

Use the current prompt, the implementation plan, the implementation deviations file, and the neighboring prompts together to determine the correct scope. However, do not use ambiguity as a reason to skip required work. Resolve reasonable ambiguities using the existing architecture, tests, benchmarks, implementation intent, and your engineering judgment.

You may edit the benchmark tool in any way you reasonably determine is necessary to support the current implementation. This includes adding extra log data, generating additional artifacts, fixing benchmark bugs, improving diagnostic output, or making the benchmark compatible with the new implementation changes. Benchmark edits should support verification and debugging; they should not hide failures, weaken correctness checks, or make incomplete implementations appear valid.

You may not stop until you are confident that everything that should be implemented up to this point is fully implemented. Do not allow uncertain, partial, placeholder, or “maybe later” implementations to propagate forward unless there is explicit evidence that the work is intentionally assigned to a specific later seam.

benchmark tool logs, artifacts, and test results must provide strong evidence that the current implementation is correct, complete, and functioning as intended. The implementation must not be considered complete if benchmark outputs contain suspicious or clearly invalid behavior, including but not limited to:

- Values that always appear to be zero without a valid explanation.
- Metrics, fields, or extraction paths that are only partially implemented.
- Edge cases or unresolved cases being collected into buckets and then ignored.
- Placeholder logic that makes benchmarks appear to pass without proving correctness.
- Silent failures, swallowed exceptions, or default values masking missing functionality.
- Artifacts that do not clearly demonstrate that the implementation works end-to-end.

Before ending the task, verify the implementation against the relevant tests, benchmarks, logs, and artifacts. Inspect outputs critically rather than assuming success from passing commands alone. Passing tests are not sufficient if the produced feature extraction outputs are obviously incomplete, degenerate, or inconsistent with the intended behavior.

Only finish once you are fully confident that the implementation for this seam is complete, correct, consistent with AGENTS.md, and supported by concrete evidence from the codebase, tests, benchmarks, logs, and generated artifacts.