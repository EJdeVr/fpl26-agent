Prompt 4

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Move feature artifact payload assembly out of `features/extraction.py` and behind an explicit artifact boundary while preserving every existing required artifact filename, schema, payload shape, and benchmark-visible output.

This prompt corresponds to Phase 4 in:

```text
docs/restructure_plan/implementation_plan.md
```

Phase 4 is an ownership split only. It should add `features/artifacts/writer.py` and `features/artifacts/manifests.py`, make `features/extraction.py` delegate artifact payload assembly to the new writer, and keep production artifacts stable.

Do not introduce diagnostics policy, debug gating, provider/cache behavior, path-group stage wrappers, runtime loop migration, measurement provider, planner boundary modules, Java splits, JSON schemas, or LLM client work in this prompt.

## Required Reading

Read these files before changing code:

- `AGENTS.md`
  - Repository operating rules, runtime invariants, benchmark expectations, docs policy, artifact retention rules, and real-tool benchmark requirements.
- `docs/restructure_plan/implementation_plan.md`
  - Use Phase 4 as this prompt's implementation boundary and acceptance criteria.
- `docs/restructure_plan/context.md`
  - Overall restructure context. For this prompt, focus on design principles, artifact policy, production feature summaries, ownership targets for `features/extraction.py` and `features/contracts.py`, Phase 4 acceptance criteria, and non-goals.
- `docs/restructure_plan/current_state_inventory.md`
  - Phase 0 baseline and caller inventory. If this file is missing, the prompt sequence is out of order; stop and report that Phase 0 has not been completed.
- Existing Phase 1 through Phase 3 code:
  - `src/fpl26_agent/features/core/`
  - `src/fpl26_agent/features/views/`
  - If prior phase modules are missing, the prompt sequence is out of order; stop and report which prior phase is missing.

Inspect these current implementation files only as needed:

- `src/fpl26_agent/features/extraction.py`
  - Current `FeatureEvidenceExtractionResult.artifacts`, `EvidenceFeatureSnapshot`, `final_feature_matrix_from_snapshot(...)`, the `build_artifact_payloads` block, and the current return shape from `extract_feature_evidence(...)`.
- `src/fpl26_agent/features/contracts.py`
  - Current artifact filenames, schema versions, `FEATURE_EXTRACTION_ARTIFACT_FILENAMES`, `FEATURE_EXTRACTION_ARTIFACTS_BY_CONTRACT`, and `schema_contracts_summary()`. Do not rename artifacts.
- `src/fpl26_agent/features/views/`
  - Current final matrix/view compatibility functions from Phases 2 and 3.
- `tests/unit/test_feature_snapshot_pipeline.py`
  - Existing artifact contract and final matrix tests.
- `tests/golden/test_feature_snapshot_schema.py`
  - Evidence schema tests.
- `tests/golden/test_feature_snapshot_determinism.py`
  - Snapshot determinism tests.
- `tests/unit/test_measurement.py`
  - Measurement behavior that exposes feature extraction artifacts.
- `tools/benchmark/run_recipe_portfolio_benchmark.py`
  - General benchmark entry point and feature-only scenario flags.
- `tools/benchmark/runtime_bridge.py`
  - How benchmark runtime records and inspects measurement artifacts.

Useful optional references:

- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Legacy developer/stage harness that writes current feature extraction artifacts. Editing it is allowed only if necessary to keep benchmark verification accurate and must not add new production requirements to this harness.
- `docs/artifacts.md`, `docs/benchmarking.md`, `docs/testing.md`
  - Current docs for artifact and benchmark expectations.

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

This prompt only moves artifact assembly ownership. Do not move orchestration, validation, stage sequencing, final matrix compatibility, or measurement behavior.

The target module shape includes:

```text
src/fpl26_agent/features/artifacts/
  writer.py            # production/debug artifact writing or payload assembly
  manifests.py         # artifact manifests and filenames
```

The context plan says:

```python
FeatureArtifactWriter.write_production_bundle(bundle, views)
FeatureArtifactWriter.write_debug_bundle(bundle, diagnostics_policy)
```

For this prompt, implement only the production artifact payload boundary needed by current code. The current production extraction path returns an in-memory `artifacts: Mapping[str, Any]`; benchmark/runtime code writes those payloads elsewhere. It is acceptable for `writer.py` to expose a pure payload builder rather than filesystem writes if that best matches current behavior. Do not introduce new filesystem side effects unless current code already has them.

Production artifacts should be compact and stable. Debug artifacts may later preserve verbose branch, anchor, Tcl, and Java details only when explicitly requested, but debug gating is not part of this prompt.

The core extraction pipeline should return evidence. It should not decide which bulky debug files to write. This prompt is the first step: artifact payload names, ordering, and construction move to `features/artifacts`, while extraction still calls the writer as a compatibility path.

## Current Required Artifact Contract

The current required artifact filenames from `features/contracts.py` must remain unchanged:

```text
schema_contracts.json
vivado_critical_paths.json
path_group_seed_pool_export.json
path_group_branch_extraction.json
path_group_anchor_resolution.json
path_group_object_fallback_clusters.json
path_group_generated_tcl.json
path_group_tcl_resolution.json
path_group_seed_clustering_checkpoint.json
candidate_path_group_snapshot.json
global_context.json
rapidwright_mapping_report.json
rapidwright_enrichment.json
cross_group_context_diagnostics.json
derived_evidence_flags_diagnostics.json
final_feature_matrix.json
final_feature_extraction.json
```

`FEATURE_EXTRACTION_ARTIFACT_FILENAMES` and `FEATURE_EXTRACTION_ARTIFACTS_BY_CONTRACT` must continue to contain these same names and mappings unless an existing local implementation has already intentionally updated them in prior prompts. If there is drift, stop and investigate rather than silently renaming artifacts.

`schema_contracts_summary()` must continue to report:

- global context schema version,
- candidate path-group snapshot schema version,
- previous attempt record schema version,
- artifact filenames by contract,
- candidate group ID contract,
- path-group creation contract.

Do not change schema versions in this prompt.

## Required Behavior

### New artifact package

Create the artifact package if it does not exist:

- `src/fpl26_agent/features/artifacts/__init__.py`
- `src/fpl26_agent/features/artifacts/manifests.py`
- `src/fpl26_agent/features/artifacts/writer.py`

Keep the package small and dependency-light. Avoid importing `features/extraction.py` from the artifact package, because that can create circular imports. Use `Mapping[str, Any]`, protocols, callables, or Phase 1 bundle types where useful.

### `manifests.py`

`features/artifacts/manifests.py` should own the artifact manifest surface used by the writer.

Required behavior:

- Reuse or re-export existing constants from `features/contracts.py` instead of duplicating string literals.
- Provide the required production artifact order.
- Provide the contract-name-to-filename mapping.
- Provide a schema contracts payload helper or delegate to `contracts.schema_contracts_summary()`.
- Do not rename artifacts or schema versions.

This prompt may leave `features/contracts.py` as the source of truth and make `manifests.py` a focused manifest facade. Do not move constants wholesale if that creates churn or import risk.

### `writer.py`

`features/artifacts/writer.py` should assemble the same artifact payload mapping that `features/extraction.py` currently builds inline.

Use a focused API such as one of these:

```python
class FeatureArtifactWriter:
    def build_production_artifacts(...) -> dict[str, Any]: ...
```

or:

```python
def build_production_feature_artifacts(...) -> dict[str, Any]: ...
```

Choose the simplest shape that fits existing code and tests. A small dataclass for inputs is acceptable if it makes the call from `extraction.py` clearer, but do not introduce a broad abstraction.

The writer must assemble payloads equivalent to the current `build_artifact_payloads` block:

- `VIVADO_CRITICAL_PATHS_ARTIFACT`: `seed_pool_export.to_dict()` under the existing current behavior,
- `PATH_GROUP_SEED_POOL_ARTIFACT`: `seed_pool_export.to_dict()`,
- `PATH_GROUP_BRANCH_EXTRACTION_ARTIFACT`: `branch_extraction_report.to_dict()`,
- `PATH_GROUP_ANCHOR_RESOLUTION_ARTIFACT`: `anchor_resolution.to_dict()`,
- `PATH_GROUP_OBJECT_FALLBACK_CLUSTERS_ARTIFACT`: `path_group_clustering.to_dict()`,
- `GENERATED_PATH_GROUP_TCL_ARTIFACT`: `generated_tcl.to_dict()`,
- `GENERATED_PATH_GROUP_RESOLUTION_ARTIFACT`: `tcl_resolution.to_dict()`,
- `PATH_GROUP_SEED_CLUSTERING_CHECKPOINT_ARTIFACT`: JSON-like copy of `seed_clustering_checkpoint`,
- `CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT`: JSON-like copy of `candidate_snapshot`,
- `GLOBAL_CONTEXT_ARTIFACT`: JSON-like copy of `global_context_payload`,
- `RAPIDWRIGHT_MAPPING_REPORT_ARTIFACT`: JSON-like copy of `rapidwright_mapping_report`,
- `RAPIDWRIGHT_ENRICHMENT_ARTIFACT`: JSON-like copy of `rapidwright_enrichment_report`,
- `CROSS_GROUP_CONTEXT_DIAGNOSTICS_ARTIFACT`: JSON-like copy of `cross_group_context_diagnostics`,
- `DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_ARTIFACT`: JSON-like copy of `derived_evidence_flags_diagnostics`,
- `FINAL_FEATURE_MATRIX_ARTIFACT`: final matrix built from `feature_snapshot`,
- `FINAL_FEATURE_EXTRACTION_ARTIFACT`: `feature_snapshot.to_dict()`.

Preserve the current oddity that `VIVADO_CRITICAL_PATHS_ARTIFACT` uses `seed_pool_export.to_dict()` if that is what current production code does. Do not "fix" it in this phase unless a failing existing test proves it is already intentionally changed.

The writer should avoid mutating inputs. Use deep JSON-like copies for mapping payloads as current extraction does. If the project already has a shared copy helper from prior phases, reuse it; otherwise keep a small private helper in the artifact package.

The writer may accept a callable for final matrix construction to avoid importing `features/extraction.py`:

```python
final_feature_matrix_builder: Callable[[Any], Mapping[str, Any]]
```

or it may call the Phase 2/3 view compatibility functions directly if that avoids cycles. Preserve `final_feature_matrix_from_snapshot(...)` behavior for old callers.

### `features/extraction.py` delegation

Update `features/extraction.py` so the `build_artifact_payloads` timed block delegates artifact payload assembly to the new writer.

Required behavior:

- Keep the timed operation label `build_artifact_payloads` unless there is a strong reason to change it.
- Keep `FeatureEvidenceExtractionResult.artifacts` return shape unchanged.
- Keep `extract_feature_evidence(...)` public behavior unchanged.
- Keep `final_feature_matrix_from_snapshot(...)` public behavior unchanged.
- Keep bundle validation before artifact assembly.
- Do not move feature-stage orchestration, path-group stage sequencing, RapidWright calls, Vivado calls, or validation logic.

### No debug gating yet

Do not gate existing artifacts behind diagnostics policy in this prompt. Phase 16 and Phase 17 own diagnostics policy and bulky diagnostic gating.

This prompt may avoid adding new optional artifacts. If a clearly optional new output is unavoidable for tests, keep it out of the required production artifact manifest and explain why.

## Likely Files To Change

Expected changes should be limited to:

- `src/fpl26_agent/features/artifacts/__init__.py`
- `src/fpl26_agent/features/artifacts/manifests.py`
- `src/fpl26_agent/features/artifacts/writer.py`
- `src/fpl26_agent/features/extraction.py`
- `src/fpl26_agent/features/__init__.py` only if exposing artifact helpers is clearly useful without creating import cycles
- focused tests such as `tests/unit/test_feature_artifact_writer.py`
- focused additions to `tests/unit/test_feature_snapshot_pipeline.py` only if needed for compatibility coverage

Do not edit DCP loading, checkpoint lifecycle, `runtime/loop.py`, `runtime/measurement.py`, `actions/`, `recipes/`, `sessions/`, Java worker code, benchmark control flow, or production docs unless a focused Phase 4 test proves a tiny compatibility adjustment is required.

Any additional file change must be justified in the final response and must remain strictly tied to Phase 4.

## Testing Requirements

Add focused tests for the artifact boundary.

Minimum test coverage:

- `features/artifacts/manifests.py` exposes the same required artifact filenames and contract mapping as `features/contracts.py`.
- `schema_contracts_summary()` or the manifest facade still reports the same schema versions and artifact filename mapping.
- The new writer builds exactly the same artifact-key set as the old inline extraction block.
- The writer uses the same payload sources for each artifact listed above.
- The writer returns JSON-like copies for mapping payloads so mutating returned artifact payloads does not mutate source inputs.
- `FINAL_FEATURE_MATRIX_ARTIFACT` matches `final_feature_matrix_from_snapshot(feature_snapshot)` or the compatibility view output for the same feature snapshot.
- `FINAL_FEATURE_EXTRACTION_ARTIFACT` matches `feature_snapshot.to_dict()`.
- `features/extraction.py` delegates artifact assembly to the writer.
- Existing final matrix/schema/determinism tests remain compatible.

Run focused artifact tests:

```powershell
python -m pytest tests\unit\test_feature_artifact_writer.py -q
```

If you add compatibility assertions to an existing file instead of creating a new test file, run that file directly.

Run feature snapshot and artifact contract compatibility tests:

```powershell
python -m pytest `
  tests\unit\test_feature_snapshot_pipeline.py `
  tests\golden\test_feature_snapshot_schema.py `
  tests\golden\test_feature_snapshot_determinism.py `
  -q
```

Run narrow measurement/runtime compatibility tests because measurement exposes feature artifacts:

```powershell
python -m pytest `
  tests\unit\test_measurement.py `
  tests\unit\test_runtime_loop_fake.py `
  -q
```

Run compile checks for the touched package:

```powershell
python -m compileall -q src\fpl26_agent\features
```

Do not run the full suite unless a focused failure indicates broader fallout.

## Lightweight Benchmark Requirement

Because this prompt must not change production feature extraction behavior or required artifacts, run a small general benchmark feature-only smoke after tests pass.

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
  --output-dir "tools\benchmark\outputs\restructure_phase4_dry_run_$stamp" `
  --work-dir "tools\benchmark\_work\restructure_phase4_dry_run_$stamp"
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
  --output-dir "tools\benchmark\outputs\restructure_phase4_feature_only_$stamp" `
  --work-dir "tools\benchmark\_work\restructure_phase4_feature_only_$stamp"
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
- normal feature measurement artifacts still present,
- the feature extraction artifact directory contains all names from `FEATURE_EXTRACTION_ARTIFACT_FILENAMES`,
- `final_feature_matrix.json` remains compact and compatible,
- `final_feature_extraction.json` remains the full feature snapshot shape,
- schema contracts artifact still reports the same artifact filenames and schema versions,
- no required production artifact has been renamed, omitted, or gated.

Regression indicators:

- required artifact filename set changes unexpectedly,
- schema version changes unexpectedly,
- `FeatureEvidenceExtractionResult.artifacts` shape changes,
- final matrix keys or pruning behavior drift,
- feature-only benchmark no longer reaches `measure_only`,
- candidates are produced during `feature_extraction`,
- artifacts are renamed or missing,
- feature extraction stages run differently,
- runtime loop promotion/rejection behavior changes,
- existing artifacts are hidden behind diagnostics policy,
- new raw Tcl/debug payloads are added to default production artifacts.

## Failure Handling

Do not delete, skip, or weaken failing tests or benchmark validations merely to make Phase 4 pass.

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

Benchmark failures must be investigated. Do not ignore failures that affect artifact filenames, schema versions, feature snapshot artifacts, final matrix artifacts, measurement artifacts, runtime measure-only behavior, benchmark scenario parsing, or existing production control flow.

## Out Of Scope

Do not implement later phases:

- no path-group stage wrappers,
- no path-group creation split,
- no anchor resolution split,
- no RapidWright enrichment split,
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

Do not touch DCP loading, checkpoint ownership, promotion gate semantics, path-group clustering, generated Tcl semantics, Vivado Tcl behavior, RapidWright evidence semantics, action schemas, recipes, sessions, or benchmark control flow.

Code changes should stay as small as possible while keeping the new artifact boundary clean and modular. Do not add logs, timers, raw dumps, or debug artifacts. Do not bypass established contracts in the repo. This prompt must stay limited to feature artifact payload assembly and manifests.

Editing the feature extraction benchmark is allowed only to test this behavior or collect focused verification output, and only if it does not break other benchmark functionality. Do not add new production requirements to the legacy feature extraction benchmark.

## Internet And Documentation

Internet use is allowed whenever useful, but this prompt should be implementable from local code and docs. If you rely on external API behavior for JSON/schema handling, serialization, command-line behavior, or Python standard library behavior, verify it against authoritative documentation and mention the source in the final response.

Prefer local current docs first:

- `docs/artifacts.md`
- `docs/benchmarking.md`
- `docs/testing.md`
- `docs/architecture.md`

Do not rely on memory for external APIs or tool behavior.

## Completion Criteria

You may finish only when:

- `features/artifacts/writer.py` and `features/artifacts/manifests.py` exist and are importable without circular imports,
- `features/extraction.py` delegates artifact payload assembly to the new writer,
- required artifact filenames and schema versions remain unchanged,
- `FeatureEvidenceExtractionResult.artifacts` remains compatible,
- final matrix and final feature extraction artifacts remain compatible,
- existing feature extraction stage behavior has not changed,
- existing artifacts are not diagnostics-gated,
- changes are limited to necessary Phase 4 files or clearly justified,
- focused tests pass,
- golden/schema/artifact tests pass,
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