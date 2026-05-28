Prompt 5

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Introduce the first `features/path_groups/` stage-wrapper package and route the production feature extraction path through it, without changing path-group behavior, generated Tcl behavior, artifacts, or runtime physopt semantics.

This prompt corresponds to Phase 5 in:

```text
docs/restructure_plan/implementation_plan.md
```

Phase 5 is an ownership split only. Add wrapper modules around existing seed-pool export, RapidWright branch extraction, and generated path-group Tcl rendering/resolution. Then update `features/extraction.py` to call the wrappers.

Do not split clustering, anchor resolution, RapidWright enrichment, derived evidence, runtime measurement, provider/cache behavior, planner boundary modules, diagnostics policy, Java services, JSON schemas, or LLM client work in this prompt.

## Required Reading

Read these files before changing code:

- `AGENTS.md`
  - Repository operating rules, runtime invariants, benchmark expectations, docs policy, artifact retention rules, and real-tool benchmark requirements.
- `docs/restructure_plan/implementation_plan.md`
  - Use Phase 5 as this prompt's implementation boundary and acceptance criteria.
- `docs/restructure_plan/context.md`
  - Overall restructure context. For this prompt, focus on design principles, lazy path-group stage graph, target `features/path_groups/` module shape, ownership targets for `vivado_timing.py`, `path_group_branch_extraction.py`, `vivado_path_groups.py`, and the non-goals.
- `docs/restructure_plan/current_state_inventory.md`
  - Phase 0 baseline and caller inventory. If this file is missing, the prompt sequence is out of order; stop and report that Phase 0 has not been completed.
- Existing Phase 1 through Phase 4 code:
  - `src/fpl26_agent/features/core/`
  - `src/fpl26_agent/features/views/`
  - `src/fpl26_agent/features/artifacts/`
  - If prior phase modules are missing, the prompt sequence is out of order; stop and report which prior phase is missing.

Inspect these current implementation files only as needed:

- `src/fpl26_agent/features/extraction.py`
  - Current path-group stage sequence in `extract_feature_evidence(...)`, especially calls to `export_path_group_seed_pool(...)`, `extract_path_group_seed_branches(...)`, `build_lazy_path_groups_with_anchor_resolution(...)`, `render_generated_path_groups_tcl(...)`, and `cheap_resolve_generated_path_groups(...)`.
- `src/fpl26_agent/features/vivado_timing.py`
  - Existing `export_path_group_seed_pool(...)`, `VivadoPathGroupSeedPoolExport`, `PATH_GROUP_SEED_POOL_EXPORT_SCHEMA`, `PATH_GROUP_SEED_POOL_MODE`, `PATH_GROUP_SEED_POOL_SIZE_DEFAULT`, and `PATH_GROUP_SEED_POOL_NWORST_DEFAULT`.
- `src/fpl26_agent/features/path_group_branch_extraction.py`
  - Existing `extract_path_group_seed_branches(...)`, `build_path_group_branch_extraction_payload(...)`, `validate_path_group_branch_extraction_report(...)`, `PathGroupBranchExtractionReport`, and `PATH_GROUP_BRANCH_EXTRACTION_SCHEMA`.
- `src/fpl26_agent/features/vivado_path_groups.py`
  - Existing `render_generated_path_group_tcl(...)`, `render_generated_path_groups_tcl(...)`, `cheap_resolve_generated_path_groups(...)`, generated Tcl/resolution dataclasses, schema constants, and resolution parser.
- `src/fpl26_agent/features/path_group_anchor_resolution.py`
  - Read only to understand the current anchor/clustering call boundary. Do not split it in this prompt.
- `src/fpl26_agent/features/path_group_creation.py`
  - Read only to understand current `PathGroupBranchClustering`, group IDs, group kinds, metadata, and `MAX_GROUP_WIDTH`/`N_GROUPS`. Do not split it in this prompt.
- `src/fpl26_agent/features/contracts.py`
  - Current artifact filenames for generated group snapshots, generated Tcl, and Tcl resolution.
- Relevant tests:
  - `tests/unit/test_feature_snapshot_pipeline.py`
  - `tests/unit/test_path_group_branch_extraction.py`
  - `tests/unit/test_path_group_tcl_generation.py`
  - `tests/unit/test_vivado_path_group_resolution.py`
  - `tests/unit/test_path_group_seed_clustering_checkpoint.py`
  - `tests/unit/test_physopt_portfolio.py`
  - `tests/unit/test_runtime_loop_fake.py`
- Benchmark entry points:
  - `tools/benchmark/run_recipe_portfolio_benchmark.py`
  - `tools/benchmark/manifest.py`
  - `tools/benchmark/runtime_bridge.py`

Useful optional references:

- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Legacy developer/stage harness. Editing it is allowed only to test this behavior or collect focused verification output, and must not add new production requirements or break other benchmark functionality.
- `docs/architecture.md`, `docs/runtime_loop.md`, `docs/action_registry.md`, `docs/benchmarking.md`, `docs/testing.md`, `docs/artifacts.md`
  - Current production docs if a focused question arises.

Do not inspect broad historical docs or legacy implementation notes unless a focused failure requires it. Do not edit `docs/legacy*`, `docs/api_refs`, `docs/sources`, `tools/phase6`, or `tools/phase7`.

## Context

The restructure plan is a boundary cleanup, not an algorithm rewrite. Preserve:

- current path-group creation semantics,
- current Vivado and RapidWright evidence semantics,
- current physopt recipe behavior,
- current `ActionRegistry` and promotion-gate authority,
- current checkpoint/lifecycle ownership model,
- current contest-clock Fmax calculation,
- current benchmark ability to exercise production behavior.

`src/fpl26_agent/features/extraction.py` currently owns too many responsibilities:

- live Vivado and RapidWright orchestration,
- feature-stage sequencing,
- path-group stage sequencing,
- feature snapshot construction,
- artifact assembly,
- bundle validation,
- final feature/planning matrix creation,
- runtime measurement support.

Phase 5 only introduces path-group stage wrapper ownership. `features/extraction.py` remains the compatibility pipeline and continues to own the overall sequence for now.

The target module shape includes:

```text
src/fpl26_agent/features/path_groups/
  service.py           # path-group orchestration facade
  seed_pool.py         # failing seed-pool export wrapper
  branch_extraction.py # branch extraction stage wrapper
  anchor_resolution.py # later prompt, not this one
  clustering.py        # later prompt, not this one
  generated_tcl.py     # generated Tcl rendering and resolution wrapper
```

The relevant lazy stage graph from `context.md` is:

```text
seed_pool
  -> branch_extraction
  -> anchor_resolution
  -> path_groups
  -> generated_tcl
  -> tcl_resolution

path_groups + generated_tcl + tcl_resolution
  -> runtime_scope[group_ids]
```

This prompt establishes wrapper seams for:

- `seed_pool`,
- `branch_extraction`,
- `generated_tcl`,
- `tcl_resolution`.

Anchor resolution and path-group creation still call the current monolithic modules directly. Later phases split those modules.

## Current Behavior To Preserve

The production path currently does this inside `extract_feature_evidence(...)`:

```text
export_failing_seed_pool timed operation
  -> vivado_timing.export_path_group_seed_pool(...)

extract_path_group_branches timed operation
  -> path_group_branch_extraction.extract_path_group_seed_branches(...)

build_path_groups_with_anchor_resolution timed operation
  -> path_group_anchor_resolution.build_lazy_path_groups_with_anchor_resolution(...)

render_generated_path_group_tcl timed operation
  -> vivado_path_groups.render_generated_path_groups_tcl(...)

resolve_generated_path_group_tcl timed operation
  -> vivado_path_groups.cheap_resolve_generated_path_groups(...)
```

Preserve the timed operation names unless a focused test proves they have already intentionally changed in earlier phases:

```text
export_failing_seed_pool
extract_path_group_branches
build_path_groups_with_anchor_resolution
render_generated_path_group_tcl
resolve_generated_path_group_tcl
```

Preserve all current schemas, dataclass return types, artifact payload shapes, generated group IDs, group kinds, generated metadata, width caps, fallback behavior, and generated Tcl text semantics.

Generated Tcl remains runtime-critical. The runtime must still receive generated create/cleanup Tcl through existing validated structures, and physopt must still resolve generated candidate groups such as `PG_AUTO_0`.

## Required Behavior

### New path-group package

Create the package if it does not exist:

```text
src/fpl26_agent/features/path_groups/__init__.py
src/fpl26_agent/features/path_groups/service.py
src/fpl26_agent/features/path_groups/seed_pool.py
src/fpl26_agent/features/path_groups/branch_extraction.py
src/fpl26_agent/features/path_groups/generated_tcl.py
```

Keep these modules small and dependency-light. They should wrap existing behavior, not duplicate or rewrite it.

Do not move code out of the existing modules yet. Public imports from existing modules must continue to work.

### `seed_pool.py`

Add a wrapper around `features.vivado_timing.export_path_group_seed_pool(...)`.

Use a clear stage-owned function name. For example:

```python
def export_failing_seed_pool(...) -> VivadoPathGroupSeedPoolExport:
    return export_path_group_seed_pool(...)
```

Required behavior:

- Accept the same inputs currently passed by `features/extraction.py`.
- Forward all limit/config parameters unchanged:
  - `seed_pool_size`
  - `seed_pool_nworst`
  - `timing_path_max_ordered_pins`
  - `timing_path_max_ordered_cells`
  - `timing_path_max_branch_records`
  - `timing_path_branch_pair_scan_limit`
  - `timing_path_segment_fallback_limit`
- Return `VivadoPathGroupSeedPoolExport`.
- Re-export only the constants/types needed by callers if that keeps imports clean.
- Do not change Vivado Tcl query behavior, parser behavior, path IDs, path ordering, slack filtering, unique-pin behavior, or seed-pool artifact shape.

### `branch_extraction.py`

Add a wrapper around `features.path_group_branch_extraction.extract_path_group_seed_branches(...)`.

Use a clear stage-owned function name. For example:

```python
def extract_path_group_branches(...) -> PathGroupBranchExtractionReport:
    return extract_path_group_seed_branches(...)
```

Required behavior:

- Accept the same inputs currently passed by `features/extraction.py`.
- Forward checkpoint identity, seed-pool export, RapidWright worker, and branch extraction caps unchanged.
- Return `PathGroupBranchExtractionReport`.
- Preserve RapidWright RPC payload construction, empty-report fallback, validation, schema versions, unresolved segment classification, and report shape.
- Do not change Java worker protocol payloads or outputs.

### `generated_tcl.py`

Add wrappers around current generated Tcl helpers from `features.vivado_path_groups`.

Required wrappers should cover:

- single-group rendering via `render_generated_path_group_tcl(...)`,
- all-group export via `render_generated_path_groups_tcl(...)`,
- cheap Vivado resolution via `cheap_resolve_generated_path_groups(...)`.

Use names that make the stage ownership clear while keeping compatibility simple. Examples:

```python
def render_generated_tcl(...) -> GeneratedPathGroupTclExport: ...
def resolve_generated_tcl(...) -> GeneratedPathGroupResolutionExport: ...
```

or re-export the existing function names from the new module. Choose the smallest clean API, but make `features/extraction.py` import from `features.path_groups.generated_tcl`.

Required behavior:

- Preserve generated group names such as `PG_AUTO_<zero_based_index>`.
- Preserve generated Tcl text byte-for-byte where practical.
- Preserve from/to/through object handling and no-through fallback behavior.
- Preserve generated Tcl schema and resolution schema.
- Preserve cheap resolution Tcl request behavior.
- Preserve `GeneratedPathGroupTclExport` and `GeneratedPathGroupResolutionExport` return semantics.
- Do not hide raw generated Tcl behind diagnostics policy in this prompt.
- Do not introduce runtime-scope view behavior; that belongs to later provider/view phases.

### `service.py`

Add a thin facade only if it helps centralize the wrappers. Good options are:

```python
@dataclass(frozen=True)
class PathGroupStageServices:
    ...
```

or small delegating functions that call the three wrapper modules.

Keep `service.py` intentionally modest:

- It may compose seed-pool, branch-extraction, and generated-Tcl wrappers.
- It must not move anchor resolution or clustering logic.
- It must not become a new full feature provider.
- It must not write artifacts.
- It must not introduce caching.
- It must not create new diagnostics policy.

If a facade would add indirection without value, keep it as a minimal explicit module that exports the current stage functions for later provider work.

### `features/extraction.py` routing

Update `features/extraction.py` so the production extraction path reaches these stages through the new wrappers:

- seed-pool export through `features.path_groups.seed_pool`,
- branch extraction through `features.path_groups.branch_extraction`,
- generated Tcl rendering and resolution through `features.path_groups.generated_tcl`.

Keep these direct current calls in place for later phases:

- `build_branch_anchor_candidates(...)`,
- `build_lazy_path_groups_with_anchor_resolution(...)`,
- current path-group creation/clustering types and constants.

Required behavior:

- `extract_feature_evidence(...)` public return shape remains unchanged.
- `FeatureEvidenceExtractionResult` fields remain unchanged.
- Artifact names and payloads remain unchanged.
- Validation order remains unchanged.
- Timed operation labels remain unchanged.
- No new logs, timers, raw dumps, Java dumps, or debug artifacts are added.
- No DCP loading, checkpoint lifecycle, session management, runtime loop, action schema, recipe, promotion gate, or measurement behavior changes.

## Likely Files To Change

Expected changes should be limited to:

- `src/fpl26_agent/features/path_groups/__init__.py`
- `src/fpl26_agent/features/path_groups/service.py`
- `src/fpl26_agent/features/path_groups/seed_pool.py`
- `src/fpl26_agent/features/path_groups/branch_extraction.py`
- `src/fpl26_agent/features/path_groups/generated_tcl.py`
- `src/fpl26_agent/features/extraction.py`
- focused tests such as `tests/unit/test_path_group_stage_wrappers.py`
- focused updates to `tests/unit/test_feature_snapshot_pipeline.py` if the current source-string assertion needs to become a wrapper-routing assertion

Do not edit DCP loading, checkpoint lifecycle, `runtime/loop.py`, `runtime/measurement.py`, actions, recipes, sessions, Java worker code, benchmark control flow, or production docs unless a focused Phase 5 test proves a tiny compatibility adjustment is required.

Any additional file change must be justified in the final response and must remain strictly tied to Phase 5.

## Testing Requirements

Add focused tests for the wrapper boundary.

Minimum test coverage:

- The seed-pool wrapper delegates to `vivado_timing.export_path_group_seed_pool(...)` with all arguments unchanged.
- The branch-extraction wrapper delegates to `path_group_branch_extraction.extract_path_group_seed_branches(...)` with all arguments unchanged.
- The generated-Tcl wrapper delegates to `vivado_path_groups.render_generated_path_groups_tcl(...)` and `vivado_path_groups.cheap_resolve_generated_path_groups(...)` with arguments unchanged.
- Wrapper return values are the same objects or equivalent dataclass payloads returned by the underlying functions.
- `features/extraction.py` imports and calls the new wrappers for seed-pool export, branch extraction, generated Tcl rendering, and cheap Tcl resolution.
- Existing public imports from `vivado_timing.py`, `path_group_branch_extraction.py`, and `vivado_path_groups.py` still work.
- Generated group snapshots, generated Tcl artifacts, and Tcl resolution artifacts remain compatible.
- Runtime physopt tests still resolve generated candidate groups correctly.
- No clustering, anchor ranking, or fallback behavior changes.

Prefer behavior-level delegation tests using monkeypatching or lightweight fake objects over source-string-only tests. If `tests/unit/test_feature_snapshot_pipeline.py` currently asserts on `inspect.getsource(...)`, replace or supplement that assertion with focused evidence that the new wrappers are on the extraction path.

Run focused wrapper tests:

```powershell
python -m pytest tests\unit\test_path_group_stage_wrappers.py -q
```

Run feature path-group compatibility tests:

```powershell
python -m pytest `
  tests\unit\test_feature_snapshot_pipeline.py `
  tests\unit\test_path_group_branch_extraction.py `
  tests\unit\test_path_group_tcl_generation.py `
  tests\unit\test_vivado_path_group_resolution.py `
  tests\unit\test_path_group_seed_clustering_checkpoint.py `
  tests\unit\test_path_group_anchor_resolution.py `
  tests\unit\test_path_group_branch_clustering.py `
  tests\unit\test_path_group_object_fallback.py `
  -q
```

Run runtime physopt compatibility tests:

```powershell
python -m pytest `
  tests\unit\test_physopt_portfolio.py `
  tests\unit\test_runtime_loop_fake.py `
  -q
```

Run compile checks for the touched package:

```powershell
python -m compileall -q src\fpl26_agent\features
```

Do not run the full suite unless a focused failure indicates broader fallout.

## Lightweight Benchmark Requirement

Because this prompt must not change production path-group behavior or generated Tcl/runtime scope behavior, run a small general benchmark feature-only smoke after tests pass.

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
  --output-dir "tools\benchmark\outputs\restructure_phase5_dry_run_$stamp" `
  --work-dir "tools\benchmark\_work\restructure_phase5_dry_run_$stamp"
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
  --output-dir "tools\benchmark\outputs\restructure_phase5_feature_only_$stamp" `
  --work-dir "tools\benchmark\_work\restructure_phase5_feature_only_$stamp"
```

Use `vexriscv_re-place_2025.1` if `amd_mini-isp_2025.1` is unavailable.

Real Vivado/RapidWright benchmark runs must be requested outside the sandbox. If real tools or DCPs are unavailable, document the environment blocker. Do not claim real-tool proof from dry runs.

Inspect and summarize:

- benchmark exit status,
- aggregate `control_loop_benchmark.json`,
- Markdown summary,
- scenario `summary.json`,
- scenario timeline operation names include the existing path-group operation labels,
- final metrics,
- `stop_reason == measure_only`,
- zero candidates,
- no physopt attempt during `feature_extraction`,
- generated group snapshot artifact is present and compatible,
- `path_group_generated_tcl.json` is present and compatible,
- `path_group_tcl_resolution.json` is present and compatible,
- generated candidate group IDs still use `PG_AUTO_<zero_based_index>`,
- generated Tcl/resolution status fields remain compatible,
- no new default debug dumps or raw tool payloads were added.

Also run or preserve a small runtime physopt check. At minimum, the unit tests above must prove generated candidate groups still resolve in physopt. If the environment and time allow a real one-iteration physopt smoke, use a small DCP and request outside-sandbox execution:

```powershell
$stamp = Get-Date -Format "yyyyMMddTHHmmss"
python tools\benchmark\run_recipe_portfolio_benchmark.py `
  --filter amd_mini-isp_2025.1 `
  --max-dcps 1 `
  --max-iterations 1 `
  --compile-worker auto `
  --scenarios physopt.runtime `
  --runtime loop `
  --planner scripted `
  --output-dir "tools\benchmark\outputs\restructure_phase5_physopt_smoke_$stamp" `
  --work-dir "tools\benchmark\_work\restructure_phase5_physopt_smoke_$stamp"
```

Regression indicators:

- extraction still calls old seed-pool, branch extraction, or generated-Tcl modules directly for stages this prompt should wrap,
- wrapper APIs mutate or reinterpret arguments,
- generated group snapshot changes unexpectedly,
- generated Tcl text changes unexpectedly,
- Tcl resolution artifact shape or statuses change unexpectedly,
- `PG_AUTO_*` naming changes,
- path-group clustering, anchor ranking, or fallback behavior changes,
- runtime physopt can no longer resolve generated candidate groups,
- feature-only benchmark no longer reaches `measure_only`,
- candidates are produced during `feature_extraction`,
- artifacts are renamed or missing,
- new raw Tcl/debug/worker dumps appear in production defaults.

## Failure Handling

Do not delete, skip, or weaken failing tests or benchmark validations merely to make Phase 5 pass.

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

Benchmark failures must be investigated. Do not ignore failures that affect wrapper routing, generated group artifacts, generated Tcl artifacts, Tcl resolution artifacts, runtime physopt path-group resolution, feature extraction control flow, benchmark scenario parsing, or existing production behavior.

## Out Of Scope

Do not implement later phases:

- no path-group creation split,
- no anchor resolution split,
- no RapidWright enrichment split,
- no derived evidence split,
- no artifact writer changes beyond using the existing Phase 4 boundary as needed,
- no runtime-scope view,
- no `FeatureProvider`,
- no provider integration into `extract_feature_evidence(...)`,
- no `MeasurementProvider`,
- no cache storage,
- no planner boundary modules,
- no action gateway,
- no diagnostics policy,
- no gating of existing artifacts,
- no runtime loop migration,
- no Java split,
- no compatibility-wrapper removal,
- no LLM JSON schemas,
- no LLM client integration.

Do not touch DCP loading, checkpoint ownership, promotion gate semantics, path-group clustering decisions, path-group membership, anchor ranking, generated Tcl semantics, Vivado Tcl behavior, RapidWright evidence semantics, action schemas, recipes, sessions, or benchmark control flow.

Code changes should stay as small as possible while keeping the new path-group stage boundary clean and modular. Do not add logs, timers, raw dumps, or debug artifacts. Do not bypass established contracts in the repo. This prompt must stay limited to path-group stage wrappers and extraction routing through them.

Editing the feature extraction benchmark is allowed only to test this behavior or collect focused verification output, and only if it does not break other benchmark functionality. Do not add new production requirements to the legacy feature extraction benchmark.

## Internet And Documentation

Internet use is allowed whenever useful, but this prompt should be implementable from local code and docs. If you rely on external API behavior for Vivado Tcl, RapidWright worker protocol, generated artifact formats, command-line benchmark behavior, serialization, or Python standard library behavior, verify it against authoritative documentation and mention the source in the final response.

Prefer local current docs first:

- `docs/architecture.md`
- `docs/runtime_loop.md`
- `docs/action_registry.md`
- `docs/benchmarking.md`
- `docs/testing.md`
- `docs/artifacts.md`

Do not rely on memory for external APIs or tool behavior.

## Completion Criteria

You may finish only when:

- `features/path_groups/seed_pool.py`, `branch_extraction.py`, `generated_tcl.py`, and `service.py` exist and are importable,
- `features/extraction.py` routes seed-pool export, branch extraction, generated Tcl rendering, and cheap Tcl resolution through the new wrappers,
- existing public imports from old modules still work,
- path-group anchor and clustering logic have not been moved,
- generated group snapshots remain compatible,
- generated Tcl artifacts remain compatible,
- Tcl resolution artifacts remain compatible,
- runtime physopt still resolves generated candidate groups,
- no clustering, anchor ranking, fallback, DCP loading, checkpoint, action, recipe, or runtime behavior changed,
- changes are limited to necessary Phase 5 files or clearly justified,
- focused wrapper tests pass,
- feature path-group compatibility tests pass,
- runtime physopt compatibility tests pass,
- compile checks pass,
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