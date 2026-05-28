Prompt 1

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Introduce the first production-code restructure primitives: core feature bundle types, lifecycle-derived feature design state, and deterministic fingerprint helpers.

This prompt corresponds to Phase 1 in:

```text
docs/restructure_plan/implementation_plan.md
```

This is a type/foundation seam only. It must not change feature extraction behavior, runtime behavior, benchmark control flow, artifact writing, final feature matrix output, path-group creation, Vivado/RapidWright evidence semantics, or promotion behavior.

## Required Reading

Read these files before changing code:

- `AGENTS.md`
  - Repository operating rules, runtime invariants, checkpoint lifecycle rules, benchmark expectations, docs policy, and real-tool benchmark requirements.
- `docs/restructure_plan/implementation_plan.md`
  - Use Phase 1 as this prompt's implementation boundary.
- `docs/restructure_plan/context.md`
  - Overall restructure context. For this prompt, focus on design principles, target module shape, lifecycle-aware design state, lazy stage graph as future context, Phase 1 acceptance criteria, and non-goals.
- `docs/restructure_plan/current_state_inventory.md`
  - Phase 0 baseline and caller inventory. If this file is missing, the prompt sequence is out of order; stop and report that Phase 0 has not been completed.

Inspect these current implementation files only as needed:

- `src/fpl26_agent/features/extraction.py`
  - Current `EvidenceFeatureSnapshot`, `FeatureEvidenceExtractionResult`, `FeatureEvidenceExtractionConfig`, and the exact stage-output fields the new bundle type should mirror.
- `src/fpl26_agent/types.py`
  - `CheckpointIdentity` and its `to_dict()` shape.
- `src/fpl26_agent/validation/checkpoint_lifecycle.py`
  - `CheckpointLifecycle`, `LifecycleSnapshot`, `feature_checkpoint_identity()`, `generation_id`, and clean-best lifecycle semantics.
- `src/fpl26_agent/config.py`
  - `FeatureExtractionConfig`, `PolicyThresholds`, and existing `to_dict()` methods useful for fingerprint tests.
- `src/fpl26_agent/features/contracts.py`
  - Schema version constants and artifact contract names that may be useful fingerprint inputs.

Useful focused tests to inspect or extend:

- `tests/unit/test_measurement.py`
- `tests/unit/test_feature_snapshot_pipeline.py`
- `tests/unit/test_runtime_loop_fake.py`
- Add a new focused test file such as `tests/unit/test_feature_core_types.py` for this prompt.

Do not inspect broad historical docs or legacy implementation notes unless a focused failure requires it. Do not edit `docs/legacy*`, `docs/api_refs`, `docs/sources`, `tools/phase6`, or `tools/phase7`.

## Context

The restructure plan is a boundary cleanup, not an algorithm rewrite. The current production code still uses:

- `features/extraction.py` as the main feature extraction orchestrator and artifact assembler,
- `runtime.measurement.measure_current_best(...)` as the current measurement entry point,
- full feature snapshots and final feature matrices as current planner-facing payloads,
- `runtime.loop.run_optimizer_loop(...)` as the control authority for execution, candidate recording, promotion/rejection, rollback, and remeasurement.

Later phases will add `FeatureProvider`, feature views, cache layers, artifact writer movement, measurement provider, planner boundary modules, diagnostics policy, and runtime migration. This prompt only creates foundational types and helper functions that later phases can use.

The target module shape from the restructure context includes:

```text
src/fpl26_agent/features/core/
  provider.py          # later prompt
  pipeline.py          # later prompt
  bundle.py            # this prompt: typed DesignEvidenceBundle and stage outputs
  cache.py             # later prompt
  design_state.py      # this prompt: lifecycle-derived FeatureDesignState and fingerprints
  validation.py        # later prompt
```

The lifecycle-aware design-state rule is important:

- Do not invent a parallel design-state authority.
- Feature cache identity must be derived from existing lifecycle/tool-state code.
- `CheckpointLifecycle` already tracks generation ID, durable best checkpoint, Vivado clean-best/candidate/unknown state, RapidWright clean-best/candidate/unknown state, current candidate handle, and checkpoint identity.
- Future feature cache identity should be derived from lifecycle, normally through `feature_checkpoint_identity()`.

The intended future shape is:

```python
@dataclass(frozen=True)
class FeatureDesignState:
    generation_id: int
    checkpoint: CheckpointIdentity
    target_clock: str
```

Construct it only from lifecycle/tool state:

```python
FeatureDesignState.from_lifecycle(
    lifecycle=tool_state.lifecycle,
    target_clock=context.contest_clock,
)
```

Stage keys later will include design state and deterministic stage/config/schema fingerprints:

```python
@dataclass(frozen=True)
class FeatureStageKey:
    design_state: FeatureDesignState
    stage: str
    config_fingerprint: str
    schema_version: str
    dependency_fingerprints: tuple[str, ...]
```

This prompt may define `FeatureStageKey` if it is useful and covered by tests, but it must not add an actual cache or alter runtime code. Cache behavior belongs to a later phase.

## Required Behavior

### Core package

Create the `src/fpl26_agent/features/core/` package if it does not exist.

Expected files:

- `src/fpl26_agent/features/core/__init__.py`
- `src/fpl26_agent/features/core/bundle.py`
- `src/fpl26_agent/features/core/design_state.py`

Keep the package small. Do not add provider, pipeline, cache, artifact writer, or validation modules in this prompt unless a tiny placeholder is unavoidable for imports. Prefer no placeholders.

### `DesignEvidenceBundle`

Add a frozen dataclass that mirrors the current stage outputs in `FeatureEvidenceExtractionResult` without changing `FeatureEvidenceExtractionResult` itself.

The bundle should include the current extraction result fields:

```text
feature_snapshot
artifacts
vivado_critical_path_export
path_group_seed_pool_export
path_group_branch_extraction_report
path_group_anchor_resolution
path_group_clustering
path_group_generated_tcl
path_group_tcl_resolution
path_group_seed_clustering_checkpoint
path_group_predicate_mapping_payload
rapidwright_mapping_report
rapidwright_enrichment_report
vivado_blocker_report
cross_group_context_diagnostics
derived_evidence_flags_diagnostics
operation_log
```

Use concrete type hints where they are easy and do not create import cycles. Use `Mapping[str, Any]` or `Any` for fields whose concrete imports would make the core package depend awkwardly on the old extraction module. Do not restructure extraction imports to satisfy typing.

Add a small compatibility constructor:

```python
DesignEvidenceBundle.from_extraction_result(result)
```

This should copy references/tuples into the bundle without mutating or transforming production data. It should not change `extract_feature_evidence(...)` return type.

Do not make `extract_feature_evidence(...)` return `DesignEvidenceBundle` yet. That belongs to later phases.

### `FeatureDesignState`

Add a frozen dataclass with:

```python
generation_id: int
checkpoint: CheckpointIdentity
target_clock: str
```

Required behavior:

- Construct from lifecycle through `from_lifecycle(lifecycle, target_clock)`.
- Use `lifecycle.generation_id` and `lifecycle.feature_checkpoint_identity()`.
- Reject missing/non-integer generation IDs with a clear error.
- Reject empty/non-string target clocks with a clear error.
- Propagate lifecycle errors from `feature_checkpoint_identity()` rather than silently falling back to `durable_best` or a raw path.
- Provide `to_dict()` with stable JSON-like content:

```python
{
    "generation_id": <int>,
    "checkpoint": checkpoint.to_dict(),
    "target_clock": <str>,
}
```

Do not add any new lifecycle behavior or modify `CheckpointLifecycle`.

### Fingerprint helpers

Add deterministic fingerprint helpers needed by later cache keys. Keep them general and small.

Required behavior:

- Stable fingerprints must be deterministic across equivalent mapping key orders.
- Support JSON-like values and common local objects:
  - mappings,
  - sequences/tuples,
  - frozen dataclasses,
  - objects with `to_dict()`,
  - `Path`,
  - enums,
  - primitive JSON scalar values.
- Use a deterministic serialization strategy such as sorted-key JSON with compact separators.
- Return a SHA-256 hex digest.
- Provide a helper for config/schema fingerprints, for example:

```python
stable_fingerprint(value: object) -> str
feature_config_fingerprint(value: object) -> str
schema_fingerprint(value: object) -> str
```

Local naming may differ if it is cleaner, but tests must show deterministic behavior.

Do not use fingerprints to change runtime behavior in this prompt.

## Likely Files To Change

Expected changes should be limited to:

- `src/fpl26_agent/features/core/__init__.py`
- `src/fpl26_agent/features/core/bundle.py`
- `src/fpl26_agent/features/core/design_state.py`
- `tests/unit/test_feature_core_types.py`

You may update `src/fpl26_agent/features/__init__.py` only if exposing the new core types there is clearly useful and does not create import cycles. It is acceptable to leave imports under `fpl26_agent.features.core`.

Any additional file change must be justified in the final response and must remain strictly tied to Phase 1.

## Testing Requirements

Add focused tests for:

- importing the new `fpl26_agent.features.core` package,
- `DesignEvidenceBundle.from_extraction_result(...)` preserving current extraction result fields,
- `FeatureDesignState.from_lifecycle(...)` using `feature_checkpoint_identity()` and lifecycle generation ID,
- `FeatureDesignState.from_lifecycle(...)` rejecting missing generation ID,
- `FeatureDesignState` rejecting empty target clock,
- fingerprint helpers producing the same digest for equivalent mappings with different key order,
- fingerprint helpers accepting dataclasses, `to_dict()` objects, `Path`, enums, tuples/lists, and config objects,
- changed config/schema input changing the digest.

Run focused tests:

```powershell
python -m pytest tests\unit\test_feature_core_types.py -q
```

Run compatibility tests proving existing behavior did not move:

```powershell
python -m pytest `
  tests\unit\test_feature_snapshot_pipeline.py `
  tests\unit\test_measurement.py `
  tests\unit\test_runtime_loop_fake.py `
  -q
```

Run compile checks for the touched package:

```powershell
python -m compileall -q src\fpl26_agent\features
```

Do not run the full unit suite unless a focused failure indicates broader fallout.

## Lightweight Benchmark Requirement

Because this prompt must not change production behavior, run a small general benchmark feature-only smoke after tests pass.

Dry-run first:

```powershell
$stamp = Get-Date -Format "yyyyMMddTHHmmss"
python tools\benchmark\run_recipe_portfolio_benchmark.py `
  --dry-run `
  --filter amd_mini-isp_2025.1 `
  --max-dcps 1 `
  --compile-worker never `
  --scenarios feature_extraction `
  --runtime loop `
  --planner null `
  --output-dir "tools\benchmark\outputs\restructure_phase1_dry_run_$stamp" `
  --work-dir "tools\benchmark\_work\restructure_phase1_dry_run_$stamp"
```

Then run the real feature-only benchmark:

```powershell
$stamp = Get-Date -Format "yyyyMMddTHHmmss"
python tools\benchmark\run_recipe_portfolio_benchmark.py `
  --filter amd_mini-isp_2025.1 `
  --max-dcps 1 `
  --compile-worker auto `
  --scenarios feature_extraction `
  --runtime loop `
  --planner null `
  --output-dir "tools\benchmark\outputs\restructure_phase1_feature_only_$stamp" `
  --work-dir "tools\benchmark\_work\restructure_phase1_feature_only_$stamp"
```

Use `vexriscv_re-place_2025.1` if `amd_mini-isp_2025.1` is unavailable.

Real Vivado/RapidWright benchmark runs must be requested outside the sandbox. If real tools or DCPs are unavailable, document the environment blocker. Do not claim real-tool proof from dry runs.

Inspect and summarize:

- benchmark exit status,
- aggregate `control_loop_benchmark.json`,
- Markdown summary,
- scenario `summary.json`,
- scenario timeline,
- event counts,
- final metrics,
- `stop_reason == measure_only`,
- zero candidates,
- no physopt attempt,
- normal feature measurement artifacts still present.

Regression indicators:

- feature-only benchmark no longer reaches `measure_only`,
- candidates are produced during `feature_extraction`,
- feature snapshot/final matrix artifacts change unexpectedly,
- measurement calls legacy critical-path fallback queries,
- runtime loop promotion/rejection behavior changes,
- new core imports create circular import failures.

## Failure Handling

Do not delete, skip, or weaken failing tests or benchmark validations merely to make Phase 1 pass.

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

Benchmark failures must be investigated. Do not ignore failures that affect imports, feature snapshots, measurement, runtime measure-only behavior, artifact writing, benchmark scenario parsing, or existing production control flow.

## Out Of Scope

Do not implement later phases:

- no `FeatureProvider`,
- no provider integration into `extract_feature_evidence(...)`,
- no `MeasurementProvider`,
- no cache storage,
- no feature view module split,
- no artifact writer movement,
- no path-group stage wrappers,
- no path-group creation split,
- no anchor resolution split,
- no enrichment split,
- no planner boundary modules,
- no diagnostics policy,
- no runtime loop migration,
- no Java split,
- no compatibility-wrapper removal,
- no LLM schemas or LLM client integration.

Do not touch DCP loading, checkpoint ownership, promotion gate semantics, path-group clustering, Vivado Tcl behavior, RapidWright evidence semantics, action schemas, recipes, or benchmark control flow.

Code changes should stay as small as possible while keeping the new core types clean and modular. Do not add logs, timers, raw dumps, or debug artifacts.

## Internet And Documentation

Internet use is allowed whenever useful, but this prompt should be implementable from local code and docs. If you rely on external API behavior for hashing, serialization, dataclass handling, or Python standard library behavior, verify it against authoritative documentation and mention the source in the final response.

Prefer local current docs first:

- `docs/runtime_loop.md`
- `docs/planning.md`
- `docs/benchmarking.md`
- `docs/artifacts.md`
- `docs/testing.md`

## Completion Criteria

You may finish only when:

- `features/core` exists and exposes the new core types without circular imports,
- `DesignEvidenceBundle` mirrors current extraction stage outputs,
- `FeatureDesignState` is lifecycle-derived through `feature_checkpoint_identity()`,
- fingerprint helpers are deterministic and covered by tests,
- existing extraction, measurement, and runtime loop behavior remains unchanged,
- changes are limited to the necessary Phase 1 files or clearly justified,
- focused tests pass,
- dry-run benchmark passes,
- real feature-only benchmark passes on a small DCP, or real tool/DCP blockers are investigated and documented,
- benchmark outputs/logs/artifacts have been inspected for correctness,
- no known prompt-related regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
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