Prompt 7

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Split `src/fpl26_agent/features/path_group_anchor_resolution.py` into cohesive path-group anchor modules while preserving lazy anchor ranking, emit-through resolution behavior, selected anchors, unresolved/non-routed/disconnected classification, fallback reasons, generated group behavior, and production output size.

This prompt corresponds to Phase 7 in:

```text
docs/restructure_plan/implementation_plan.md
```

Phase 7 is a move/split cleanup only. It should separate candidate construction, resolver interaction, selected-anchor summaries, and diagnostics projection. It must keep `features/path_group_anchor_resolution.py` as a compatibility facade or update imports in one controlled pass with the old public surface preserved.

Do not split RapidWright enrichment, generated Tcl rendering, runtime measurement, provider/cache behavior, planner boundary modules, diagnostics policy, Java services, JSON schemas, or LLM client work in this prompt.

## Required Reading

Read these files before changing code:

- `AGENTS.md`
  - Repository operating rules, runtime invariants, benchmark expectations, docs policy, artifact retention rules, and real-tool benchmark requirements.
- `docs/restructure_plan/implementation_plan.md`
  - Use Phase 7 as this prompt's implementation boundary and acceptance criteria.
- `docs/restructure_plan/context.md`
  - Overall restructure context. For this prompt, focus on design principles, lazy path-group stage graph, target `features/path_groups/` module shape, ownership target for `features/path_group_anchor_resolution.py`, production feature summaries, diagnostics discipline, and non-goals.
- `docs/restructure_plan/current_state_inventory.md`
  - Phase 0 baseline and caller inventory. If this file is missing, the prompt sequence is out of order; stop and report that Phase 0 has not been completed.
- Existing Phase 1 through Phase 6 code:
  - `src/fpl26_agent/features/core/`
  - `src/fpl26_agent/features/views/`
  - `src/fpl26_agent/features/artifacts/`
  - `src/fpl26_agent/features/path_groups/seed_pool.py`
  - `src/fpl26_agent/features/path_groups/branch_extraction.py`
  - `src/fpl26_agent/features/path_groups/generated_tcl.py`
  - `src/fpl26_agent/features/path_groups/models.py`
  - `src/fpl26_agent/features/path_groups/clustering.py`
  - `src/fpl26_agent/features/path_groups/serialization.py`
  - `src/fpl26_agent/features/path_groups/validation.py`
  - If prior phase modules are missing, the prompt sequence is out of order; stop and report which prior phase is missing.

Inspect these current implementation files only as needed:

- `src/fpl26_agent/features/path_group_anchor_resolution.py`
  - Current constants, public dataclasses, candidate construction, lazy ranking, Vivado emit-through resolver interaction, eager anchor-resolution builder, selected-anchor summary payloads, diagnostics payloads, validation helpers, and `__all__`.
- `src/fpl26_agent/features/path_groups/`
  - Existing wrapper and path-group creation modules from Phases 5 and 6. Use their public imports instead of reintroducing old ownership.
- `src/fpl26_agent/features/path_group_creation.py`
  - Compatibility facade from Phase 6. Use only as needed for old import compatibility.
- `src/fpl26_agent/features/path_group_branch_extraction.py`
  - Branch extraction report schema and unresolved branch segment semantics that feed anchor candidates.
- `src/fpl26_agent/features/extraction.py`
  - Current production extraction imports and calls to `build_branch_anchor_candidates(...)` and `build_lazy_path_groups_with_anchor_resolution(...)`.
- `src/fpl26_agent/features/vivado_path_groups.py`
  - Downstream generated Tcl expectations for clustered and exact-fallback groups.
- `src/fpl26_agent/recipes/physopt_portfolio.py`
  - Runtime physopt validation of generated candidate groups, generated Tcl, and path-group resolution.
- `src/fpl26_agent/sessions/vivado_session.py`
  - Current Vivado session API used by emit-through resolution. Do not alter session behavior unless a tiny import-only compatibility change is required.
- Relevant tests:
  - `tests/unit/test_path_group_anchor_resolution.py`
  - `tests/unit/test_path_group_branch_extraction.py`
  - `tests/unit/test_path_group_branch_clustering.py`
  - `tests/unit/test_path_group_object_fallback.py`
  - `tests/unit/test_path_group_tcl_generation.py`
  - `tests/unit/test_vivado_path_group_resolution.py`
  - `tests/unit/test_path_group_seed_clustering_checkpoint.py`
  - `tests/unit/test_feature_snapshot_pipeline.py`
  - `tests/unit/test_physopt_portfolio.py`
- Benchmark entry points:
  - `tools/benchmark/run_recipe_portfolio_benchmark.py`
  - `tools/benchmark/manifest.py`
  - `tools/benchmark/runtime_bridge.py`

Useful optional references:

- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Legacy developer/stage harness with direct `path_group_anchor_resolution` imports and producer strings. Editing it is allowed only to test this behavior or collect focused verification output, and must not add new production requirements or break other benchmark functionality.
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

The current `path_group_anchor_resolution.py` combines:

- branch-anchor candidate construction from seed-pool and RapidWright branch evidence,
- emit-through candidate generation and preference ordering,
- Vivado emit-through resolver request rendering and response parsing,
- eager anchor-resolution artifact assembly,
- overlap-first lazy anchor/emit-through ranking,
- selected-anchor summaries,
- path-group artifact construction for lazy resolution,
- lazy diagnostics and resolution diagnostics,
- primitive validation helpers,
- compatibility exports.

The target ownership from `context.md` is:

```text
src/fpl26_agent/features/path_groups/
  anchor_candidates.py # candidate construction
  anchor_resolution.py # resolver interaction and lazy/eager resolution orchestration
  anchor_diagnostics.py# selected-anchor summaries and diagnostics projection
```

The exact internal placement can shift if dependency cycles make a slightly different split cleaner. If you add a tiny extra module such as `emit_resolution.py` or `anchor_models.py`, keep it narrow and justify it in the final response. Do not create a broad new provider or stage framework in this prompt.

The relevant lazy stage graph is:

```text
seed_pool
  -> branch_extraction
  -> anchor_resolution
  -> path_groups
  -> generated_tcl
  -> tcl_resolution
```

This prompt owns only the `anchor_resolution` stage internals. It must not change seed-pool export, branch extraction, path-group clustering decisions, generated Tcl, or Tcl resolution behavior.

## Current Public API To Preserve

Keep old imports from `fpl26_agent.features.path_group_anchor_resolution` working unless you update every direct caller in one controlled pass and still leave a compatibility facade.

The current public constants include:

```text
ANCHOR_KIND_BRANCH_SIGNATURE
ANCHOR_KIND_NET_SEGMENT
ANCHOR_KIND_NODE
ANCHOR_KIND_PIP
EMIT_THROUGH_RESOLUTION_EXPORT_RECORD_PREFIX
EMIT_THROUGH_RESOLUTION_RECORD_PREFIX
EMIT_THROUGH_RESOLUTION_SCHEMA
EMIT_THROUGH_STATUS_AMBIGUOUS
EMIT_THROUGH_STATUS_RESOLVED
EMIT_THROUGH_STATUS_UNRESOLVED
PATH_GROUP_ANCHOR_RESOLUTION_ARTIFACT
PATH_GROUP_ANCHOR_RESOLUTION_SCHEMA
```

Keep these current values stable:

```text
PATH_GROUP_ANCHOR_RESOLUTION_SCHEMA = "path_group_anchor_resolution_v1"
PATH_GROUP_ANCHOR_RESOLUTION_ARTIFACT = "path_group_anchor_resolution.json"
PATH_GROUP_ANCHOR_RESOLUTION_SOURCE = "Prompt 2 seed pool + Prompt 3 RapidWright branch extraction + Vivado emit-through resolution"
EMIT_THROUGH_RESOLUTION_RECORD_PREFIX = "FPL26_FEATURE_EMIT_THROUGH_RESOLUTION"
EMIT_THROUGH_RESOLUTION_EXPORT_RECORD_PREFIX = "FPL26_FEATURE_EMIT_THROUGH_RESOLUTION_EXPORT"
EMIT_THROUGH_RESOLUTION_SCHEMA = "vivado_emit_through_resolution_v1"
EMIT_THROUGH_RESOLUTION_SOURCE = "Vivado get_pins/get_nets/get_cells"
TCL_RECORD_SCHEMA_VERSION = 1
EMIT_THROUGH_STATUS_RESOLVED = "resolved"
EMIT_THROUGH_STATUS_UNRESOLVED = "unresolved"
EMIT_THROUGH_STATUS_AMBIGUOUS = "ambiguous"
EMIT_THROUGH_CANDIDATE_POLICY = "same_segment_sink_pin_then_source_pin_then_net_then_sink_cell_then_source_cell"
LAZY_EMIT_THROUGH_BATCH_SIZE = 16
LAZY_ANCHOR_RESOLUTION_SOURCE = "Prompt 2 seed pool + Prompt 3 RapidWright branch extraction + overlap-first lazy Vivado emit-through resolution"
```

The current public classes must remain import-compatible:

```text
BranchAnchorCandidate
EmitThroughCandidate
EmitThroughResolutionExport
EmitThroughResolutionRecord
LazyPathGroupResolutionResult
PathGroupAnchorResolutionError
PathGroupBranchAnchorResolution
```

The current public functions must remain import-compatible:

```text
build_branch_anchor_candidates
build_lazy_path_groups_with_anchor_resolution
build_path_group_anchor_resolution
empty_emit_through_resolution_export
parse_emit_through_resolution_output
resolve_branch_anchor_emit_throughs
resolve_emit_through_candidates
resolve_emit_through_candidate_requests
```

Keep the legacy `__all__` complete and accurate.

## Required Behavior

### Module split

Create or extend these Phase 7 modules:

```text
src/fpl26_agent/features/path_groups/anchor_candidates.py
src/fpl26_agent/features/path_groups/anchor_resolution.py
src/fpl26_agent/features/path_groups/anchor_diagnostics.py
```

Suggested ownership:

- `anchor_candidates.py`
  - `EmitThroughCandidate`,
  - `BranchAnchorCandidate`,
  - anchor-kind order/sort metadata,
  - `build_branch_anchor_candidates(...)`,
  - anchor ID/hash construction,
  - branch signature and net-segment resource construction,
  - same-segment emit-through candidate construction and preference ordering.
- `anchor_resolution.py`
  - `LazyPathGroupResolutionResult`,
  - `EmitThroughResolutionRecord`,
  - `EmitThroughResolutionExport`,
  - `PathGroupBranchAnchorResolution`,
  - `resolve_branch_anchor_emit_throughs(...)`,
  - `resolve_emit_through_candidates(...)`,
  - `resolve_emit_through_candidate_requests(...)`,
  - `parse_emit_through_resolution_output(...)`,
  - `empty_emit_through_resolution_export()`,
  - `build_path_group_anchor_resolution(...)`,
  - `build_lazy_path_groups_with_anchor_resolution(...)`,
  - lazy pair ranking and batch resolution orchestration.
- `anchor_diagnostics.py`
  - selected-anchor summary/projection helpers,
  - lazy-resolution diagnostics payload construction,
  - compact artifact diagnostics helpers,
  - no new bulky dumps.

If putting all dataclasses in one module avoids cycles, that is acceptable, but the ownership split must still be clear.

### Compatibility facade

Keep `src/fpl26_agent/features/path_group_anchor_resolution.py` as a compatibility module.

Recommended shape:

```python
from fpl26_agent.features.path_groups.anchor_candidates import ...
from fpl26_agent.features.path_groups.anchor_resolution import ...
from fpl26_agent.features.path_groups.anchor_diagnostics import ...

__all__ = [...]
```

The old module may contain only imports and `__all__` after the split, or a few compatibility aliases if needed. It should not keep a second copy of the implementation.

Downstream code may continue importing from `fpl26_agent.features.path_group_anchor_resolution`. If you update downstream imports to the new modules, do it in one controlled pass and keep the legacy module working for tests, runtime, benchmarks, and compatibility.

### Candidate construction preservation

Preserve current branch-anchor candidate behavior:

- Resolved branch segments create deterministic PIP, node, branch-signature, and net-segment anchors.
- Unresolved branch segments do not create anchors.
- `anchor_instance_id` remains stable and matches current `pga_<10 hex chars>` behavior.
- Anchor ordering remains stable when branch report segment order changes.
- `anchor_key`, `resource_name`, `resource_names`, `resource_order`, branch PIP/node counts, net PIP count, and path rank metadata remain unchanged.
- Emit-through candidates remain same-segment and preference ordered:
  - timing sink pin,
  - timing source pin,
  - segment net,
  - sink pin cell,
  - source pin cell.
- Getter mapping remains:
  - pin -> `get_pins`,
  - net -> `get_nets`,
  - cell -> `get_cells`.

Do not change RapidWright branch extraction semantics or branch report validation.

### Resolver interaction preservation

Preserve current Vivado emit-through resolution behavior:

- `resolve_emit_through_candidates(...)` and `resolve_emit_through_candidate_requests(...)` continue to use the existing Vivado session API.
- The Tcl/request format and record prefixes remain unchanged.
- `parse_emit_through_resolution_output(...)` continues to accept pin, net, and cell records.
- The parser continues to reject malformed headers, duplicate records, invalid object kinds, getter mismatches, invalid status values, and count mismatches.
- `EmitThroughResolutionExport` count validation remains unchanged.
- `EmitThroughResolutionRecord` semantics for resolved, unresolved, and ambiguous records remain unchanged:
  - unresolved records have `resolved_count == 0` and no resolved names,
  - ambiguous records remain distinct from unresolved,
  - object-level resolution records may apply to repeated anchor candidates where current behavior allows it.

Do not change Vivado Tcl safety or session behavior.

### Lazy resolution preservation

Preserve current overlap-first lazy behavior:

- `build_lazy_path_groups_with_anchor_resolution(...)` still ranks physical overlap before Vivado resolution.
- Candidate-pair scoring and tie-break ordering remain unchanged:
  - admitted proven path count,
  - admitted proven negative slack sum,
  - admitted plausible path count,
  - admitted plausible negative slack sum,
  - anchor middle distance,
  - anchor kind sort index,
  - anchor key,
  - anchor instance ID,
  - emit candidate preference rank,
  - emit candidate object kind,
  - emit candidate object name.
- Batch resolution behavior remains unchanged.
- Resolver cache behavior remains unchanged.
- Selected anchors and selected object names remain unchanged for deterministic inputs.
- Lazy diagnostics remain compact and compatible:
  - enabled flag,
  - raw anchor count,
  - raw candidate emit-through count,
  - selected anchor count,
  - candidate pairs scored,
  - candidate pairs resolution failed,
  - resolver batch count,
  - resolved/unresolved/ambiguous object counts,
  - batch size,
  - per-group compact diagnostics.

Default production output must not grow new bulky diagnostics.

### Classification and fallback preservation

Preserve current classifications and fallback reasons:

- Non-routed/unresolved branch segments from branch extraction do not produce usable anchors.
- Disconnected/different-branch style classifications remain stable through the branch relation logic.
- Missing emit-through objects remain `missing_through_object`.
- Same-through unknown branch remains `same_through_unknown_branch`.
- Same-through definite different branch remains `same_through_definite_different_branch`.
- Fallback statuses remain stable:
  - `branch_no_usable_anchor`,
  - `branch_emit_through_unavailable`,
  - `branch_no_companion_decisive`,
  - `branch_width_cap_no_companion`,
  - `branch_cluster_created`.
- Exact seed fallback behavior remains unchanged when no selected resolved anchor/emit-through candidate is available.

Do not change path-group clustering decisions or broaden path-group membership beyond failing seed paths.

## Likely Files To Change

Expected changes should be limited to:

- `src/fpl26_agent/features/path_groups/anchor_candidates.py`
- `src/fpl26_agent/features/path_groups/anchor_resolution.py`
- `src/fpl26_agent/features/path_groups/anchor_diagnostics.py`
- `src/fpl26_agent/features/path_groups/__init__.py` if useful for package exports
- `src/fpl26_agent/features/path_groups/service.py` only if Phase 5 service exports need to point at the new anchor module
- `src/fpl26_agent/features/path_group_anchor_resolution.py`
- focused tests such as `tests/unit/test_path_group_anchor_resolution_compatibility.py`
- focused updates to `tests/unit/test_path_group_anchor_resolution.py` if needed for import paths or stronger compatibility coverage

Likely supporting files to inspect, and edit only if necessary:

- `src/fpl26_agent/features/extraction.py`
- `src/fpl26_agent/features/path_groups/clustering.py`
- `src/fpl26_agent/features/path_groups/models.py`
- `src/fpl26_agent/features/path_group_creation.py`
- `src/fpl26_agent/sessions/vivado_session.py`

Do not edit DCP loading, checkpoint lifecycle, `runtime/loop.py`, `runtime/measurement.py`, actions, recipes, Java worker code, benchmark control flow, or production docs unless a focused Phase 7 test proves a tiny compatibility adjustment is required.

Any additional file change must be justified in the final response and must remain strictly tied to Phase 7.

## Implementation Guidance

Before moving code, run or inspect enough focused tests/fixtures to understand the current deterministic outputs. If you use temporary output snapshots for comparison, keep them outside committed files.

Implement the split mechanically:

1. Move candidate dataclasses and candidate construction helpers into `anchor_candidates.py`.
2. Move emit-through resolver dataclasses, parser, resolver request helpers, eager anchor resolution, and lazy orchestration into `anchor_resolution.py`.
3. Move selected-anchor summaries and lazy diagnostics payload assembly into `anchor_diagnostics.py` if that can be done without cycles.
4. Update imports to use Phase 6 `features/path_groups` modules where possible.
5. Rebuild `path_group_anchor_resolution.py` as the compatibility facade.
6. Keep old public names and `__all__` intact.
7. Run tests after each meaningful chunk if the split becomes tricky.

Do not change sort keys, JSON serialization, hash input construction, candidate order, resolver status handling, fallback reason strings, schema versions, source strings, or dict field names just for cleanup.

If a helper is private but difficult to move without cycles, it may stay next to its owner. The goal is cohesive ownership, not arbitrary file-size reduction.

## Testing Requirements

Add focused compatibility tests for the split.

Minimum new or updated test coverage:

- Importing every name in `path_group_anchor_resolution.__all__` from `fpl26_agent.features.path_group_anchor_resolution` still works.
- Important new-module imports work from:
  - `fpl26_agent.features.path_groups.anchor_candidates`,
  - `fpl26_agent.features.path_groups.anchor_resolution`,
  - `fpl26_agent.features.path_groups.anchor_diagnostics`.
- The old facade returns the same objects/functions as the new owner modules where appropriate.
- Resolved branch segment candidate output remains deterministic.
- Unresolved branch segments do not create anchors.
- Emit-through candidate preference order remains unchanged.
- Anchor IDs and ordering remain stable under shuffled branch report input.
- Resolver selection still chooses the first resolved non-ambiguous candidate.
- Object-level resolution records still apply to repeated anchor candidates where current behavior allows it.
- Parser malformed-input rejection behavior remains unchanged.
- Lazy resolution still ranks overlap before Vivado resolution and preserves resolver batch count behavior for representative inputs.
- Default production anchor diagnostics do not grow new bulky arrays or raw dumps.

Run focused anchor tests:

```powershell
python -m pytest `
  tests\unit\test_path_group_anchor_resolution.py `
  tests\unit\test_path_group_anchor_resolution_compatibility.py `
  -q
```

If you do not create `test_path_group_anchor_resolution_compatibility.py`, replace it with the focused test file where you added compatibility coverage.

Run surrounding path-group compatibility tests:

```powershell
python -m pytest `
  tests\unit\test_path_group_branch_extraction.py `
  tests\unit\test_path_group_branch_clustering.py `
  tests\unit\test_path_group_object_fallback.py `
  tests\unit\test_path_group_tcl_generation.py `
  tests\unit\test_vivado_path_group_resolution.py `
  tests\unit\test_path_group_seed_clustering_checkpoint.py `
  tests\unit\test_feature_snapshot_pipeline.py `
  -q
```

Run runtime physopt compatibility tests because physopt consumes generated candidate path groups:

```powershell
python -m pytest `
  tests\unit\test_physopt_portfolio.py `
  tests\unit\test_runtime_loop_fake.py `
  -q
```

Run compile checks for the touched packages:

```powershell
python -m compileall -q src\fpl26_agent\features src\fpl26_agent\sessions
```

Do not run the full suite unless a focused failure indicates broader fallout.

## Lightweight Benchmark Requirement

Because this prompt must not change production anchor resolution or generated path-group behavior, run a small general benchmark feature-only smoke after tests pass.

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
  --output-dir "tools\benchmark\outputs\restructure_phase7_dry_run_$stamp" `
  --work-dir "tools\benchmark\_work\restructure_phase7_dry_run_$stamp"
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
  --output-dir "tools\benchmark\outputs\restructure_phase7_feature_only_$stamp" `
  --work-dir "tools\benchmark\_work\restructure_phase7_feature_only_$stamp"
```

Use `vexriscv_re-place_2025.1` if `amd_mini-isp_2025.1` is unavailable.

Real Vivado/RapidWright benchmark runs must be requested outside the sandbox. If real tools or DCPs are unavailable, document the environment blocker. Do not claim real-tool proof from dry runs.

Inspect and summarize:

- benchmark exit status,
- aggregate `control_loop_benchmark.json`,
- Markdown summary,
- scenario `summary.json`,
- scenario timeline,
- final metrics,
- `stop_reason == measure_only`,
- zero candidates,
- no physopt attempt during `feature_extraction`,
- `path_group_anchor_resolution.json` is present and compatible,
- anchor resolution schema/source fields remain compatible,
- selected anchors and lazy diagnostics remain compact,
- non-routed/unresolved/disconnected classification summaries remain stable where observable,
- generated group snapshot artifact is present and compatible,
- generated groups still pass seed-clustering sanity checks,
- generated group count, group kinds, group IDs, and `PG_AUTO_*` names are compatible,
- `path_group_generated_tcl.json` and `path_group_tcl_resolution.json` are still present and compatible,
- no new default debug dumps, raw Tcl dumps, Java dumps, or raw worker payloads were added.

Regression indicators:

- old imports from `fpl26_agent.features.path_group_anchor_resolution` break,
- anchor IDs or anchor ordering change unexpectedly,
- unresolved branch segments start producing anchors,
- emit-through candidate preference order changes,
- parser accepts malformed resolver output that it previously rejected,
- parser rejects valid resolver output that it previously accepted,
- lazy resolution requests candidates in a different deterministic order,
- selected anchors or fallback reasons change for deterministic tests,
- non-routed, unresolved, or disconnected classifications drift,
- default production output grows bulky diagnostics,
- generated group snapshots change unexpectedly,
- generated Tcl or Tcl resolution artifacts change unexpectedly,
- runtime physopt can no longer resolve generated candidate groups,
- feature-only benchmark no longer reaches `measure_only`,
- candidates are produced during `feature_extraction`,
- artifacts are renamed or missing.

## Failure Handling

Do not delete, skip, or weaken failing tests or benchmark validations merely to make Phase 7 pass.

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

Benchmark failures must be investigated. Do not ignore failures that affect anchor resolution, selected anchors, fallback reasons, generated group artifacts, generated Tcl artifacts, Tcl resolution artifacts, runtime physopt path-group resolution, feature extraction control flow, benchmark scenario parsing, or existing production behavior.

## Out Of Scope

Do not implement later phases:

- no RapidWright enrichment split,
- no cross-group split,
- no derived evidence split,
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

Do not touch DCP loading, checkpoint ownership, promotion gate semantics, seed-pool export, branch extraction semantics, path-group clustering decisions, generated Tcl semantics, Vivado signoff behavior, RapidWright evidence semantics, action schemas, recipes, sessions beyond import compatibility, or benchmark control flow.

Code changes should stay as small as possible while keeping the new anchor-resolution boundary clean and modular. Do not add logs, timers, raw dumps, or debug artifacts. Do not bypass established contracts in the repo. This prompt must stay limited to path-group anchor resolution module ownership and compatibility.

Editing the feature extraction benchmark is allowed only to test this behavior or collect focused verification output, and only if it does not break other benchmark functionality. Do not add new production requirements to the legacy feature extraction benchmark.

## Internet And Documentation

Internet use is allowed whenever useful, but this prompt should be implementable from local code and docs. If you rely on external API behavior for Vivado Tcl, generated artifact formats, command-line benchmark behavior, serialization, hashing, JSON determinism, or Python standard library behavior, verify it against authoritative documentation and mention the source in the final response.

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

- `features/path_groups/anchor_candidates.py`, `anchor_resolution.py`, and `anchor_diagnostics.py` exist and are importable,
- `features/path_group_anchor_resolution.py` remains a working compatibility facade,
- every public name in the old `path_group_anchor_resolution.__all__` remains import-compatible,
- old public imports continue to work or all direct callers are updated in one controlled pass with the old facade preserved,
- branch-anchor candidate construction is unchanged,
- Vivado emit-through resolver interaction and parser behavior are unchanged,
- lazy resolution ranking and batch behavior are unchanged,
- selected anchors and deterministic fallback reasons remain stable,
- non-routed, unresolved, and disconnected classifications remain stable,
- default production output does not grow new bulky diagnostics,
- generated groups still pass sanity checks,
- generated Tcl and Tcl resolution consumers remain compatible,
- runtime physopt still resolves generated candidate groups,
- no DCP loading, checkpoint, action, recipe, or runtime behavior changed,
- changes are limited to necessary Phase 7 files or clearly justified,
- focused anchor resolution and compatibility tests pass,
- surrounding path-group compatibility tests pass,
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