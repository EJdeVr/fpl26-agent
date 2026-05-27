Prompt 8

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Wire the new failing-seed path-group creation pipeline into a focused benchmark
checkpoint before replacing the full production feature extractor.

This prompt corresponds to Seam 8 in:

```text
docs/feature_extraction_reimplementation/path_group_implementation_plan.md
```

This is the first end-to-end checkpoint for the new algorithm. It should prove,
on a real DCP, that the previous seams work together:

```text
failing seed pool export
-> RapidWright branch extraction
-> branch anchor / emit_through resolution
-> branch-based clustering
-> low-ambiguity Vivado-object fallback
-> generated Tcl rendering
-> cheap Vivado object resolution
-> checkpoint validation artifact
```

This prompt should not replace the production extractor yet unless the local
implementation has already chosen this seam as the explicit integration point.
The normal implementation should be an opt-in benchmark mode that writes
additional artifacts while the old production exact-selector artifacts continue
to be written.

## Required Reading

Read these files before changing code:

- `AGENTS.md`
  - Repository operating rules, benchmark expectations, DCP handling, test
    maintenance policy, and scope discipline.
- `docs/feature_extraction_reimplementation/path_group_implementation_plan.md`
  - Use Seam 8 as this prompt's implementation boundary.
- `docs/feature_extraction_reimplementation/context.md`
  - Source of truth for seed-only group membership, `PG_AUTO_0`, branch status,
    fallback behavior, generated Tcl resolution, metadata, sanity checks, and
    out-of-scope behavior.
- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Primary integration point for the opt-in checkpoint mode and artifact
    writing.
- `tools/feature_extraction/README.md`
  - Existing benchmark command and artifact expectations.
- `src/fpl26_agent/features/path_group_creation.py`
  - Prompt 1/5/6 group model, grouping algorithm, fallback behavior,
    diagnostics, and `to_dict()` shape.
- `src/fpl26_agent/features/vivado_timing.py`
  - Prompt 2 failing seed-pool export API and parser.
- `src/fpl26_agent/features/path_group_branch_extraction.py`
  - Prompt 3 branch extraction API, request/response model, and status fields,
    if implemented as a separate module.
- `src/fpl26_agent/features/path_group_anchor_resolution.py`
  - Prompt 4 anchor and `emit_through` resolution API, if implemented as a
    separate module.
- `src/fpl26_agent/features/vivado_path_groups.py`
  - Prompt 7 generated Tcl rendering and cheap Vivado object resolution API.
- `src/fpl26_agent/features/contracts.py`
  - Artifact naming conventions if you add a named benchmark artifact constant.

If the Prompt 1-7 implementation files are absent or their contracts are not
implemented yet, report that the prompt sequence is out of order instead of
quietly implementing prior seams inside this prompt.

Useful focused tests to inspect or extend:

- `tests/unit/test_path_group_creation.py`
  - Group invariants, clustering behavior, and serialization.
- `tests/unit/test_path_group_branch_extraction.py`
  - Branch extraction status fixtures, if present.
- `tests/unit/test_path_group_anchor_resolution.py`
  - Resolved anchor fixtures, if present.
- `tests/unit/test_path_group_object_fallback.py`
  - Fallback group behavior, if present.
- `tests/unit/test_path_group_tcl_generation.py`
  - Prompt 7 renderer behavior, if present.
- `tests/unit/test_vivado_path_group_resolution.py`
  - Prompt 7 cheap-resolution parser behavior, if present.
- `tests/unit/test_feature_extraction_limits.py`
  - CLI validation expectations if you add new public flags.
- `tests/unit/test_feature_extraction_timeline.py`
  - Timeline expectations if you add a benchmark operation name.

Do not inspect broad historical docs or unrelated runtime/physopt code unless a
focused failure requires it.

## Context

The final strategy is critical-path clustering:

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

## Benchmark Checkpoint Behavior

Add an opt-in benchmark mode that runs the whole new path-group creation
pipeline once after the Vivado and RapidWright sessions are ready.

A clear flag name would be:

```text
--exercise-path-group-seed-clustering-checkpoint
```

When this flag is enabled, the benchmark should:

1. Export the failing seed pool for the target timing context.
2. If the seed pool is empty, write a valid checkpoint artifact with status
   `no_failing_seed_paths` and skip branch/group/Tcl steps.
3. For non-empty seed pools, run branch extraction over the seed path timing
   segments.
4. Resolve branch anchors and legal `emit_through` objects.
5. Build path groups with branch clustering and low-ambiguity fallback.
6. Render generated Tcl for the groups.
7. Run cheap Vivado object resolution for the generated groups.
8. Validate checkpoint invariants.
9. Write an aggregate checkpoint artifact, for example:

```text
path_group_seed_clustering_checkpoint.json
```

The checkpoint flag should call or reuse the previous seam APIs directly. Do
not require users to pass all previous individual exercise flags just to run the
checkpoint. If those flags are also present, avoid running the same expensive
step twice; share results or write the same payload once.

The checkpoint mode must not:

- create active Vivado path groups during discovery,
- run `phys_opt_design`,
- run software masking,
- save output DCPs,
- alter DCP loading/checkpoint ownership,
- replace the old production feature extraction path unless this prompt is
  explicitly chosen as the integration point.

## Aggregate Artifact Shape

The aggregate artifact should be compact but strong enough to audit the full
pipeline. Use local naming if an existing schema convention has already been
created, but include at least:

```text
schema_version
status
target_clock_or_group
requested_group_count
generated_group_count
seed_pool_size
seed_pool_nworst
failing_seed_count
seed_pool_slack_order_preserved
absolute_worst_seed_path_id
pg_auto_0_contains_absolute_worst
branch_extraction_segment_count
branch_status_counts
branch_unresolved_reason_counts
anchor_candidate_count
resolved_emit_through_count
clustered_group_count
exact_seed_boundary_group_count
object_fallback_group_count
covered_seed_path_count
seed_pool_covered_by_generated_groups
max_group_width
max_observed_group_width
generated_tcl_group_count
tcl_resolution_status
old_production_artifacts_present
timeline_operation_names
checks
artifact_paths
```

The `checks` section should list each invariant with:

```text
name
status = pass | fail | warning | skipped
message
```

Use `warning` sparingly. Do not make a suspicious or invalid result appear
successful by moving it to a warning bucket. For example, a non-empty seed pool
with zero branch extraction attempts is a failure. A non-empty seed pool with
all branch segments unresolved may be acceptable only if every unresolved
segment has a specific reason and the artifact makes this easy to inspect; it
should be investigated and clearly summarized.

Include paths or artifact names for the previous seam outputs, using local
artifact names if they differ:

```text
path_group_seed_pool_export.json
path_group_branch_extraction.json
path_group_anchor_resolution.json
path_group_branch_clusters.json
path_group_object_fallback_clusters.json
path_group_generated_tcl.json
path_group_tcl_resolution.json
```

If some previous seam stores its payload under a combined artifact, point to the
combined artifact and record the relevant section name.

## Required Invariants

The checkpoint validator must enforce these invariants for a non-empty failing
seed pool:

- the seed pool contains only failing paths, or positive-slack paths have been
  filtered out before grouping,
- seed paths preserve Vivado slack/rank order,
- `PG_AUTO_0` exists,
- `PG_AUTO_0` contains the absolute worst failing seed path,
- every covered path in every group belongs to the failing seed pool,
- no group covers a non-failing or non-seed path,
- every group includes its seed path,
- grouped path count is less than or equal to `N_GROUPS`,
- every group has non-empty `from_set` and `to_set`,
- `group_width == len(from_set) * len(to_set)` for every group,
- no group has `group_width > MAX_GROUP_WIDTH`,
- clustered groups have non-empty `emit_through`,
- exact fallback groups have `no_through_fallback = true`,
- exact fallback groups cover exactly one seed path,
- object-fallback groups are marked as fallback evidence rather than proven
  branch overlap,
- exact duplicate predicates are absent,
- generated Tcl exists for every generated group,
- cheap Tcl resolution reports non-empty FROM and TO for every group,
- cheap Tcl resolution reports non-empty THROUGH for every clustered group,
- exact fallback generated Tcl does not contain `-through`,
- branch extraction reports either resolved status or specific unresolved
  reasons for every attempted segment.

For an empty failing seed pool:

- no generated groups is valid,
- group/Tcl resolution steps may be skipped,
- the aggregate status should clearly be `no_failing_seed_paths`,
- old production artifacts should still write unless the benchmark itself
  fails earlier.

## Timeline And Summary

Add a clear timeline operation name for the aggregate checkpoint, for example:

```text
path_group_seed_clustering_checkpoint
```

If individual substeps are timed, use names that are easy to correlate with
artifacts, such as:

```text
export_failing_seed_pool
extract_path_group_branches
resolve_path_group_anchors
create_path_group_clusters
render_generated_path_group_tcl
resolve_generated_path_group_tcl
validate_seed_clustering_checkpoint
```

The benchmark summary or case logs should include a short status summary:

```text
checkpoint status
failing seed count
generated group count
PG_AUTO_0 check result
branch resolved/unresolved counts
Tcl resolution status
aggregate artifact path
```

Keep logs concise. Do not dump full seed paths, full branch resources, or huge
Tcl blobs into console summaries.

## Old Production Artifact Compatibility

Until the full production extractor is replaced in a later seam, this prompt
should preserve the old benchmark artifacts:

```text
candidate_path_group_snapshot.json
vivado_critical_paths.json
vivado_path_group_validation.json
rapidwright_enrichment.json
final_feature_matrix.json
```

The new checkpoint artifacts are additional evidence. They should not break the
old exact-selector benchmark path unless this prompt is deliberately chosen as
the integration point and the artifact contract is updated accordingly.

If the local implementation has already integrated the new path-group builder
into the production extractor before this prompt, preserve the same checkpoint
invariants and explain the integration choice in the final response.

## Out Of Scope

Do not implement later seams in this prompt:

- predicate-based representative path matching for RapidWright enrichment,
- cross-group context updates for new predicates,
- Java enrichment changes for new group kinds,
- full feature snapshot replacement,
- main controller/runtime path-group selection,
- physopt recipe execution,
- promotion/rollback changes,
- cleanup of old exact-selector extraction code.

Do not modify DCP loading, checkpoint identity, official output checkpoint
ownership, or runtime promotion behavior.

## Likely Files To Change

Expected changes should be limited to:

- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Add the opt-in checkpoint flag, orchestration, artifact writing, timeline
    event, and summary fields.
- `src/fpl26_agent/features/path_group_creation.py`
  - Add or expose a small checkpoint validation helper if that belongs with the
    group model.
- `src/fpl26_agent/features/vivado_path_groups.py`
  - Reuse Prompt 7 renderer/resolution exports as inputs to the checkpoint.
- `src/fpl26_agent/features/contracts.py`
  - Only if you add a stable artifact filename constant.
- `tests/unit/test_path_group_seed_clustering_checkpoint.py`
  - New focused tests for aggregate validation and benchmark payload shape.
- `tests/unit/test_feature_extraction_limits.py`
  - Only if you add new CLI validation or limit policy names.
- `tests/unit/test_feature_extraction_timeline.py`
  - Only if timeline expectations need a narrow update.
- `tools/feature_extraction/README.md`
  - Only if you add a user-facing benchmark flag that needs one-line
    documentation.

Any additional file change must be justified in the final response and must
stay strictly tied to Prompt 8.

## Unit Test Requirements

Add focused tests for the checkpoint behavior.

Cover at least:

- checkpoint payload accepts a valid non-empty pipeline result,
- checkpoint payload accepts an empty failing seed pool with
  `no_failing_seed_paths`,
- non-empty seed pool with no `PG_AUTO_0` fails,
- `PG_AUTO_0` missing the absolute worst failing seed path fails,
- group covering a non-seed path fails,
- non-failing path admitted to a group fails,
- group count greater than `N_GROUPS` fails,
- empty `from_set` or `to_set` fails,
- mismatched `group_width` fails,
- `group_width > MAX_GROUP_WIDTH` fails,
- clustered group with missing `emit_through` fails,
- exact fallback group with `-through` or non-null `emit_through` fails,
- exact fallback group covering more than one path fails,
- duplicate predicate fails,
- missing generated Tcl for a group fails,
- failed cheap resolution for FROM, TO, or clustered THROUGH fails,
- branch segment without resolved status or specific unresolved reason fails,
- benchmark CLI flag is parsed and reported in config/summary,
- checkpoint artifact path appears in benchmark case summary.

Run focused tests, adjusting file names to match where you placed coverage:

```powershell
python -m pytest tests\unit\test_path_group_seed_clustering_checkpoint.py -q
```

Also run relevant existing regression tests:

```powershell
python -m pytest tests\unit\test_path_group_creation.py tests\unit\test_feature_extraction_limits.py tests\unit\test_feature_extraction_timeline.py -q
```

Do not run the full unit suite unless a focused failure indicates broader
fallout.

## Lightweight Benchmark Requirement

Run one small feature extraction benchmark smoke with the seed-path clustering
checkpoint enabled. Prefer `vexriscv_re-place_2025.1`; use
`amd_mini-isp_2025.1` if the preferred DCP is unavailable.

Example command, assuming the suggested flag name:

```powershell
$stamp = Get-Date -Format "yyyyMMddTHHmmss"
python tools\feature_extraction\feature_extraction_benchmark.py `
  --filter vexriscv_re-place_2025.1 `
  --max-dcps 1 `
  --compile-worker auto `
  --output-dir "tools\feature_extraction\outputs\prompt_8_seed_clustering_checkpoint_$stamp" `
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
  --rw-max-hot-net-sink-pins 128 `
  --exercise-path-group-seed-clustering-checkpoint
```

Do not add `--exercise-physopt-integration`.

Do not add `--save-output-dcp` unless needed to debug a failure.

After the small case is stable, run `boom_soc_2025.1` as an additional
checkpoint if the DCP and runtime budget are available. If it is not practical
in the current environment, document that deferral in the final response rather
than pretending it ran.

Real Vivado/RapidWright benchmark runs may require outside-sandbox execution.
Follow `AGENTS.md`: request approval rather than silently replacing the real
benchmark with a dry run.

Inspect:

- benchmark exit status,
- case `logs/timeline.md`,
- `path_group_seed_clustering_checkpoint.json`,
- individual new path-group artifacts from Prompts 2-7,
- existing old production artifacts:
  - `candidate_path_group_snapshot.json`,
  - `vivado_critical_paths.json`,
  - `vivado_path_group_validation.json`,
  - `rapidwright_enrichment.json`,
  - `final_feature_matrix.json`.

Success for this prompt means:

- the aggregate checkpoint artifact exists and parses as JSON,
- the artifact status is `ok` or `no_failing_seed_paths`,
- for non-empty seed pools, `PG_AUTO_0` contains the absolute worst failing
  path,
- branch extraction attempted the expected seed timing segments and reports
  resolved or specifically unresolved status,
- clustered groups cover only failing seed paths,
- exact fallback groups are explicit and marked,
- generated Tcl resolves non-empty through cheap resolution,
- no group exceeds `MAX_GROUP_WIDTH`,
- old production exact-selector benchmark artifacts still write unless the seam
  was explicitly chosen as the integration point,
- no DCP loading, checkpoint, runtime, or physopt behavior changed.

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

Benchmark failures must be investigated. Do not ignore failures that affect the
seed-pool export, branch extraction, anchor resolution, clustering, fallback,
Tcl rendering, cheap resolution, aggregate artifact writing, imports, timeline,
or existing exact-selector artifacts.

Do not treat suspicious outputs as success. In particular, investigate:

- non-empty seed pools with zero branch extraction attempts,
- all branch segments unresolved without specific reasons,
- generated group counts that are always zero for non-empty seed pools,
- missing `PG_AUTO_0`,
- empty resolved FROM/TO/THROUGH sets,
- missing old production artifacts when this seam is not replacing production.

## Internet And Documentation

Internet use is allowed whenever useful. You may consult online documentation,
upstream source references, API docs, tool manuals, issue trackers, examples,
or other authoritative sources to verify implementation details.

If exact behavior depends on Vivado Tcl commands, RapidWright APIs, benchmark
artifact formats, or DCP/tool behavior, verify those APIs locally or against
official documentation. Do not rely on memory for external API behavior.

Mention any external sources used in the final response.

## Completion Criteria

You may finish only when:

- the opt-in seed-path clustering checkpoint benchmark mode exists,
- the checkpoint mode runs the previous seam APIs together without requiring
  users to pass every prior exercise flag,
- the aggregate checkpoint artifact is written and validates the required
  invariants,
- `PG_AUTO_0` is checked against the absolute worst failing seed path for
  non-empty seed pools,
- branch extraction status is summarized and suspicious all-zero behavior is not
  hidden,
- clustered groups are proven to cover only failing seed paths,
- exact fallback groups are explicit and marked,
- generated Tcl cheap resolution is checked and summarized,
- old production exact-selector artifacts still write unless this seam was
  explicitly chosen as the integration point,
- changes are limited to the files required for Prompt 8,
- relevant requirements from `context.md` are preserved,
- any external API or tool behavior used by the implementation has been
  verified,
- focused unit tests pass,
- the lightweight feature extraction benchmark checkpoint passes on a small DCP,
  or a real environment blocker is investigated and reported,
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