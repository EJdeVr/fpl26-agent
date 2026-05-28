Prompt 12

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Clean up old exact-selector path-group extraction code and configuration after
the new failing-seed path-group flow has passed production feature extraction
and controller integration.

This prompt corresponds to Seam 12 in:

```text
docs/feature_extraction_reimplementation/path_group_implementation_plan.md
```

This is the final cleanup seam. It should remove obsolete production code,
configuration, schemas, tests, Tcl helpers, Java checks, benchmark flags, and
current documentation that exist only to support the old
`exact_startpoint_to_endpoint` path-group flow.

Do not reimplement path-group creation, branch extraction, generated Tcl,
RapidWright enrichment, feature snapshot integration, or controller integration
inside this prompt. Those belong to Prompts 1-11. If any required Prompt 1-11
contract is missing, stop and report that the prompt sequence is out of order.

## Required Reading

Read these files before changing code:

- `AGENTS.md`
  - Repository operating rules, current docs, benchmark expectations, DCP
    handling, test maintenance policy, and scope discipline.
- `docs/feature_extraction_reimplementation/path_group_implementation_plan.md`
  - Use Seam 12 as this prompt's implementation boundary.
- `docs/feature_extraction_reimplementation/context.md`
  - Source of truth for the final seed-only path-group algorithm, final group
    kinds, generated Tcl, metadata, sanity checks, and out-of-scope behavior.
- `docs/feature_extraction_reimplementation/implementation_deviations.md`
  - Read if it exists. Account for any relevant documented deviations from
    earlier prompts before deleting compatibility code.
- `src/fpl26_agent/features/extraction.py`
  - Production extraction orchestration, feature config usage, artifact
    assembly, result object, and bundle validation.
- `src/fpl26_agent/features/contracts.py`
  - Artifact filename constants, schema versions, and old selector contract
    constants that may now be obsolete.
- `src/fpl26_agent/features/candidate_groups.py`
  - Old exact startpoint-to-endpoint group builder. Remove it if no longer
    imported by production or runtime after Prompts 10-11.
- `src/fpl26_agent/features/vivado_timing.py`
  - Keep seed-pool and timing-path export logic. Remove old selector validation
    code if it is no longer used.
- `src/fpl26_agent/features/vivado_path_groups.py`
  - Keep new generated Tcl rendering and cheap-resolution helpers. Remove old
    active generated exact path-group validation if it is no longer used.
- `src/fpl26_agent/features/rapidwright_mapping.py`
  - Ensure mapping no longer depends on old exact selectors for new generated
    groups.
- `src/fpl26_agent/features/cross_group.py`
  - Ensure cross-group context no longer rejects non-exact group kinds.
- `src/fpl26_agent/recipes/physopt_portfolio.py`
  - Ensure controller/runtime selection now uses generated group metadata and
    no old active `path_group_validation_export` dependency remains.
- `src/fpl26_agent/sessions/vivado_session.py`
  - Candidate physopt path-group Tcl helpers. Remove or rename old exact-only
    helpers only when they are not actively used by new runtime integration.
- `src/fpl26_agent/feature_extraction_limits.py`
  - Remove limit policy entries used only by removed selector/path-group
    validation.
- `src/fpl26_agent/config.py` and `configs/default.yaml`
  - Remove config fields used only by removed selector/path-group validation.
- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Remove benchmark CLI flags, summaries, timeline expectations, and artifact
    assumptions that only configure removed validation paths.
- `tools/feature_extraction/README.md`
  - Update current benchmark documentation so it describes the new generated
    group flow and no longer claims there is no `-through` construction.
- `docs/benchmarking.md`, `docs/artifacts.md`, `docs/architecture.md`, and
  `README.md`
  - Update only if they contain current documentation for the old exact flow.
- `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupFeatureService.java`
  - Ensure Java no longer rejects new group kinds in favor of
    `exact_startpoint_to_endpoint`.
- `schemas/`
  - Remove or replace schemas that require old exact selector shape when those
    schemas are no longer part of the production artifact contract.

Useful tests to inspect or update:

- `tests/unit/test_feature_snapshot_pipeline.py`
- `tests/golden/test_feature_snapshot_schema.py`
- `tests/golden/test_feature_snapshot_determinism.py`
- `tests/unit/test_feature_extraction_limits.py`
- `tests/unit/test_feature_extraction_timeline.py`
- `tests/unit/test_feature_modules.py`
- `tests/unit/test_rapidwright_mapping_payload_limits.py`
- `tests/unit/test_physopt_portfolio.py`
- `tests/unit/test_runtime_loop_fake.py`
- `tests/unit/test_equivalence.py`
- `tests/unit/test_history_artifacts.py`
- `tests/unit/test_worker_feature_source.py`
- `tests/unit/test_tcl_contracts.py`

Do not inspect broad historical docs or legacy tools unless a focused failure
requires it. Do not edit `docs/legacy*`, `docs/api_refs`, `docs/sources`,
`tools/phase6`, or `tools/phase7`.

## Context

The final path-group strategy is critical-path clustering:

```text
top failing Vivado timing paths
-> recover per-net physical branch evidence with RapidWright
-> choose the worst uncovered seed path
-> find the best shared bottleneck on that seed path
-> emit a Vivado path group covering only failing seed paths through that bottleneck
-> fall back to an exact seed path when no shared bottleneck is proven or plausible
-> repeat
```

Path groups are built only from actual failing Vivado seed paths:

```text
No broad frontier discovery.
No launch/capture expansion beyond failing seed-path boundaries.
No arbitrary structural neighborhood.
No per-candidate timing validation.
No temporary timing-constraint mutation during discovery.
```

The seed pool is the entire universe for path-group construction. Every covered
path must come from the failing seed pool. RapidWright physical evidence may
explain why paths are grouped, but Vivado timing paths define which paths
currently matter. The controller promotes only improvements to absolute
contest-clock Fmax.

There are two final group kinds:

```text
critical_path_branch_cluster
exact_seed_boundary
```

Clustered groups emit bounded `-from/-through/-to` predicates. Exact
seed-boundary fallback groups emit `-from/-to`, are marked
`no_through_fallback = true`, and cover exactly one seed path.

Generated group metadata must continue to include:

```text
group name
group kind
seed path id/rank/slack/startpoint/endpoint
covered seed path ids/count
from_set
to_set
group_width
configured MAX_GROUP_WIDTH
seed pool size/nworst/failing path count
no_through_fallback flag
match_anchor kind and physical resource names
emit_through object kind/name/resolver kind
branch resolution status counts
unknown branch count
definite different branch count
admission reason per covered path
rejection reason samples
generated Tcl and cheap-resolution summary
```

The final sanity checks remain:

```text
covered seed paths are all from the failing seed pool
seed path P is included
from_set is non-empty
to_set is non-empty
group_width == len(from_set) * len(to_set)
group_width <= MAX_GROUP_WIDTH
clustered groups have non-empty emit_through
fallback groups have no_through_fallback = true
fallback groups cover exactly one seed path
all emitted Tcl objects resolve non-empty
the group is not an exact duplicate of a previous group
```

Do not remove these final checks while deleting old validation code.

## Cleanup Boundary

Remove old code only when it is no longer actively used by the new production
feature extraction or runtime/controller path.

Clean up:

- old exact selector builder code that is no longer called,
- old selector validation production path,
- old generated exact path-group validation production path,
- old Tcl procs used only by exact selector validation,
- config fields used only by selector validation,
- config fields used only by old path-group report validation,
- benchmark CLI flags that only configure removed selector/path-group
  validation,
- schemas and tests that require `exact_startpoint_to_endpoint` as the only
  group kind,
- Java checks that reject non-exact group kinds,
- current documentation claiming there is no `-through` path-group
  construction.

Keep compatibility only where it is still actively used by runtime/controller
inputs after Prompt 11. Do not keep legacy fallback branches just to support
removed extraction artifacts.

This prompt should leave the repo in a clean final state where the production
path is the new generated path-group flow, not a mixture of new flow plus dead
old validation scaffolding.

## Removal Audit

Before deleting code, run a targeted audit with `rg` and inspect each hit. Use
this as a starting point:

```powershell
rg -n "exact_startpoint_to_endpoint|validate_candidate_selectors|validate_vivado_path_groups|selector_validation|path_group_validation|fpl26_feature_resolve_exact_pin|fpl26_candidate_physopt_exact_path_group" src java\rw_worker tools\feature_extraction tests configs schemas docs -g "*.py" -g "*.java" -g "*.tcl" -g "*.yaml" -g "*.json" -g "*.md" -g "!tools/feature_extraction/outputs/**" -g "!tools/feature_extraction/_work/**" -g "!docs/legacy_development/**"
```

Classify each hit as one of:

```text
remove: dead exact-selector production code or dead test/schema/docs
update: current code/docs/tests that must describe the new generated group flow
keep: actively used compatibility required by runtime/controller inputs
historical: prompt/history/deviation material that should not be rewritten
```

Do not delete a symbol just because its name contains `exact` if it is now a
generic runtime helper required for generated groups. Prefer renaming narrow
helpers only when the name is misleading and the rename stays local.

Do not leave a compatibility branch whose only user is an obsolete test or
obsolete artifact.

## Expected Production State

After cleanup, production feature extraction should not call:

```text
build old exact candidate selectors
validate_candidate_selectors
apply_selector_validation_to_snapshot
validate_vivado_path_groups as active report_timing -group validation
apply_path_group_validation_to_snapshot for old exact groups
```

The normal production path should remain:

```text
export failing seed pool and timing segments
recover RapidWright branch evidence
resolve anchors and legal emit_through objects
build seed-only critical-path clusters and exact fallback groups
render generated path-group Tcl
cheap-resolve generated Tcl objects
write generated group metadata and diagnostics
perform predicate-aware RapidWright mapping/enrichment
build predicate-aware cross-group context
write final feature snapshot and final feature matrix
runtime/controller can select generated candidate group IDs
```

The normal benchmark artifacts should no longer pretend that old selector
validation or old active generated path-group validation ran.

If Prompt 10 left temporary `not_applicable` artifacts for:

```text
selector_validation.json
vivado_path_group_validation.json
```

remove them from the required production artifact contract unless they are still
needed by runtime/controller integration. Replace references with the new
artifacts established by Prompts 7-10, such as:

```text
path_group_seed_pool_export.json
path_group_branch_extraction.json
path_group_anchor_resolution.json
path_group_generated_tcl.json
path_group_tcl_resolution.json
path_group_seed_clustering_checkpoint.json
```

Use the exact local artifact names established by the earlier prompts.

## Config And CLI Cleanup

Remove config fields and CLI flags that only controlled removed validation:

```text
selector_validation.max_paths
selector_validation.nworst
path_group_validation.max_paths
path_group_validation.nworst
--selector-validation-max-paths
--selector-validation-nworst
--path-group-validation-max-paths
--path-group-validation-nworst
```

Also remove their:

- dataclass fields,
- config parsing,
- default config entries,
- hard-limit policy entries,
- LLM-facing limit metadata entries,
- benchmark summary fields,
- timeline metadata fields,
- tests that assert the old fields remain.

Do not remove limits that still apply to the new path-group flow, such as:

```text
max_paths
nworst
top_k_candidate_groups or replacement generated-group count
timing path object caps
branch extraction caps
RapidWright mapping payload caps
RapidWright route geometry/fanout/pressure caps
cross-group caps
derived evidence caps
```

If an old config field was repurposed by a previous prompt for the new flow,
rename it to describe the new behavior instead of preserving an old
`selector_validation` or `path_group_validation` name.

## Schema And Contract Cleanup

Update schema/contracts so they describe the new generated group shape.

Remove or deprecate old exact-selector schemas only if nothing current imports
or emits them. In particular, audit:

```text
schemas/candidate_path_selector.schema.json
FEATURE_EXTRACTION_ARTIFACT_FILENAMES
FEATURE_EXTRACTION_ARTIFACTS_BY_CONTRACT
schema_contracts.json content
candidate_path_group_snapshot schema/golden expectations
final_feature_matrix schema/golden expectations
```

The final candidate snapshot contract should accept and validate:

```text
critical_path_branch_cluster
exact_seed_boundary
generated_group_path_tcl
generated_vivado_path_group_name
no_through_fallback
from_set
to_set
group_width
match_anchor
emit_through
covered_seed_paths
admission reasons
branch resolution status
cheap-resolution summary
```

It should not require every group to contain:

```text
selector_schema_version
exact_startpoint_to_endpoint
through_data_pins = []
old selector validation status
old path_group_validation.created
old path_group_validation.report_timing_group_succeeded
actual_group_path_from_pin
```

If an old `CandidatePathSelector` utility remains because another current
contract still uses it, document in code/tests why it remains and ensure it is
not part of production path-group creation.

## Tcl And Vivado Helper Cleanup

Remove old Tcl helpers used only by removed validation paths.

Examples to audit:

```text
fpl26_feature_resolve_exact_pin
fpl26_feature_resolve_exact_pin_list
fpl26_begin_selector_validation
fpl26_begin_generated_path_group_validation
fpl26_candidate_physopt_exact_path_group
```

Do not remove helpers still used by:

- new generated Tcl rendering,
- cheap object resolution,
- runtime physopt group creation,
- local timing reports for selected generated groups,
- unrelated current feature extraction behavior.

If `fpl26_candidate_physopt_exact_path_group` remains active only as a generic
single-name path-group resolver for runtime local timing, rename or wrap it so
the code no longer suggests it is tied to the old exact selector model.

## Java Worker Cleanup

Remove exact-only Java checks that reject new group kinds.

In `CandidateGroupFeatureService.java`, the final worker must accept the group
kinds implemented by Prompts 1-10, including:

```text
critical_path_branch_cluster
exact_seed_boundary
```

It may keep exact-selector support only if a current runtime/controller input
still needs it. Do not keep exact-only rejection or tests asserting that only
`exact_startpoint_to_endpoint` is supported.

Update Java source tests such as `tests/unit/test_worker_feature_source.py` so
they assert the final supported group-kind behavior, not the old
`SUPPORTED_GROUP_KIND = "exact_startpoint_to_endpoint"` shape.

## Documentation Cleanup

Update only current documentation.

At minimum, update `tools/feature_extraction/README.md` and any current docs
that still say:

```text
candidate groups are first K exact startpoint-to-endpoint selectors
selector validation is part of production feature extraction
vivado_path_group_validation.json is a required production artifact
there is no -through path-group construction
first_data_source_pin is relevant to generated group -from behavior
```

Replace with the new truth:

```text
candidate groups are generated from failing seed paths
clustered groups use branch/object bottleneck evidence
clustered Tcl uses -from/-through/-to
fallback groups use exact seed-boundary -from/-to
all covered paths come from the failing seed pool
feature extraction does not mutate constraints during discovery
runtime/controller selects generated candidate IDs
promotion remains based on absolute contest-clock Fmax
```

Do not rewrite old prompt files or historical notes just because they mention
the old flow. Prompt files are implementation instructions, not current runtime
documentation. If a prompt-specific historical statement confuses a current doc,
fix the current doc instead.

## Out Of Scope

Do not change:

- DCP loading,
- checkpoint ownership,
- warm-session lifecycle,
- promotion gate semantics,
- contest-clock Fmax calculation,
- equivalence policy,
- planner/action registry boundaries,
- RapidWright branch extraction behavior,
- path-group clustering decisions,
- generated Tcl semantics,
- runtime/controller selection semantics from Prompt 11.

Do not remove old code that is still actively used by the final runtime or
controller path. Do not keep old code that is used only by obsolete tests,
obsolete schemas, obsolete benchmark flags, or removed artifacts.

## Likely Files To Change

Expected changes should be limited to the files found by the cleanup audit,
likely including:

- `src/fpl26_agent/features/extraction.py`
- `src/fpl26_agent/features/contracts.py`
- `src/fpl26_agent/features/candidate_groups.py`
- `src/fpl26_agent/features/vivado_timing.py`
- `src/fpl26_agent/features/vivado_path_groups.py`
- `src/fpl26_agent/features/rapidwright_mapping.py`
- `src/fpl26_agent/features/cross_group.py`
- `src/fpl26_agent/feature_extraction_limits.py`
- `src/fpl26_agent/config.py`
- `configs/default.yaml`
- `src/fpl26_agent/recipes/physopt_portfolio.py`
- `src/fpl26_agent/sessions/vivado_session.py`
- `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupFeatureService.java`
- `tools/feature_extraction/feature_extraction_benchmark.py`
- `tools/feature_extraction/README.md`
- current docs under `docs/` that describe feature extraction, benchmarking,
  artifacts, architecture, or runtime/controller integration
- `schemas/*.schema.json` that describe old exact selectors or old artifacts
- tests directly covering the touched modules

Any additional file change must be justified in the final response and must
stay tied to Prompt 12 cleanup.

## Unit Test Requirements

Run focused tests for touched modules first.

At minimum, update and run the focused set that covers the new production path
and removed old contracts:

```powershell
python -m pytest tests\unit\test_feature_snapshot_pipeline.py tests\golden\test_feature_snapshot_schema.py tests\golden\test_feature_snapshot_determinism.py -q
python -m pytest tests\unit\test_feature_extraction_limits.py tests\unit\test_feature_extraction_timeline.py -q
python -m pytest tests\unit\test_rapidwright_mapping_payload_limits.py tests\unit\test_physopt_portfolio.py tests\unit\test_runtime_loop_fake.py -q
```

Also run tests for any touched boundary:

```powershell
python -m pytest tests\unit\test_equivalence.py tests\unit\test_history_artifacts.py tests\unit\test_worker_feature_source.py tests\unit\test_tcl_contracts.py -q
```

Because Seam 12 is cross-cutting cleanup, run the full unit/golden suite after
focused tests pass:

```powershell
python -m compileall -q src\fpl26_agent tools\feature_extraction tools\benchmark
python -m pytest tests\unit tests\golden -q
```

Run focused integration tests only if you touched Java/RapidWright worker
integration or an existing focused failure points there. Do not run broad
integration suites merely to compensate for weak focused tests.

## Lightweight Benchmark Requirement

Run one small feature extraction benchmark with the normal production path and
runtime/physopt integration smoke. Prefer `vexriscv_re-place_2025.1`; use
`amd_mini-isp_2025.1` if the preferred DCP is unavailable.

Example command:

```powershell
$stamp = Get-Date -Format "yyyyMMddTHHmmss"
python tools\feature_extraction\feature_extraction_benchmark.py `
  --filter vexriscv_re-place_2025.1 `
  --max-dcps 1 `
  --compile-worker auto `
  --output-dir "tools\feature_extraction\outputs\prompt_12_cleanup_small_$stamp" `
  --max-paths 50 `
  --nworst 3 `
  --top-k-candidate-groups 3 `
  --timing-path-branch-pair-scan-limit 64 `
  --timing-path-segment-fallback-limit 8 `
  --rw-max-net-pips-for-branch-geometry 4096 `
  --rw-max-branch-walk-pips 1024 `
  --rw-hot-net-evaluation-limit 5 `
  --rw-max-hot-net-sink-pins 128 `
  --exercise-runtime-measurement `
  --exercise-physopt-integration `
  --physopt-action physopt.runtime
```

Do not pass removed selector/path-group validation flags. The command should
fail fast if those flags are still required by production code after cleanup.

After the small DCP is stable, run `boom_soc_2025.1` if the DCP is available
and the runtime budget allows it, because the Seam 12 plan calls for one larger
feature extraction benchmark before considering cleanup complete:

```powershell
$stamp = Get-Date -Format "yyyyMMddTHHmmss"
python tools\feature_extraction\feature_extraction_benchmark.py `
  --filter boom_soc_2025.1 `
  --max-dcps 1 `
  --compile-worker auto `
  --output-dir "tools\feature_extraction\outputs\prompt_12_cleanup_boom_soc_$stamp" `
  --max-paths 100 `
  --nworst 100 `
  --top-k-candidate-groups 5 `
  --exercise-runtime-measurement
```

Do not add `--save-output-dcp` unless needed to debug a failure. Do not run the
broader public benchmark set unless the user explicitly approves the runtime
cost or the local benchmark plan already includes it.

Also run a controller/runtime smoke through the general benchmark harness if
Vivado, RapidWright, and a small DCP are available:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --runtime loop --planner scripted --filter vexriscv_re-place_2025.1 --scenarios physopt.runtime --max-dcps 1 --max-iterations 1 --compile-worker auto
```

Real Vivado/RapidWright benchmark runs may require outside-sandbox execution.
Follow `AGENTS.md`: request approval rather than silently replacing the real
benchmark with a dry run.

Inspect:

- benchmark exit status,
- case `logs/timeline.md`,
- `candidate_path_group_snapshot.json`,
- seed-pool export artifact,
- branch extraction artifact,
- anchor resolution artifact,
- generated Tcl artifact,
- Tcl resolution artifact,
- `rapidwright_mapping_report.json`,
- `rapidwright_enrichment.json`,
- `cross_group_context_diagnostics.json`,
- `derived_evidence_flags_diagnostics.json`,
- `final_feature_matrix.json`,
- `final_feature_extraction.json`,
- `physopt_integration_smoke.json` when the physopt smoke runs,
- benchmark summary JSON/Markdown.

Success for this prompt means:

- normal benchmark execution uses the new generated path-group flow,
- no old selector validation or old active exact path-group validation appears
  in the production timeline,
- removed validation artifacts are absent from the required artifact contract,
  or the new contract explicitly documents their removal,
- generated groups cover only failing seed paths,
- `PG_AUTO_0` or current-most-critical group contains the absolute worst
  failing path,
- clustered groups emit and resolve `-from/-through/-to`,
- exact fallback groups emit and resolve `-from/-to`,
- RapidWright enrichment and cross-group context work for the new group shape,
- final feature matrix reflects the new group evidence,
- controller/runtime smoke selects generated groups successfully,
- no DCP loading, checkpoint, promotion, rollback, or equivalence behavior
  changed.

If real tools or DCPs are unavailable, document the environment blocker in the
final response. Do not claim benchmark proof from a skipped run or dry run.

## Failure Handling

Do not delete, skip, or weaken failing tests or benchmark validations merely to
make the run pass.

A failing check should generally be preserved and the implementation fixed when
it still represents intended behavior.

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

Benchmark failures must be investigated. Do not ignore failures that affect
feature extraction production flow, generated group metadata, generated Tcl,
Tcl resolution, RapidWright enrichment, cross-group context, runtime/controller
selection, recipe certificates, artifact writing, imports, or timeline events.

Do not treat suspicious outputs as success. In particular, investigate:

- production timeline still running `validate_candidate_selectors`,
- production timeline still running old active `validate_vivado_path_groups`,
- benchmark summaries still reporting selector-validation/path-group-validation
  counts as successful production work,
- current docs still claiming no `-through` group construction,
- Java still accepting only `exact_startpoint_to_endpoint`,
- generated groups with zero covered seed paths,
- all branch extraction counts stuck at zero without a valid no-failing-path
  explanation,
- high unresolved branch/source/sink/net counts with no diagnosis,
- final matrix still shaped around old selectors,
- runtime physopt selecting stale old exact group IDs or requiring old
  validation artifacts.

## Internet And Documentation

Internet use is allowed whenever useful. You may consult online documentation,
upstream source references, API docs, tool manuals, issue trackers, examples,
or other authoritative sources to verify implementation details.

If exact behavior depends on Vivado Tcl commands, RapidWright APIs, Java worker
behavior, generated artifact formats, schema behavior, benchmark CLI behavior,
or file-format details, verify those APIs locally or against authoritative
documentation. Do not rely on memory for external API behavior.

Mention any external sources used in the final response.

## Completion Criteria

You may finish only when:

- removed old exact selector code is not part of the production path,
- production path-group creation follows the algorithm in `context.md`,
- discovery does not mutate Vivado timing constraints,
- seed selection uses the failing seed pool sorted by slack,
- generated groups cover only failing Vivado seed paths,
- `PG_AUTO_0` or current-most-critical group contains the current absolute
  worst failing path,
- branch evidence is recovered or explicitly diagnosed per timing segment,
- clustered groups emit bounded `-from/-through/-to` predicates,
- exact seed-boundary fallback groups are explicit and marked,
- group width is capped by `MAX_GROUP_WIDTH`,
- generated groups can be selected by the main controller loop,
- old selector/path-group validation config fields and benchmark flags are gone
  unless a documented active runtime compatibility path still requires them,
- schemas/tests no longer require `exact_startpoint_to_endpoint` as the only
  group kind,
- Java no longer rejects non-exact generated group kinds,
- current documentation no longer describes the old exact-selector flow as the
  production truth,
- changes are limited to files required for Prompt 12 cleanup,
- relevant requirements from `context.md` are preserved,
- any external API or tool behavior used by the implementation has been
  verified,
- focused tests pass,
- full unit/golden tests pass,
- the small feature extraction benchmark and controller/runtime smoke pass, or
  real environment blockers are investigated and reported,
- `boom_soc_2025.1` benchmark is run when available and runtime allows, or the
  reason it could not be run is documented,
- benchmark outputs/logs are inspected when benchmarks run,
- no known prompt-related regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
- any justified deviation is documented in
  `docs/feature_extraction_reimplementation/implementation_deviations.md`,
- the final response summarizes what changed, how it was verified, what sources
  or docs were used, and why any removed tests/checks were obsolete.

## Implementation guidance
Important implementation guidance:
MOST IMPORTANT: First of all keep code SIMPLE and MODULAR. Avoid enormous log dumps or convoluted code when easier/shorter code suffices

This prompt was generated with the assistance of an LLM. Treat it as authoritative guidance for the current implementation task, but do not treat every statement as absolute truth without applying engineering judgment. Your own engineering judgment is leading over the literal wording of this prompt when there is a clear conflict, ambiguity, or evidence from the codebase that the prompt is incomplete or slightly incorrect.

However, this does not give permission to invent broad reimplementations, expand the scope beyond the current seam without justification, or ignore established repository rules. Do not deviate from the rules, constraints, or workflows defined in AGENTS.md. Use judgment to implement the intended seam correctly, not to redesign unrelated systems.

Before doing any implementation work, check whether previous agents documented any deviations here:

docs/feature_extraction_reimplementation/implementation_deviations.md

If this file exists, read it and account for any relevant prior deviations before continuing. If it does not exist, create it only if you need to document a deviation yourself.

If you deviate from this prompt in any way, even for a justified reason, briefly document the deviation in:

docs/feature_extraction_reimplementation/implementation_deviations.md

The deviation note should be short but specific. It should explain what was changed or not followed, why the deviation was necessary, and what evidence supports the decision. Do this before continuing with implementation work that depends on the deviation, so future agents can understand the altered path.

Implement everything explicitly requested in this prompt. Do not treat any requested item as optional or defer it unless the prompt itself explicitly says otherwise.

In addition, if you identify missing behavior that is necessary for the feature extraction reimplementation to be correct, complete, or compatible with future seams, use your engineering judgment to decide whether to implement it now. If that behavior is not already implemented and is not specifically assigned to a later implementation stage, implement it as part of the current work rather than leaving a gap for future agents.

Do not leave required or necessary behavior unimplemented based on assumptions. If something appears necessary for the current seam, or necessary to prevent the current seam from becoming incomplete or inconsistent with later seams, and there is no explicit evidence that it belongs to a specific later stage, implement it now.

For additional context, consult the implementation overview for each seam here:

docs/feature_extraction_reimplementation/path_group_implementation_plan.md

If more context is needed, review the surrounding prompts here:

docs/feature_extraction_reimplementation/prompts

Use the current prompt, the implementation plan, the implementation deviations file, and the neighboring prompts together to determine the correct scope. However, do not use ambiguity as a reason to skip required work. Resolve reasonable ambiguities using the existing architecture, tests, benchmarks, implementation intent, and your engineering judgment.

You may edit the feature extraction benchmark in any way you reasonably determine is necessary to support the current implementation. This includes adding extra log data, generating additional artifacts, fixing benchmark bugs, improving diagnostic output, or making the benchmark compatible with the new implementation changes. Benchmark edits should support verification and debugging; they should not hide failures, weaken correctness checks, or make incomplete implementations appear valid.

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
