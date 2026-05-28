Prompt 10

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Integrate the new failing-seed path-group builder into production feature
extraction.

This prompt corresponds to Seam 10 in:

```text
docs/feature_extraction_reimplementation/path_group_implementation_plan.md
```

Replace the old production sequence:

```text
export critical paths
build exact candidate groups
validate exact selectors
validate generated exact path groups
```

with:

```text
export failing seed pool and timing segments
recover RapidWright branch evidence
build critical-path branch clusters
cheap-resolve generated Tcl objects
write generated group Tcl and metadata
continue RapidWright enrichment, blockers, cross-group context, evidence flags,
and final matrix generation
```

This is the production feature snapshot integration seam. The controller/runtime
path-group action selection changes belong to Seam 11. Cleanup of unused old
exact-selector code belongs to Seam 12.

## Required Reading

Read these files before changing code:

- `AGENTS.md`
  - Repository operating rules, benchmark expectations, DCP handling, test
    maintenance policy, and scope discipline.
- `docs/feature_extraction_reimplementation/path_group_implementation_plan.md`
  - Use Seam 10 as this prompt's implementation boundary.
- `docs/feature_extraction_reimplementation/context.md`
  - Source of truth for seed-only group membership, final group kinds, seed-pool
    query, branch/fallback decisions, generated Tcl, metadata, sanity checks,
    and out-of-scope behavior.
- `src/fpl26_agent/features/extraction.py`
  - Production `extract_feature_evidence(...)` orchestration, config, artifact
    assembly, bundle validation, and final `FeatureEvidenceExtractionResult`.
- `src/fpl26_agent/features/contracts.py`
  - Artifact filename constants, schema summary, and selector/group contract
    constants that may need versioned updates.
- `src/fpl26_agent/features/llm_matrix.py`
  - Compact final feature matrix projection. Update it only for the new
    production group shape.
- `src/fpl26_agent/features/path_group_creation.py`
  - New generated group model and clustering/fallback result.
- `src/fpl26_agent/features/vivado_timing.py`
  - Failing seed-pool export API and seed path evidence.
- `src/fpl26_agent/features/path_group_branch_extraction.py`
  - Branch extraction API, if implemented as a separate module.
- `src/fpl26_agent/features/path_group_anchor_resolution.py`
  - Anchor and `emit_through` resolution API, if implemented as a separate
    module.
- `src/fpl26_agent/features/vivado_path_groups.py`
  - Generated Tcl rendering and cheap Vivado object resolution API.
- `src/fpl26_agent/features/rapidwright_mapping.py`
  - Predicate-based RapidWright mapping/enrichment API from Prompt 9.
- `src/fpl26_agent/features/cross_group.py`
  - Predicate-aware cross-group context from Prompt 9.
- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Main benchmark harness that must now exercise the new production path by
    default.
- `tools/feature_extraction/README.md`
  - Update only if user-facing benchmark artifacts/commands change.

If the Prompt 1-9 implementation files are absent or their contracts are not
implemented yet, report that the prompt sequence is out of order instead of
quietly implementing prior seams inside this prompt.

Useful focused tests to inspect or extend:

- `tests/unit/test_feature_snapshot_pipeline.py`
  - Feature snapshot validation and final matrix projection expectations.
- `tests/golden/test_feature_snapshot_schema.py`
  - JSON schema coverage for feature artifacts.
- `tests/golden/test_feature_snapshot_determinism.py`
  - Determinism of projected feature snapshots.
- `tests/unit/test_rapidwright_mapping_payload_limits.py`
  - Existing payload-cap behavior that must remain true.
- Prompt-specific tests added by Prompts 1-9.
- `tests/unit/test_feature_extraction_limits.py`
  - Config/limit expectations if you add or remove production knobs.
- `tests/unit/test_feature_extraction_timeline.py`
  - Timeline expectations if operation names change.

Do not inspect broad historical docs or unrelated runtime/physopt code unless a
focused failure requires it.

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

The important fixed parameters are:

```text
N_GROUPS = 5
SEED_POOL_SIZE = 100
SEED_POOL_NWORST = 100
MAX_GROUP_WIDTH = 512
```

The seed pool is the entire universe for path-group construction. A generated
group may cover one seed path or multiple seed paths, but every covered path
must come from the failing seed pool. `PG_AUTO_0` must contain the current
absolute worst failing setup path when any failing paths are available.

## Production Extraction Flow

Update `extract_feature_evidence(...)` so the production path no longer calls
the old exact-selector group builder or old active generated path-group
validation.

Remove these operations from the production feature extraction sequence:

```text
build_candidate_path_group_snapshot from exact_startpoint_to_endpoint selectors
validate_candidate_selectors
validate_vivado_path_groups using active group_path/report_timing -group
```

Replace them with operations equivalent to:

```text
export_failing_seed_pool
extract_path_group_branches
resolve_path_group_anchors
create_path_group_clusters
render_generated_path_group_tcl
resolve_generated_path_group_tcl
validate_seed_clustering_checkpoint
build_global_context
enrich_candidate_path_groups using predicate-aware mapping
collect/apply blockers
build_cross_group_context using predicate-aware relationships
add_derived_evidence_flags
validate_evidence_bundle
build_artifact_payloads
```

Use exact local function names from the previous prompts. Keep the operation log
and benchmark timeline names clear and stable.

The new production flow must still:

- build `global_context.json`,
- collect Vivado congestion summary,
- run RapidWright enrichment,
- collect/apply Vivado blockers,
- build cross-group context,
- add derived evidence flags,
- build `final_feature_matrix.json`,
- return a complete `FeatureEvidenceExtractionResult`.

If the failing seed pool is empty, produce a valid feature extraction result
with no candidate groups, a clear `no_failing_seed_paths` status in the new
path-group artifacts, and final artifacts that still validate.

## Candidate Snapshot Shape

The production `candidate_path_group_snapshot.json` should now describe the new
generated groups, not old exact selectors.

Each group should include the metadata required by `context.md`:

```text
group name
group kind
seed path id
seed rank
seed slack
seed startpoint
seed endpoint
covered seed path ids
covered seed count
from_set
to_set
group_width
configured MAX_GROUP_WIDTH
seed pool size
seed pool nworst
seed pool failing path count
no_through_fallback flag
match_anchor kind
match_anchor physical resource names
emit_through object kind
emit_through object name
emit_through resolver kind
branch extraction source
branch resolution status counts
unknown branch count
definite different branch count
admission reason per covered path
rejection reason samples, capped
generated_group_path_tcl
generated Tcl cheap-resolution summary
```

For every covered path entry, record:

```text
path id
rank
slack
startpoint
endpoint
admission_reason
branch_overlap_status
emit_through_present
```

Do not store inferred root-cause labels as part of path group creation. The
group metadata should describe evidence and decisions, not claim cause.

The snapshot should preserve the existing high-level concepts that downstream
code expects where they still make sense:

```text
schema_version
iteration
target_clock
current_most_critical_group_id
candidate_path_groups
cross_group_context
```

`current_most_critical_group_id` must refer to the group containing the absolute
worst failing seed path when any group exists.

## Artifact Contract

Update artifacts so production evidence reflects the new path-group flow.

Keep stable artifact names where they still represent the same high-level
contract:

```text
candidate_path_group_snapshot.json
global_context.json
rapidwright_mapping_report.json
rapidwright_enrichment.json
cross_group_context_diagnostics.json
derived_evidence_flags_diagnostics.json
final_feature_matrix.json
final_feature_extraction.json
```

The Vivado timing export artifact may keep the old filename:

```text
vivado_critical_paths.json
```

only if it clearly contains the failing seed-pool export, with schema/mode
metadata such as:

```text
mode = seed_pool
setup = true
max_paths_requested = 100
nworst_requested = 100
slack_lesser_than = 0.0 or python_slack_filter = true
unique_pins = true
sort_by = slack
no_report_unconstrained = true
```

If that would be misleading in the local implementation, add a new stable
artifact such as:

```text
path_group_seed_pool_export.json
```

and update `contracts.py`, schema summaries, benchmark initial artifact writing,
and tests accordingly.

Add production artifacts for new path-group stages where they are not already
represented in the snapshot:

```text
path_group_branch_extraction.json
path_group_anchor_resolution.json
path_group_generated_tcl.json
path_group_tcl_resolution.json
path_group_seed_clustering_checkpoint.json
```

Use local names if previous prompts established stable artifact constants.

The old artifacts:

```text
selector_validation.json
vivado_path_group_validation.json
```

must not pretend that old validation ran if it no longer does. Prefer replacing
them in `FEATURE_EXTRACTION_ARTIFACT_FILENAMES` with the new artifacts. If the
benchmark harness still needs these filenames during transition, write explicit
`not_applicable` artifacts with a reason such as:

```text
replaced_by_failing_seed_path_group_creation
```

Do not run old selector validation or active `group_path` validation merely to
populate legacy artifacts.

Update schema versions whenever the contract changes. Keep schema changes
focused on the production artifact shape needed by this seam.

## Final Feature Matrix

Update `final_feature_matrix.json` projection for the new candidate group shape.

The compact LLM-facing matrix should expose high-signal group evidence such as:

```text
group kind
whether exact seed fallback
seed rank/slack
covered seed count
group width
match-anchor kind
emit-through object kind
branch status counts
admission reason counts
route/geometry/fanout/pressure evidence from enrichment
cross-group relationship evidence
```

Preserve existing compactness rules. If the current projection excludes raw
net/pin names, generated Tcl, full branch resource lists, or verbose logs, keep
excluding them unless a focused downstream contract requires otherwise.

The final matrix must not include stale exact-selector-only fields as if they
still drive the group, for example:

```text
selector_timing_sample_partial
hold_margin_available_for_selector
selector validation status
```

unless they are explicitly retained as deprecated or not-applicable metadata
with clear naming.

## Bundle Validation

Update `_validate_evidence_bundle(...)` and related validators so they validate
the new production shape.

Required checks include:

- every covered path belongs to the failing seed pool,
- `current_most_critical_group_id` references an emitted group when groups
  exist,
- `PG_AUTO_0` or the current-most-critical group contains the absolute worst
  failing seed path,
- every group includes its seed path,
- `from_set` and `to_set` are non-empty for every group,
- `group_width == len(from_set) * len(to_set)`,
- `group_width <= MAX_GROUP_WIDTH`,
- clustered groups have non-empty `emit_through`,
- exact fallback groups have `no_through_fallback = true`,
- exact fallback groups cover exactly one seed path,
- generated Tcl exists for every generated group,
- cheap resolution succeeded for FROM/TO and clustered THROUGH objects,
- exact duplicate predicates are absent,
- RapidWright mapping/enrichment group IDs match the snapshot group IDs,
- cross-group context references the current most-critical group,
- derived evidence flags are present and valid for every emitted group.

If there are no failing seed paths, validators should accept a zero-group
snapshot with explicit no-failing-path status and no fake candidate groups.

## Benchmark Behavior

After this seam, the normal feature extraction benchmark should exercise the new
production path by default. The previous opt-in checkpoint flags from Prompts
2-9 may remain for debugging, but they should not be required to generate the
new production artifacts.

The benchmark summary should record:

```text
failing seed count
generated group count
current most-critical group ID
PG_AUTO_0 / absolute-worst check status
clustered group count
exact fallback group count
object fallback group count
branch resolved/unresolved counts
generated Tcl resolution status
final matrix path
```

Keep summaries compact. Do not dump full seed paths, full branch resources, or
generated Tcl blobs to console output.

## Out Of Scope

Do not implement later seams in this prompt:

- main controller/runtime path-group selection,
- making scoped optimization consume the new generated Tcl,
- physopt recipe execution changes,
- promotion/rollback changes,
- cleanup/removal of old exact-selector code and flags.

It is acceptable for old helper functions to remain unused after this seam.
Deleting them belongs to Seam 12.

Do not modify DCP loading, checkpoint identity, official output checkpoint
ownership, runtime promotion behavior, or recipe/action semantics.

## Likely Files To Change

Expected changes should be limited to:

- `src/fpl26_agent/features/extraction.py`
  - Replace production orchestration, artifact assembly, result fields, and
    bundle validation.
- `src/fpl26_agent/features/contracts.py`
  - Update artifact constants and schema summary for the new production
    artifacts.
- `src/fpl26_agent/features/llm_matrix.py`
  - Update compact projection for new group metadata.
- `schemas/candidate_path_group_snapshot.schema.json`
  - Update schema if this repo validates candidate snapshots against JSON
    schema.
- Other `schemas/*.schema.json`
  - Only if artifact contract changes require it.
- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Update benchmark summary, initial artifact expectations, and artifact
    inspection behavior.
- `tools/feature_extraction/README.md`
  - Update the feature extraction benchmark description and artifact list.
- `tests/unit/test_feature_snapshot_pipeline.py`
  - Update production pipeline and final matrix tests.
- `tests/golden/test_feature_snapshot_schema.py`
  - Update schema tests if schema changed.
- `tests/golden/test_feature_snapshot_determinism.py`
  - Update determinism expectations for new group shape.
- `tests/unit/test_feature_extraction_limits.py`
  - Only if config/limit policy changes.
- `tests/unit/test_feature_extraction_timeline.py`
  - Only if operation names change.

Any additional file change must be justified in the final response and must
stay strictly tied to Prompt 10.

## Unit Test Requirements

Add or update focused tests for production feature snapshot integration.

Cover at least:

- `extract_feature_evidence(...)` uses the new seed-path clustering pipeline
  rather than `build_candidate_path_group_snapshot`,
  `validate_candidate_selectors`, or old active `validate_vivado_path_groups`,
- production zero-failing-seed case returns a valid zero-group snapshot and
  final matrix,
- non-empty seed pool produces `current_most_critical_group_id` pointing at the
  group containing the absolute worst failing seed path,
- production snapshot includes generated groups, generated Tcl, cheap-resolution
  summaries, covered seed path metadata, branch status counts, match-anchor
  metadata, `emit_through` metadata, fallback metadata, group width, and
  `MAX_GROUP_WIDTH`,
- old selector-validation artifacts are removed from the required contract or
  explicitly marked `not_applicable` without running old validation,
- `vivado_critical_paths.json` is either the failing seed-pool export with clear
  seed-pool metadata or a new seed-pool artifact is written,
- RapidWright mapping/enrichment consumes the new predicate snapshot,
- blockers still attach to groups,
- cross-group context still validates,
- derived evidence flags still attach to every group,
- final feature matrix projection includes new group evidence and excludes stale
  exact-selector-only fields,
- JSON schemas validate the new snapshot shape,
- artifact filenames in `contracts.py`, benchmark initial artifacts, and schema
  contract summaries agree.

Run focused tests, adjusting file names to match where you placed coverage:

```powershell
python -m pytest tests\unit\test_feature_snapshot_pipeline.py tests\golden\test_feature_snapshot_schema.py tests\golden\test_feature_snapshot_determinism.py -q
```

Also run relevant existing regression tests:

```powershell
python -m pytest tests\unit\test_rapidwright_mapping_payload_limits.py tests\unit\test_feature_extraction_limits.py tests\unit\test_feature_extraction_timeline.py -q
```

Do not run the full unit suite unless a focused failure indicates broader
fallout.

## Lightweight Benchmark Requirement

Run one small feature extraction benchmark smoke using the normal production
path. Prefer `vexriscv_re-place_2025.1`; use `amd_mini-isp_2025.1` if the
preferred DCP is unavailable.

Example command:

```powershell
$stamp = Get-Date -Format "yyyyMMddTHHmmss"
python tools\feature_extraction\feature_extraction_benchmark.py `
  --filter vexriscv_re-place_2025.1 `
  --max-dcps 1 `
  --compile-worker auto `
  --output-dir "tools\feature_extraction\outputs\prompt_10_feature_snapshot_$stamp" `
  --max-paths 50 `
  --nworst 3 `
  --top-k-candidate-groups 3 `
  --selector-validation-max-paths 10 `
  --selector-validation-nworst 10 `
  --path-group-validation-max-paths 10 `
  --path-group-validation-nworst 10 `
  --timing-path-branch-pair-scan-limit 64 `
  --timing-path-segment-fallback-limit 8 `
  --rw-max-net-pips-for-branch-geometry 4096 `
  --rw-max-branch-walk-pips 1024 `
  --rw-hot-net-evaluation-limit 5 `
  --rw-max-hot-net-sink-pins 128
```

If legacy selector/path-group validation CLI flags are still present during this
seam, they may be accepted for backward CLI compatibility, but the new
production extractor must not rely on them. The benchmark summary should make
clear which new path-group settings were actually used.

Also run a runtime measurement smoke if available and not prohibitively
expensive:

```powershell
$stamp = Get-Date -Format "yyyyMMddTHHmmss"
python tools\feature_extraction\feature_extraction_benchmark.py `
  --filter vexriscv_re-place_2025.1 `
  --max-dcps 1 `
  --compile-worker auto `
  --output-dir "tools\feature_extraction\outputs\prompt_10_runtime_measurement_$stamp" `
  --max-paths 50 `
  --nworst 3 `
  --top-k-candidate-groups 3 `
  --timing-path-branch-pair-scan-limit 64 `
  --timing-path-segment-fallback-limit 8 `
  --rw-max-net-pips-for-branch-geometry 4096 `
  --rw-max-branch-walk-pips 1024 `
  --rw-hot-net-evaluation-limit 5 `
  --rw-max-hot-net-sink-pins 128 `
  --exercise-runtime-measurement
```

Do not add `--exercise-physopt-integration`.

Do not add `--save-output-dcp` unless needed to debug a failure.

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
- benchmark summary JSON/Markdown.

Success for this prompt means:

- normal benchmark execution writes the new production path-group artifacts,
- old exact-selector production sequence is not used,
- non-empty seed pools produce groups covering only failing seed paths,
- `current_most_critical_group_id` points at the absolute-worst-containing
  group,
- generated Tcl resolves non-empty through cheap resolution,
- RapidWright enrichment and cross-group context complete for the new group
  shape,
- final feature matrix exists, parses as JSON, and projects the new group
  evidence,
- no DCP loading, checkpoint, runtime promotion, or physopt behavior changed.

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
seed-pool export, branch extraction, group creation, generated Tcl resolution,
RapidWright enrichment, blockers, cross-group context, derived flags, final
matrix projection, artifact writing, imports, or timeline events.

Do not treat suspicious outputs as success. In particular, investigate:

- non-empty seed pools with zero generated groups,
- generated groups that do not cover the absolute worst failing seed path,
- groups covering paths outside the failing seed pool,
- all branch extraction counts stuck at zero without a valid no-failing-path
  explanation,
- missing generated Tcl or empty cheap-resolution objects,
- final matrix still shaped around exact selectors,
- legacy validation artifacts that look successful even though old validation
  did not run.

## Internet And Documentation

Internet use is allowed whenever useful. You may consult online documentation,
upstream source references, API docs, tool manuals, issue trackers, examples,
or other authoritative sources to verify implementation details.

If exact behavior depends on Vivado Tcl commands, RapidWright APIs, benchmark
artifact formats, schema behavior, or DCP/tool behavior, verify those APIs
locally or against official documentation. Do not rely on memory for external
API behavior.

Mention any external sources used in the final response.

## Completion Criteria

You may finish only when:

- `extract_feature_evidence(...)` uses the new failing-seed path-group creation
  flow in production,
- old exact-selector construction and validation are not part of the production
  extraction sequence,
- production artifacts include seed-pool, branch extraction, group creation,
  generated Tcl, cheap-resolution, mapping/enrichment, cross-group, derived
  flags, and final matrix evidence,
- `candidate_path_group_snapshot.json` describes the new generated group shape,
- final feature matrix projection is updated for the new group evidence,
- bundle validation enforces the new invariants from `context.md`,
- changes are limited to the files required for Prompt 10,
- relevant requirements from `context.md` are preserved,
- any external API or tool behavior used by the implementation has been
  verified,
- focused unit/golden tests pass,
- the lightweight feature extraction benchmark production smoke passes on a
  small DCP, or a real environment blocker is investigated and reported,
- benchmark outputs/logs are inspected when the benchmark runs,
- no known prompt-related regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
- the final response summarizes what changed, how it was verified, what sources
  or docs were used, and what remains intentionally deferred to later prompts.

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