Prompt 8

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Split the Python RapidWright enrichment, cross-group evidence, and derived evidence flag code into clearer owner modules while preserving every production contract those modules feed today.

This prompt corresponds to Phase 8 in:

```text
docs/restructure_plan/implementation_plan.md
```

Phase 8 is a move/split cleanup only. It must not change RapidWright RPC payload semantics, Java worker input/output contracts, candidate path-group snapshot fields, derived evidence flag values, cross-group relationships, final feature matrix fields, artifact names, or feature extraction behavior.

Do not implement `FeatureProvider`, cache behavior, measurement-provider behavior, planner boundary modules, diagnostics policy, Java worker service splits, JSON schemas for an LLM adapter, or an LLM client in this prompt.

## Required Reading

Read these files before changing code:

- `AGENTS.md`
  - Repository operating rules, runtime invariants, benchmark expectations, docs policy, artifact retention rules, and real-tool benchmark requirements.
- `docs/restructure_plan/implementation_plan.md`
  - Use Phase 8 as this prompt's implementation boundary and acceptance criteria.
- `docs/restructure_plan/context.md`
  - Overall restructure context. For this prompt, focus on design principles, target `features/enrichment/` and `features/views/` ownership, the ownership rows for `rapidwright_mapping.py`, `cross_group.py`, and derived evidence, production feature summaries, diagnostics discipline, Java/RW compatibility requirements, final matrix compatibility, and non-goals.
- `docs/restructure_plan/current_state_inventory.md`
  - Phase 0 baseline and caller inventory. If this file is missing, the prompt sequence is out of order; stop and report that Phase 0 has not been completed.
- Existing Phase 1 through Phase 7 code:
  - `src/fpl26_agent/features/core/`
  - `src/fpl26_agent/features/views/`
  - `src/fpl26_agent/features/artifacts/`
  - `src/fpl26_agent/features/path_groups/`
  - If prior phase modules are missing, the prompt sequence is out of order; stop and report which prior phase appears missing.

Inspect these current implementation files only as needed:

- `src/fpl26_agent/features/rapidwright_mapping.py`
  - Current RapidWright mapping constants, payload limits, schema/source strings, `RapidWrightMappingError`, `RapidWrightMappingPayloadConfig`, `build_path_group_predicate_mapping_payload(...)`, `build_path_group_predicate_cross_group_snapshot(...)`, predicate mapping/enrichment validators, generic mapping/enrichment validators, snapshot enrichment projection, congestion/pressure overlap validation, route branch/fanout/route pressure limit validation, and private helpers.
- `src/fpl26_agent/features/cross_group.py`
  - Current `CrossGroupContextConfig`, `CrossGroupContextResult`, `build_cross_group_context(...)`, relationship reason ordering, diagnostics schema/version/producer strings, source-backed overlap requirements, and validation behavior.
- `src/fpl26_agent/features/evidence_flags.py`
  - This is the current implementation of what the restructure plan calls derived evidence. Inspect `EvidenceFlagConfig`, `EvidenceFlagsResult`, `add_derived_evidence_flags(...)`, `EVIDENCE_FLAG_NAMES`, diagnostics schema/version/producer strings, and the five flag evaluators.
- `src/fpl26_agent/features/extraction.py`
  - Current production call order: RapidWright predicate payload/enrichment validation, candidate snapshot creation, cross-group context attachment, derived evidence flags attachment, final feature matrix assembly, and artifact payload references.
- `src/fpl26_agent/features/llm_matrix.py`
  - Final feature matrix projection and candidate group projection fields that must remain stable.
- `src/fpl26_agent/sessions/rw_worker_client.py`
  - Python-to-Java worker request construction and response validation. Do not change transport behavior unless a narrow import compatibility change is required.
- `src/fpl26_agent/features/path_group_branch_extraction.py`
  - Imports RapidWright mapping defaults for branch-walk limits; preserve this compatibility.
- `schemas/candidate_path_group_snapshot.schema.json`
  - Candidate snapshot requirements for `cross_group_context`, `route_branches`, `fanout`, `congestion_and_pressure_overlap`, and `derived_evidence_flags`.
- Relevant tests:
  - `tests/unit/test_path_group_predicate_mapping.py`
  - `tests/unit/test_rapidwright_mapping_payload_limits.py`
  - `tests/unit/test_path_group_predicate_cross_group.py`
  - `tests/unit/test_feature_modules.py`
  - `tests/unit/test_feature_snapshot.py`
  - `tests/unit/test_worker_feature_source.py`
  - `tests/unit/test_feature_snapshot_pipeline.py`
  - `tests/golden/test_feature_snapshot_schema.py`
  - `tests/golden/test_feature_snapshot_determinism.py`
- Benchmark entry points:
  - `tools/benchmark/run_recipe_portfolio_benchmark.py`
  - `tools/benchmark/manifest.py`
  - `tools/benchmark/runtime_bridge.py`
  - `tools/feature_extraction/feature_extraction_benchmark.py`

Use `rg` to find any additional direct imports of:

```text
fpl26_agent.features.rapidwright_mapping
fpl26_agent.features.cross_group
fpl26_agent.features.evidence_flags
build_path_group_predicate_mapping_payload
validate_path_group_predicate_enrichment_report
build_cross_group_context
add_derived_evidence_flags
```

Keep the context set focused. Do not inspect or edit broad unrelated runtime, action, recipe, checkpoint, or Java directories unless an import-only compatibility issue requires it.

## Relevant Context From The Restructure Plan

The overall restructure is a boundary cleanup, not an algorithm rewrite. Preserve:

- current path-group creation semantics,
- current Vivado and RapidWright evidence semantics,
- current physopt recipe behavior,
- current action registry and promotion-gate authority,
- current checkpoint/lifecycle ownership model,
- current contest-clock Fmax calculation,
- current benchmark ability to exercise production behavior.

The target model is:

- core computations return typed evidence objects,
- production feature views project only fields needed by the caller,
- debug artifacts serialize additional internal detail only when requested.

For this prompt, the specific ownership targets from `context.md` are:

- `src/fpl26_agent/features/rapidwright_mapping.py`
  - Current problem: payload validation, enrichment projection, summaries, and feature-view preparation are mixed.
  - New owner: `features/enrichment/rapidwright_mapping.py` and `features/views/group_view.py`.
  - Compatibility rule: enrichment output contracts stay stable during migration.
- `src/fpl26_agent/features/cross_group.py`
  - Current problem: cross-group evidence is both production feature data and an overlap view source.
  - New owner: `features/enrichment/cross_group.py` and `features/views/overlap_view.py`.
  - Compatibility rule: existing cross-group diagnostics and final feature fields remain available.
- `src/fpl26_agent/features/derived_evidence.py`
  - Current plan wording refers to `derived_evidence.py`, but the current repository implements this logic in `src/fpl26_agent/features/evidence_flags.py`.
  - New owner: `features/views/derived_flags_view.py` or `features/views/global_view.py`.
  - Compatibility rule: existing derived flag names and values stay stable.

Phase 8 requirements are:

- Split RapidWright mapping payload validation, enrichment projection, cross-group projection, and derived flag projection into smaller Python modules.
- Keep Java/RW RPC payloads and outputs compatible.
- Keep final feature matrix fields stable.

Phase 8 acceptance criteria are:

- RapidWright mapping payload-limit tests and worker feature-source tests pass.
- Cross-group and derived-evidence outputs remain compatible.
- Final feature matrix schema/determinism tests pass.
- Java/RW RPC payload names and required fields are unchanged.

Production runs should stay compact. Do not add logs, timers, Java dumps, raw Tcl dumps, raw worker payload dumps, raw Java reports, full branch/PIP/node arrays, or bulky debug artifacts merely because the split makes them easy to expose. Diagnostics policy and gating belong to later phases.

## Required Behavior

### Module split

Create or extend these Phase 8 modules:

```text
src/fpl26_agent/features/enrichment/__init__.py
src/fpl26_agent/features/enrichment/rapidwright_mapping.py
src/fpl26_agent/features/enrichment/cross_group.py
src/fpl26_agent/features/views/derived_flags_view.py
```

Suggested ownership:

- `features/enrichment/rapidwright_mapping.py`
  - RapidWright mapping schema/source constants and payload artifact constants that are RapidWright-enrichment owned,
  - `RapidWrightMappingError`,
  - `RapidWrightMappingPayloadConfig`,
  - `build_path_group_predicate_mapping_payload(...)`,
  - `build_path_group_predicate_cross_group_snapshot(...)`,
  - `validate_path_group_predicate_mapping_report(...)`,
  - `validate_path_group_predicate_enrichment_report(...)`,
  - `validate_rapidwright_mapping_report(...)`,
  - `validate_rapidwright_enrichment_report(...)`,
  - `apply_rapidwright_enrichment_to_snapshot(...)`,
  - payload-limit validation,
  - Java/RW request/runtime-limit validation,
  - route branch, fanout, route pressure, congestion/pressure overlap validation and compact projection helpers currently owned by `rapidwright_mapping.py`.
- `features/enrichment/cross_group.py`
  - `CROSS_GROUP_CONTEXT_DEFINITION`,
  - `CROSS_GROUP_CONTEXT_DIAGNOSTICS_SCHEMA_VERSION`,
  - `CROSS_GROUP_CONTEXT_PRODUCER`,
  - cross-group config defaults,
  - `CrossGroupContextError`,
  - `CrossGroupContextConfig`,
  - `CrossGroupContextResult`,
  - `build_cross_group_context(...)`,
  - relationship reason ordering and validation,
  - compact diagnostics payload assembly.
- `features/views/derived_flags_view.py`
  - `DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_SCHEMA_VERSION`,
  - `DERIVED_EVIDENCE_FLAGS_PRODUCER`,
  - the five flag-name constants,
  - `EVIDENCE_FLAG_NAMES`,
  - `EvidenceFlagError`,
  - `EvidenceFlagConfig`,
  - `EvidenceFlagsResult`,
  - `add_derived_evidence_flags(...)`,
  - derived flag evaluators and diagnostics projection.

Keep these existing modules as compatibility facades:

```text
src/fpl26_agent/features/rapidwright_mapping.py
src/fpl26_agent/features/cross_group.py
src/fpl26_agent/features/evidence_flags.py
```

The old facade modules must continue to satisfy existing imports. If the modules currently have no explicit `__all__`, preserve all public constants, classes, and functions currently imported by production code, tests, benchmark code, and worker client code. Adding explicit `__all__` is allowed if it makes compatibility safer.

### RapidWright mapping compatibility

Preserve these schema/source strings and payload names unless there is already an intentional documented prior-phase deviation:

```text
RAPIDWRIGHT_MAPPING_REPORT_SCHEMA = "rapidwright_mapping_report_v1"
RAPIDWRIGHT_ENRICHMENT_SCHEMA = "rapidwright_enrichment_v1"
RAPIDWRIGHT_MAPPING_REPORT_SOURCE = "RapidWright routed DCP"
PATH_GROUP_PREDICATE_MAPPING_PAYLOAD_SCHEMA = "path_group_predicate_mapping_payload_v1"
PATH_GROUP_PREDICATE_MAPPING_PAYLOAD_ARTIFACT = "path_group_predicate_mapping_payload.json"
PATH_GROUP_PREDICATE_MAPPING_REPORT_ARTIFACT = "path_group_predicate_rapidwright_mapping_report.json"
PATH_GROUP_PREDICATE_ENRICHMENT_ARTIFACT = "path_group_predicate_rapidwright_enrichment.json"
PATH_GROUP_PREDICATE_CROSS_GROUP_CONTEXT_ARTIFACT = "path_group_predicate_cross_group_context.json"
PATH_GROUP_PREDICATE_CROSS_GROUP_CONTEXT_DIAGNOSTICS_ARTIFACT = "path_group_predicate_cross_group_context_diagnostics.json"
```

Preserve the Java/RW predicate payload shape produced by `build_path_group_predicate_mapping_payload(...)`, including:

- `schema_version`,
- `source`,
- `checkpoint`,
- `mapping_only`,
- `target_clock`,
- `candidate_group_count`,
- `candidate_groups`,
- `seed_pool_export_schema`,
- `path_group_clustering_schema`,
- `mapping_payload_limits`,
- all `rw_*` runtime limit fields,
- optional `high_fanout_min`,
- optional `vivado_congestion_summary`.

The payload `source` string currently identifies `fpl26_agent.features.rapidwright_mapping`. Preserve that string for compatibility unless tests and documented contracts are intentionally updated with equivalent coverage. In this phase, prefer preserving it.

Preserve all default RapidWright limits and their validation behavior:

- representative paths per group,
- ordered pins/cells/nets per group,
- route branch observations per group,
- route branch candidate evaluation limit,
- emitted route branch limit,
- route branch diagnostics emit limit,
- net PIP and branch walk caps,
- hot-net evaluation and emitted hot-net caps,
- hot-net sink pin caps,
- fanout diagnostics emit limit,
- route pressure window dimensions,
- max route pressure regions,
- max overlap regions per group,
- CLB headroom expansion tiles.

The worker client and Java worker must see the same request field names and required fields after the split. Do not edit `java/rw_worker` for this phase.

### Cross-group compatibility

Preserve `build_cross_group_context(...)` behavior:

- It attaches `cross_group_context` to the candidate path-group snapshot.
- Relationships are measured only between the current most-critical group and each other emitted candidate group.
- The reference group must be the current most-critical emitted group and must contain the current absolute worst path.
- Source-backed route overlap still requires RapidWright enrichment.
- Relationship reasons and order remain stable:

```text
shared_seed_path
shared_seed_startpoint
shared_seed_endpoint
shared_emit_through_object
shared_match_anchor_resource
shared_net
shared_route_pips
shared_route_tiles
shared_vivado_congestion_area
shared_rapidwright_pressure_region
```

Do not reintroduce removed legacy relationship fields such as `shared_data_sources`.

Preserve cross-group diagnostics fields, schema version, producer semantics, config defaults, and validation errors unless an existing test explicitly documents a different intended behavior.

### Derived evidence flag compatibility

Preserve `add_derived_evidence_flags(...)` behavior and the exact flag names:

```text
route_dominated_by_delay_split
detour_supported_by_branch_geometry
congestion_overlap_present
high_fanout_branch_present
logic_depth_extreme_relative_to_sample
```

Every candidate group in the production candidate path-group snapshot must still receive `derived_evidence_flags` as an object containing exactly those boolean fields.

Preserve:

- `EvidenceFlagConfig` defaults,
- runtime config mapping into evidence thresholds,
- diagnostic schema version,
- diagnostics producer semantics,
- finite JSON validation,
- status strings such as `computed`, `source_unavailable`, and `not_computed`,
- trigger sample limit behavior,
- diagnostic evidence paths and rules,
- validation that diagnostics do not present guesses as root causes or recommendations.

The plan calls these "derived evidence" fields, but current code and tests use `features/evidence_flags.py` and `derived_evidence_flags`. Keep the old module and field names compatible.

### Final feature matrix compatibility

Final feature matrix and snapshot projection must remain stable through existing wrapper paths. This includes current projections of:

- `candidate_path_group_snapshot.cross_group_context`,
- per-group `route_branches`,
- `route_branches_partial`,
- `geometry`,
- `fanout`,
- `congestion_and_pressure_overlap`,
- `blockers`,
- `derived_evidence_flags`,
- all schema versions used by feature snapshots and final matrix artifacts.

Byte-for-byte identical output is preferred where practical. If field ordering changes because code moved, semantic output must still be identical, deterministic, schema-valid, and covered by tests.

## Implementation Guidance

Before moving code, run or inspect enough focused tests/fixtures to understand current deterministic outputs. If you use temporary output snapshots for comparison, keep them outside committed files.

Implement the split mechanically:

1. Add `features/enrichment/` as a Python package.
2. Move RapidWright enrichment-owned code into `features/enrichment/rapidwright_mapping.py`.
3. Move cross-group evidence-owned code into `features/enrichment/cross_group.py`.
4. Move derived flag view/projection code from `features/evidence_flags.py` into `features/views/derived_flags_view.py`, or keep only very small compatibility glue in `evidence_flags.py` if moving everything at once causes cycles.
5. Rebuild `features/rapidwright_mapping.py`, `features/cross_group.py`, and `features/evidence_flags.py` as compatibility facades that re-export old public names.
6. Update internal imports in `extraction.py`, `rw_worker_client.py`, benchmark code, and tests only where doing so clarifies ownership. Keep old import paths working.
7. Add focused compatibility tests for old and new import paths.
8. Run tests after each meaningful chunk if the split becomes tricky.

Do not change sort keys, relationship reason ordering, default limit values, source strings, schema versions, artifact names, JSON field names, validation error meanings, final matrix field names, or candidate group IDs just for cleanup.

If a helper is private but difficult to move without cycles, it may stay next to its owner. The goal is cohesive ownership, not arbitrary file-size reduction.

Avoid introducing new generic abstractions. This phase should be a narrow module-ownership cleanup that makes later `FeatureProvider` work easier.

## Testing Requirements

Add focused compatibility tests for the split.

Minimum new or updated test coverage:

- Old public imports still work from:
  - `fpl26_agent.features.rapidwright_mapping`,
  - `fpl26_agent.features.cross_group`,
  - `fpl26_agent.features.evidence_flags`.
- Important new-module imports work from:
  - `fpl26_agent.features.enrichment.rapidwright_mapping`,
  - `fpl26_agent.features.enrichment.cross_group`,
  - `fpl26_agent.features.views.derived_flags_view`.
- The old facades return the same objects/functions/constants as the new owner modules where appropriate.
- `build_path_group_predicate_mapping_payload(...)` produces the same representative payload shape and schema/source strings.
- Predicate mapping/enrichment validators still reject malformed payloads and reports.
- Cross-group relationship output remains unchanged for representative fixtures.
- Derived flag values and diagnostics remain unchanged for representative fixtures.
- Final feature matrix schema and determinism remain unchanged.
- Worker feature-source tests still find required feature snapshot fields used by Java services.

Run focused Python tests:

```powershell
python -m pytest `
  tests\unit\test_path_group_predicate_mapping.py `
  tests\unit\test_rapidwright_mapping_payload_limits.py `
  tests\unit\test_path_group_predicate_cross_group.py `
  tests\unit\test_feature_modules.py `
  tests\unit\test_feature_snapshot.py `
  tests\unit\test_worker_feature_source.py `
  -q
```

Run final matrix/schema/determinism checks:

```powershell
python -m pytest `
  tests\unit\test_feature_snapshot_pipeline.py `
  tests\golden\test_feature_snapshot_schema.py `
  tests\golden\test_feature_snapshot_determinism.py `
  -q
```

Run compile checks for the touched Python surface:

```powershell
python -m compileall -q src\fpl26_agent\features src\fpl26_agent\sessions tools\feature_extraction tools\benchmark
```

Run the general benchmark dry run:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py `
  --manifest tools\benchmark\benchmark_manifest.example.yaml `
  --dry-run `
  --runtime loop `
  --planner scripted `
  --scenarios physopt.runtime `
  --filter vexriscv_re-place_2025.1 `
  --max-dcps 1 `
  --max-iterations 1 `
  --output-dir .\artifacts\phase8_benchmark_dry_run
```

Run a small real feature extraction or runtime-loop smoke if Vivado, Java/RapidWright, and benchmark DCPs are available. This must be requested outside the sandbox:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py `
  --runtime loop `
  --planner scripted `
  --filter vexriscv_re-place_2025.1 `
  --scenarios physopt.runtime `
  --max-dcps 1 `
  --max-iterations 1 `
  --output-dir .\artifacts\phase8_benchmark_real_smoke
```

If `vexriscv_re-place_2025.1` is unavailable, use `amd_mini-isp_2025.1`. If real tools or DCPs are unavailable, report that as an environment blocker. Do not claim real-tool proof from dry runs or skipped tests.

Inspect benchmark outputs, logs, and artifacts. For Phase 8, success means:

- feature extraction reaches RapidWright mapping/enrichment, cross-group context, and derived flag stages without import or schema failures,
- predicate payload artifacts still contain the same schema/source strings and required Java/RW fields,
- candidate path-group snapshots still contain `cross_group_context`,
- each candidate group still contains boolean `derived_evidence_flags`,
- final matrix/schema artifacts remain valid,
- no new bulky raw worker, raw Java, raw Tcl, branch/PIP/node dump, or debug-only artifact appears by default,
- runtime-loop smoke still reaches normal action validation/execution paths when using the benchmark.

Regressions include:

- changed Java/RW request field names,
- changed schema/source strings without documented intentional migration and equivalent tests,
- missing payload limits,
- missing or reordered cross-group relationship reasons,
- missing or non-boolean derived evidence flags,
- changed final feature matrix fields,
- new default debug dumps,
- feature extraction benchmark or runtime benchmark silently skipping the affected stages,
- edits to Java worker, DCP loading, sessions, actions, recipes, promotion, or runtime control flow beyond narrow import compatibility.

## Failure Handling

Do not delete, skip, or weaken failing tests or benchmark validations merely to make Phase 8 pass.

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

Benchmark failures must be investigated. Do not ignore failures that affect RapidWright predicate payloads, enrichment report validation, cross-group context, derived evidence flags, final matrix schema/determinism, worker feature-source requirements, feature extraction control flow, benchmark scenario parsing, or existing production behavior.

## Out Of Scope

Do not implement later phases:

- no `FeatureProvider`,
- no provider integration into `extract_feature_evidence(...)`,
- no stage cache,
- no `MeasurementProvider`,
- no planner boundary modules,
- no action gateway,
- no runtime loop migration,
- no rejected-candidate cache reuse,
- no diagnostics policy,
- no gating of existing artifacts,
- no Java split,
- no compatibility-wrapper removal,
- no LLM JSON schemas,
- no LLM client integration.

Do not touch DCP loading, checkpoint ownership, promotion gate semantics, seed-pool export, branch extraction semantics, anchor ranking, path-group clustering decisions, generated Tcl semantics, Vivado signoff behavior, RapidWright evidence semantics, action schemas, recipes, sessions beyond import compatibility, benchmark control flow, or Java worker code.

Code changes should stay as small as possible while keeping the new enrichment and derived-flag boundaries clean and modular. Do not add logs, timers, raw dumps, or debug artifacts. Do not bypass established contracts in the repo.

Editing the feature extraction benchmark is allowed only to test this behavior or collect focused verification output, and only if it does not break other benchmark functionality. Do not add new production requirements to the legacy feature extraction benchmark.

## Internet And Documentation

Internet use is allowed whenever useful, but this prompt should be implementable from local code and docs. If you rely on external API behavior for Vivado Tcl, RapidWright worker command behavior, generated artifact formats, command-line benchmark behavior, serialization, JSON determinism, or Python standard library behavior, verify it against authoritative documentation and mention the source in the final response.

Prefer local current docs first:

- `docs/architecture.md`
- `docs/runtime_loop.md`
- `docs/planning.md`
- `docs/benchmarking.md`
- `docs/testing.md`
- `docs/artifacts.md`

Do not rely on memory for external APIs or tool behavior.

## Completion Criteria

You may finish only when:

- `features/enrichment/rapidwright_mapping.py` and `features/enrichment/cross_group.py` exist and are importable,
- `features/views/derived_flags_view.py` exists and is importable, unless a documented prior-phase view-module decision placed the derived flag owner in another current view module,
- `features/rapidwright_mapping.py`, `features/cross_group.py`, and `features/evidence_flags.py` remain working compatibility facades,
- old public imports continue to work or all direct callers are updated in one controlled pass with the old facades preserved,
- Java/RW RPC payload names, schema strings, source strings, required fields, and default limits are unchanged,
- mapping and enrichment validators preserve their current rejection behavior,
- cross-group context output, relationship reasons, diagnostics, and validation behavior remain compatible,
- derived evidence flag names, boolean values, diagnostics, and config defaults remain compatible,
- final feature matrix fields remain stable,
- worker feature-source requirements remain satisfied,
- default production output does not grow new bulky diagnostics,
- no DCP loading, checkpoint, action, recipe, Java worker, or runtime behavior changed,
- changes are limited to necessary Phase 8 files or clearly justified,
- focused RapidWright mapping, cross-group, derived evidence, worker feature-source, and final matrix tests pass,
- compile checks pass,
- dry-run benchmark passes,
- real benchmark smoke passes on a small DCP, or real tool/DCP blockers are investigated and documented,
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