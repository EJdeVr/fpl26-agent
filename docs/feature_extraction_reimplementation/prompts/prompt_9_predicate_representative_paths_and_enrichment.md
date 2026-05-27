Prompt 9

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Update RapidWright mapping, Java enrichment, and cross-group context to
understand the new failing-seed path-group predicates.

This prompt corresponds to Seam 9 in:

```text
docs/feature_extraction_reimplementation/path_group_implementation_plan.md
```

This prompt consumes the generated groups and cheap-resolution artifacts from
Prompts 1-8. It should prove that downstream enrichment can work with:

```text
critical_path_branch_cluster
exact_seed_boundary
```

or equivalent local names established by the earlier prompts.

This prompt should not replace the full production feature extractor yet. That
belongs to Seam 10. The normal implementation should add an opt-in benchmark
mode and focused helper APIs that can enrich the new group predicates while the
old production exact-selector artifacts continue to work.

## Required Reading

Read these files before changing code:

- `AGENTS.md`
  - Repository operating rules, benchmark expectations, DCP handling, test
    maintenance policy, and scope discipline.
- `docs/feature_extraction_reimplementation/path_group_implementation_plan.md`
  - Use Seam 9 as this prompt's implementation boundary.
- `docs/feature_extraction_reimplementation/context.md`
  - Source of truth for seed-only group membership, group kinds, metadata,
    branch/fallback admission reasons, generated Tcl constraints, and
    out-of-scope behavior.
- `src/fpl26_agent/features/path_group_creation.py`
  - New generated group model, covered seed path metadata, `from_set`,
    `to_set`, `match_anchor`, `emit_through`, group width, fallback markers, and
    serialization.
- `src/fpl26_agent/features/vivado_timing.py`
  - Failing seed-pool export and seed path records used to recover
    representative paths.
- `src/fpl26_agent/features/rapidwright_mapping.py`
  - Current Python payload builder and mapping/enrichment validators. This is
    where old exact-selector representative-path matching must be adapted.
- `src/fpl26_agent/features/cross_group.py`
  - Current cross-group context builder. It currently assumes exact selector
    data sources and must be updated to use the new predicate evidence.
- `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupFeatureService.java`
  - Java worker candidate-group parser, group-kind validation, object
    resolution, route geometry, fanout, pressure, and enrichment output.
- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Focused benchmark entry point and the right place for an opt-in predicate
    enrichment smoke mode or artifact.
- `tools/feature_extraction/README.md`
  - Existing benchmark command and artifact expectations.

If the Prompt 1-8 implementation files are absent or their contracts are not
implemented yet, report that the prompt sequence is out of order instead of
quietly implementing prior seams inside this prompt.

Useful focused tests to inspect or extend:

- `tests/unit/test_rapidwright_mapping_payload_limits.py`
  - Current Python mapping payload caps and exact-selector assumptions.
- `tests/unit/test_rapidwright_route_geometry_limits.py`
  - Existing route geometry cap behavior.
- `tests/unit/test_rapidwright_route_branch_evaluation_limits.py`
  - Existing route-branch diagnostics and budget behavior.
- `tests/unit/test_rapidwright_fanout_limits.py`
  - Existing fanout evidence caps.
- `tests/unit/test_feature_snapshot_pipeline.py`
  - Snapshot pipeline expectations if you add new predicate enrichment helpers.
- `tests/golden/test_feature_snapshot_schema.py`
  - Only if you intentionally change shared artifact schema.
- `tests/integration/test_rw_worker_feature_snapshot.py`
  - Real worker smoke pattern. Do not require this broad integration test unless
    a focused Java/worker check needs it.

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

The seed pool is the entire universe for path-group construction. A generated
group may cover one seed path or multiple seed paths, but every covered path
must come from the failing seed pool.

RapidWright physical evidence may explain why paths are grouped, but Vivado
timing paths define which paths currently matter. This prompt must preserve that
boundary: enrichment may add evidence about the generated groups, but it must
not expand group membership beyond the recorded covered seed paths.

## Current Behavior To Replace

The current downstream feature extraction path is built around old exact
startpoint-to-endpoint selectors.

In Python mapping, the existing flow matches Vivado timing paths back to a group
by rebuilding an `exact_startpoint_to_endpoint` selector and deriving a candidate
group ID from:

```text
timing_startpoint_pin
first_data_source_pin
timing_endpoint_pins
selector_policy
selector_schema_version
```

That is no longer correct for generated branch clusters. For new groups,
representative paths are not "all timing paths matching an exact selector."
They are the specific covered failing seed paths recorded on the group.

In cross-group context, the existing flow assumes a group has one
`first_data_source_pin` and uses `shared_first_data_source_pin` as a relationship
reason. New groups may cover multiple seed paths and therefore may have multiple
launch/source pins, multiple endpoints, a shared `emit_through` object, physical
branch anchors, and route evidence.

In Java enrichment, the current worker rejects any group kind except
`exact_startpoint_to_endpoint`. That hard rejection must be removed for the new
group kinds.

## Representative Path Contract

For new generated groups:

```text
representative paths = covered failing seed paths recorded on the group
```

Do not discover additional representative paths by:

- matching a broad `from_set`/`to_set`,
- querying Vivado again,
- adding paths through the same `emit_through`,
- adding physical neighbors,
- reusing old exact selector reconstruction.

For a clustered group, representative paths are the covered seed paths admitted
by branch clustering or low-ambiguity object fallback.

For an exact seed-boundary fallback group, the representative path is exactly
the one covered seed path.

If a covered seed path ID/rank from a group cannot be found in the failing
seed-pool export, fail with a clear error. Do not silently drop it.

If a seed path has capped or partial path-object evidence, preserve the existing
source-limit diagnostics. Omitted pins/cells/nets/branches are not negative
evidence.

## Python Mapping Payload Requirements

Update the Python mapping payload builder or add a new helper for the new group
predicate shape. A clear API shape would be:

```python
build_path_group_predicate_mapping_payload(...)
```

Use local naming if a better convention already exists.

The payload sent to Java for each new group must include:

```text
candidate_group_id
generated_vivado_path_group_name
group_kind
no_through_fallback
seed_path_id
seed_rank
seed_slack
covered_seed_paths
covered_seed_path_ids
covered_seed_count
from_set
to_set
group_width
max_group_width
match_anchor
emit_through
generated_group_path_tcl, if available
representative_paths
representative_path_count
matching_path_count, if kept for compatibility
ordered_pins
ordered_cells
ordered_nets
route_branch_observations
vivado_path_evidence_limits
mapping_payload_limits
```

For every covered representative path, include at least:

```text
path id
rank
slack
startpoint
endpoint
admission_reason
branch_overlap_status
emit_through_present
ordered pins/cells/nets evidence, capped by existing payload limits
per-net source/sink pins needed for route branch observations
```

The payload must still respect existing caps:

```text
rw_mapping_max_representative_paths_per_group
rw_mapping_max_ordered_pins_per_group
rw_mapping_max_ordered_cells_per_group
rw_mapping_max_ordered_nets_per_group
rw_mapping_max_route_branch_observations_per_group
```

If the representative-path cap omits some covered seed paths, the group remains
valid, but the omission must be recorded in `mapping_payload_limits`. The Java
worker should enrich the capped representative subset and report source limits
truthfully. The covered seed path list itself should remain present as metadata
so the group membership is not lost.

The payload must include enough objects for Java to resolve geometry and route
evidence:

- all covered seed startpoints in `from_set`,
- all covered seed endpoints in `to_set`,
- `emit_through` object for clustered groups,
- pins/cells/nets from selected representative paths,
- route branch observations from selected representative paths,
- match-anchor resources when available.

Do not require old exact selector fields for new groups. If a compatibility
`selector` object remains in the snapshot during transition, it must not be used
to derive group membership for new group kinds.

Keep the old exact-selector mapping path working if it is still used by the old
production extractor before Seam 10.

## Java Worker Requirements

Update `CandidateGroupFeatureService` so the worker accepts the new group kinds
and consumes the new predicate fields.

The worker should support at least:

```text
critical_path_branch_cluster
exact_seed_boundary
```

and any equivalent local group-kind constants introduced in Prompt 1.

It may keep support for:

```text
exact_startpoint_to_endpoint
```

while the old production extractor still exists.

For new groups, Java must not reject the payload merely because:

- `selector.group_kind` is not `exact_startpoint_to_endpoint`,
- `through_data_pins` is absent or not relevant,
- there is more than one startpoint or endpoint,
- `first_data_source_pin` is absent as a single top-level field,
- `emit_through` is present for clustered groups.

Java should consume:

```text
from_set
to_set
covered_seed_paths
representative_paths
ordered_pins
ordered_cells
ordered_nets
route_branch_observations
match_anchor
emit_through
```

and preserve existing output evidence as much as possible:

- mapping report object counts,
- unresolved pins/cells/nets diagnostics,
- geometry evidence,
- route branch details,
- fanout hot-net evidence,
- congestion overlap,
- route pressure,
- blockers,
- route geometry budget diagnostics.

Do not add semantic root-cause labels, recommended actions, or action scores.
The enrichment output should describe evidence and limitations, not infer cause.

If a field cannot be used by Java yet, preserve it in diagnostics or metadata
and explain why. Do not swallow it silently.

## Cross-Group Context Requirements

Update cross-group context so it no longer assumes exactly one
`first_data_source_pin` per group.

For new groups, relationship evidence should use:

- covered seed path IDs,
- covered seed startpoints,
- covered seed endpoints,
- emitted through object kind/name,
- match-anchor resources,
- route nets,
- route PIP/tile keys from enrichment,
- Vivado congestion area overlap,
- RapidWright pressure region overlap.

The relationship reason ordering must remain deterministic. A reasonable order
is:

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

Use local names if the existing output schema has a better convention, but do
not keep `shared_first_data_source_pin` as the only data-source relationship for
new groups.

Cross-group context may still compare only the current most-critical group
against each other emitted group, as the existing definition does. It must
validate that the reference group contains the current absolute worst path.

Do not add non-seed paths to cross-group context. Cross-group evidence may show
overlap between groups, but it must not change group membership.

## Artifact And Schema Expectations

Add opt-in benchmark artifacts for the new predicate enrichment path. Clear
names would be:

```text
path_group_predicate_mapping_payload.json
path_group_predicate_rapidwright_mapping_report.json
path_group_predicate_rapidwright_enrichment.json
path_group_predicate_cross_group_context.json
path_group_predicate_cross_group_context_diagnostics.json
```

Use local names if prior prompts established different artifact names.

The artifacts should make these checks easy:

- Java accepted the new group kinds,
- representative paths are exactly covered seed paths, modulo explicit payload
  caps,
- no non-seed path became a representative path,
- `from_set`, `to_set`, `emit_through`, `match_anchor`, and covered path
  metadata reached the worker payload,
- route/geometry/fanout/pressure evidence still appears where available,
- cross-group context uses new predicate evidence instead of a single
  `first_data_source_pin`.

Do not change the compact LLM-facing final matrix in this prompt unless a
focused benchmark mode needs a diagnostic copy. Final feature snapshot
integration belongs to Seam 10.

## Benchmark Smoke

Add or extend a narrow benchmark exercise for this seam. Prefer a dedicated
opt-in flag such as:

```text
--exercise-path-group-predicate-enrichment
```

When enabled, the benchmark should:

1. Run or reuse the Seam 8 seed-path clustering checkpoint results.
2. Build the new RapidWright mapping payload from generated group predicates.
3. Send the payload to the Java worker for mapping/enrichment.
4. Build cross-group context from the new predicate groups and enrichment.
5. Write the new predicate mapping/enrichment/cross-group artifacts.
6. Add a timeline event with a clear operation name, for example:

```text
enrich_path_group_predicates
```

7. Record a short status summary in the benchmark summary or case logs.

The flag may imply `--exercise-path-group-seed-clustering-checkpoint` so users
do not need to pass every prior exercise flag manually. Avoid duplicate
expensive work if both flags are present.

This benchmark smoke must not run `phys_opt_design`, save output DCPs, mutate
Vivado constraints, or change DCP loading/checkpoint behavior.

## Out Of Scope

Do not implement later seams in this prompt:

- replacing the full production `extract_feature_evidence` sequence,
- changing the compact final feature matrix projection,
- main controller/runtime path-group selection,
- physopt recipe execution,
- promotion/rollback changes,
- cleanup of old exact-selector extraction code.

Do not modify DCP loading, checkpoint identity, official output checkpoint
ownership, or runtime promotion behavior.

## Likely Files To Change

Expected changes should be limited to:

- `src/fpl26_agent/features/rapidwright_mapping.py`
  - Add new predicate mapping payload support, representative path selection,
    validator updates, and schema-safe metadata.
- `src/fpl26_agent/features/cross_group.py`
  - Update relationship evidence for new group predicates.
- `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupFeatureService.java`
  - Accept new group kinds and consume predicate fields.
- `src/fpl26_agent/sessions/rw_worker_client.py`
  - Only if a small request wrapper change is required for the new payload.
- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Add the opt-in predicate enrichment smoke flag/artifacts/timeline event.
- `tools/feature_extraction/README.md`
  - Only if you add a user-facing benchmark flag that needs one-line
    documentation.
- `tests/unit/test_path_group_predicate_mapping.py`
  - Focused Python mapping tests for new group predicates.
- `tests/unit/test_path_group_predicate_cross_group.py`
  - Focused cross-group context tests for new predicate evidence.
- Java/worker focused tests, using the existing local test pattern.
- `tests/unit/test_feature_extraction_limits.py`
  - Only if you add new CLI validation or limit policy names.
- `tests/unit/test_feature_extraction_timeline.py`
  - Only if timeline expectations need a narrow update.

Any additional file change must be justified in the final response and must
stay strictly tied to Prompt 9.

## Unit Test Requirements

Add focused tests for the new predicate enrichment contract.

Cover at least:

- clustered group representative paths are exactly the covered failing seed
  paths recorded on the group,
- exact seed-boundary fallback representative path is exactly its one covered
  seed path,
- mapping payload rejects a covered seed path ID/rank that is missing from the
  seed-pool export,
- mapping payload does not include an uncovered timing path even if it shares
  the same startpoint, endpoint, or `emit_through`,
- mapping payload includes `from_set`, `to_set`, `emit_through`,
  `match_anchor`, covered path metadata, and generated Tcl metadata,
- representative path caps preserve covered-path metadata and report omitted
  representative paths in limit metadata,
- old exact-selector mapping still works if the old production flow still uses
  it,
- cross-group context accepts clustered groups without a single
  `first_data_source_pin`,
- cross-group context emits deterministic relationship reasons for shared
  seed path/startpoint/endpoint, shared `emit_through`, shared branch resource,
  shared net, and shared route PIPs/tiles,
- cross-group context validates the reference group contains the absolute worst
  path,
- Java worker accepts new group kinds,
- Java worker rejects an unsupported group kind,
- Java worker preserves route/geometry/fanout/pressure evidence for new groups
  where the fixture provides resolvable objects,
- validators reject enrichment reports that include forbidden root-cause or
  action-score fields.

Run focused tests, adjusting file names to match where you placed coverage:

```powershell
python -m pytest tests\unit\test_path_group_predicate_mapping.py tests\unit\test_path_group_predicate_cross_group.py -q
```

Also run relevant existing regression tests:

```powershell
python -m pytest tests\unit\test_rapidwright_mapping_payload_limits.py tests\unit\test_rapidwright_route_geometry_limits.py tests\unit\test_rapidwright_route_branch_evaluation_limits.py tests\unit\test_rapidwright_fanout_limits.py tests\unit\test_feature_extraction_limits.py tests\unit\test_feature_extraction_timeline.py -q
```

If you add Java worker tests, run the focused Java/worker test command used by
the repository. Do not run the full unit suite unless a focused failure
indicates broader fallout.

## Lightweight Benchmark Requirement

Run one small feature extraction benchmark smoke with predicate enrichment
enabled. Prefer `vexriscv_re-place_2025.1`; use `amd_mini-isp_2025.1` if the
preferred DCP is unavailable.

Example command, assuming the suggested flag name:

```powershell
$stamp = Get-Date -Format "yyyyMMddTHHmmss"
python tools\feature_extraction\feature_extraction_benchmark.py `
  --filter vexriscv_re-place_2025.1 `
  --max-dcps 1 `
  --compile-worker auto `
  --output-dir "tools\feature_extraction\outputs\prompt_9_predicate_enrichment_$stamp" `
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
  --exercise-path-group-predicate-enrichment
```

Do not add `--exercise-physopt-integration`.

Do not add `--save-output-dcp` unless needed to debug a failure.

If the first small DCP produces only exact fallback groups and no clustered
group, run the other small DCP once. If neither small DCP naturally creates a
clustered group, document that the real benchmark proved worker integration for
the observed group kinds and that clustered-group behavior is covered by focused
tests. Do not claim real-DCP clustered-group proof from a run that did not
contain one.

Real Vivado/RapidWright benchmark runs may require outside-sandbox execution.
Follow `AGENTS.md`: request approval rather than silently replacing the real
benchmark with a dry run.

Inspect:

- benchmark exit status,
- case `logs/timeline.md`,
- Seam 8 checkpoint artifact,
- `path_group_predicate_mapping_payload.json`,
- `path_group_predicate_rapidwright_mapping_report.json`,
- `path_group_predicate_rapidwright_enrichment.json`,
- `path_group_predicate_cross_group_context.json`,
- `path_group_predicate_cross_group_context_diagnostics.json`,
- existing old production artifacts:
  - `candidate_path_group_snapshot.json`,
  - `vivado_critical_paths.json`,
  - `rapidwright_enrichment.json`,
  - `final_feature_matrix.json`.

Success for this prompt means:

- the new predicate mapping payload exists and parses as JSON,
- Java accepts the new group kinds observed in the benchmark,
- representative paths match covered seed paths, modulo explicit payload caps,
- no non-seed path appears as a representative path,
- enrichment report contains expected route/geometry/fanout/pressure sections
  where evidence is available,
- cross-group context is generated without relying on a single
  `first_data_source_pin`,
- old production exact-selector benchmark artifacts still write,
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

Benchmark failures must be investigated. Do not ignore failures that affect
representative path selection, Java group-kind acceptance, enrichment evidence,
cross-group context, artifact writing, imports, timeline, or existing
exact-selector artifacts.

Do not treat suspicious outputs as success. In particular, investigate:

- representative path counts that are always zero for non-empty groups,
- Java silently accepting payloads but emitting no group evidence,
- new group kinds being downgraded to exact selectors,
- non-seed paths appearing in representative paths,
- cross-group context containing only empty relationships when overlap evidence
  exists,
- missing old production artifacts when this seam is not replacing production.

## Internet And Documentation

Internet use is allowed whenever useful. You may consult online documentation,
upstream source references, API docs, tool manuals, issue trackers, examples,
or other authoritative sources to verify implementation details.

If exact behavior depends on RapidWright APIs, Java worker JSON handling,
benchmark artifact formats, or DCP/tool behavior, verify those APIs locally or
against official documentation. Do not rely on memory for external API
behavior.

Mention any external sources used in the final response.

## Completion Criteria

You may finish only when:

- Python mapping payloads support the new path-group predicate shape,
- representative paths for new groups are exactly covered failing seed paths,
  subject only to explicit payload caps,
- new payloads include `from_set`, `to_set`, `emit_through`, `match_anchor`, and
  covered seed path metadata,
- Java worker accepts the new group kinds and preserves existing enrichment
  outputs where evidence is available,
- cross-group context uses new predicate evidence and no longer requires a
  single `first_data_source_pin`,
- old exact-selector mapping remains compatible if still used before Seam 10,
- the opt-in predicate enrichment benchmark mode/artifacts exist,
- changes are limited to the files required for Prompt 9,
- relevant requirements from `context.md` are preserved,
- any external API or tool behavior used by the implementation has been
  verified,
- focused unit tests pass,
- the lightweight feature extraction benchmark predicate-enrichment smoke
  passes on a small DCP, or a real environment blocker is investigated and
  reported,
- benchmark outputs/logs are inspected when the benchmark runs,
- existing old exact-selector production artifacts still work,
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
