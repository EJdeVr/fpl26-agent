Prompt 6

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

Benchmarks involving Vivado must be requested to run outside of the sandbox; otherwise they will not work.

## Objective

Replace eager path-group anchor materialization with compact routed-resource overlap indexing.

The goal is to keep the current semantic model:

- generated path groups are bundles of failing setup seed paths,
- clustered groups are based on shared routed resources or routed branch evidence,
- final Vivado `group_path` commands still use logical handles such as pins, nets, or cells,
- PIPs, nodes, branch signatures, and net segments are physical overlap evidence, not direct Vivado `group_path` predicates.

The current implementation explodes this evidence into huge Python object sets before it knows which resources matter. This prompt should change that shape. It should build compact `resource_key -> seed path bitmask` indexes first, rank indexed resources against the current worst uncovered seed path, and materialize detailed group evidence only for selected groups.

Do not turn this into a broad refactor. Keep changes as small as possible while making the new indexing path clean and removing stale eager-anchor code that is no longer used.

## Context To Preserve

The feature-extraction runtime optimization effort is moving Vivado out of feature-time static probing. By this point, earlier chunks should have removed Vivado blockers, Vivado congestion/utilization, legacy critical-path compatibility export, and feature-time Vivado emit-through resolution during intermediate clustering.

For this prompt, Vivado must not be introduced into path-group clustering. Path-group creation should be pure Python over timing-truth seed paths plus RapidWright-backed routed branch evidence.

The relevant target flow is:

1. Vivado exports timing truth:
   - failing setup seed paths,
   - ordered timing pins,
   - slack, requirement, delay, and logic-level fields,
   - optional global timing summary.
2. RapidWright-derived enrichment provides static/physical routed facts:
   - branch segments,
   - route PIPs/nodes,
   - candidate through-object handles,
   - fanout/route-pressure/congestion-proxy facts where available.
3. Python builds generated path groups from shared routed-resource overlap.
4. Python keeps a small ordered emit-through candidate list for each selected group.
5. Exact Vivado emit-through resolution is a later/following concern. This prompt should prepare the data shape for it but should not implement a new Vivado resolver.

The observed runtime motivation from the large `boom_soc_2025.1` feature-extraction run is:

- `export_failing_seed_pool`: 77.198s
- `extract_path_group_branches`: 4.540s
- `resolve_path_group_anchors`: 21.420s
- `create_path_group_clusters`: 128.223s
- `resolve_generated_path_group_tcl`: 103.271s
- `enrich_candidate_path_groups`: 152.692s
- total feature extraction: 659.909s

That run created:

- 382,405 raw anchors,
- 1,912,025 raw emit-through candidates,
- 11,270 semantic candidate pairs,
- only 3 selected generated groups.

The key conclusion is that resolving routed paths is necessary, but materializing every possible `(anchor, emit-through)` candidate up front is not. Once routed branch evidence exists, counting which routing resources are shared by seed paths should be an inverted-index problem.

## Scope

This prompt is responsible for:

- replacing eager full-object anchor generation with compact overlap indexes,
- querying resources on the current worst uncovered seed path,
- scoring indexed resources before materializing detailed candidate/group evidence,
- materializing final group evidence only for selected groups,
- preserving routed-resource overlap semantics,
- adding useful diagnostics for index size, considered resources, selected resources, admission, rejection, and width-cap behavior,
- rewriting tests that currently assert the old eager-anchor contract.

This prompt is intentionally out of scope for:

- changing DCP loading,
- changing Vivado timing-truth extraction,
- implementing selected emit-through exact resolution in Vivado,
- modifying physopt action execution,
- reintroducing Vivado blockers, congestion, utilization, or generated Tcl resolution,
- adding legacy fallbacks for the old anchor materialization path,
- changing planner prompt/gateway behavior except where required by changed path-group artifact shapes.

Do not add a second hard cap such as "validate only 5 groups" in this work. Use the existing generated-group policy/configuration that bounds path-group creation earlier in the flow.

## Files To Inspect

Start with these files only, then inspect direct callers/tests as needed:

- `docs/feature_extraction/implementation_plan.md`
  - Read the section for Chunk 6, "Replace Anchor Materialization With Overlap Indexing."
- `docs/feature_extraction/context.md`
  - Read the path-group creation, runtime bottleneck, target flow, and Prompt/Chunk 6 sections.
- `src/fpl26_agent/features/path_groups/anchor_resolution.py`
  - Current clustering/ranking logic. Look for `build_lazy_path_groups_with_anchor_resolution(...)`, eager anchor conversion, candidate-pair ranking, diagnostics, and selected-group construction.
- `src/fpl26_agent/features/path_groups/anchor_candidates.py`
  - Current source of eager `BranchAnchorCandidate` and `EmitThroughCandidate` explosion. This should become a selected-group evidence materializer or be narrowed/deleted if no longer needed.
- `src/fpl26_agent/features/path_groups/models.py`
  - Constants and model contracts such as anchor kinds, group kinds, `MAX_GROUP_WIDTH`, generated group fields, match-anchor shape, and `group_width` invariants.
- `src/fpl26_agent/features/path_groups/clustering.py`
  - Reuse existing admission/width-cap helpers where possible, especially logic that admits seed paths under `MAX_GROUP_WIDTH`.
- `src/fpl26_agent/features/path_group_branch_extraction.py`
  - Understand the branch report/segment fields that provide RapidWright-backed routed-resource evidence.
- `src/fpl26_agent/features/extraction.py`
  - Feature extraction stage names and artifact-writing integration. Rename or replace old `resolve_path_group_anchors` style stages if they no longer describe the work.
- Existing path-group tests under `tests/unit/`
  - Inspect only tests that fail or directly reference anchor materialization, clustering, path-group predicates, feature snapshot artifacts, or pipeline stage names.
- `tools/benchmark/run_recipe_portfolio_benchmark.py`
  - Benchmark entry point. Editing this tool is allowed if needed to preserve production-like control flow or add small diagnostics, as long as other benchmark functionality is not broken.

## Required Design

Implement a compact resource-overlap index over resolved branch evidence.

At a high level, build these concepts or equivalent clean structures:

- resource key:
  - stable kind/name identity for a routed resource or branch-derived resource,
  - expected kinds include PIP, node, branch signature, and net segment when present in branch evidence,
  - do not silently drop a resource family just to reduce counts; if a family must be bounded or disabled, make that explicit in diagnostics and justify it with tests/benchmark evidence.
- resource entry:
  - resource key,
  - seed-path bitmask or compact set of seed path ids,
  - representative branch segments,
  - small ordered candidate emit-through handles derived from the representative segments,
  - enough metadata to materialize final selected group evidence later.
- seed index:
  - stable mapping from seed path id/rank to bit position,
  - slack/criticality data needed for scoring,
  - startpoint/endpoints needed by existing group construction.

Build the index in one pass over RapidWright-backed branch segment evidence:

- skip unresolved branch segments for overlap matching, but count unresolved reasons in diagnostics,
- for each resolved segment, add compact resource memberships without constructing full `BranchAnchorCandidate` objects for every resource,
- deduplicate memberships so repeated resource occurrence on the same seed path does not inflate overlap,
- preserve deterministic ordering for resource keys, representative segments, and candidate emit-through handles.

Cluster groups by querying the index:

1. Track uncovered seed paths.
2. Pick the current worst uncovered seed path.
3. Look up only resources that occur on that seed path.
4. Score those indexed resources by overlap and criticality before materializing group evidence.
5. Use existing width-cap admission logic where possible:
   - `group_width = len(from_set) * len(to_set)`,
   - reject/admit paths deterministically under `MAX_GROUP_WIDTH`.
6. Materialize detailed match-anchor/group evidence only for the selected resource.
7. Keep a small ordered list of possible emit-through handles for the selected resource/group.
8. If no shared routed resource can form a clustered group for a seed path, preserve the existing exact seed-boundary fallback behavior.

`PG_AUTO_0` must still include the absolute worst failing seed path when failing seed paths exist.

Groups must still be based on shared routed resources. A final selected group should be able to point back to the selected resource key and representative routed segment/branch evidence.

Do not use logical pins/nets/cells as the primary proof of overlap. They are candidate `group_path -through` handles. The physical overlap proof is the selected routed resource or branch-derived resource.

## Diagnostics And Artifacts

Add or update diagnostics so a benchmark run can prove the new implementation is not doing the old eager explosion.

Prefer a structured artifact such as `path_group_overlap_index_diagnostics.json`, or update the current equivalent artifact if one already exists. The diagnostics should include at least:

- total resources indexed,
- resource counts by kind,
- total resource/path memberships,
- unresolved branch segment counts/reasons,
- resources considered per emitted group,
- selected resource keys,
- selected resource kind/name,
- admitted seed path counts,
- rejected seed path counts,
- width rejection counts,
- selected group coverage,
- whether fallback exact seed-boundary groups were emitted,
- final number of materialized groups,
- final number of materialized emit-through candidate handles.

Remove or replace misleading old diagnostics such as massive `raw_anchor_count` and `raw_candidate_emit_through_count` if those fields no longer describe the implementation. Do not keep stale schema or artifact fields purely for compatibility.

Stage/timeline naming should reflect the new flow. For example, prefer names like `build_resource_overlap_index` and `create_path_group_clusters` over `resolve_path_group_anchors` if no anchor-resolution pass remains.

## Implementation Notes

Keep the implementation deterministic:

- stable sort resource keys,
- stable tie-break scoring,
- stable selected group ids/names,
- stable candidate emit-through ordering,
- stable diagnostics output.

Avoid repeated full scans of all indexed resources during each group selection. The intended query shape is "resources on the current worst uncovered seed path," not "rank every resource in the design for every group."

Use compact bitmasks or another efficient set representation for seed membership. The seed pool is bounded enough that Python integers as bitsets may be a good fit. If you choose a different representation, keep it simple and justify it in code/tests.

Keep comments sparse and useful. Do not leave stale TODOs in implemented paths.

## Tests

Rewrite tests that only preserve the old eager-anchor contract. Do not delete failing checks just to make the suite pass.

Add or update narrow tests that prove:

- a small fixture with two or more seed paths sharing a PIP/resource forms a clustered generated group from that shared resource,
- `PG_AUTO_0` includes the absolute worst seed path,
- width-cap admission admits/rejects deterministically and records width rejections,
- unresolved branch segments are skipped for overlap indexing and counted in diagnostics,
- detailed anchor/group evidence is materialized only for selected groups,
- old eager counts are gone or replaced by overlap-index diagnostics,
- no Vivado session or Tcl resolver is called from clustering.

Useful targeted commands:

```powershell
python -m compileall -q src\fpl26_agent tools\benchmark
python -m pytest tests\unit\test_path_group_anchor_resolution.py tests\unit\test_path_group_creation.py tests\unit\test_path_group_seed_clustering_checkpoint.py tests\unit\test_feature_snapshot_pipeline.py tests\unit\test_path_group_predicate_mapping.py -q
```

Adjust the exact test list to the files that exist after previous chunks. Prefer adding or rewriting prompt-specific tests over running unrelated broad suites.

A test may be rewritten only when it asserts intentionally removed eager-anchor behavior and the replacement test gives equal or better coverage of the new overlap-index contract. Explain such rewrites in the final response.

## Benchmark Verification

Run a lightweight feature-extraction benchmark on a small DCP. Use one of:

- `amd_mini-isp_2025.1`
- `vexriscv_re-place_2025.1`

Example command:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --filter vexriscv_re-place_2025.1 --scenarios feature_extraction --max-dcps 1 --max-iterations 0 --compile-worker auto
```

Request this benchmark outside the sandbox because it involves Vivado.

Inspect the resulting benchmark output, especially:

- `feature_extraction/logs/timeline.md`,
- `feature_extraction/logs/timeline.json`,
- the candidate/path-group snapshot artifact,
- the overlap-index diagnostics artifact.

The benchmark proves success when:

- `create_path_group_clusters` runtime is substantially lower than the old eager materialization shape for the same small benchmark, or the timeline clearly shows the new indexed stages replacing the old eager stage,
- no huge raw anchor or raw emit-through candidate counts are produced,
- diagnostics show compact resource-index counts and selected resource keys,
- generated groups are still produced when failing seeds and shared routed resources exist,
- `PG_AUTO_0` covers the absolute worst failing seed path,
- selected groups cite routed-resource overlap evidence,
- no feature-time Vivado calls are added by this chunk.

A regression includes:

- clustering still materializes hundreds of thousands of anchor objects on a small design,
- selected groups lose routed-resource provenance,
- `PG_AUTO_0` no longer covers the worst seed path,
- a Vivado/Tcl path is introduced into clustering,
- candidate snapshots or planner-visible groups lose required fields without a documented schema update.

Benchmark failures must be investigated. Do not hand-wave failures that affect this prompt's required behavior.

## External References

Internet usage is allowed. Use online documentation, upstream source references, API docs, vendor docs, examples, or issue trackers whenever useful.

If you depend on exact RapidWright object APIs, Vivado object naming behavior, benchmark command behavior, JSON schema behavior, or Python serialization details, verify the exact behavior from local API references, official documentation, upstream source, or authoritative external sources before implementation. Do not rely on memory for external APIs.

## Completion Criteria

You may finish only after:

- the eager anchor materialization path has been replaced or narrowed so it is not used for full candidate generation,
- resource-overlap indexing drives path-group clustering,
- detailed evidence is materialized only for selected groups,
- diagnostics prove indexed behavior and admission/width-cap behavior,
- changes are limited to files needed for this prompt,
- stale unused eager-anchor code, schema fields, and tests introduced solely for the old contract are removed or rewritten,
- targeted tests pass,
- the lightweight feature-extraction benchmark has run outside the sandbox,
- benchmark outputs/logs/artifacts have been inspected,
- no prompt-related regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
- the final response summarizes what changed, how it was verified, what docs/sources were used, and what remains intentionally deferred.

## Implementation guidance
Important implementation guidance:
MOST IMPORTANT: First of all keep code SIMPLE and MODULAR. Avoid enormous log dumps or convoluted code when easier/shorter code suffices

This prompt was generated with the assistance of an LLM. Treat it as authoritative guidance for the current implementation task, but do not treat every statement as absolute truth without applying engineering judgment. Your own engineering judgment is leading over the literal wording of this prompt when there is a clear conflict, ambiguity, or evidence from the codebase that the prompt is incomplete or slightly incorrect.

However, this does not give permission to invent broad reimplementations, expand the scope beyond the current seam without justification, or ignore established repository rules. Do not deviate from the rules, constraints, or workflows defined in AGENTS.md. Use judgment to implement the intended seam correctly, not to redesign unrelated systems.

Before doing any implementation work, check whether previous agents documented any deviations here:

docs/feature_extraction/implementation_deviations.md

If this file exists, read it and account for any relevant prior deviations before continuing. If it does not exist, create it only if you need to document a deviation yourself.

If you deviate from this prompt in any way, even for a justified reason, briefly document the deviation in:

docs/feature_extraction//implementation_deviations.md

The deviation note should be short but specific. It should explain what was changed or not followed, why the deviation was necessary, and what evidence supports the decision. Do this before continuing with implementation work that depends on the deviation, so future agents can understand the altered path.

Implement everything explicitly requested in this prompt. Do not treat any requested item as optional or defer it unless the prompt itself explicitly says otherwise.

In addition, if you identify missing behavior that is necessary for the feature extraction reimplementation to be correct, complete, or compatible with future seams, use your engineering judgment to decide whether to implement it now. If that behavior is not already implemented and is not specifically assigned to a later implementation stage, implement it as part of the current work rather than leaving a gap for future agents.

Do not leave required or necessary behavior unimplemented based on assumptions. If something appears necessary for the current seam, or necessary to prevent the current seam from becoming incomplete or inconsistent with later seams, and there is no explicit evidence that it belongs to a specific later stage, implement it now.

For additional context, consult the implementation overview for each seam here:

docs/feature_extraction/implementation_plan.md

If more context is needed, review the surrounding prompts here:

docs/feature_extraction/prompts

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