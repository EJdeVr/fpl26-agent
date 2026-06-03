Prompt 6

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Split `src/fpl26_agent/features/path_group_creation.py` into cohesive path-group modules while preserving the public API, generated group artifacts, generated group IDs, group kinds, metadata, width caps, fallback behavior, and downstream runtime behavior.

This prompt corresponds to Phase 6 in:

```text
docs/restructure_plan/implementation_plan.md
```

Phase 6 is a move/split cleanup only. It should not change the path-group creation algorithm. It should move ownership into `features/path_groups/models.py`, `clustering.py`, `serialization.py`, and `validation.py`, while keeping `features/path_group_creation.py` as a compatibility facade or updating imports in one controlled pass with the old public surface preserved.

Do not split anchor resolution, RapidWright enrichment, generated Tcl rendering, runtime measurement, provider/cache behavior, planner boundary modules, diagnostics policy, Java services, JSON schemas, or LLM client work in this prompt.

## Required Reading

Read these files before changing code:

- `AGENTS.md`
  - Repository operating rules, runtime invariants, benchmark expectations, docs policy, artifact retention rules, and real-tool benchmark requirements.
- `docs/restructure_plan/implementation_plan.md`
  - Use Phase 6 as this prompt's implementation boundary and acceptance criteria.
- `docs/restructure_plan/context.md`
  - Overall restructure context. For this prompt, focus on design principles, lazy path-group stage graph, target `features/path_groups/` module shape, ownership target for `features/path_group_creation.py`, benchmark compatibility, and non-goals.
- `docs/restructure_plan/current_state_inventory.md`
  - Phase 0 baseline and caller inventory. If this file is missing, the prompt sequence is out of order; stop and report that Phase 0 has not been completed.
- Existing Phase 1 through Phase 5 code:
  - `src/fpl26_agent/features/core/`
  - `src/fpl26_agent/features/views/`
  - `src/fpl26_agent/features/artifacts/`
  - `src/fpl26_agent/features/path_groups/service.py`
  - `src/fpl26_agent/features/path_groups/seed_pool.py`
  - `src/fpl26_agent/features/path_groups/branch_extraction.py`
  - `src/fpl26_agent/features/path_groups/generated_tcl.py`
  - If prior phase modules are missing, the prompt sequence is out of order; stop and report which prior phase is missing.

Inspect these current implementation files only as needed:

- `src/fpl26_agent/features/path_group_creation.py`
  - Current constants, public dataclasses, public helper functions, clustering algorithm, low-ambiguity object fallback, serialization helpers, validation helpers, and `__all__`.
- `src/fpl26_agent/features/path_group_anchor_resolution.py`
  - Downstream imports and expectations for `PathGroupBranchClustering`, `build_clustered_path_group_predicate(...)`, constants, group names, and width caps. Do not split this module in this prompt.
- `src/fpl26_agent/features/extraction.py`
  - Imports of `GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER`, `GROUP_KIND_EXACT_SEED_BOUNDARY`, `LOW_AMBIGUITY_VIVADO_OBJECT_FALLBACK_SOURCE`, `MAX_GROUP_WIDTH`, `N_GROUPS`, `PATH_GROUP_OBJECT_FALLBACK_CLUSTERING_SCHEMA`, and `PathGroupBranchClustering`.
- `src/fpl26_agent/features/vivado_path_groups.py`
  - Generated Tcl expectations for group kinds, `MAX_GROUP_WIDTH`, and exact/clustered group shapes.
- `src/fpl26_agent/features/rapidwright_mapping.py`
  - Downstream imports of group-kind constants and payload expectations.
- `src/fpl26_agent/recipes/physopt_portfolio.py`
  - Runtime physopt validation of `PG_AUTO_*` names, group kinds, width caps, generated path-group Tcl, and runtime path-group resolution.
- `src/fpl26_agent/features/contracts.py`
  - Current artifact filenames and candidate group ID contract.
- Relevant tests:
  - `tests/unit/test_path_group_creation.py`
  - `tests/unit/test_path_group_branch_clustering.py`
  - `tests/unit/test_path_group_object_fallback.py`
  - `tests/unit/test_path_group_anchor_resolution.py`
  - `tests/unit/test_path_group_tcl_generation.py`
  - `tests/unit/test_vivado_path_group_resolution.py`
  - `tests/unit/test_path_group_seed_clustering_checkpoint.py`
  - `tests/unit/test_path_group_predicate_mapping.py`
  - `tests/unit/test_rapidwright_mapping_payload_limits.py`
  - `tests/unit/test_feature_snapshot_pipeline.py`
  - `tests/unit/test_physopt_portfolio.py`
- Benchmark entry points:
  - `tools/benchmark/run_recipe_portfolio_benchmark.py`
  - `tools/benchmark/manifest.py`
  - `tools/benchmark/runtime_bridge.py`

Useful optional references:

- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Legacy developer/stage harness with direct `path_group_creation` imports and producer strings. Editing it is allowed only to test this behavior or collect focused verification output, and must not add new production requirements or break other benchmark functionality.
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

The current `path_group_creation.py` combines:

- group model dataclasses,
- constants and schema names,
- clustering algorithm,
- low-ambiguity Vivado object fallback algorithm,
- predicate identity and generated-name serialization,
- artifact entry rendering,
- sanity checks and primitive validation helpers,
- compatibility exports.

The target ownership from `context.md` is:

```text
src/fpl26_agent/features/path_groups/
  models.py        # group constants and typed model/data classes
  clustering.py    # cluster/fallback group builder logic
  serialization.py # predicate identity, names, dict/artifact projections
  validation.py    # path-group invariants and primitive validation helpers
```

The exact internal placement can shift if dependency cycles make a slightly different split cleaner, but the ownership must remain clear and the public behavior must not change. If you add a tiny extra module such as `constants.py` to avoid circular imports, keep it narrow and justify it in the final response.

The relevant lazy stage graph is:

```text
seed_pool
  -> branch_extraction
  -> anchor_resolution
  -> path_groups
  -> generated_tcl
  -> tcl_resolution
```

This prompt owns only the `path_groups` creation stage internals. It must not change seed-pool export, branch extraction, anchor resolution, generated Tcl, or Tcl resolution behavior.

## Current Public API To Preserve

Keep old imports from `fpl26_agent.features.path_group_creation` working unless you update every direct caller in one controlled pass and still leave a compatibility facade.

The current public surface includes these constants:

```text
ADMISSION_REASON_LOW_AMBIGUITY_VIVADO_OBJECT_OVERLAP
ADMISSION_REASON_PLAUSIBLE_SAME_THROUGH_UNKNOWN_BRANCH
ADMISSION_REASON_PROVEN_BRANCH_OVERLAP
ADMISSION_REASON_SEED_ANCHOR
ANCHOR_KIND_BRANCH_SIGNATURE
ANCHOR_KIND_LOW_AMBIGUITY_VIVADO_OBJECT
ANCHOR_KIND_NET_SEGMENT
ANCHOR_KIND_NODE
ANCHOR_KIND_PIP
BRANCH_ATTEMPT_STATUS_BRANCH_CLUSTER_CREATED
BRANCH_ATTEMPT_STATUS_BRANCH_EMIT_THROUGH_UNAVAILABLE
BRANCH_ATTEMPT_STATUS_BRANCH_EVIDENCE_UNAVAILABLE
BRANCH_ATTEMPT_STATUS_BRANCH_NO_COMPANION_DECISIVE
BRANCH_ATTEMPT_STATUS_BRANCH_NO_USABLE_ANCHOR
BRANCH_ATTEMPT_STATUS_BRANCH_WIDTH_CAP_NO_COMPANION
BRANCH_OVERLAP_STATUS_CONTAINS_ANCHOR
BRANCH_OVERLAP_STATUS_LOW_AMBIGUITY_VIVADO_OBJECT
BRANCH_OVERLAP_STATUS_SAME_THROUGH_UNKNOWN_BRANCH
BRANCH_OVERLAP_STATUS_SEED
BRANCH_RELATION_CONTAINS_ANCHOR
BRANCH_RELATION_MISSING_THROUGH_OBJECT
BRANCH_RELATION_SAME_THROUGH_DEFINITE_DIFFERENT_BRANCH
BRANCH_RELATION_SAME_THROUGH_UNKNOWN_BRANCH
BRANCH_RELATION_UNSUPPORTED_RELATION
EMIT_THROUGH_KIND_CELL
EMIT_THROUGH_KIND_NET
EMIT_THROUGH_KIND_PIN
GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER
GROUP_KIND_EXACT_SEED_BOUNDARY
LOW_AMBIGUITY_HIGH_FANOUT_THRESHOLD_DEFAULT
MAX_GROUP_WIDTH
N_GROUPS
PATH_GROUP_BRANCH_CLUSTERING_SCHEMA
PATH_GROUP_BRANCH_CLUSTERS_ARTIFACT
PATH_GROUP_OBJECT_FALLBACK_CLUSTERING_SCHEMA
PATH_GROUP_OBJECT_FALLBACK_CLUSTERS_ARTIFACT
PG_AUTO_NAME_PREFIX
PREDICATE_GROUP_ID_PREFIX
PREDICATE_HASH_HEX_CHARS
REJECTION_REASON_CONTROL_LIKE_OBJECT
REJECTION_REASON_HIGH_FANOUT_OBJECT
REJECTION_REASON_INSUFFICIENT_OBJECT_COVERAGE
REJECTION_REASON_MISSING_THROUGH_OBJECT
REJECTION_REASON_SAME_THROUGH_DEFINITE_DIFFERENT_BRANCH
REJECTION_REASON_UNSUPPORTED_RELATION
REJECTION_REASON_WIDTH_LIMIT
UNUSABLE_ANCHOR_REASON_EMIT_THROUGH_AMBIGUOUS
UNUSABLE_ANCHOR_REASON_EMIT_THROUGH_UNRESOLVED
UNUSABLE_ANCHOR_REASON_MISSING_BRANCH_RESOURCES
UNUSABLE_ANCHOR_REASON_NO_EMIT_THROUGH_CANDIDATE
UNUSABLE_ANCHOR_REASON_UNSUPPORTED_ANCHOR_KIND
```

Keep these current values stable:

```text
GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER = "critical_path_branch_cluster"
GROUP_KIND_EXACT_SEED_BOUNDARY = "exact_seed_boundary"
PREDICATE_GROUP_ID_PREFIX = "pg_"
PREDICATE_HASH_HEX_CHARS = 10
PATH_GROUP_BRANCH_CLUSTERING_SCHEMA = "path_group_branch_clusters_v1"
PATH_GROUP_BRANCH_CLUSTERS_ARTIFACT = "path_group_branch_clusters.json"
PATH_GROUP_OBJECT_FALLBACK_CLUSTERING_SCHEMA = "path_group_object_fallback_clusters_v1"
PATH_GROUP_OBJECT_FALLBACK_CLUSTERS_ARTIFACT = "path_group_object_fallback_clusters.json"
N_GROUPS = 5
PG_AUTO_NAME_PREFIX = "PG_AUTO_"
MAX_GROUP_WIDTH = 512
LOW_AMBIGUITY_HIGH_FANOUT_THRESHOLD_DEFAULT = 512
LOW_AMBIGUITY_VIVADO_OBJECT_FALLBACK_SOURCE = "low_ambiguity_vivado_object_fallback"
RAPIDWRIGHT_BRANCH_ANCHOR_SOURCE = "rapidwright_branch_anchor"
EXACT_SEED_BOUNDARY_SOURCE = "exact_seed_boundary"
```

The current public model/classes must remain import-compatible:

```text
AdmissionResult
CoveredSeedPath
EmitThroughObject
MatchAnchor
PathGroupCreationError
PathGroupBranchClustering
PathGroupPredicate
RejectedSeedPath
SeedPathRecord
SeedPoolMetadata
```

The current public functions must remain import-compatible:

```text
admit_seed_paths_under_width_cap
build_branch_based_path_groups
build_clustered_path_group_predicate
build_exact_seed_boundary_predicate
build_group_for_seed
build_path_groups_with_object_fallback
canonical_predicate_identity_json
canonical_predicate_sha256_prefix
classify_path_against_anchor
classify_low_ambiguity_object_anchor
duplicate_key_for_predicate
generated_group_name_for_predicate
is_exact_duplicate
path_group_id_for_predicate
```

Keep the legacy `__all__` complete and accurate.

## Required Behavior

### Module split

Create or extend these Phase 6 modules:

```text
src/fpl26_agent/features/path_groups/models.py
src/fpl26_agent/features/path_groups/clustering.py
src/fpl26_agent/features/path_groups/serialization.py
src/fpl26_agent/features/path_groups/validation.py
```

Suggested ownership:

- `models.py`
  - public constants,
  - public dataclasses,
  - lightweight model properties,
  - model-level `to_dict()` methods if keeping them on the dataclasses avoids churn.
- `clustering.py`
  - `admit_seed_paths_under_width_cap(...)`,
  - `build_exact_seed_boundary_predicate(...)`,
  - `build_clustered_path_group_predicate(...)`,
  - `build_branch_based_path_groups(...)`,
  - `build_path_groups_with_object_fallback(...)`,
  - `build_group_for_seed(...)`,
  - `classify_path_against_anchor(...)`,
  - `classify_low_ambiguity_object_anchor(...)`,
  - private anchor/object fallback evaluation helpers.
- `serialization.py`
  - canonical predicate identity JSON,
  - predicate hash prefix generation,
  - predicate duplicate keys,
  - generated group names,
  - path-group IDs,
  - artifact entry helpers if they are not model methods.
- `validation.py`
  - `PathGroupCreationError` if this avoids cycles, or re-export it from `models.py`,
  - primitive value validators,
  - finite JSON validation,
  - group invariant checks.

Prefer the simplest split that avoids circular imports and keeps code readable. Do not create a broad abstraction layer. This is not a rewrite.

### Compatibility facade

Keep `src/fpl26_agent/features/path_group_creation.py` as a compatibility module.

Recommended shape:

```python
from fpl26_agent.features.path_groups.models import ...
from fpl26_agent.features.path_groups.clustering import ...
from fpl26_agent.features.path_groups.serialization import ...
from fpl26_agent.features.path_groups.validation import ...

__all__ = [...]
```

The old module may contain only imports and `__all__` after the split, or a few compatibility aliases if needed. It should not keep a second copy of the implementation.

Downstream code may continue importing from `fpl26_agent.features.path_group_creation`. If you update downstream imports to the new modules, do it in one controlled pass and keep the legacy module working for tests, runtime, benchmarks, and compatibility.

### Algorithm and output preservation

Preserve all current path-group behavior:

- Do not change path-group clustering decisions.
- Do not broaden path-group membership beyond failing seed paths.
- Do not change exact-seed fallback behavior.
- Do not change low-ambiguity Vivado object fallback behavior.
- Do not change width-cap admission behavior.
- Do not change rejection reasons.
- Do not change branch relation classification.
- Do not change anchor/object fallback tie-break sorting.
- Do not change duplicate predicate detection.
- Do not change generated group IDs or names.
- Do not change schema versions, artifact names, source strings, or payload field names.

Critical generated-name behavior to preserve:

- Predicate IDs keep the `pg_` prefix with the existing hash length and canonical identity.
- Runtime/generated candidate path group names keep the `PG_AUTO_<zero_based_index>` format.
- `PG_AUTO_0` continues to cover the absolute worst failing seed when failing seeds exist.
- No generated group exceeds `MAX_GROUP_WIDTH`.

Critical payload behavior to preserve:

- Empty failing seed pools still produce a valid empty artifact.
- Branch clustering and object fallback payloads keep their current schema versions.
- `path_group_creation` metadata in candidate snapshots remains compatible.
- `PathGroupBranchClustering.to_dict()` remains JSON-finite and returns the same shape.
- `PathGroupPredicate.to_dict()` remains JSON-finite and returns the same shape.
- Generated Tcl rendering and Tcl resolution downstream still accept the path-group artifact payload.

### No extra diagnostics

Do not add logs, timers, raw dumps, Java dumps, raw Tcl dumps, or debug artifacts. Do not expand default production diagnostics. Existing fields and diagnostics already present in the path-group creation payload should remain compatible, but do not add new bulky payloads.

## Likely Files To Change

Expected changes should be limited to:

- `src/fpl26_agent/features/path_groups/models.py`
- `src/fpl26_agent/features/path_groups/clustering.py`
- `src/fpl26_agent/features/path_groups/serialization.py`
- `src/fpl26_agent/features/path_groups/validation.py`
- `src/fpl26_agent/features/path_groups/__init__.py` if useful for package exports
- `src/fpl26_agent/features/path_group_creation.py`
- focused tests such as `tests/unit/test_path_group_creation_compatibility.py`
- focused updates to existing path-group tests only when needed for import paths or stronger compatibility coverage

Likely supporting files to inspect, and edit only if necessary:

- `src/fpl26_agent/features/path_group_anchor_resolution.py`
- `src/fpl26_agent/features/extraction.py`
- `src/fpl26_agent/features/vivado_path_groups.py`
- `src/fpl26_agent/features/rapidwright_mapping.py`
- `src/fpl26_agent/recipes/physopt_portfolio.py`

Do not edit DCP loading, checkpoint lifecycle, `runtime/loop.py`, `runtime/measurement.py`, actions, sessions, Java worker code, benchmark control flow, or production docs unless a focused Phase 6 test proves a tiny compatibility adjustment is required.

Any additional file change must be justified in the final response and must remain strictly tied to Phase 6.

## Implementation Guidance

Before moving code, run or inspect enough focused tests/fixtures to understand the current deterministic outputs. If you use temporary output snapshots for comparison, keep them outside committed files.

Implement the split mechanically:

1. Move constants and dataclasses into the new model/validation/serialization modules.
2. Move clustering and fallback functions with their private helpers into `clustering.py`.
3. Move canonical identity/name/hash helpers into `serialization.py`.
4. Move validation helpers into `validation.py`.
5. Update imports to avoid cycles.
6. Rebuild `path_group_creation.py` as the compatibility facade.
7. Keep old public names and `__all__` intact.
8. Run tests after each meaningful chunk if the split becomes tricky.

Do not change comparison keys, sort keys, JSON serialization separators, hash input construction, admission ordering, source strings, schema versions, or dict field order just for cleanup.

If a helper is private but difficult to move without cycles, it may stay next to its owner. The goal is cohesive ownership, not arbitrary file-size reduction.

## Testing Requirements

Add focused compatibility tests for the split.

Minimum new or updated test coverage:

- Importing every name in `path_group_creation.__all__` from `fpl26_agent.features.path_group_creation` still works.
- Important new-module imports work from:
  - `fpl26_agent.features.path_groups.models`,
  - `fpl26_agent.features.path_groups.clustering`,
  - `fpl26_agent.features.path_groups.serialization`,
  - `fpl26_agent.features.path_groups.validation`.
- The old facade returns the same objects/functions as the new owner modules where appropriate.
- Representative exact-seed boundary predicate output matches existing expected shape.
- Representative branch-cluster output matches existing expected shape.
- Representative object-fallback output matches existing expected shape.
- `PG_AUTO_0` still contains the absolute worst seed in the normal failing-seed case.
- `MAX_GROUP_WIDTH`, `N_GROUPS`, group-kind strings, schema strings, and artifact names are unchanged.

Run focused path-group tests:

```powershell
python -m pytest `
  tests\unit\test_path_group_creation.py `
  tests\unit\test_path_group_creation_compatibility.py `
  tests\unit\test_path_group_branch_clustering.py `
  tests\unit\test_path_group_object_fallback.py `
  tests\unit\test_path_group_anchor_resolution.py `
  -q
```

If you do not create `test_path_group_creation_compatibility.py`, replace it with the focused test file where you added compatibility coverage.

Run generated Tcl and feature snapshot compatibility tests:

```powershell
python -m pytest `
  tests\unit\test_path_group_tcl_generation.py `
  tests\unit\test_vivado_path_group_resolution.py `
  tests\unit\test_path_group_seed_clustering_checkpoint.py `
  tests\unit\test_path_group_predicate_mapping.py `
  tests\unit\test_rapidwright_mapping_payload_limits.py `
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
python -m compileall -q src\fpl26_agent\features src\fpl26_agent\recipes
```

Do not run the full suite unless a focused failure indicates broader fallout.

## Lightweight Benchmark Requirement

Because this prompt must not change production path-group creation behavior, run a small general benchmark feature-only smoke after tests pass.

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
  --output-dir "tools\benchmark\outputs\restructure_phase6_dry_run_$stamp" `
  --work-dir "tools\benchmark\_work\restructure_phase6_dry_run_$stamp"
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
  --output-dir "tools\benchmark\outputs\restructure_phase6_feature_only_$stamp" `
  --work-dir "tools\benchmark\_work\restructure_phase6_feature_only_$stamp"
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
- generated group snapshot artifact is present and compatible,
- generated group count, group kinds, group IDs, and `PG_AUTO_*` names are compatible,
- `PG_AUTO_0` still covers the absolute worst failing seed when failing seeds exist,
- no generated group exceeds `MAX_GROUP_WIDTH`,
- fallback counts and object-fallback diagnostics remain compatible,
- `path_group_generated_tcl.json` and `path_group_tcl_resolution.json` are still present and compatible,
- no new default debug dumps or raw tool payloads were added.

Regression indicators:

- old imports from `fpl26_agent.features.path_group_creation` break,
- group-kind constants or schema strings change,
- generated groups differ unexpectedly from pre-split behavior,
- `PG_AUTO_*` naming changes,
- predicate IDs or canonical hash behavior changes,
- branch clustering or object-fallback decisions change,
- exact-seed fallback behavior changes,
- width-cap behavior changes,
- generated Tcl or Tcl resolution artifacts change unexpectedly,
- runtime physopt can no longer resolve generated candidate groups,
- feature-only benchmark no longer reaches `measure_only`,
- candidates are produced during `feature_extraction`,
- artifacts are renamed or missing,
- new raw/debug payloads appear in production defaults.

## Failure Handling

Do not delete, skip, or weaken failing tests or benchmark validations merely to make Phase 6 pass.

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

Benchmark failures must be investigated. Do not ignore failures that affect path-group creation, generated group artifacts, generated Tcl artifacts, Tcl resolution artifacts, runtime physopt path-group resolution, feature extraction control flow, benchmark scenario parsing, or existing production behavior.

## Out Of Scope

Do not implement later phases:

- no anchor resolution split,
- no RapidWright enrichment split,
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

Do not touch DCP loading, checkpoint ownership, promotion gate semantics, seed-pool export, branch extraction, anchor ranking, generated Tcl semantics, Vivado Tcl behavior, RapidWright evidence semantics, action schemas, recipes beyond import compatibility, sessions, or benchmark control flow.

Code changes should stay as small as possible while keeping the new path-group creation boundary clean and modular. Do not add logs, timers, raw dumps, or debug artifacts. Do not bypass established contracts in the repo. This prompt must stay limited to path-group creation module ownership and compatibility.

Editing the feature extraction benchmark is allowed only to test this behavior or collect focused verification output, and only if it does not break other benchmark functionality. Do not add new production requirements to the legacy feature extraction benchmark.

## Internet And Documentation

Internet use is allowed whenever useful, but this prompt should be implementable from local code and docs. If you rely on external API behavior for generated artifact formats, command-line benchmark behavior, serialization, hashing, JSON determinism, or Python standard library behavior, verify it against authoritative documentation and mention the source in the final response.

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

- `features/path_groups/models.py`, `clustering.py`, `serialization.py`, and `validation.py` exist and are importable,
- `features/path_group_creation.py` remains a working compatibility facade,
- every public name in the old `path_group_creation.__all__` remains import-compatible,
- old public imports continue to work or all direct callers are updated in one controlled pass with the old facade preserved,
- generated group IDs, group kinds, metadata, width caps, source strings, schema strings, and fallback behavior are unchanged,
- generated group snapshots are byte-for-byte or semantically equivalent to pre-split outputs,
- generated Tcl and Tcl resolution consumers remain compatible,
- runtime physopt still resolves generated candidate groups,
- no clustering, fallback, DCP loading, checkpoint, action, recipe, or runtime behavior changed,
- changes are limited to necessary Phase 6 files or clearly justified,
- focused path-group creation and compatibility tests pass,
- generated Tcl and feature snapshot compatibility tests pass,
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